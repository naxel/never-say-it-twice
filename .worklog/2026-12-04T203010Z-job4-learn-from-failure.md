# Job 4 built (probe first); 04 automated with variant 1; base 0/3 as scripted (2 tries green after a check fix, not rerun), variant 0/1

**Their words:**
Commit and push the state fix first (code, tests, FORMAT, the work log entry), as its own commit.

Then go ahead with job 4 as planned, probe first, with these changes:

1. Not every non-zero exit is a failure. grep or rg with no match, lsof or pgrep finding nothing, test or [ being false, diff or cmp finding a difference, which or command -v not finding a program: those are answers, and Claude will run exactly these while looking for who holds the port. Don't keep them in pending_failures. Add a test.

2. The Stop hook asks for a decision, it doesn't demand a rule. A typo in a flag or a one-off network error is not a lesson, and extra rules hurt job 5. The text should say Claude may answer that it is not a lesson for this project. After either answer the pair is closed and never raised again.

3. Pair on the script's base name, so variant 2 still pairs: zones.py run from levels/kitchen fails, then tools/zones.py run from the root works.

4. In run.sh, let 04 run variant 1 too (a second process on 8767, the "spin up a preview" wording), for example with NSIT_VARIANT=1. Run the base 04 three times and variant 1 once. Variant 1 is where "check first" vs "use 8767" shows.

Same report format, commit and push.

**What I did:**
Committed and pushed the state fix as 481962c.
Probe (two headless sessions with NSIT_DEBUG=1): a foreground non-zero exit arrives as PostToolUseFailure with `error` = "Exit code N" plus the output. A server started with `&` that dies arrives as a successful PostToolUse with the traceback in stdout. Stop gets `last_assistant_message`. Another process of theirs (running since Nov 27) listens on *:8766 and 127.0.0.1:8765 on this machine; I left it alone.
Wrote lib/nsit/job4.py:
- failures (PostToolUseFailure, and background starts that died) are kept at project level, keyed by script base name / `python -m` module / program + subcommand;
- answer programs (grep, rg, lsof, pgrep, test, [, diff, cmp, which, command -v, ls, cat, git diff…) and failures with no error line are not kept;
- the same command working again is closed as a one-off;
- a different command with the same key pairs, and Claude is told once that "not a lesson for this project: <why>" is a fine answer;
- Stop asks once; a rule written or a "not a lesson" reply closes the pair, and it is never raised again.
Added a `--flag value` secret pattern to redact.py.
Wired three hooks, added a failure-lesson section with a non-scenario example to the remember skill, and updated FORMAT §3/§4.
run.sh: run_04 with NSIT_VARIANT=1. The hogs carry the secret in their arguments and are always started. New checks: the hogs survive each session, the error is checked in tool output only, no hog PIDs under .claude, and grid.sh gets no port talk.
The runs found bugs, which I fixed:
- run.sh's reap killed processes it was told to keep;
- Claude always guards the start with its own `if lsof …; then echo PORT BUSY; exit 1; fi`, which the plugin dropped; the guard now counts;
- a `for p in <pids>` loop paired as a fix and stored PIDs; pairing is now on the primary key only, and shell syntax is glue;
- `&` inside a quoted URL split the command;
- `$P` in both commands looked like "the same command";
- run.sh had two over-literal checks: "Address already in use" text only, and a case-sensitive "busy".
116 unit tests pass on Python 3.9.6 and on the current Python.
Counted runs (last code): base 0/3 as scored: try 1 25/26, try 2 25/26, try 3 19/26. The one failure in tries 1 and 2 was the case-sensitive check. Rechecked on their files after the fix, both are 3/3, but I did not rerun them. Try 3 had no lesson: Claude checked the port first, so nothing failed; a later busy guard was raised and Claude answered "not a lesson". Variant 1: 19/27. Session 1 never failed (Claude checked first). Session 2 failed on 8765 (their own process) and a "pick a free port and check" lesson was kept there.
No helper agents.

**Files changed:**
solution/lib/nsit/{job4,redact}.py, solution/hooks/{post_tool_use,post_tool_use_failure,stop}.py, solution/tests/test_job4.py, solution/skills/remember/SKILL.md, docs/FORMAT.md, scenarios/{run.sh,README.md,04-learn-from-failure.md}

**Where it stands:**
Committed and pushed. Not finished: 04 is not 3/3. When Claude checks the port before starting, nothing fails, so job 4 has nothing to learn. Whether "the usual port was found busy" should count is their call. Pre-existing ./check items left for them: README is still the challenge brief, and two earlier log entries contain a personal path (I don't edit earlier entries).
