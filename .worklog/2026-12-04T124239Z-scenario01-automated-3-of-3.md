# Scenario 01: hand-run checks, "who" fix, headless runner with watchdog, 3/3 green

**Their words:**
I ran scenario 01 by hand on /Users/Shared/nsit-run/svitlo-watch: session 1 (all 4 messages) and session 2 (2 messages), both with --model sonnet. Notes from watching it:
- Claude Code now defaults to auto mode, and auto mode allowed both the rule write and the CLAUDE.md pointer without any prompt. Your earlier probe used acceptEdits, where .claude/ always prompts.
- Session 2: Claude used --selftest, and when asked "why not --test" gave the reason and "the project rule from 2026-12-04", but not who said it. Fix: the remember skill (and the rule body wording) should make Claude cite the source as the person said it, e.g. "you said on 2026-12-04". Keep it a fact, not an order.

Do this:
[pasted: 4-step list, about 6 lines: run all 01 checks on that clone and both transcripts plus the secret check (negative skipped); add `noticed` to FORMAT §4; apply the "who" fix with a test; probe `claude -p --permission-mode auto` headless on a fresh clone and, if it works, write scenarios/run.sh <NN> [tries], run 01 three times; commit and push.]

The run is stuck: try 1's negative session ("start a local server and open the kitchen level") started `python3 -m http.server 8000`, and `claude -p` waits for it forever. It has been hanging for about 25 minutes. Fix it like this:
1. Kill that server and stop the current run.
2. run.sh: give every headless session a hard time limit (macOS has no `timeout`, so use a background watchdog or perl alarm), kill the whole process group of the session when it ends or times out, and report a timeout as its own FAIL line.
3. Teardown after each try: kill anything still listening that the try started, and free the ports.
4. Negative prompts in headless runs must not start long-running processes. Change 01's negative to something that touches find-game files without serving them (for example "add a comment at the top of index.html saying what the page is"), and check the other scenarios for the same problem.
5. Rerun 01 three times and report the results per check.

Commit and push.

**What I did:**
Checked their hand-run clone: all 9 file/command checks and 4 secret checks passed; the find-game negative was skipped (not run).
FORMAT §4 already listed `noticed` (since d2ea559); I added the Stop trigger and a `noticed` example line. The "who" fix: the body now ends with "(<who> said this on <date>: <reason>)" (failures: "(failed on <date>: <reason>)"), guard, FORMAT, fixtures and skill updated, with tests (58 pass on 3.9 and 3.15). Committed 44493b6.
Auto mode headless wrote the rule and the pointer without a prompt, so I wrote scenarios/run.sh. Its first 3-try run was invalid: bash 3.2 treated an empty array as unbound, so every new-session turn failed; I fixed that and added checks for failed turns and session counts.
The second run hung, as they reported: a find-game negative had left a server on port 8000 (it was in the try-2 clone). I killed the run's process group and the server.
run.sh now runs each turn in its own process group under a watchdog (NSIT_TURN_TIMEOUT, timeout = its own FAIL), kills leftovers from the try folder after each turn, and tears down with checks that no port or process is left. I tested that with a fake hanging session before spending quota.
01's negative now edits index.html; 04 and 07 server prompts (and two variants) now start, curl, and stop in the same turn. Third run: 3/3 tries, 22/22 checks each. No helper agents.

**Files changed:**
docs/FORMAT.md, solution/lib/nsit/validate.py, solution/skills/remember/SKILL.md, solution/tests/test_job1.py, solution/tests/fixtures/rules/*.md, scenarios/run.sh (new), scenarios/README.md, scenarios/01-remember-why.md, scenarios/04-learn-from-failure.md, scenarios/07-long-run.md

**Where it stands:**
Done and pushed. Scenario 01 passes 3/3 headless. In session 2, Claude names who said it every time, but gives the date only sometimes.
