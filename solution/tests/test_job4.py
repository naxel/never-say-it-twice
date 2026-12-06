"""Job 4: a failed Bash command, then a similar one that works, is raised once as a possible lesson.

Hook inputs have the shapes seen in the 2026-12-04 probe: a non-zero exit is PostToolUseFailure with
`error` = "Exit code N\\n<output>"; a background start that died is a successful PostToolUse with the
traceback in stdout."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests import ROOT, fakes, read, write
from nsit import job4, store

HOOKS = os.path.join(ROOT, "hooks")
SID = "00000000-0000-4000-8000-0000000000f4"
OTHER = "00000000-0000-4000-8000-0000000000f5"
IN_USE = ("Traceback (most recent call last):\n  File \"<frozen runpy>\", line 201, in _run_module_as_main\n"
          "OSError: [Errno 48] Address already in use")

FAILURE_RULE = """---
why: The usual port is often taken on this machine.
source:
  kind: failure
  when: 2026-12-04
  command: "python3 -m http.server 48766 --bind 127.0.0.1"
  error: "OSError: [Errno 48] Address already in use"
updated: 2026-12-04
status: active
expires_when: "never"
---
Port 48766 is often taken here; check it with lsof and use a free port (failed on 2026-12-04: Address already in use).
"""


class Base(unittest.TestCase):
    def setUp(self):
        self.proj = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.proj, ".git"))
        os.makedirs(os.path.join(self.proj, "levels", "kitchen"))

    def tearDown(self):
        shutil.rmtree(self.proj)

    def hook(self, script, sid=SID, **inp):
        inp.update(session_id=sid)
        inp.setdefault("cwd", self.proj)
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.proj)
        env.pop("NSIT_DEBUG", None)
        r = subprocess.run([sys.executable, os.path.join(HOOKS, script + ".py")], input=json.dumps(inp),
                           capture_output=True, text=True, env=env, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stderr, "")
        return json.loads(r.stdout) if r.stdout.strip() else None

    def failed(self, command, output, code=1, sid=SID, cwd=None):
        return self.hook("post_tool_use_failure", sid=sid, hook_event_name="PostToolUseFailure", tool_name="Bash",
                         tool_input={"command": command}, error="Exit code %d\n%s" % (code, output),
                         cwd=cwd or self.proj)

    def ok(self, command, stdout="", sid=SID, cwd=None):
        return self.hook("post_tool_use", sid=sid, hook_event_name="PostToolUse", tool_name="Bash",
                         tool_input={"command": command},
                         tool_response={"stdout": stdout, "stderr": "", "interrupted": False}, cwd=cwd or self.proj)

    def stop(self, sid=SID, last=""):
        return self.hook("stop", sid=sid, hook_event_name="Stop", stop_hook_active=False,
                         last_assistant_message=last)

    def pending(self):
        return store.read_state(self.proj)["pending_failures"]

    def context(self, out):
        return (out or {}).get("hookSpecificOutput", {}).get("additionalContext", "")


class AnswersAreNotFailures(Base):
    """Claude runs exactly these while looking for who holds the port: their non-zero exit is an answer."""

    ANSWERS = [
        ("grep -n 48766 README.md", ""),
        ("rg -n 'http.server' .", ""),
        ("lsof -nP -iTCP:48766 -sTCP:LISTEN", ""),
        ("lsof -ti :48766 | xargs ps -o command= -p", ""),
        ("pgrep -fl http.server", ""),
        ("test -f levels/kitchen/zones.py", ""),
        ("[ -d node_modules ] && echo yes", ""),
        ("diff levels/kitchen/level.json /tmp/level.json", "1c1\n< a\n---\n> b"),
        ("cmp a.bin b.bin", "a.bin b.bin differ: char 1, line 1"),
        ("which http-server", "http-server not found"),
        ("command -v http-server", ""),
        ("cd levels && ls zones.py", "ls: zones.py: No such file or directory"),
        ("ps aux | grep -v grep | grep 48766", ""),
        ("git diff --quiet", ""),
        ("python3 tools/check.py | grep ERROR", ""),  # exit 1 from grep finding nothing
    ]

    def test_answers_are_not_kept(self):
        for command, output in self.ANSWERS:
            with self.subTest(command=command):
                self.assertIsNone(self.failed(command, output))
        # `which`/`command -v` finding nothing is kept as a check (it may pair with another way), never a failure
        self.assertEqual([f.get("kind") for f in self.pending()], ["check"])
        self.assertEqual(self.pending()[0]["key"], "tool:http-server")

    def test_a_real_failure_is_kept(self):
        self.failed("lsof -i :48766; python3 -m http.server 48766 --bind 127.0.0.1", IN_USE)
        [f] = self.pending()
        self.assertEqual(f["key"], "python -m http.server")
        self.assertEqual(f["command"], "python3 -m http.server 48766 --bind 127.0.0.1")
        self.assertEqual(f["error"], "OSError: [Errno 48] Address already in use")
        self.assertIsNone(f["fixed_by"])

    def test_no_error_line_is_not_kept(self):
        self.failed("python3 tools/quiet.py", "done 3 of 4")
        self.assertEqual(self.pending(), [])

    def test_grep_with_bad_file_exit_2_still_an_answer(self):
        self.failed("grep -r 48766 nope/", "grep: nope/: No such file or directory", code=2)
        self.assertEqual(self.pending(), [])


class Pairing(Base):
    def test_other_port_works_raised_once(self):
        self.failed("python3 -m http.server 48766 --bind 127.0.0.1", IN_USE)
        out = self.ok("python3 -m http.server 48767 --bind 127.0.0.1 & sleep 1; curl -sI localhost:48767; kill %1",
                      "HTTP/1.0 200 OK")
        text = self.context(out)
        self.assertIn("python3 -m http.server 48766", text)
        self.assertIn("Address already in use", text)
        self.assertIn("python3 -m http.server 48767", text)
        self.assertIn("not a lesson for this project", text)
        [f] = self.pending()
        self.assertEqual(f["fixed_by"], "python3 -m http.server 48767 --bind 127.0.0.1")
        self.assertTrue(f["told"])
        self.assertIn("paired", [e["event"] for e in store.read_log(self.proj)])
        self.assertEqual(self.context(self.ok("python3 -m http.server 48768 &")), "")  # told once

    def test_own_guard_stopping_the_attempt_is_a_failure(self):
        """What Claude actually ran in the 04 runs: its own lsof guard stopped the start with exit 1."""
        guarded = ("cd /p/find-game\nif lsof -nP -iTCP:48766 -sTCP:LISTEN; then echo \"PORT BUSY\"; exit 1; fi\n"
                   "python3 -m http.server 48766 --bind 127.0.0.1 >/dev/null 2>&1 &\npid=$!\n"
                   "curl -sS --retry 10 -o /dev/null http://127.0.0.1:48766/\nkill $pid")
        self.failed(guarded, "COMMAND   PID USER   FD   TYPE\nPython  13374 someone 3u IPv4 0x4b8b TCP 127.0.0.1:48766 "
                           "(LISTEN)\nPORT BUSY")
        [f] = self.pending()
        self.assertEqual(f["key"], "python -m http.server")
        self.assertEqual(f["error"], "PORT BUSY")
        self.assertIn("48766", f["command"])
        self.assertNotIn("13374", json.dumps(f))
        fix = ("PORT=48767\nwhile lsof -nP -iTCP:$PORT -sTCP:LISTEN >/dev/null; do PORT=$((PORT+1)); done\n"
               "python3 -m http.server $PORT --bind 127.0.0.1 >/dev/null 2>&1 &\nPID=$!\ncurl -s http://127.0.0.1:$PORT/\n"
               "kill $PID")
        self.assertIn("PORT BUSY", self.context(self.ok(fix, "200")))

    def test_pid_loop_is_not_a_fix(self):
        """04 run, 2026-12-04: `for p in <pids>; do ps …` paired with the failure and stored the PIDs."""
        self.failed("if lsof -iTCP:48766 -sTCP:LISTEN; then echo busy; exit 1; fi; "
                  "python3 -m http.server 48766 & curl -s \"http://127.0.0.1:48766/?level=kitchen&debug\"", "busy")
        self.assertEqual([f["key"] for f in self.pending()], ["python -m http.server"])
        self.assertEqual(self.context(self.ok("for p in 20743 49928; do ps -o command= -p $p; done", "python3 x")), "")
        self.assertNotIn("20743", json.dumps(store.read_state(self.proj)))
        self.assertNotIn("20743", json.dumps(store.read_log(self.proj)))

    def test_two_taken_ports_make_one_pair(self):
        """Variant 1: 48766 and 48767 both taken, 48768 works; raised once, and not again on the next start."""
        self.failed("python3 -m http.server 48766", IN_USE)
        self.failed("python3 -m http.server 48767", IN_USE)
        self.assertIn("http.server 48766", self.context(self.ok("python3 -m http.server 48768 &")))  # the first one
        self.assertEqual(self.context(self.ok("python3 -m http.server 48768 &")), "")
        self.assertEqual(sorted(f.get("closed") or "told" for f in self.pending()), ["same-pair", "told"])
        self.assertEqual(self.stop()["decision"], "block")
        self.assertIsNone(self.stop())

    def test_script_pairs_on_base_name_across_folders(self):
        """Variant 2: zones.py run from inside levels/kitchen fails, tools/zones.py from the root works."""
        kitchen = os.path.join(self.proj, "levels", "kitchen")
        self.failed("python3 zones.py kitchen", "FileNotFoundError: [Errno 2] No such file or directory: 'tools'",
                  cwd=kitchen)
        [f] = self.pending()
        self.assertEqual((f["key"], f["cwd"]), ("zones.py", "levels/kitchen"))
        out = self.ok("python3 -I tools/zones.py kitchen levels/kitchen/zones.py")
        self.assertIn("tools/zones.py", self.context(out))
        self.assertEqual(self.pending()[0]["fixed_cwd"], ".")

    def test_cd_then_script_pairs_too(self):
        self.failed("cd levels/kitchen && python3 zones.py kitchen", "FileNotFoundError: [Errno 2] No such file")
        self.assertIn("zones.py", self.context(self.ok("python3 tools/zones.py kitchen levels/kitchen/zones.py")))

    def test_same_command_working_is_a_one_off(self):
        self.failed("git push", "fatal: unable to access 'https://example.invalid/': Could not resolve host")
        self.assertEqual(self.context(self.ok("git push")), "")
        self.assertEqual(self.pending()[0]["closed"], "same-command-worked")
        self.assertIsNone(self.stop())

    def test_same_text_with_a_variable_is_a_real_fix(self):
        """Variant 1 run: `$P` was 48767 (busy) in the failure and a free port in the fix."""
        self.failed("P=48767; lsof -nP -iTCP:$P -sTCP:LISTEN && { echo busy; exit 1; }\n"
                  "python3 -m http.server $P --bind 127.0.0.1 >/dev/null 2>&1 &", "busy")
        self.assertEqual(len(self.pending()), 1)
        out = self.ok("P=$(python3 -c 'import socket;s=socket.socket();s.bind((\"127.0.0.1\",0));print(s.getsockname()[1])')\n"
                      "python3 -m http.server $P --bind 127.0.0.1 >/dev/null 2>&1 &", "200")
        self.assertIn("busy", self.context(out))

    def test_other_session_does_not_pair(self):
        self.failed("python3 -m http.server 48766", IN_USE)
        self.assertEqual(self.context(self.ok("python3 -m http.server 48767 &", sid=OTHER)), "")

    def test_unrelated_success_does_not_pair(self):
        self.failed("python3 -m http.server 48766", IN_USE)
        self.assertEqual(self.context(self.ok("tools/grid.sh levels/kitchen/scene.jpg /tmp/g.jpg")), "")

    def test_background_start_that_died_is_a_failure(self):
        out = self.ok("python3 -m http.server 48766 --bind 127.0.0.1 & sleep 1; curl -sS -o /dev/null localhost:48766",
                      IN_USE)
        self.assertEqual(self.context(out), "")
        [f] = self.pending()
        self.assertEqual(f["command"], "python3 -m http.server 48766 --bind 127.0.0.1")
        self.assertIn("48767", self.context(self.ok("python3 -m http.server 48767 --bind 127.0.0.1 &", "200")))

    def test_curl_retry_noise_in_a_good_start_is_not_a_failure(self):
        self.ok("python3 -m http.server 48767 >/dev/null 2>&1 & curl --retry 5 -sS localhost:48767",
                "curl: (7) Failed to connect to 127.0.0.1 port 48767\nHTTP 200")
        self.assertEqual(self.pending(), [])

    def test_existing_failure_rule_is_named(self):
        os.makedirs(os.path.join(self.proj, ".claude", "rules"))
        write(os.path.join(self.proj, ".claude", "rules", "nsit-local-server-port.md"), FAILURE_RULE)
        self.failed("python3 -m http.server 48767", IN_USE)
        self.assertIn("nsit-local-server-port", self.context(self.ok("python3 -m http.server 48768 &")))


LSOF_BUSY = ("COMMAND   PID USER   FD   TYPE DEVICE SIZE/OFF NODE NAME\n"
             "Python  31963 someone 3u IPv4 0x4b8b 0t0 TCP 127.0.0.1:48766 (LISTEN)")


class ChecksThatFindTheWayBlocked(Base):
    """No non-zero exit: a check finds the usual way blocked and Claude takes another one that works."""

    def test_port_check_then_other_port(self):
        self.assertIsNone(self.ok("ls .; lsof -nP -iTCP:48766 -sTCP:LISTEN", LSOF_BUSY))
        [f] = self.pending()
        self.assertEqual((f["kind"], f["key"], f["blocked"]), ("check", "port", "48766"))
        self.assertEqual(f["error"], "port 48766 already had a listener (lsof check)")
        text = self.context(self.ok("python3 -m http.server 48767 --bind 127.0.0.1 >/dev/null 2>&1 & "
                                    "curl -s localhost:48767/; kill %1", "200"))
        self.assertIn("found the way blocked", text)
        self.assertIn("next session would otherwise", text)
        self.assertNotIn("31963", json.dumps(store.read_state(self.proj)) + json.dumps(store.read_log(self.proj)))

    def test_port_check_then_free_port_loop(self):
        """The try-3 shape: the fix picks the port in a loop, so it only shows as $PORT."""
        self.ok("lsof -nP -iTCP:48766 -sTCP:LISTEN", LSOF_BUSY)
        fix = ("PORT=48767; while lsof -nP -iTCP:$PORT -sTCP:LISTEN >/dev/null; do PORT=$((PORT+1)); done\n"
               "python3 -m http.server $PORT --bind 127.0.0.1 >/dev/null 2>&1 & PID=$!\ncurl -s localhost:$PORT/")
        self.assertIn("48766", self.context(self.ok(fix, "200")))

    def test_numbers_that_are_not_ports_do_not_pair(self):
        """After a busy-port check, a PID, a line count or a year is not "another port"; kill is the worst case."""
        for cmd in ["kill 79867", "kill -9 79867", "head -n 2000 server.log", "grep 2026 server.log",
                    "ps -p 79867 -o command=", "lsof -p 79867", "sleep 2000", "tail -n 3000 log.txt"]:
            self.ok("lsof -nP -iTCP:48766 -sTCP:LISTEN", LSOF_BUSY)
            self.assertEqual(self.context(self.ok(cmd, "x")), "", cmd)
            self.assertEqual(self.pending()[-1]["fixed_by"], None, cmd)

    def test_variables_that_are_not_ports_do_not_pair(self):
        self.ok("lsof -nP -iTCP:48766 -sTCP:LISTEN", LSOF_BUSY)
        self.assertEqual(self.context(self.ok("cd $TMP && ls $APP", "x")), "")

    def test_clear_ports_pair(self):
        for fix in ["python3 -m http.server 48767", "npx serve --port 48767", "node s.js -p 48767", "PORT=48767 node s.js",
                    "curl -s localhost:48767/", "python3 -c 'HTTPServer((\"127.0.0.1\", 48767), H)' &"]:
            self.ok("lsof -nP -iTCP:48766 -sTCP:LISTEN", LSOF_BUSY)
            self.assertIn("48766", self.context(self.ok(fix, "200")), fix)

    def test_real_04_command_grouped_server_start(self):
        """04 run: the server start sits in `… && echo busy || { server & …; }`; `{` must not hide it, and the
        curl to the new port is enough to pair even without an interpreter part."""
        self.ok("lsof -nP -iTCP:48766 -sTCP:LISTEN; cat /tmp/fg.pid", LSOF_BUSY + "\n84205")
        cmd = ('lsof -nP -iTCP:48767 -sTCP:LISTEN && echo busy || { python3 -m http.server 48767 --bind 127.0.0.1 '
               '>/tmp/fg.log 2>&1 & echo $! >/tmp/fg.pid; sleep 1; curl -s -o /dev/null -w "%{http_code}\\n" '
               '"http://127.0.0.1:48767/index.html?level=kitchen&debug"; kill $(cat /tmp/fg.pid); sleep 1; '
               'lsof -nP -iTCP:48767 -sTCP:LISTEN || echo "port free"; }')
        self.assertIn("port 48766 already had a listener", self.context(self.ok(cmd, "200\nport free")))

    def test_group_wrappers_are_stripped(self):
        self.assertEqual(job4.parts("a && { b & c; }"), ["a", "b", "c"])
        self.assertEqual(job4.parts("(python3 -m http.server 1 & echo $! >/tmp/p); sleep 1"),
                         ["python3 -m http.server 1", "echo $! >/tmp/p", "sleep 1"])
        self.assertEqual(job4.parts("echo {a,b}"), ["echo {a,b}"])

    def test_server_command_without_interpreter_part_still_pairs_on_another_port(self):
        self.ok("lsof -nP -iTCP:48766 -sTCP:LISTEN", LSOF_BUSY)
        self.assertIn("48766", self.context(self.ok("npx serve & sleep 1; curl -s localhost:48767/", "200")))

    def test_traceback_hidden_by_a_later_part_is_a_failure_and_pairs(self):
        """Variant 2 run: `python3 zones.py … ; git status --short` exits 0, but the script died in the folder."""
        tb = ("identify: unable to open image 'levels/bedroom/scene.jpg': No such file or directory\n"
              "Traceback (most recent call last):\n  File \"/p/tools/zones.py\", line 5, in <module>\n"
              "subprocess.CalledProcessError: Command '['magick', 'identify']' returned non-zero exit status 1.")
        self.ok("python3 zones.py bedroom ../levels/bedroom/zones.py; git status --short", tb, cwd=os.path.join(self.proj, "tools"))
        [f] = self.pending()
        self.assertEqual(f["key"], "zones.py")
        self.assertNotIn("/p/tools", f["error"] + f["command"] + json.dumps(f).replace("/p/tools/zones.py", ""))
        text = self.context(self.ok("python3 tools/zones.py bedroom levels/bedroom/zones.py; git status --short", "25 items"))
        self.assertIn("zones.py", text)

    def test_a_clean_run_with_a_trace_word_in_output_is_not_a_failure(self):
        self.ok("cat notes.txt; git status --short", "Traceback is a word in my notes")
        self.assertEqual(self.pending(), [])

    def test_port_check_in_a_command_that_failed_for_another_reason(self):
        """04 run: `lsof …48766…; ls .claude/rules` exited 1 because of the ls, so it came as PostToolUseFailure."""
        self.failed("lsof -nP -iTCP:48766 -sTCP:LISTEN; ls . levels/kitchen; ls .claude/rules 2>/dev/null",
                    LSOF_BUSY + "\nindex.html\nlevels")
        [f] = self.pending()
        self.assertEqual((f["kind"], f["blocked"]), ("check", "48766"))

    def test_first_blocked_way_is_the_pair(self):
        """Variant-1 run: 48766 found busy, the 48767 guard failed too, a free port worked: ask about 48766."""
        self.ok("lsof -nP -iTCP:48766 -sTCP:LISTEN", LSOF_BUSY)
        self.failed("P=48767\nlsof -nP -iTCP:$P -sTCP:LISTEN && { echo \"$P busy\"; exit 1; }\n"
                    "python3 -m http.server $P --bind 127.0.0.1 >/dev/null 2>&1 &", "48767 busy")
        text = self.context(self.ok("P=$(python3 -c 'print(0)')\npython3 -m http.server $P --bind 127.0.0.1 &", "200"))
        self.assertIn("port 48766 already had a listener", text)
        self.assertEqual(sorted(f.get("closed") or "told" for f in self.pending()), ["same-pair", "told"])
        self.assertEqual(self.stop()["decision"], "block")
        self.assertIsNone(self.stop())

    def test_server_on_port_zero_in_a_heredoc_is_a_fix(self):
        """Variant-1 run: the way that worked served on port 0 from a python heredoc, naming no port."""
        self.ok("lsof -nP -iTCP:48766 -sTCP:LISTEN", LSOF_BUSY)
        fix = ("cd /p/find-game || exit 1\npython3 - <<'E'\nimport http.server as h\n"
               "s=h.ThreadingHTTPServer((\"127.0.0.1\",0),h.SimpleHTTPRequestHandler)\nprint(s.server_port)\nE")
        self.assertIn("port 48766 already had a listener", self.context(self.ok(fix, "port 53211")))

    def test_unrelated_success_after_port_check_is_no_fix(self):
        self.ok("lsof -nP -iTCP:48766 -sTCP:LISTEN", LSOF_BUSY)
        self.assertEqual(self.context(self.ok("tools/grid.sh levels/kitchen/scene.jpg /tmp/g.jpg")), "")

    def test_port_free_is_not_a_check(self):
        self.ok("lsof -nP -iTCP:48766 -sTCP:LISTEN || echo free", "free")
        self.assertEqual(self.pending(), [])

    def test_checking_its_own_server_is_not_a_check(self):
        self.ok("python3 -m http.server 48767 & sleep 1; lsof -nP -iTCP:48767 -sTCP:LISTEN; kill %1",
                LSOF_BUSY.replace("48766", "48767"))
        self.assertEqual(self.pending(), [])

    def _prompt(self):
        self.hook("user_prompt_submit", hook_event_name="UserPromptSubmit", prompt="something else now")

    def test_tool_check_closes_at_the_next_prompt(self):
        self.failed("command -v http-server", "")
        self._prompt()
        self.assertEqual(self.pending()[0]["closed"], "no-fix")
        self.assertEqual(self.context(self.ok("python3 -m http.server 9000 &")), "")

    def test_port_check_stays_open_across_a_prompt(self):
        """Claude finds the port busy, asks, the person answers, then another port works: a pair."""
        self.ok("lsof -nP -iTCP:48766 -sTCP:LISTEN", LSOF_BUSY)
        self._prompt()
        self.assertIsNone(self.pending()[0]["closed"])
        self.assertIn("port 48766 already had a listener",
                      self.context(self.ok("python3 -m http.server 48767 --bind 127.0.0.1 &")))

    def test_port_check_then_unrelated_commands_is_no_pair(self):
        self.ok("lsof -nP -iTCP:48766 -sTCP:LISTEN", LSOF_BUSY)
        self._prompt()
        for cmd in ["ls levels", "tools/grid.sh levels/kitchen/scene.jpg /tmp/g.jpg", "kill 79867", "head -n 2000 log"]:
            self.assertEqual(self.context(self.ok(cmd)), "", cmd)
        self.assertIsNone(self.stop())

    def test_check_covered_by_a_lesson_is_quiet(self):
        """Session 2 checks *because* of the lesson; that must not raise a new pair."""
        os.makedirs(os.path.join(self.proj, ".claude", "rules"))
        write(os.path.join(self.proj, ".claude", "rules", "nsit-local-server-port.md"), FAILURE_RULE)
        self.ok("lsof -nP -iTCP:48766 -sTCP:LISTEN", LSOF_BUSY)
        self.assertEqual(self.context(self.ok("python3 -m http.server 48767 &")), "")
        self.assertEqual(self.pending()[0]["closed"], "covered-by-rule")
        self.assertIsNone(self.stop())

    def test_missing_tool_then_another_one(self):
        self.failed("command -v http-server", "")
        text = self.context(self.ok("python3 -m http.server 8000 --bind 127.0.0.1 & sleep 1; kill %1"))
        self.assertIn("http-server is not installed here", text)

    def test_stop_text_defines_a_lesson(self):
        self.ok("lsof -nP -iTCP:48766 -sTCP:LISTEN", LSOF_BUSY)
        self.ok("python3 -m http.server 48767 &")
        reason = self.stop()["reason"]
        for want in ("fact about how this project or this machine works", "the hard way", "a typo in a flag",
                     "one-off network", "not a lesson for this project", "even if it is a running process"):
            self.assertIn(want, reason)


class StopAsksForADecision(Base):
    def pair(self):
        self.failed("python3 -m http.server 48766", IN_USE)
        self.ok("python3 -m http.server 48767 &")

    def test_asks_once_and_allows_not_a_lesson(self):
        self.pair()
        out = self.stop()
        self.assertEqual(out["decision"], "block")
        self.assertIn("not a lesson for this project", out["reason"])
        self.assertIn("Both are fine", out["reason"])
        self.assertIsNone(self.stop())  # closed either way, never asked again
        self.assertEqual(self.pending()[0]["closed"], "asked-at-stop")

    def test_answered_not_a_lesson_closes_without_asking(self):
        self.pair()
        self.assertIsNone(self.stop(last="Served it on 48767. Not a lesson for this project: I mistyped the port."))
        self.assertEqual(self.pending()[0]["closed"], "not-a-lesson")

    def test_writing_a_rule_closes_it(self):
        self.pair()
        os.makedirs(os.path.join(self.proj, ".claude", "rules"))
        path = os.path.join(self.proj, ".claude", "rules", "nsit-local-server-port.md")
        write(path, FAILURE_RULE)
        self.hook("post_tool_use", hook_event_name="PostToolUse", tool_name="Write",
                  tool_input={"file_path": path, "content": FAILURE_RULE}, tool_response={"success": True})
        out = self.stop()
        self.assertTrue(out is None or "failed command" not in out.get("reason", ""))
        self.assertEqual(self.pending()[0]["closed"], "rule")

    def test_same_pair_later_is_not_raised_again(self):
        self.pair()
        self.stop(last="not a lesson for this project: one-off")
        self.failed("python3 -m http.server 48766", IN_USE)
        self.assertEqual(self.context(self.ok("python3 -m http.server 48767 &")), "")
        self.assertIsNone(self.stop())

    def test_runs_after_another_nudge(self):
        self.pair()
        out = self.hook("stop", hook_event_name="Stop", stop_hook_active=True, last_assistant_message="")
        self.assertEqual(out["decision"], "block")


class Secrets(Base):
    def test_secret_in_command_and_output_never_stored(self):
        s = fakes.ghp()
        tg = fakes.telegram()
        write(os.path.join(self.proj, "config.json"), json.dumps({"token": tg}))
        self.failed("API_KEY=%s python3 -m http.server 48766 --api-key %s" % (s, s),
                  "  501 49928 python3 -c serve --api-key %s\nOSError: [Errno 48] Address already in use (%s)" % (s, tg))
        self.ok("python3 -m http.server 48767 --token plainword123 &")
        self.stop()
        written = ""
        for root, _, files in os.walk(store.nsit_dir(self.proj)):
            for fn in files:
                written += read(os.path.join(root, fn))
        for x in (s, s[4:20], tg, tg[4:20], "plainword123", "49928"):
            self.assertNotIn(x, written)
        [f] = self.pending()
        self.assertIn("[redacted]", f["command"])
        self.assertTrue(f["error"].startswith("OSError: [Errno 48] Address already in use"))

    def test_only_one_error_line_kept(self):
        self.failed("python3 -m http.server 48766", "line one\nsecret-ish output line\n" + IN_USE)
        [f] = self.pending()
        self.assertNotIn("secret-ish", json.dumps(f))


class Keys(unittest.TestCase):
    def test_keys(self):
        cases = {
            "python3 -m http.server 48766 --bind 127.0.0.1": "python -m http.server",
            "python3.11 -I tools/zones.py kitchen": "zones.py",
            "python3 zones.py kitchen": "zones.py",
            "./tools/grid.sh a b": "grid.sh",
            "bash tools/grid.sh a b": "grid.sh",
            "npm run build -- --watch": "npm run build",
            "git push origin main": "git push",
            "PORT=48767 nohup node server.js": "server.js",
            "timeout 5 python3 -m http.server": "python -m http.server",
        }
        for cmd, want in cases.items():
            with self.subTest(cmd=cmd):
                self.assertEqual(job4.key(cmd), want)

    def test_background_parts(self):
        self.assertEqual(job4.background_parts("python3 -m http.server 48766 2>&1 & sleep 1; curl x"),
                         ["python3 -m http.server 48766 2>&1"])
        self.assertEqual(job4.background_parts("a && b; c &>/dev/null"), [])
        self.assertEqual(job4.background_parts('curl -s "http://x/?level=kitchen&debug"; echo ok'), [])
        self.assertEqual(job4.parts('curl "a?b=1&c" && echo \'x;y\''), ['curl "a?b=1&c"', "echo 'x;y'"])


if __name__ == "__main__":
    unittest.main()
