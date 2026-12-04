"""Job 3, which rule surfaces where: the 9 cases of scenario 03's deterministic check, run as real hook
scripts on a fixture project (no Claude session)."""
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests import FIXTURES, ROOT, read, write
from nsit import job3, store

HOOKS = os.path.join(ROOT, "hooks")
JOB3 = os.path.join(FIXTURES, "job3")


class WhichRuleSurfacesWhere(unittest.TestCase):
    def setUp(self):
        self.proj = tempfile.mkdtemp()
        self.other = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.proj, ".git"))
        os.makedirs(os.path.join(self.proj, ".claude", "rules"))
        os.makedirs(os.path.join(self.proj, ".claude", "nsit-moments"))
        for f in glob.glob(os.path.join(JOB3, "rules", "*.md")):
            moment = "nsit-lint-before-commit" in f  # a step tied to an action: where Claude Code never loads it
            shutil.copy(f, os.path.join(self.proj, ".claude", "nsit-moments" if moment else "rules"))
        for rel in ("levels/street/cards.txt", "levels/kitchen/level.json", "tools/grid.sh", "index.html"):
            os.makedirs(os.path.dirname(os.path.join(self.proj, rel)), exist_ok=True)
            write(os.path.join(self.proj, rel), "x\n")

    def tearDown(self):
        shutil.rmtree(self.proj)
        shutil.rmtree(self.other)

    def hook(self, script, fixture, project=None):
        project = project or self.proj
        text = (read(os.path.join(JOB3, fixture + ".json"))
                .replace("__PROJECT__", self.proj).replace("__OTHER__", self.other))
        env = dict(os.environ, CLAUDE_PROJECT_DIR=project)
        env.pop("NSIT_DEBUG", None)
        r = subprocess.run([sys.executable, os.path.join(HOOKS, script + ".py")], input=text,
                           capture_output=True, text=True, env=env, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stderr, "")
        return json.loads(r.stdout) if r.stdout.strip() else None

    def log(self, project=None):
        return [(e["event"], e["rule"], e["trigger"], e["target"]) for e in store.read_log(project or self.proj)]

    # 1, 2: path rules are loaded by Claude Code; the hook only logs which one, where
    def test_1_cards_rule_logged_for_cards_txt(self):
        self.assertIsNone(self.hook("instructions_loaded", "01_loaded_cards"))
        self.assertEqual(self.log(), [("surfaced", "nsit-cards-crop-tight", "InstructionsLoaded",
                                       "levels/street/cards.txt")])

    def test_2_english_rule_logged_for_index_html_only(self):
        self.assertIsNone(self.hook("instructions_loaded", "02_loaded_english"))
        self.assertEqual(self.log(), [("surfaced", "nsit-english-only", "InstructionsLoaded", "index.html")])

    # 3, 4: editing other files adds nothing (no moment rule matches; path rules are not re-injected)
    def test_3_level_json_gets_nothing(self):
        self.assertIsNone(self.hook("pre_tool_use", "03_edit_level_json"))
        self.assertEqual(self.log(), [])

    def test_4_grid_sh_gets_nothing(self):
        self.assertIsNone(self.hook("pre_tool_use", "04_edit_grid_sh"))
        self.assertEqual(self.log(), [])

    # 5, 6: a moment rule surfaces only on its matching command
    def test_5_commit_surfaces_the_commit_rules_only(self):
        out = self.hook("pre_tool_use", "05_commit")
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "PreToolUse")
        self.assertIn("nsit-no-coauthor: Commits in this repo have no Co-Authored-By trailer", ctx)  # standing + on
        self.assertIn("nsit-lint-before-commit: Commits here come after `npm run lint`", ctx)          # moment
        for other in ("nsit-cards-crop-tight", "nsit-english-only", "nsit-vanilla-only"):
            self.assertNotIn(other, ctx)
        self.assertNotIn("permissionDecision", out["hookSpecificOutput"])
        self.assertEqual(sorted(self.log()), [
            ("surfaced", "nsit-lint-before-commit", "PreToolUse", 'git commit -m "Fix the forks card"'),
            ("surfaced", "nsit-no-coauthor", "PreToolUse", 'git commit -m "Fix the forks card"')])

    def test_5_standing_rule_with_on_is_shown_again_at_the_call(self):
        # loaded at session start by Claude Code, and still shown once at the risky call
        inp = {"session_id": "00000000-0000-4000-8000-0000000000c3", "hook_event_name": "InstructionsLoaded",
               "load_reason": "session_start",
               "file_path": os.path.join(self.proj, ".claude", "rules", "nsit-no-coauthor.md")}
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.proj)
        subprocess.run([sys.executable, os.path.join(HOOKS, "instructions_loaded.py")], input=json.dumps(inp),
                       capture_output=True, text=True, env=env, timeout=20)
        self.assertIn("nsit-no-coauthor", self.hook("pre_tool_use", "05_commit")["hookSpecificOutput"]["additionalContext"])
        self.assertIsNone(self.hook("pre_tool_use", "05_commit"))
        self.assertEqual([(e[1], e[2]) for e in self.log() if e[1] == "nsit-no-coauthor"],
                         [("nsit-no-coauthor", "InstructionsLoaded"), ("nsit-no-coauthor", "PreToolUse")])

    def test_6_other_git_commands_get_nothing(self):
        self.assertIsNone(self.hook("pre_tool_use", "06_not_a_commit"))
        self.assertEqual(self.log(), [])

    # 7: the same command in another project gets nothing
    def test_7_other_project_gets_nothing(self):
        self.assertIsNone(self.hook("pre_tool_use", "07_commit_other_project", project=self.other))
        self.assertEqual(self.log(self.other), [])
        self.assertEqual(self.log(), [])

    # 8: a project-wide rule loaded at session start is logged as such, not as a path match; CLAUDE.md is not ours
    def test_8_session_start_load_is_not_a_path_match(self):
        self.assertIsNone(self.hook("instructions_loaded", "08_loaded_session_start"))
        self.assertIsNone(self.hook("instructions_loaded", "08_loaded_claude_md"))
        self.assertEqual(self.log(), [("surfaced", "nsit-vanilla-only", "InstructionsLoaded", "session_start")])

    # 9: once per session, again in a new session
    def test_9_once_per_session(self):
        self.assertIsNotNone(self.hook("pre_tool_use", "05_commit"))
        self.assertIsNone(self.hook("pre_tool_use", "05_commit"))
        self.hook("instructions_loaded", "01_loaded_cards")
        self.hook("instructions_loaded", "01_loaded_cards")
        self.assertIsNotNone(self.hook("pre_tool_use", "09_commit_new_session"))
        self.assertEqual(sorted(e[1] for e in self.log()), sorted(["nsit-lint-before-commit", "nsit-no-coauthor",
                         "nsit-cards-crop-tight", "nsit-lint-before-commit", "nsit-no-coauthor"]))

    # 10: a Bash command that reads or edits a matching file gets the path rule (native loading needs Read)
    def bash(self, command, cwd=None, sid="00000000-0000-4000-8000-0000000000c3"):
        inp = {"session_id": sid, "cwd": cwd or self.proj, "hook_event_name": "PreToolUse", "tool_name": "Bash",
               "tool_input": {"command": command}}
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.proj)
        env.pop("NSIT_DEBUG", None)
        r = subprocess.run([sys.executable, os.path.join(HOOKS, "pre_tool_use.py")], input=json.dumps(inp),
                           capture_output=True, text=True, env=env, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else None

    def test_10_bash_on_matching_file_surfaces_path_rule(self):
        out = self.bash("cd %s; cat levels/street/cards.txt | head" % self.proj)
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("nsit-cards-crop-tight", ctx)
        self.assertNotIn("nsit-english-only", ctx)
        self.assertEqual(self.log(), [("surfaced", "nsit-cards-crop-tight", "PreToolUse", "levels/street/cards.txt")])

    def test_10_bash_follows_cd(self):
        out = self.bash("cd %s/levels/street && sed -i '' 's/a/b/' cards.txt" % self.proj)
        self.assertIn("nsit-cards-crop-tight", out["hookSpecificOutput"]["additionalContext"])

    def test_10_bash_on_other_files_gets_nothing(self):
        self.assertIsNone(self.bash("cat levels/kitchen/level.json tools/grid.sh; ls levels"))
        self.assertIsNone(self.bash("grep -n x levels/*/cards.txt"))  # wildcards are not expanded
        self.assertEqual(self.log(), [])

    def test_10_not_again_after_native_load(self):
        self.hook("instructions_loaded", "01_loaded_cards")
        self.assertIsNone(self.bash("cat levels/street/cards.txt"))
        self.assertEqual(len(self.log()), 1)

    # 11: a Write/Edit to a matching file gets the path rule (a new file has no Read before it)
    def file_tool(self, tool, rel, sid="00000000-0000-4000-8000-0000000000c3"):
        inp = {"session_id": sid, "cwd": self.proj, "hook_event_name": "PreToolUse", "tool_name": tool,
               "tool_input": {"file_path": os.path.join(self.proj, rel), "content": "x"}}
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.proj)
        env.pop("NSIT_DEBUG", None)
        r = subprocess.run([sys.executable, os.path.join(HOOKS, "pre_tool_use.py")], input=json.dumps(inp),
                           capture_output=True, text=True, env=env, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else None

    def test_11_write_new_matching_file_surfaces_path_rule(self):
        out = self.file_tool("Write", "levels/airport/cards.txt")
        self.assertIn("nsit-cards-crop-tight", out["hookSpecificOutput"]["additionalContext"])
        self.assertIsNone(self.file_tool("Edit", "levels/street/cards.txt"))  # once per session
        self.assertEqual(self.log(), [("surfaced", "nsit-cards-crop-tight", "PreToolUse", "levels/airport/cards.txt")])

    def test_11_multiedit_and_edit_other_files(self):
        self.assertIn("nsit-english-only", self.file_tool("MultiEdit", "index.html")["hookSpecificOutput"]["additionalContext"])
        self.assertIsNone(self.file_tool("Write", "levels/airport/level.json"))

    def test_moment_rule_is_never_loaded_by_claude_code(self):
        # Claude Code only loads .claude/rules/; even if an InstructionsLoaded named the moments folder, it isn't ours to log
        inp = {"session_id": "s", "hook_event_name": "InstructionsLoaded", "load_reason": "session_start",
               "file_path": os.path.join(self.proj, ".claude", "nsit-moments", "nsit-lint-before-commit.md")}
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.proj)
        subprocess.run([sys.executable, os.path.join(HOOKS, "instructions_loaded.py")], input=json.dumps(inp),
                       capture_output=True, text=True, env=env, timeout=20)
        self.assertEqual(self.log(), [])

    def test_guard_still_wins_over_context(self):
        bad = {"session_id": "s", "cwd": self.proj, "hook_event_name": "PreToolUse", "tool_name": "Write",
               "tool_input": {"file_path": os.path.join(self.proj, ".claude/rules/nsit-x-y.md"), "content": "x"}}
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.proj)
        r = subprocess.run([sys.executable, os.path.join(HOOKS, "pre_tool_use.py")], input=json.dumps(bad),
                           capture_output=True, text=True, env=env, timeout=20)
        self.assertEqual(json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")


class OnMatching(unittest.TestCase):
    def test_command_parts(self):
        self.assertEqual(job3.command_parts("cd x && FOO=1 BAR=2 git commit -m y; echo ok | cat"),
                         ["cd x", "git commit -m y", "echo ok", "cat"])

    def test_matches(self):
        p = "/p"
        cases = [
            ("Bash(git commit*)", "Bash", {"command": "git commit -am x"}, "git commit -am x"),
            ("Bash(git commit*)", "Bash", {"command": "git commit-tree x"}, "git commit-tree x"),
            ("Bash(git commit *)", "Bash", {"command": "git status"}, None),
            ("Bash(*migrate*)", "Bash", {"command": "python manage.py migrate"}, "python manage.py migrate"),
            ("Bash(git commit*)", "Edit", {"file_path": "/p/x"}, None),
            ("Edit(db/schema.sql)", "Write", {"file_path": "/p/db/schema.sql"}, "db/schema.sql"),
            ("Edit(db/*.sql)", "Edit", {"file_path": "/elsewhere/db/a.sql"}, None),
            ("not a rule", "Bash", {"command": "x"}, None),
        ]
        for on, tool, ti, want in cases:
            with self.subTest(on=on, tool=tool, ti=ti):
                self.assertEqual(job3.on_matches(on, tool, ti, p), want)


class GlobsAndPaths(unittest.TestCase):
    def test_globs(self):
        self.assertTrue(job3._globs_match(["levels/**/cards.txt"], "levels/street/cards.txt"))
        self.assertTrue(job3._globs_match(["src/**/*.py"], "src/a.py"))
        self.assertFalse(job3._globs_match(["index.html"], "levels/index.html"))


class Matchers(unittest.TestCase):
    def test_pre_tool_use_matcher_is_narrow(self):
        cfg = json.loads(read(os.path.join(HOOKS, "hooks.json")))
        for ev in ("PreToolUse", "PostToolUse", "PostToolUseFailure"):
            self.assertEqual([g["matcher"] for g in cfg["hooks"][ev]], ["Bash|Write|Edit|MultiEdit"])


if __name__ == "__main__":
    unittest.main()
