"""Parallel hooks of one session must not lose state updates (state.json is read, changed and written
under a lock)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests import ROOT
from nsit import store

HOOKS = os.path.join(ROOT, "hooks")
N = 16

INCREMENT = """
import sys, time
sys.path.insert(0, %r)
from nsit import store
with store.state_txn(sys.argv[1]) as state:
    r = state["rules"].setdefault("nsit-x", {"violations": 0})
    v = r["violations"]
    time.sleep(0.05)  # widen the window a lost update would need
    r["violations"] = v + 1
""" % os.path.join(ROOT, "lib")


class NoLostUpdates(unittest.TestCase):
    def setUp(self):
        self.proj = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.proj, ".git"))

    def tearDown(self):
        shutil.rmtree(self.proj)

    def parallel(self, argv_list, inputs=None):
        procs = [subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, env=dict(os.environ, CLAUDE_PROJECT_DIR=self.proj))
                 for argv in argv_list]
        for i, p in enumerate(procs):
            out, err = p.communicate((inputs or [""] * len(procs))[i], timeout=60)
            self.assertEqual(p.returncode, 0, err)

    def test_counter_increments_all_land(self):
        self.parallel([[sys.executable, "-c", INCREMENT, self.proj]] * N)
        self.assertEqual(store.read_state(self.proj)["rules"]["nsit-x"]["violations"], N)

    def test_parallel_prompt_hooks_keep_every_noticed_phrase(self):
        sid = "00000000-0000-4000-8000-0000000000d1"
        inputs = [json.dumps({"session_id": sid, "cwd": self.proj, "hook_event_name": "UserPromptSubmit",
                              "prompt": "from now on rule number %d applies" % i}) for i in range(N)]
        self.parallel([[sys.executable, os.path.join(HOOKS, "user_prompt_submit.py")]] * N, inputs)
        noticed = store.find_session(store.read_state(self.proj), sid)["noticed"]
        self.assertEqual(len(noticed), N)
        self.assertEqual(sum(1 for e in store.read_log(self.proj) if e["event"] == "noticed"), N)


if __name__ == "__main__":
    unittest.main()
