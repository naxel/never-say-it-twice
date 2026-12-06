"""Job 6: a rule with `enforce` reminds below its threshold and denies from it; only commands that ran count.

Hook inputs are JSON fixtures in fixtures/job6/ (PreToolUse, PostToolUse, PostToolUseFailure shapes)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests import FIXTURES, ROOT, read, write
from nsit import store

HOOKS = os.path.join(ROOT, "hooks")
FX = os.path.join(FIXTURES, "job6")


class Base(unittest.TestCase):
    def setUp(self):
        self.proj = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.proj, ".git"))
        self.install(self.proj)

    def install(self, proj):
        os.makedirs(os.path.join(proj, ".claude", "rules"), exist_ok=True)
        shutil.copy(os.path.join(FX, "nsit-no-coauthor.md"), os.path.join(proj, ".claude", "rules"))

    def tearDown(self):
        shutil.rmtree(self.proj)

    def run_hook(self, script, fixture, proj=None, cwd=None, command=None):
        proj = proj or self.proj
        with open(os.path.join(FX, fixture + ".json")) as f:
            inp = json.load(f)
        inp["cwd"] = cwd or proj
        if command:
            inp["tool_input"]["command"] = command
        env = dict(os.environ, CLAUDE_PROJECT_DIR=proj)
        env.pop("NSIT_DEBUG", None)
        r = subprocess.run([sys.executable, os.path.join(HOOKS, script + ".py")], input=json.dumps(inp),
                           capture_output=True, text=True, env=env, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stderr, "")
        return json.loads(r.stdout) if r.stdout.strip() else None

    def pre(self, fixture, **kw):
        return self.run_hook("pre_tool_use", fixture, **kw)

    def post(self, fixture="post_commit_trailer", **kw):
        return self.run_hook("post_tool_use", fixture, **kw)

    def set_count(self, n, proj=None):
        proj = proj or self.proj
        with store.state_txn(proj) as state:
            state["rules"]["nsit-no-coauthor"] = {"violations": n, "last_violation": "2026-12-05T10:00:00Z"}

    def count(self, proj=None):
        return (store.read_state(proj or self.proj)["rules"].get("nsit-no-coauthor") or {}).get("violations", 0)

    def hso(self, out):
        return (out or {}).get("hookSpecificOutput", {})


class BelowTheThreshold(Base):
    def test_reminder_with_rule_why_and_source(self):
        for n in (0, 1):
            self.set_count(n)
            h = self.hso(self.pre("pre_commit_trailer"))
            self.assertNotIn("permissionDecision", h)
            text = h["additionalContext"]
            for want in ("nsit-no-coauthor", "history is the person's own", "the person said this on 2026-12-04",
                         "no Co-Authored-By line in this repo"):
                self.assertIn(want, text)
        events = [json.loads(l) for l in read(store.log_path(self.proj)).splitlines()]
        self.assertEqual([e["event"] for e in events if e["event"] == "reminded"], ["reminded"] * 2)


class AtTheThreshold(Base):
    def test_deny_quotes_rule_source_and_count(self):
        self.set_count(2)
        h = self.hso(self.pre("pre_commit_trailer"))
        self.assertEqual(h["permissionDecision"], "deny")
        for want in ("nsit-no-coauthor", "broken 2 times", "the person said this on 2026-12-04",
                     "no Co-Authored-By line in this repo", "again without", "changed their mind",
                     ".claude/rules/nsit-no-coauthor.md"):
            self.assertIn(want, h["permissionDecisionReason"])
        events = [json.loads(l) for l in read(store.log_path(self.proj)).splitlines()]
        denied = [e for e in events if e["event"] == "denied"]
        self.assertEqual(len(denied), 1)
        self.assertIn("git commit", denied[0]["target"])

    def test_heredoc_form_is_denied_too(self):
        self.set_count(3)
        self.assertEqual(self.hso(self.pre("pre_commit_heredoc"))["permissionDecision"], "deny")

    def test_clean_commit_and_amend_and_log_are_untouched(self):
        self.set_count(2)
        for fx in ("pre_commit_clean", "pre_commit_amend", "pre_log_grep"):
            self.assertIsNone(self.pre(fx), fx)


class Counting(Base):
    def test_a_commit_that_ran_counts_with_time_and_command(self):
        self.assertIsNone(self.hso(self.post()).get("permissionDecision"))
        self.post()
        self.assertEqual(self.count(), 2)
        entry = store.read_state(self.proj)["rules"]["nsit-no-coauthor"]
        self.assertRegex(entry["last_violation"], r"^\d{4}-\d\d-\d\dT")
        self.assertEqual(len(entry["history"]), 2)
        self.assertIn("Co-Authored-By", entry["history"][0]["command"])
        self.assertNotIn("1a2b3c4", json.dumps(entry))  # nothing from the output

    def test_the_second_one_says_so_and_the_third_is_denied(self):
        self.post()
        out = self.post()
        self.assertIn("2 times now", self.hso(out)["additionalContext"])
        self.assertEqual(self.hso(self.pre("pre_commit_trailer"))["permissionDecision"], "deny")

    def test_a_denied_command_does_not_count(self):
        self.set_count(2)
        self.pre("pre_commit_trailer")
        self.assertEqual(self.count(), 2)

    def test_a_failed_or_not_run_command_does_not_count(self):
        self.run_hook("post_tool_use_failure", "postfail_commit_trailer")
        self.pre("pre_commit_trailer")
        self.assertEqual(self.count(), 0)

    def test_a_clean_commit_does_not_count(self):
        self.post(command="git commit -m 'Bump alert'")
        self.assertEqual(self.count(), 0)

    def test_stored_command_is_redacted(self):
        secret = "ghp_" + "a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8"
        self.post(command="git commit -m \"x\" -m \"Co-Authored-By: bot token=%s\"" % secret)
        self.assertNotIn(secret, json.dumps(store.read_state(self.proj)))
        self.assertNotIn(secret, read(store.log_path(self.proj)))


class Scope(Base):
    def test_other_project_without_the_rule_is_untouched(self):
        other = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(other, ".git"))
            self.set_count(2)
            self.assertIsNone(self.pre("pre_commit_trailer", proj=other))
            self.assertIsNone(self.post(proj=other))
            self.assertFalse(os.path.exists(os.path.join(other, ".claude", "nsit", "state.json"))
                             and store.read_state(other)["rules"])
        finally:
            shutil.rmtree(other)

    def test_command_run_in_a_folder_outside_the_project_is_untouched(self):
        self.set_count(2)
        other = tempfile.mkdtemp()
        try:
            self.assertIsNone(self.pre("pre_commit_trailer", cwd=other))
            cmd = "cd %s && git commit -m x -m 'Co-Authored-By: Claude'" % other
            self.assertIsNone(self.pre("pre_commit_trailer", command=cmd))
            self.assertIsNone(self.post(command=cmd))
            self.assertEqual(self.count(), 2)
        finally:
            shutil.rmtree(other)

    def test_a_rule_without_enforce_never_blocks(self):
        path = os.path.join(self.proj, ".claude", "rules", "nsit-no-coauthor.md")
        text = read(path).replace("enforce:\n  match: \"Co-Authored-By\"\n  threshold: 2\n", "")
        write(path, text)
        self.set_count(5)
        self.assertIsNone(self.hso(self.pre("pre_commit_trailer")).get("permissionDecision"))

    def test_a_rule_that_is_not_active_never_blocks(self):
        path = os.path.join(self.proj, ".claude", "rules", "nsit-no-coauthor.md")
        write(path, read(path).replace("status: active", "status: ended"))
        self.set_count(5)
        self.assertIsNone(self.hso(self.pre("pre_commit_trailer")).get("permissionDecision"))


if __name__ == "__main__":
    unittest.main()
