"""Pipe each fixture into its entry script: for now every hook must exit 0 with no output."""
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests import FIXTURES, ROOT, read

HOOKS = os.path.join(ROOT, "hooks")


class Skeleton(unittest.TestCase):
    def setUp(self):
        self.proj = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.proj)

    def run_hook(self, name, stdin):
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.proj, CLAUDE_PLUGIN_ROOT=ROOT)
        env.pop("NSIT_DEBUG", None)
        return subprocess.run([sys.executable, os.path.join(HOOKS, name + ".py")], input=stdin,
                              capture_output=True, text=True, env=env, timeout=20)

    def test_hooks_json_points_at_existing_scripts(self):
        cfg = json.loads(read(os.path.join(HOOKS, "hooks.json")))
        events = set(cfg["hooks"])
        self.assertEqual(events, {"SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse",
                                  "PostToolUseFailure", "InstructionsLoaded", "Stop"})
        for groups in cfg["hooks"].values():
            for g in groups:
                for h in g["hooks"]:
                    self.assertIn('"${CLAUDE_PLUGIN_ROOT}/hooks/', h["command"])
                    script = h["command"].split("/hooks/")[1].rstrip('"')
                    self.assertTrue(os.path.exists(os.path.join(HOOKS, script)), script)

    def test_every_fixture_exits_0_silently(self):
        fixtures = sorted(glob.glob(os.path.join(FIXTURES, "hooks", "*.json")))
        self.assertEqual(len(fixtures), 7)
        for path in fixtures:
            name = os.path.basename(path)[:-5]
            with self.subTest(hook=name):
                stdin = read(path).replace("__PROJECT__", self.proj)
                r = self.run_hook(name, stdin)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(r.stdout, "")

    def test_garbage_input_exits_0(self):
        for stdin in ("", "not json", "[1,2]"):
            with self.subTest(stdin=stdin):
                self.assertEqual(self.run_hook("pre_tool_use", stdin).returncode, 0)


if __name__ == "__main__":
    unittest.main()
