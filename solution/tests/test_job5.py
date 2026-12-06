"""Job 5, clean instructions: update instead of duplicate, supersede to the archive, one pointer line,
a contradiction flagged with both rules named. Real hook scripts, JSON fixtures in fixtures/job5/."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests import FIXTURES, ROOT, read, write
from nsit import rules, store

HOOKS = os.path.join(ROOT, "hooks")
FX = os.path.join(FIXTURES, "job5")


def rule(body, why="they said so", extra="", status="active", when="2026-12-04"):
    return ("---\nwhy: %s\nsource:\n  kind: person\n  who: the person\n  when: %s\n  quote: \"as said\"\n"
            "updated: %s\nstatus: %s\nexpires_when: \"never\"\n%s---\n%s (the person said this on %s: %s)\n"
            % (why, when, when, status, extra, body, when, why))


ROUND = rule("A round is all items of the level, in random order.", why="a short round keeps little kids engaged")


class Base(unittest.TestCase):
    def setUp(self):
        self.proj = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.proj, ".claude", "rules"))
        os.makedirs(os.path.join(self.proj, ".claude", "nsit-archive"))
        self.put("nsit-round-size", ROUND)

    def tearDown(self):
        shutil.rmtree(self.proj)

    def put(self, name, text, folder="rules"):
        write(os.path.join(self.proj, ".claude", folder, name + ".md"), text)

    def hook(self, script, fixture, **repl):
        text = read(os.path.join(FX, fixture + ".json")).replace("__PROJECT__", self.proj)
        for k, v in repl.items():
            text = text.replace("__%s__" % k.upper(), json.dumps(v)[1:-1])
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.proj)
        env.pop("NSIT_DEBUG", None)
        r = subprocess.run([sys.executable, os.path.join(HOOKS, script + ".py")], input=text,
                           capture_output=True, text=True, env=env, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stderr, "")
        return json.loads(r.stdout) if r.stdout.strip() else None

    def pre_rule(self, name, text, folder="rules"):
        path = os.path.join(self.proj, ".claude", folder, name + ".md")
        return self.hook("pre_tool_use", "pre_write", path=path, content=text)

    def ctx(self, out):
        return ((out or {}).get("hookSpecificOutput") or {}).get("additionalContext", "")

    def hso(self, out):
        return (out or {}).get("hookSpecificOutput") or {}


class UpdateInsteadOfDuplicate(Base):
    def test_a_second_file_on_the_same_thing_gets_the_existing_one_named_with_scope_and_first_line(self):
        text = self.ctx(self.pre_rule("nsit-items-per-round", rule("Rounds are 10 random items.",
                                                                    why="25 items per round is too long")))
        self.assertIn("nsit-round-size", text)
        self.assertIn("[whole project]", text)
        self.assertIn("A round is all items of the level", text)
        self.assertIn("edit THAT file", text)

    def test_editing_the_same_file_is_not_flagged(self):
        out = self.pre_rule("nsit-round-size", rule("A round is 10 random items.", why="25 items is too long"))
        self.assertEqual(self.ctx(out), "")

    def test_an_unrelated_rule_is_not_flagged(self):
        out = self.pre_rule("nsit-no-lodash", rule("No lodash in this repo.", why="bundle size"))
        self.assertEqual(self.ctx(out), "")

    def test_same_on_target_counts_even_without_shared_words(self):
        extra = 'on: "Bash(git push*)"\n'
        self.put("nsit-push", rule("Pushes go through review.", why="four eyes", extra=extra))
        out = self.pre_rule("nsit-force", rule("Never force.", why="history", extra=extra))
        self.assertIn("nsit-push", self.ctx(out))

    def test_prompt_lists_candidates_with_scope_and_the_claude_md_line(self):
        write(os.path.join(self.proj, "CLAUDE.md"), "# p\n- A round = all items of the level, in random order.\n")
        text = self.ctx(self.hook("user_prompt_submit", "prompt",
                                  prompt="from now on rounds are 10 random items, because 25 items is too long. "
                                         "Always."))
        self.assertIn("nsit-round-size [whole project]", text)
        self.assertIn("CLAUDE.md:2:", text)


class Contradiction(Base):
    def test_a_different_number_flags_both_rules(self):
        text = self.ctx(self.pre_rule("nsit-items-per-round", rule("A round is 10 random items of the level.",
                                                                    why="25 items per round is too long")))
        self.assertIn("may contradict", text)
        self.assertIn("nsit-round-size", text)
        self.assertIn("CONTRADICT", text)

    def test_opposite_polarity_flags(self):
        self.put("nsit-hint", rule("The hint shows only after the button is pressed, never automatically.",
                                   why="kids should try first"))
        text = self.ctx(self.pre_rule("nsit-hint-misses", rule("The hint shows automatically after 3 misses.",
                                                               why="waiting is too slow")))
        self.assertIn("CONTRADICT", text)
        self.assertIn("nsit-hint", text)


class Supersede(Base):
    SUPERSEDED = rule("A round is all items of the level, in random order.", why="a short round keeps kids engaged",
                      status="superseded", extra="superseded_by: nsit-items-per-round\n").replace(
        "expires_when:", 'ended:\n  on: 2026-12-06\n  reason: "the person wants 10 items"\nexpires_when:')

    def test_a_superseded_archive_file_needs_superseded_by(self):
        bad = self.SUPERSEDED.replace("superseded_by: nsit-items-per-round\n", "")
        out = self.pre_rule("nsit-round-size", bad, folder="nsit-archive")
        self.assertEqual(self.hso(out)["permissionDecision"], "deny")
        self.assertIn("superseded_by", self.hso(out)["permissionDecisionReason"])
        self.assertIsNone(self.pre_rule("nsit-round-size", self.SUPERSEDED, folder="nsit-archive"))

    def test_it_is_logged_as_superseded_and_no_longer_active(self):
        os.remove(os.path.join(self.proj, ".claude", "rules", "nsit-round-size.md"))
        self.put("nsit-round-size", self.SUPERSEDED, folder="nsit-archive")
        path = os.path.join(self.proj, ".claude", "nsit-archive", "nsit-round-size.md")
        self.hook("post_tool_use", "post_write", path=path)
        self.assertIn(("superseded", "nsit-round-size"), [(e["event"], e["rule"]) for e in store.read_log(self.proj)])
        self.assertEqual([r.id for r in rules.list_rules(self.proj)], [])
        # the new rule is not compared with the archived one
        self.assertEqual(self.ctx(self.pre_rule("nsit-items-per-round", rule("Rounds are 10 random items.",
                                                                              why="25 is too long"))), "")


class OnePointerLine(Base):
    def edit(self, old, new):
        return self.hook("pre_tool_use", "pre_edit_claude_md", old=old, new=new)

    def test_a_second_pointer_line_is_refused_and_one_is_fine(self):
        write(os.path.join(self.proj, "CLAUDE.md"), "# p\n%s\nmore\n" % rules.POINTER)
        out = self.edit("more", rules.POINTER)
        self.assertEqual(self.hso(out)["permissionDecision"], "deny")
        self.assertIn("exactly one", self.hso(out)["permissionDecisionReason"])
        self.assertIsNone(self.edit("more", "even more"))

    def test_rule_text_is_never_copied_into_claude_md(self):
        write(os.path.join(self.proj, "CLAUDE.md"), "# p\nmore\n")
        body = "A round is all items of the level, in random order."
        out = self.edit("more", "- " + body + " (the person said this on 2026-12-04: a short round keeps little kids engaged)")
        self.assertEqual(self.hso(out)["permissionDecision"], "deny")
        self.assertIn("nsit-round-size", self.hso(out)["permissionDecisionReason"])

    def test_the_persons_own_line_can_be_replaced_in_place(self):
        write(os.path.join(self.proj, "CLAUDE.md"), "# p\n- A round = all items, in random order.\n")
        self.assertIsNone(self.edit("- A round = all items, in random order.", "- A round = 10 random items."))


if __name__ == "__main__":
    unittest.main()
