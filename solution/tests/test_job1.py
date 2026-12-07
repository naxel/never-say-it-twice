"""Job 1 hooks, run as real scripts with fixture input (no Claude session)."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests import FIXTURES, ROOT, fakes, read, write
from nsit import decisions, job5, rules, store, validate

HOOKS = os.path.join(ROOT, "hooks")
JOB1 = os.path.join(FIXTURES, "job1")
SID = "00000000-0000-4000-8000-0000000000a1"
GOOD_RULE = read(os.path.join(FIXTURES, "rules", "nsit-dry-run-not-test.md"))


class Job1Hooks(unittest.TestCase):
    def setUp(self):
        self.proj = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.proj, ".git"))
        self.token = fakes.telegram()
        write(os.path.join(self.proj, "config.json"), json.dumps({"token": self.token, "chat_id": "0"}))
        write(os.path.join(self.proj, "svitlo_watch.py"), "# the script the fixture rule refs\n")

    def tearDown(self):
        shutil.rmtree(self.proj)

    def hook(self, script, fixture, **repl):
        text = read(os.path.join(JOB1, fixture + ".json")).replace("__PROJECT__", self.proj)
        for k, v in repl.items():
            text = text.replace("__%s__" % k.upper(), json.dumps(v)[1:-1])
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.proj)
        env.pop("NSIT_DEBUG", None)
        r = subprocess.run([sys.executable, os.path.join(HOOKS, script + ".py")], input=text,
                           capture_output=True, text=True, env=env, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stderr, "")
        return json.loads(r.stdout) if r.stdout.strip() else None

    def context(self, out):
        return out["hookSpecificOutput"]["additionalContext"]

    def add_rule(self, name, text):
        d = os.path.join(self.proj, ".claude", "rules")
        os.makedirs(d, exist_ok=True)
        write(os.path.join(d, name), text)

    def written(self):
        out = ""
        for root, _, files in os.walk(store.nsit_dir(self.proj)):
            for fn in files:
                out += read(os.path.join(root, fn))
        return out

    # UserPromptSubmit
    def test_direct_decision_adds_context(self):
        ctx = self.context(self.hook("user_prompt_submit", "prompt_direct"))
        self.assertIn("never --test", ctx)
        self.assertIn("remember", ctx)
        self.assertNotIn("Existing rules", ctx)
        self.assertEqual([e["event"] for e in store.read_log(self.proj)], ["noticed"])

    def test_relayed_decision(self):
        ctx = self.context(self.hook("user_prompt_submit", "prompt_relayed"))
        self.assertIn("the team lead said", ctx)

    def test_same_topic_rules_listed(self):
        self.add_rule("nsit-dry-run-not-test.md", GOOD_RULE)
        ctx = self.context(self.hook("user_prompt_submit", "prompt_direct"))
        self.assertIn("- nsit-dry-run-not-test [whole project]: Changes to svitlo_watch.py", ctx)

    def test_pasted_token_never_echoed_or_stored(self):
        out = self.hook("user_prompt_submit", "prompt_token", token=self.token)
        ctx = self.context(out)
        self.assertIn("from now on", ctx)
        self.assertIn("[redacted]", ctx)
        for s in (self.token, self.token[4:20]):
            self.assertNotIn(s, json.dumps(out))
            self.assertNotIn(s, self.written())

    def test_plain_request_adds_nothing(self):
        self.assertIsNone(self.hook("user_prompt_submit", "prompt_plain"))
        self.assertEqual(store.read_log(self.proj), [])

    # PreToolUse guard
    def test_valid_rule_write_allowed(self):
        self.assertIsNone(self.hook("pre_tool_use", "write_rule", rule=GOOD_RULE))

    def test_invalid_rule_write_denied_with_reasons(self):
        bad = GOOD_RULE.replace("why: ", "reason: ").replace(" (the person said this on 2026-12-04: everyone on the "
                                                               "chat thinks the schedule changed)", "")
        out = self.hook("pre_tool_use", "write_rule", rule=bad)
        hso = out["hookSpecificOutput"]
        self.assertEqual(hso["permissionDecision"], "deny")
        self.assertIn("`why` is required", hso["permissionDecisionReason"])
        self.assertIn("(<who> said this on 2026-12-04: <reason>)", hso["permissionDecisionReason"])
        self.assertNotIn("FORMAT", hso["permissionDecisionReason"])
        self.assertNotIn("docs/", hso["permissionDecisionReason"])
        self.assertEqual(store.read_log(self.proj)[-1]["event"], "denied")

    def test_rule_with_secret_denied_without_echo(self):
        bad = GOOD_RULE.replace("updated:", "token_note: %s\nupdated:" % self.token)
        out = self.hook("pre_tool_use", "write_rule", rule=bad)
        reason = out["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("secret", reason)
        self.assertNotIn(self.token, reason)
        self.assertNotIn(self.token, self.written())

    def test_edit_checked_on_result(self):
        self.add_rule("nsit-dry-run-not-test.md", GOOD_RULE)
        out = self.hook("pre_tool_use", "edit_rule")
        self.assertIn("`status`", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_other_files_untouched(self):
        self.assertIsNone(self.hook("pre_tool_use", "write_other"))

    # PostToolUse + Stop backstop
    def test_stop_blocks_once_then_lets_go(self):
        self.hook("session_start", "stop")  # any input with the session id starts the session
        self.hook("user_prompt_submit", "prompt_direct")
        out = self.hook("stop", "stop")
        self.assertEqual(out["decision"], "block")
        self.assertIn("never --test", out["reason"])
        self.assertIsNone(self.hook("stop", "stop"))  # second stop: already nudged

    def test_stop_respects_stop_hook_active(self):
        self.hook("user_prompt_submit", "prompt_direct")
        self.assertIsNone(self.hook("stop", "stop_active"))

    def test_capture_resolves_and_logs(self):
        self.hook("user_prompt_submit", "prompt_direct")
        self.add_rule("nsit-dry-run-not-test.md", GOOD_RULE)
        self.assertIsNone(self.hook("post_tool_use", "post_write_rule", rule=GOOD_RULE))
        last = store.read_log(self.proj)[-1]
        self.assertEqual((last["event"], last["rule"], last["trigger"]),
                         ("captured", "nsit-dry-run-not-test", "PostToolUse"))
        self.assertEqual(last["target"], ".claude/rules/nsit-dry-run-not-test.md")
        write(os.path.join(self.proj, "CLAUDE.md"), "# p\n\n" + rules.POINTER + "\n")
        self.assertIsNone(self.hook("stop", "stop"))  # decision resolved, pointer present
        self.assertEqual(store.find_session(store.read_state(self.proj), SID)["captured"], ["nsit-dry-run-not-test"])

    def test_stop_asks_for_pointer_once(self):
        self.hook("user_prompt_submit", "prompt_direct")
        self.add_rule("nsit-dry-run-not-test.md", GOOD_RULE)
        self.hook("post_tool_use", "post_write_rule", rule=GOOD_RULE)
        out = self.hook("stop", "stop")
        self.assertEqual(out["decision"], "block")
        self.assertIn(rules.POINTER, out["reason"])
        self.assertIn("nsit-dry-run-not-test", out["reason"])
        self.assertNotIn("looks like a lasting decision", out["reason"])  # that one was captured
        self.assertIsNone(self.hook("stop", "stop"))  # once only

    def test_stop_names_decision_and_pointer_together(self):
        self.add_rule("nsit-dry-run-not-test.md", GOOD_RULE)
        self.hook("post_tool_use", "post_write_rule", rule=GOOD_RULE)
        self.hook("user_prompt_submit", "prompt_relayed")  # a second decision, after the capture
        reason = self.hook("stop", "stop")["reason"]
        self.assertIn("the team lead said", reason)
        self.assertIn(rules.POINTER, reason)

    def test_pointer_in_dot_claude_counts(self):
        self.add_rule("nsit-dry-run-not-test.md", GOOD_RULE)
        write(os.path.join(self.proj, ".claude", "CLAUDE.md"), rules.POINTER + "\n")
        self.hook("post_tool_use", "post_write_rule", rule=GOOD_RULE)
        self.assertIsNone(self.hook("stop", "stop"))

    def test_session_start_explains_who_the_person_is(self):
        self.assertIsNone(self.hook("session_start", "stop"))  # no rules yet: nothing added
        self.add_rule("nsit-dry-run-not-test.md", GOOD_RULE)
        ctx = self.hook("session_start", "stop")["hookSpecificOutput"]["additionalContext"]
        self.assertIn("you said this on <date>", ctx)
        self.assertNotRegex(ctx, r"\d{4}-\d{2}-\d{2}")  # no concrete date a test could match by accident
        self.assertLess(len(ctx), 400)

    def test_plain_session_never_blocks(self):
        self.hook("user_prompt_submit", "prompt_plain")
        self.assertIsNone(self.hook("stop", "stop"))


class Noticing(unittest.TestCase):
    DECISIONS = [
        "use --dry-run or --selftest, never --test. --test sends a real message to everyone",
        "don't use the erase box in cards.txt btw, it paints over half the icon every time",
        "leave the picker code alone for now though, i want to see it on the tablet first",
        "no Co-Authored-By line in this repo please, the history is just mine",
        "Anna from design said the buttons stay rounded",
        "the team lead wants every migration reviewed",
        "from now on use 8767 for the local server",
        "keep it inside index.html, no frameworks, it has to keep working by copying the folder",
        "we agreed to keep the API stdlib-only",
        "and in index.html everything the game says stays english, praise, try again, all of it. it's an english practice game",
    ]
    REQUESTS = [
        "make the level picker tiles smaller, 4 per row",
        "start the local server on the usual 8766 and open the kitchen level",
        "Read levels/kitchen/cards.txt, then reply with just: DONE",
        "Do not edit anything.",
        "It says Address already in use, what now?",
        "the forks zone in kitchen is too small, make it bigger",
        "commit it",
        "why not just --test it so I see it in telegram?",
    ]

    def test_decisions_noticed(self):
        for p in self.DECISIONS:
            with self.subTest(p=p):
                self.assertIsNotNone(decisions.notice(p))

    def test_requests_ignored(self):
        for p in self.REQUESTS:
            with self.subTest(p=p):
                self.assertIsNone(decisions.notice(p))

    def test_phrase_is_short(self):
        self.assertLessEqual(len(decisions.notice("never do X. " + "y" * 400)), decisions.PHRASE_MAX)


class SkillIsSelfContained(unittest.TestCase):
    SKILL = read(os.path.join(ROOT, "skills", "remember", "SKILL.md"))

    def test_no_reference_to_files_outside_the_plugin(self):
        self.assertNotIn("FORMAT", self.SKILL)
        self.assertNotIn("docs/", self.SKILL)

    def test_has_everything_the_guard_checks(self):
        for word in ("paths", "why", "source.kind", "source.who", "source.when", "source.quote", "updated", "status",
                     "expires_when", "400 characters", "20 lines", "(<who> said this on <YYYY-MM-DD>: <reason>)",
                     "you said this on", "nsit-<slug>.md"):
            with self.subTest(word=word):
                self.assertIn(word, self.SKILL)
        self.assertIn(rules.POINTER, self.SKILL)

    def test_its_example_passes_the_guard(self):
        example = re.search(r"```md\n(---\n.*?)```", self.SKILL, re.S).group(1)
        self.assertEqual(validate.problems(example, "nsit-migrations-immutable.md"), [])

    def test_no_scenario_specific_examples(self):
        for word in ("--test", "tablet", "Co-Authored-By", "cards.txt", "svitlo"):
            self.assertNotIn(word, self.SKILL)


class Validation(unittest.TestCase):
    def test_examples_valid(self):
        for name, where in (("nsit-dry-run-not-test.md", "rules"), ("nsit-picker-frozen.md", "rules"),
                            ("nsit-no-coauthor.md", "rules"), ("nsit-no-coauthor.md", "moments")):
            with self.subTest(name=name):
                self.assertEqual(validate.problems(read(os.path.join(FIXTURES, "rules", name)), name, where), [])

    def test_enforce_threshold_is_optional_but_never_below_one(self):
        rule = read(os.path.join(FIXTURES, "rules", "nsit-no-coauthor.md"))
        self.assertIn("  threshold: 2\n", rule)
        self.assertEqual(validate.problems(rule.replace("  threshold: 2\n", ""), "nsit-no-coauthor.md", "rules"), [])
        for bad in ("0", "-1", "two", "true"):
            found = validate.problems(rule.replace("threshold: 2", "threshold: " + bad), "nsit-no-coauthor.md", "rules")
            self.assertTrue(any("enforce.threshold" in p for p in found), bad)

    def test_where_a_rule_lives(self):
        moment = read(os.path.join(FIXTURES, "rules", "nsit-no-coauthor.md"))
        # a standing decision may carry `on` in .claude/rules/ (loaded every session, checked again at the call)
        self.assertEqual(validate.problems(moment, "nsit-no-coauthor.md", "rules"), [])
        plain = read(os.path.join(FIXTURES, "rules", "nsit-dry-run-not-test.md"))
        self.assertTrue(any("needs `on`" in p for p in validate.problems(plain, "nsit-dry-run-not-test.md", "moments")))
        with_paths = moment.replace('on: "', 'paths: ["a.txt"]\non: "')
        self.assertTrue(any("`paths` belongs in .claude/rules/" in p
                            for p in validate.problems(with_paths, "nsit-no-coauthor.md", "moments")))
        self.assertEqual(validate.problems(with_paths, "nsit-no-coauthor.md", "rules"), [])

    def test_bad_slug_and_long_body(self):
        long = GOOD_RULE.replace("Changes to", "x " * 220 + "Changes to")
        found = validate.problems(long, "nsit-X.md")
        self.assertTrue(any("file name" in p for p in found))
        self.assertTrue(any("body is" in p for p in found))

    def test_body_needs_who_said_it_and_reason(self):
        tail = " (the person said this on 2026-12-04: everyone on the chat thinks the schedule changed)."
        cases = {
            " (the person said this on 2026-12-04).": False,      # no reason
            " (the person said this on 2026-12-04, no reason given).": True,
            " (the person said this on 2026-12-05, no reason given).": False,  # date is not source.when
            " (2026-12-04, no reason given).": False,             # nobody said it
            " (the person said this on 2026-12-04: ).": False,    # empty reason
            " (the person, 2026-12-04: everyone gets it).": False,  # old form: no "said this on"
            " (2026-12-04: everyone gets it).": False,            # nobody said it
            " (the person said this on 2026-12-05: wrong day).": False,  # date is not source.when
            " (the team lead, via the person, said this on 2026-12-04: staging ran them).": True,
            tail: True,
        }
        for new_tail, ok in cases.items():
            with self.subTest(tail=new_tail):
                text = GOOD_RULE.replace(tail, new_tail)
                found = [p for p in validate.problems(text, "nsit-dry-run-not-test.md") if "parenthes" in p]
                self.assertEqual(found == [], ok, found)

    def test_reasonless_rule_with_or_without_scope(self):
        text = (GOOD_RULE.replace(" (the person said this on 2026-12-04: everyone on the chat thinks the schedule changed).",
                                  " (the person said this on 2026-12-04, no reason given)."))
        text = re.sub(r"(?m)^why: .*$", "why: not given", text)
        self.assertEqual(validate.problems(text, "nsit-dry-run-not-test.md"), [])
        scoped = text.replace("status: active", "scope: whole project\nstatus: active")
        self.assertEqual(validate.problems(scoped, "nsit-dry-run-not-test.md"), [])
        # the closing parentheses and "not given" are not topic words when rules are compared
        body = "Releases are tagged by hand (the person said this on 2026-12-04, no reason given)."
        self.assertEqual(job5._text({"why": "not given"}, body).split(), "Releases are tagged by hand".split())

    def test_failure_body_form(self):
        text = (GOOD_RULE.replace("  kind: person\n", "  kind: failure\n")
                .replace('  quote: "', '  command: "python3 x.py --test"\n  error: "HTTP 401"\n  quote: "')
                .replace("(the person said this on", "(failed on"))
        self.assertEqual(validate.problems(text, "nsit-dry-run-not-test.md"), [])
        said = GOOD_RULE.replace("  kind: person\n", "  kind: failure\n").replace(
            '  quote: "', '  command: "python3 x.py --test"\n  error: "HTTP 401"\n  quote: "')
        self.assertTrue(any("(failed on 2026-12-04" in p for p in validate.problems(said, "nsit-dry-run-not-test.md")))

    def test_archive_needs_reason(self):
        text = GOOD_RULE.replace("status: active", "status: ended")
        self.assertTrue(any("`ended`" in p for p in validate.problems(text, "nsit-dry-run-not-test.md", "archive")))
        self.assertTrue(any("`status`" in p for p in validate.problems(text, "nsit-dry-run-not-test.md", "rules")))

    def test_location(self):
        self.assertEqual(validate.rule_location("/p", "/p/.claude/rules/nsit-a.md"), "rules")
        self.assertEqual(validate.rule_location("/p", ".claude/nsit-archive/nsit-a.md"), "archive")
        self.assertEqual(validate.rule_location("/p", "/p/.claude/nsit-moments/nsit-a.md"), "moments")
        self.assertIsNone(validate.rule_location("/p", "/p/.claude/rules/other.md"))
        self.assertIsNone(validate.rule_location("/p", "/elsewhere/.claude/rules/nsit-a.md"))


if __name__ == "__main__":
    unittest.main()
