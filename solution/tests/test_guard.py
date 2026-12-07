"""Rule files written through Bash: PreToolUse denies the write, and Stop validates whatever got through."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests import FIXTURES, ROOT, read, write
from nsit import guard, rules, store

HOOKS = os.path.join(ROOT, "hooks")
GOOD = read(os.path.join(FIXTURES, "job6", "nsit-no-coauthor.md"))
BAD = "---\nid: round-size-10\nstatus: active\n---\n\n# A round is 10 random items\n"

# the command Haiku ran in scenario 05, shortened: an invented format written with a heredoc
HAIKU_05 = """mkdir -p .claude/rules && cat > .claude/rules/nsit-round-size-10.md <<'EOF'
---
id: round-size-10
status: active
---

# A round is 10 random items

- Who: the person
- Quote: "rounds with all 25 items are way too long. make it 10 random items per round"
EOF
git diff --stat; cat CLAUDE.md"""

DENIED = [
    HAIKU_05,
    "echo x > .claude/rules/nsit-a-rule.md",
    "echo x >> .claude/nsit-moments/nsit-a-rule.md",
    "printf '%s' x >\".claude/rules/nsit-a-rule.md\"",
    "cat <<EOF > .claude/nsit-moments/nsit-a-rule.md\nx\nEOF",
    "cat <<-'END' | tee .claude/rules/nsit-a-rule.md\n\tx\n\tEND",
    "echo x | tee -a .claude/rules/nsit-a-rule.md >/dev/null",
    "cp /tmp/r.md .claude/rules/nsit-a-rule.md",
    "cp /tmp/r.md .claude/rules/",
    "mv draft.md .claude/rules/nsit-a-rule.md",
    "git mv .claude/nsit-archive/nsit-a-rule.md .claude/rules/",
    "sed -i '' 's/a/b/' .claude/rules/nsit-a-rule.md",
    "sed -i.bak s/a/b/ .claude/rules/*.md",
    "perl -pi -e 's/a/b/' .claude/nsit-moments/nsit-a-rule.md",
    "cd .claude/rules && cat > nsit-a-rule.md <<'EOF'\nx\nEOF",
    "D=.claude/rules; echo x > $D/nsit-a-rule.md",
    "echo x > \"$CLAUDE_PROJECT_DIR/.claude/rules/nsit-a-rule.md\"",
    "for f in .claude/rules/*.md; do sed -i '' s/a/b/ \"$f\"; done",
    "ls .claude/rules/*.md | xargs sed -i '' s/a/b/",
    "python3 -c \"open('.claude/rules/nsit-a-rule.md','w').write('x')\"",
    "python3 - <<'EOF'\nfrom pathlib import Path\nPath('.claude/rules/nsit-a-rule.md').write_text('x')\nEOF",
    "python3 - <<'EOF'\nimport os\np = os.path.join('.claude', 'rules', 'nsit-a-rule.md')\nopen(p, 'w').write('x')\nEOF",
    "node -e \"require('fs').writeFileSync('.claude/rules/nsit-a-rule.md','x')\"",
    "bash -c 'echo x > .claude/rules/nsit-a-rule.md'",
    "python3 - <<'E'\np='.claude/rules/nsit-a-rule.md'\ns=open(p).read()\nopen(p,'w').write(s.replace('a','b'))\nE",
    "python3 - <<'E'\nimport glob\nfor f in glob.glob('.claude/rules/*.md'):\n    open(f,'w').write('x')\nE",
    "python3 -c \"import shutil; shutil.copy('/tmp/r.md', '.claude/rules/nsit-a-rule.md')\"",
]

ALLOWED = [
    "mv .claude/rules/nsit-a-rule.md .claude/nsit-archive/",
    "git mv .claude/rules/nsit-a-rule.md .claude/nsit-archive/nsit-a-rule.md",
    "mkdir -p .claude/nsit-archive && git mv .claude/nsit-moments/nsit-a-rule.md .claude/nsit-archive/",
    "cd .claude/rules && mv nsit-a-rule.md ../nsit-archive/",
    "cat .claude/rules/nsit-a-rule.md",
    "cat .claude/rules/*.md .claude/nsit-moments/*.md 2>/dev/null",
    "grep -rn 'round' .claude/rules/ > /tmp/found.txt",
    "ls -la .claude/rules .claude/nsit-moments 2>&1",
    "head -5 .claude/rules/nsit-a-rule.md | sed 's/a/b/'",
    "sed -n 1,5p .claude/rules/nsit-a-rule.md",
    "cp .claude/rules/nsit-a-rule.md /tmp/backup.md",
    "diff .claude/rules/nsit-a-rule.md /tmp/backup.md",
    "git diff -- .claude/rules && git add .claude/rules && git commit -m 'rules > notes'",
    "rm .claude/rules/nsit-a-rule.md",
    "python3 -c \"print(open('.claude/rules/nsit-a-rule.md').read())\"",
    "python3 -c \"import sys; sys.stdout.write(open('.claude/rules/nsit-a-rule.md').read())\"",
    "echo 'see .claude/rules/nsit-a-rule.md' >> CLAUDE.md",
    "echo '%s' >> CLAUDE.md" % rules.POINTER,
    "cat > notes.md <<'EOF'\nto make a rule: echo x > .claude/rules/nsit-a-rule.md\nEOF",
    "git commit -m \"$(cat <<'EOF'\nStop writing > .claude/rules/ from the shell\nEOF\n)\"",
    "echo x > ~/.claude/rules/mine.md",
    "echo '<< EOF is how a heredoc starts'",
    # how Sonnet ended a rule in scenarios 02 and 07: read the active rule, write the archive copy, delete
    "python3 - <<'E'\nsrc='.claude/rules/nsit-a-rule.md'\ns=open(src).read()\n"
    "open('.claude/nsit-archive/nsit-a-rule.md','x').write(s)\nE\nrm .claude/rules/nsit-a-rule.md",
    "python3 - <<'E'\ns=open('.claude/rules/nsit-a-rule.md').read()\np='CLAUDE.md'\nopen(p,'w').write(s)\nE",
]


class Command(unittest.TestCase):
    def setUp(self):
        self.proj = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.proj)

    def test_writes_are_found(self):
        for command in DENIED:
            with self.subTest(command=command):
                self.assertTrue(guard.write_target(command, self.proj, self.proj))

    def test_reads_and_archive_moves_pass(self):
        for command in ALLOWED:
            with self.subTest(command=command):
                self.assertIsNone(guard.write_target(command, self.proj, self.proj))


class Hooks(unittest.TestCase):
    def setUp(self):
        self.proj = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.proj, ".git"))
        os.makedirs(os.path.join(self.proj, ".claude", "rules"))

    def tearDown(self):
        shutil.rmtree(self.proj)

    def hook(self, script, **inp):
        inp = dict({"session_id": "s1", "cwd": self.proj}, **inp)
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.proj)
        env.pop("NSIT_DEBUG", None)
        r = subprocess.run([sys.executable, os.path.join(HOOKS, script + ".py")], input=json.dumps(inp),
                           capture_output=True, text=True, env=env, timeout=20)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return json.loads(r.stdout) if r.stdout.strip() else None

    def rule(self, name, text, folder="rules"):
        os.makedirs(os.path.join(self.proj, ".claude", folder), exist_ok=True)
        write(os.path.join(self.proj, ".claude", folder, name), text)

    def stop(self, **kw):
        return self.hook("stop", **kw)

    def test_pre_tool_denies_the_heredoc_with_the_way_to_do_it(self):
        out = self.hook("pre_tool_use", tool_name="Bash", tool_input={"command": HAIKU_05})["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")
        for want in ("Write tool", "`remember` skill", "nsit-archive"):
            self.assertIn(want, out["permissionDecisionReason"])
        self.assertEqual([e["event"] for e in store.read_log(self.proj)], ["denied"])

    def test_pre_tool_leaves_a_read_alone(self):
        self.assertIsNone(self.hook("pre_tool_use", tool_name="Bash", tool_input={"command": "ls .claude/rules"}))

    def test_stop_blocks_once_for_a_bad_file_written_in_the_session(self):
        self.hook("session_start")
        self.rule("nsit-round-size.md", BAD)
        out = self.stop()
        self.assertEqual(out["decision"], "block")
        self.assertIn(".claude/rules/nsit-round-size.md", out["reason"])
        self.assertIn("`why` is required", out["reason"])
        self.assertIsNone(self.stop(stop_hook_active=True))
        self.rule("nsit-round-size.md", BAD + "still wrong\n")
        self.assertIsNone(self.stop())

    def test_stop_blocks_again_only_for_another_file(self):
        self.hook("session_start")
        self.rule("nsit-round-size.md", BAD)
        self.stop()
        self.rule("nsit-port-8767-local-server.md", BAD, folder="nsit-moments")
        reason = self.stop(stop_hook_active=True)["reason"]
        self.assertIn("nsit-port-8767-local-server.md", reason)
        self.assertNotIn("nsit-round-size.md", reason)
        self.assertIsNone(self.stop())

    def test_stop_ignores_unchanged_and_valid_files(self):
        self.rule("nsit-old-bad-one.md", BAD)
        self.hook("session_start")
        self.rule("nsit-no-coauthor.md", GOOD)
        self.assertIsNone(self.stop())
        self.hook("session_start")  # a resume must not move the starting point
        self.rule("nsit-old-bad-one.md", BAD + "edited\n")
        self.hook("session_start")
        self.assertIn("nsit-old-bad-one.md", self.stop()["reason"])


if __name__ == "__main__":
    unittest.main()
