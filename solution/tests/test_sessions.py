"""state.json keeps per-session state keyed by session id (capped), and project-level state (rule violation
counts, failed commands) outside any session, so neither is lost when other sessions come and go."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests import ROOT, write
from nsit import store

HOOKS = os.path.join(ROOT, "hooks")
A = "00000000-0000-4000-8000-00000000aaaa"
B = "00000000-0000-4000-8000-00000000bbbb"

RULE = """---
paths: ["levels/**/cards.txt"]
why: Cards are cropped tight to the object.
source:
  kind: person
  who: the person
  when: 2026-12-04
  quote: "crop cards tight"
updated: 2026-12-04
status: active
expires_when: "never"
---
Cards are cropped tight to the object (the person said this on 2026-12-04: loose crops look blurry).
"""


class OtherSessionsDoNotReset(unittest.TestCase):
    """Claude Code sends InstructionsLoaded for other session ids in the same second as the real one's events."""

    def setUp(self):
        self.proj = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.proj, ".git"))
        os.makedirs(os.path.join(self.proj, ".claude", "rules"))
        write(os.path.join(self.proj, ".claude", "rules", "nsit-cards-crop-tight.md"), RULE)

    def tearDown(self):
        shutil.rmtree(self.proj)

    def hook(self, script, **inp):
        inp.setdefault("cwd", self.proj)
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.proj)
        env.pop("NSIT_DEBUG", None)
        r = subprocess.run([sys.executable, os.path.join(HOOKS, script + ".py")], input=json.dumps(inp),
                           capture_output=True, text=True, env=env, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else None

    def loaded(self, sid):
        self.hook("instructions_loaded", session_id=sid, hook_event_name="InstructionsLoaded",
                  file_path=os.path.join(self.proj, ".claude/rules/nsit-cards-crop-tight.md"),
                  load_reason="session_start")

    def test_interleaved_sessions_keep_their_own_state(self):
        self.hook("session_start", session_id=A, hook_event_name="SessionStart", source="startup")
        self.hook("user_prompt_submit", session_id=A, hook_event_name="UserPromptSubmit",
                  prompt="from now on never use --test, it messages everyone")
        self.loaded(A)
        self.loaded(B)  # another session id: must not reset A
        self.loaded(A)  # A already had it: not surfaced twice

        state = store.read_state(self.proj)
        a, b = store.find_session(state, A), store.find_session(state, B)
        self.assertEqual(len(a["noticed"]), 1)
        self.assertEqual(a["surfaced"], ["nsit-cards-crop-tight"])
        self.assertEqual(b["surfaced"], ["nsit-cards-crop-tight"])
        self.assertEqual(b["noticed"], [])
        surfaced = [(e["session"]) for e in store.read_log(self.proj) if e["event"] == "surfaced"]
        self.assertEqual(surfaced, [A, B])

        out = self.hook("stop", session_id=A, hook_event_name="Stop", stop_hook_active=False)
        self.assertEqual(out["decision"], "block")  # A's noticed phrase survived B
        self.assertIn("--test", out["reason"])
        self.assertIsNone(self.hook("stop", session_id=B, hook_event_name="Stop", stop_hook_active=False))

    def test_stop_for_unknown_session_does_nothing(self):
        self.hook("user_prompt_submit", session_id=A, hook_event_name="UserPromptSubmit",
                  prompt="from now on never use --test")
        self.assertIsNone(self.hook("stop", session_id=B, hook_event_name="Stop", stop_hook_active=False))
        self.assertIsNone(store.find_session(store.read_state(self.proj), B))  # Stop never creates a session


class Cap(unittest.TestCase):
    def sid(self, i):
        return "00000000-0000-4000-8000-%012d" % i

    def test_oldest_dropped_beyond_cap(self):
        st = store.empty_state()
        for i in range(store.MAX_SESSIONS + 3):
            store.session(st, self.sid(i))
        self.assertEqual(len(st["sessions"]), store.MAX_SESSIONS)
        self.assertEqual(sorted(st["sessions"]), [self.sid(i) for i in range(3, store.MAX_SESSIONS + 3)])

    def test_recently_used_session_is_kept(self):
        st = store.empty_state()
        store.session(st, self.sid(0))["captured"].append("nsit-x")
        for i in range(1, store.MAX_SESSIONS + 3):
            store.session(st, self.sid(i))
            store.session(st, self.sid(0))  # the real session keeps getting events
        self.assertEqual(len(st["sessions"]), store.MAX_SESSIONS)
        self.assertEqual(store.find_session(st, self.sid(0))["captured"], ["nsit-x"])


class ProjectLevelOutlivesSessions(unittest.TestCase):
    def setUp(self):
        self.proj = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.proj, ".git"))

    def tearDown(self):
        shutil.rmtree(self.proj)

    def test_violations_and_failures_survive_session_churn(self):
        with store.state_txn(self.proj) as st:
            store.session(st, A)
            st["rules"]["nsit-no-coauthor"] = {"violations": 1}
            st["pending_failures"].append({"id": "f-1", "session": A, "command": "python3 -m http.server 8766",
                                           "error": "OSError: [Errno 48] Address already in use",
                                           "fixed_by": None})
        for i in range(store.MAX_SESSIONS * 2):  # A is evicted long before this ends
            with store.state_txn(self.proj) as st:
                store.session(st, "00000000-0000-4000-8000-%012d" % i)
        with store.state_txn(self.proj) as st:
            self.assertIsNone(store.find_session(st, A))
            st["rules"]["nsit-no-coauthor"]["violations"] += 1
        st = store.read_state(self.proj)
        self.assertEqual(st["rules"]["nsit-no-coauthor"]["violations"], 2)
        self.assertEqual(st["pending_failures"][0]["command"], "python3 -m http.server 8766")
        self.assertNotIn("rules", json.dumps(st["sessions"]))
        self.assertNotIn("pending_failures", json.dumps(st["sessions"]))

    def test_version_1_state_is_migrated(self):
        old = {"version": 1, "rules": {"nsit-x": {"violations": 3}}, "pending_failures": [],
               "session": {"id": A, "started": "2026-12-04T10:00:00Z", "surfaced": ["nsit-x"], "noticed": [],
                           "captured": []},
               "last_session": {"id": B, "ended": "2026-12-03T10:00:00Z"}}
        store.ensure_dir(self.proj)
        write(store.state_path(self.proj), json.dumps(old))
        st = store.read_state(self.proj)
        self.assertEqual(st["version"], store.STATE_VERSION)
        self.assertEqual(st["rules"]["nsit-x"]["violations"], 3)
        self.assertEqual(store.find_session(st, A)["surfaced"], ["nsit-x"])
        self.assertNotIn("session", st)
        self.assertNotIn("last_session", st)


if __name__ == "__main__":
    unittest.main()
