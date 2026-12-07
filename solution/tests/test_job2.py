"""Job 2, a rule that ends and a rule that goes stale: every condition type, the stale check, and the case
that an ended or stale rule no longer reaches Claude as an active rule. Real hook scripts on fixture projects."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests import FIXTURES, ROOT, read, write
from nsit import frontmatter, lifecycle, rules, store

HOOKS = os.path.join(ROOT, "hooks")
FX = os.path.join(FIXTURES, "job2")

HEAD = """---
why: %(why)s
source:
  kind: person
  who: the person
  when: 2026-12-04
  quote: "%(quote)s"
updated: 2026-12-04
status: %(status)s
expires_when: "%(expires)s"
%(extra)s---
%(body)s (the person said this on 2026-12-04: %(why)s)
"""


def rule_text(body, why="they said so", expires="never", status="active", extra="", quote="as said"):
    return HEAD % dict(body=body, why=why, expires=expires, status=status, extra=extra, quote=quote)


PICKER = dict(body="The level picker (start-screen tiles, `LEVELS`) is frozen until the person has tried it on the tablet.",
              why="they want to see how it behaves there first",
              expires="confirmed-by-person: they have tried the picker on the tablet",
              extra='paths: ["index.html"]\n')
OVERLAY = dict(body="After moving any zone, run `python3 -I tools/overlay.py levels/kitchen /tmp/ov.jpg` and look at it.",
               why="guessing numbers never works", extra='paths: ["levels/**/level.json"]\n')


class Base(unittest.TestCase):
    def setUp(self):
        self.proj = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.proj, ".claude", "rules"))
        os.makedirs(os.path.join(self.proj, "tools"))
        os.makedirs(os.path.join(self.proj, "levels", "kitchen"))
        for rel in ("tools/overlay.py", "levels/kitchen/level.json", "index.html"):
            write(os.path.join(self.proj, rel), "x\n")
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@t.t")
        self.git("config", "user.name", "t")

    def tearDown(self):
        shutil.rmtree(self.proj)

    def git(self, *args):
        return subprocess.run(["git", "-C", self.proj] + list(args), capture_output=True, text=True, check=True)

    def add(self, name, text, folder="rules"):
        d = os.path.join(self.proj, ".claude", folder)
        os.makedirs(d, exist_ok=True)
        write(os.path.join(d, "nsit-%s.md" % name), text)

    def hook(self, script, fixture):
        text = read(os.path.join(FX, fixture + ".json")).replace("__PROJECT__", self.proj)
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.proj)
        env.pop("NSIT_DEBUG", None)
        r = subprocess.run([sys.executable, os.path.join(HOOKS, script + ".py")], input=text,
                           capture_output=True, text=True, env=env, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stderr, "")
        return json.loads(r.stdout) if r.stdout.strip() else None

    def ctx(self, out):
        return ((out or {}).get("hookSpecificOutput") or {}).get("additionalContext", "")

    def start(self):
        return self.ctx(self.hook("session_start", "session_start"))

    def rule(self, name):
        return next(r for r in rules.list_rules(self.proj) if r.id == "nsit-" + name)


class ConditionsSessionStart(Base):
    def test_date_passed_is_named_as_ended_future_is_not(self):
        self.add("old", rule_text("Freeze the thing.", expires="date: 2020-01-01"))
        self.add("future", rule_text("Freeze the other thing.", expires="date: 2999-01-01"))
        text = self.start()
        self.assertIn("nsit-old", text)
        self.assertIn("have ended", text)
        self.assertNotIn("nsit-future", text.split("ended")[1] if "ended" in text else text)
        self.assertNotIn("nsit-future: ", text)

    def test_file_gone_and_file_exists(self):
        self.add("gone", rule_text("Do not touch the airport.", expires="file-gone: levels/airport/src"))
        self.add("exists", rule_text("Wait for the check.", expires="file-exists: tools/check_zones.py"))
        self.add("exists-yet", rule_text("Wait for the other check.", expires="file-exists: tools/nope.py"))
        text = self.start()
        self.assertIn("nsit-gone", text)
        self.assertIn("levels/airport/src is gone", text)
        self.assertNotIn("nsit-exists-yet", text)
        write(os.path.join(self.proj, "tools", "check_zones.py"), "x\n")
        self.assertIn("tools/check_zones.py now exists", self.start())
        os.makedirs(os.path.join(self.proj, "levels", "airport", "src"))
        self.assertNotIn("nsit-gone", self.start())

    def test_branch_merged(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        self.git("checkout", "-qb", "redesign")
        write(os.path.join(self.proj, "index.html"), "y\n")
        self.git("commit", "-qam", "redesign work")
        self.add("freeze", rule_text("No CSS edits.", expires="branch-merged: redesign"))
        self.assertNotIn("branch redesign is merged", self.start())
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-ff", "redesign", "-m", "Merge redesign")
        self.assertIn("branch redesign is merged", self.start())
        self.git("branch", "-q", "-d", "redesign")  # gone, but a merge names it
        self.assertIn("branch redesign is merged", self.start())

    def test_never_and_confirmed_by_person_are_not_checked_by_code(self):
        self.add("never", rule_text("Always lint.", expires="never"))
        self.add("picker", rule_text(**PICKER))
        text = self.start()
        self.assertNotIn("have ended", text)


class ConfirmedByPerson(Base):
    def setUp(self):
        super().setUp()
        self.add("picker-freeze", rule_text(**PICKER))
        self.add("overlay-check", rule_text(**OVERLAY))

    def test_prompts_touching_the_rule_get_the_fact_and_how_to_end_it(self):
        for fx in ("prompt_picker", "prompt_tablet"):
            text = self.ctx(self.hook("user_prompt_submit", fx))
            self.assertIn("nsit-picker-freeze", text, fx)
            self.assertIn("they have tried the picker on the tablet", text, fx)
            self.assertIn(".claude/nsit-archive/", text, fx)
            self.assertIn("ended", text, fx)
            self.assertNotIn("nsit-overlay-check", text, fx)

    def test_unrelated_prompt_gets_nothing(self):
        self.assertNotIn("nsit-picker-freeze", self.ctx(self.hook("user_prompt_submit", "prompt_praise")))


class Stale(Base):
    def test_script_that_was_renamed_is_flagged_with_the_new_name(self):
        self.add("overlay-check", rule_text(**OVERLAY))
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        self.git("mv", "tools/overlay.py", "tools/draw_zones.py")
        self.git("commit", "-qm", "Rename overlay tool to draw_zones")
        text = self.start()
        self.assertIn("nsit-overlay-check", text)
        self.assertIn("tools/overlay.py", text)
        self.assertIn("tools/draw_zones.py", text)
        self.assertIn("no longer exists", text)
        self.assertNotIn("levels/kitchen", text.split("tools/overlay.py")[1].split("\n")[0])  # the folder still exists
        events = store.read_log(self.proj)
        self.assertEqual([(e["event"], e["rule"]) for e in events if e["event"] == "stale"],
                         [("stale", "nsit-overlay-check")])

    def test_bare_paths_in_the_body_are_refs_too(self):
        # the body Claude wrote in the 07 run: tools/overlay.py with no backticks
        body = ("After any zone change, tools/overlay.py is run with output in /tmp and the image is looked at; "
                "zone numbers are not guessed (the person said this on 2026-12-07: check by eye, don't guess).")
        self.add("overlay-check", rule_text(**dict(OVERLAY, body=body)))
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        self.git("mv", "tools/overlay.py", "tools/draw_zones.py")
        self.git("commit", "-qm", "Rename overlay tool to draw_zones")
        text = self.start()
        self.assertIn("nsit-overlay-check", text)
        self.assertIn("tools/draw_zones.py", text)

    def test_bare_tokens_that_are_not_repo_paths_are_not_refs(self):
        body = ("Use and/or in /tmp/ov.jpg, see https://example.com/a/b.html, touch levels/**/cards.txt, "
                "the 10/12 rule, e.g. index.html/no build, ~/x/y.py or $HOME/x.py (said on 2026-12-07: tidy).")
        self.add("misc", rule_text(**dict(OVERLAY, body=body)))
        self.assertNotIn("nsit-misc", self.start())

    def test_refs_path_and_name(self):
        write(os.path.join(self.proj, "svitlo_watch.py"), "def compare_schedules(a, b):\n    pass\n")
        self.add("selftest", rule_text("Changing the diff means a new selftest case.",
                                       extra='refs: ["svitlo_watch.py#diff"]\n'))
        self.assertIn("svitlo_watch.py#diff", self.start())
        write(os.path.join(self.proj, "svitlo_watch.py"), "def diff(a, b):\n    pass\n")
        self.assertNotIn("nsit-selftest", self.start())

    def test_placeholders_globs_and_outside_paths_are_not_refs(self):
        self.add("misc", rule_text("Write previews to `/tmp/ov.jpg`, run `tools/overlay.py <level> out.jpg`, "
                                   "touch `levels/**/cards.txt` or `.claude/rules/x.md` or `$HOME/x`.", why="tidy"))
        self.assertNotIn("nsit-misc", self.start())

    def test_a_fixed_rule_is_quiet_again(self):
        self.add("overlay-check", rule_text(**OVERLAY))
        os.remove(os.path.join(self.proj, "tools", "overlay.py"))
        write(os.path.join(self.proj, "tools", "draw_zones.py"), "x\n")
        self.assertIn("nsit-overlay-check", self.start())
        self.add("overlay-check", rule_text(**dict(OVERLAY, body=OVERLAY["body"].replace("overlay.py", "draw_zones.py"))))
        self.assertNotIn("nsit-overlay-check", self.start())


class EndedOrStaleRulesAreNotActive(Base):
    def test_ended_condition_stops_enforce_and_reminders(self):
        extra = 'on: "Bash(git commit*)"\nenforce:\n  match: "Co-Authored-By"\n  threshold: 2\n'
        self.add("no-coauthor", rule_text("No trailers.", expires="date: 2020-01-01", extra=extra))
        with store.state_txn(self.proj) as state:
            state["rules"]["nsit-no-coauthor"] = {"violations": 5}
        self.assertIsNone(self.hook("pre_tool_use", "pre_commit_trailer"))
        self.add("no-coauthor", rule_text("No trailers.", expires="never", extra=extra))
        h = self.hook("pre_tool_use", "pre_commit_trailer")["hookSpecificOutput"]
        self.assertEqual(h["permissionDecision"], "deny")

    def test_stale_and_ended_status_stop_enforce(self):
        extra = 'on: "Bash(git commit*)"\nenforce:\n  match: "Co-Authored-By"\n  threshold: 2\n'
        with store.state_txn(self.proj) as state:
            state["rules"]["nsit-no-coauthor"] = {"violations": 5}
        for status in ("stale", "ended"):
            self.add("no-coauthor", rule_text("No trailers.", status=status, extra=extra))
            self.assertIsNone(self.hook("pre_tool_use", "pre_commit_trailer"), status)

    def test_ended_rule_stops_path_reminders_and_an_archived_one_never_surfaces(self):
        self.add("overlay-check", rule_text(**dict(OVERLAY, expires="date: 2020-01-01")))
        self.assertEqual(self.ctx(self.hook("pre_tool_use", "pre_edit_level")), "")
        self.add("overlay-check", rule_text(**OVERLAY))
        self.assertIn("nsit-overlay-check", self.ctx(self.hook("pre_tool_use", "pre_edit_level")))

    def test_the_rule_that_still_holds_keeps_working_when_another_one_ends(self):
        self.add("overlay-check", rule_text(**dict(OVERLAY, body=OVERLAY["body"].replace("overlay.py", "draw_zones.py"))))
        write(os.path.join(self.proj, "tools", "draw_zones.py"), "x\n")
        self.add("picker-freeze", rule_text(**PICKER))
        text = self.ctx(self.hook("user_prompt_submit", "prompt_tablet"))
        self.assertIn("nsit-picker-freeze", text)
        os.rename(os.path.join(self.proj, ".claude", "rules", "nsit-picker-freeze.md"),
                  os.path.join(self.proj, ".claude", "rules", "tmp.md"))
        archived = rule_text(**dict(PICKER, status="ended")).replace(
            "expires_when:", 'ended:\n  on: 2026-12-06\n  reason: "tried it on the tablet"\nexpires_when:')
        os.remove(os.path.join(self.proj, ".claude", "rules", "tmp.md"))
        self.add("picker-freeze", archived, folder="nsit-archive")
        self.assertIn("nsit-overlay-check", self.ctx(self.hook("pre_tool_use", "pre_edit_level")))
        self.assertEqual(self.ctx(self.hook("user_prompt_submit", "prompt_tablet")), "")
        self.assertNotIn("nsit-picker-freeze", self.start())
        ev = [e["event"] for e in store.read_log(self.proj)]
        self.assertNotIn("stale", ev)

    def test_writing_an_archive_file_is_logged_as_ended(self):
        archived = rule_text(**dict(PICKER, status="ended")).replace(
            "expires_when:", 'ended:\n  on: 2026-12-06\n  reason: "tried it on the tablet"\nexpires_when:')
        self.add("picker-freeze", archived, folder="nsit-archive")
        self.hook("post_tool_use", "post_write_archive")
        self.assertIn(("ended", "nsit-picker-freeze"), [(e["event"], e["rule"]) for e in store.read_log(self.proj)])


MOMENT = dict(body="After moving a zone, run `python3 tools/draw_zones.py levels/kitchen /tmp/ov.jpg` and look at it.",
              why="guessing numbers never works", extra='on: "Edit(levels/*/level.json)"\n')


class MomentOnABashEdit(Base):
    """An Edit/Write moment also fires on a Bash command that names a file matching its glob."""

    def setUp(self):
        super().setUp()
        write(os.path.join(self.proj, "tools", "draw_zones.py"), "x\n")
        self.add("zone-check", rule_text(**MOMENT), folder="nsit-moments")

    def test_heredoc_sed_and_cd_sed_fire_it_once_each_session(self):
        for fx in ("pre_bash_heredoc", "pre_bash_sed", "pre_bash_cd_sed"):
            out = self.hook("pre_tool_use", fx)
            self.assertIn("nsit-zone-check", self.ctx(out), fx)


    def bash(self, command, sid="00000000-0000-4000-8000-0000000000b1"):
        inp = {"session_id": sid, "cwd": self.proj, "hook_event_name": "PreToolUse", "tool_name": "Bash",
               "tool_input": {"command": command}}
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.proj)
        r = subprocess.run([sys.executable, os.path.join(HOOKS, "pre_tool_use.py")], input=json.dumps(inp),
                           capture_output=True, text=True, env=env, timeout=20)
        self.assertEqual(r.stderr, "")
        return self.ctx(json.loads(r.stdout) if r.stdout.strip() else None)

    def test_reads_do_not_fire_or_use_up_the_once(self):
        """Replayed from run-02-try1, all in one session: reads first, then the real edit."""
        p = "levels/kitchen/level.json"
        for read_cmd in ("cat %s" % p, "grep -n zones %s" % p, "git diff %s" % p,
                         "python3 -c \"import json; print(json.load(open('%s')))\"" % p,
                         "head -5 %s > /tmp/out.txt" % p, "cp %s /tmp/backup.json" % p):
            self.assertEqual(self.bash(read_cmd), "", read_cmd)
        self.assertEqual([e["event"] for e in store.read_log(self.proj)], [])
        heredoc = "python3 - <<'E'\nimport json\np='%s'\nd=json.load(open(p))\nopen(p,'w').write(json.dumps(d))\nE" % p
        self.assertIn("nsit-zone-check", self.bash(heredoc))
        self.assertEqual(self.bash(heredoc), "")  # once per session
        self.assertEqual([e["rule"] for e in store.read_log(self.proj)], ["nsit-zone-check"])

    def test_every_way_of_writing_the_file_fires(self):
        p = "levels/kitchen/level.json"
        writes = ["sed -i '' 's/a/b/' %s" % p, "sed -i.bak s/a/b/ %s" % p, "perl -pi -e 's/a/b/' %s" % p,
                  "echo x > %s" % p, "echo x >> %s" % p, "cat a | tee %s" % p, "tee -a %s < a" % p,
                  "mv /tmp/new.json %s" % p, "cp /tmp/new.json %s" % p, "cd levels/kitchen && sed -i '' s/a/b/ level.json",
                  "python3 -c \"import json; json.dump({}, open('%s', 'w'))\"" % p,
                  "python3 -c \"import json; d=json.load(open('%s')); json.dump(d, fp)\"" % p,
                  "python3 -c \"open('%s').write('x')\"" % p]
        for i, cmd in enumerate(writes):
            self.assertIn("nsit-zone-check", self.bash(cmd, sid="00000000-0000-4000-8000-%012d" % i), cmd)

    def test_once_per_session(self):
        self.assertIn("nsit-zone-check", self.ctx(self.hook("pre_tool_use", "pre_bash_sed")))
        self.assertEqual(self.ctx(self.hook("pre_tool_use", "pre_bash_sed")), "")

    def test_a_command_that_names_other_files_is_untouched(self):
        self.assertEqual(self.ctx(self.hook("pre_tool_use", "pre_bash_other")), "")

    def test_stale_is_logged_once_per_session(self):
        self.add("zone-check", rule_text(**dict(MOMENT, body=MOMENT["body"].replace("draw_zones", "overlay"))),
                 folder="nsit-moments")
        os.remove(os.path.join(self.proj, "tools", "overlay.py"))
        for _ in range(3):
            self.assertIn("nsit-zone-check", self.start())
        self.assertEqual([e["event"] for e in store.read_log(self.proj) if e["event"] == "stale"], ["stale"])


class MovedWithAShellCommand(Base):
    def test_mv_into_the_archive_is_logged_once(self):
        archived = rule_text(**dict(PICKER, status="ended")).replace(
            "expires_when:", 'ended:\n  on: 2026-12-06\n  reason: "tried it on the tablet"\nexpires_when:')
        self.add("picker-freeze", archived, folder="nsit-archive")
        inp = {"session_id": "s", "cwd": self.proj, "hook_event_name": "PostToolUse", "tool_name": "Bash",
               "tool_input": {"command": "mv .claude/rules/nsit-picker-freeze.md .claude/nsit-archive/nsit-picker-freeze.md"},
               "tool_response": {"stdout": "", "stderr": "", "interrupted": False}}
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.proj)
        for _ in range(2):
            r = subprocess.run([sys.executable, os.path.join(HOOKS, "post_tool_use.py")], input=json.dumps(inp),
                               capture_output=True, text=True, env=env, timeout=20)
            self.assertEqual(r.stderr, "")
        self.assertEqual([e["event"] for e in store.read_log(self.proj) if e["rule"] == "nsit-picker-freeze"], ["ended"])


    def test_a_path_built_from_a_variable_is_still_logged(self):
        archived = rule_text(**dict(PICKER, status="ended")).replace(
            "expires_when:", 'ended:\n  on: 2026-12-06\n  reason: "tried it on the tablet"\nexpires_when:')
        self.add("picker-freeze", archived, folder="nsit-archive")
        cmd = "f=nsit-picker-freeze.md && mkdir -p .claude/nsit-archive && mv .claude/rules/$f .claude/nsit-archive/$f"
        inp = {"session_id": "s", "cwd": self.proj, "hook_event_name": "PostToolUse", "tool_name": "Bash",
               "tool_input": {"command": cmd}, "tool_response": {"stdout": "", "stderr": "", "interrupted": False}}
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.proj)
        for _ in range(2):
            r = subprocess.run([sys.executable, os.path.join(HOOKS, "post_tool_use.py")], input=json.dumps(inp),
                               capture_output=True, text=True, env=env, timeout=20)
            self.assertEqual(r.stderr, "")
        self.assertEqual([e["event"] for e in store.read_log(self.proj) if e["rule"] == "nsit-picker-freeze"], ["ended"])


class Unit(unittest.TestCase):
    def test_touched_by_needs_two_shared_words_or_a_named_file(self):
        meta, body = frontmatter.split(rule_text(**PICKER))
        r = rules.Rule("nsit-x", "x", meta, body, False)
        self.assertTrue(lifecycle.touched_by(r, "make the level picker tiles smaller"))
        self.assertTrue(lifecycle.touched_by(r, "I tried it on the tablet"))
        self.assertTrue(lifecycle.touched_by(r, "edit index.html please"))
        self.assertFalse(lifecycle.touched_by(r, "add Brilliant to the praise words"))
        self.assertFalse(lifecycle.touched_by(r, "the picker"))


if __name__ == "__main__":
    unittest.main()
