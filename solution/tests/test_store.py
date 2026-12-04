import json
import os
import shutil
import tempfile
import unittest

from tests import FIXTURES, fakes, read, write
from nsit import rules, store


class StoreNeverKeepsSecrets(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.tg = fakes.telegram()
        with open(os.path.join(self.d, "config.json"), "w") as f:
            json.dump({"token": self.tg, "chat_id": "0"}, f)
        self.gh = fakes.ghp()

    def tearDown(self):
        shutil.rmtree(self.d)

    def all_written(self):
        out = ""
        for root, _, files in os.walk(store.nsit_dir(self.d)):
            for fn in files:
                out += read(os.path.join(root, fn))
        return out

    def assertClean(self):
        text = self.all_written()
        for s in (self.tg, self.gh):
            self.assertNotIn(s, text)
            self.assertNotIn(s[4:20], text)

    def test_state(self):
        st = store.read_state(self.d)
        st["pending_failures"].append({
            "id": "f-1", "tool": "Bash",
            "command": "SVITLO_TG_TOKEN=%s python3 svitlo_watch.py --test" % self.tg,
            "error": "HTTP 401 for https://api.telegram.org/bot%s/sendMessage" % self.tg,
            "fixed_by": "GITHUB_TOKEN=%s git push" % self.gh,
        })
        self.assertGreater(store.write_state(self.d, st), 0)
        self.assertClean()
        back = store.read_state(self.d)
        self.assertIn("[redacted]", back["pending_failures"][0]["command"])
        self.assertEqual([e["event"] for e in store.read_log(self.d)], ["redacted"])
        self.assertEqual(store.read_log(self.d)[0]["target"], ".claude/nsit/state.json")

    def test_log(self):
        store.append_log(self.d, "surfaced", rule="nsit-x", trigger="PreToolUse",
                         target="curl -H 'Authorization: Bearer %s' https://x" % self.gh, session="s1")
        store.append_log(self.d, "captured", rule="nsit-y", target="echo %s" % self.tg, session="s1")
        self.assertClean()
        events = [e["event"] for e in store.read_log(self.d)]
        self.assertEqual(events.count("redacted"), 2)
        for e in store.read_log(self.d):
            self.assertEqual(set(e), {"time", "session", "event", "rule", "trigger", "target"})

    def test_gitignore_and_rotation(self):
        store.append_log(self.d, "surfaced", rule="nsit-x")
        self.assertEqual(read(os.path.join(store.nsit_dir(self.d), ".gitignore")), "*\n")
        with open(store.log_path(self.d), "w") as f:
            f.write("{}\n" * store.LOG_MAX_LINES)
        store.append_log(self.d, "surfaced", rule="nsit-x")
        self.assertTrue(os.path.exists(store.log_path(self.d) + ".1"))
        self.assertEqual(len(store.read_log(self.d)), 1)

    def test_long_target_truncated(self):
        store.append_log(self.d, "surfaced", target="x " * 300)
        self.assertLessEqual(len(store.read_log(self.d)[0]["target"]), store.TARGET_MAX)

    def test_corrupt_state_reads_empty(self):
        os.makedirs(store.nsit_dir(self.d))
        write(store.state_path(self.d), "{not json")
        self.assertEqual(store.read_state(self.d), store.empty_state())


class ListRules(unittest.TestCase):
    def test_active_and_archive(self):
        d = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(d, rules.RULES_DIR))
            os.makedirs(os.path.join(d, rules.ARCHIVE_DIR))
            src = os.path.join(FIXTURES, "rules")
            shutil.copy(os.path.join(src, "nsit-no-coauthor.md"), os.path.join(d, rules.RULES_DIR))
            shutil.copy(os.path.join(src, "nsit-picker-frozen.md"), os.path.join(d, rules.ARCHIVE_DIR))
            write(os.path.join(d, rules.RULES_DIR, "nsit-broken.md"), "---\nbad line\n---\n")
            write(os.path.join(d, rules.RULES_DIR, "other.md"), "not ours\n")
            active = rules.list_rules(d)
            self.assertEqual([r.id for r in active], ["nsit-no-coauthor"])
            self.assertEqual([r.id for r in rules.list_rules(d, archived=True)], ["nsit-picker-frozen"])
        finally:
            shutil.rmtree(d)


if __name__ == "__main__":
    unittest.main()
