# Per-session state keyed by id, project-level counters; 01 at 1/1; job 4 plan proposed

**Their words:**
New session. Start by reading docs/FORMAT.md, scenarios/README.md, scenarios/04*.md and the last two .worklog entries, then skim solution/lib/nsit/ and solution/hooks/.

First, the bug from the last entry: state.json keeps one current session, and InstructionsLoaded events from other session ids reset it. Keep per-session state keyed by session id (cap it to the last few sessions, oldest dropped). Anything that has to last across sessions, like violation counts for job 6 and the failed commands for job 4, lives at project level, keyed by rule or by command, never inside a session. Add tests for both. Rerun 01 once to see nothing broke.

Then, before writing job 4: tell me in a few lines how you plan to do it on top of what's there (where a failed command is kept, how a later success counts as the fix, what the stored lesson looks like and where it lives, how secrets in the failing command or its output are kept out) and which parts of run.sh you will reuse to make 04 runnable. Don't start coding job 4 until I answer.

**What I did:**
Read the docs, scenario 04, the last two log entries and the plugin code. state.json is now version 2: `sessions` is a map keyed by session id, capped at 8, and the one used least recently is dropped first. A project-wide `seq` counter sets that order, because timestamps tie within a second. `rules` and `pending_failures` stay at project level. A version-1 file is migrated when read. Stop only looks up its own session id and never creates one. FORMAT §3 is rewritten to match.
Added tests/test_sessions.py with 6 tests: interleaved session ids, Stop for an unknown id, the cap, a recently used session surviving the cap, violation and failure counts surviving session churn, and the v1 migration. 90 tests pass on Python 3.9.6 and on the current Python. Against the old code the new tests error, partly only because `find_session` did not exist then.
run.sh 01 has a new check: session 2's entry keeps its surfaced list. One 01 run: 30/30. Its state.json held 5 session entries for 2 real svitlo-watch sessions, so the other-id events still arrive but no longer reset anything.
Wrote the job 4 plan in my reply. No job 4 code. No helper agents. Not committed.

**Files changed:**
solution/lib/nsit/{store,job1}.py, solution/tests/{test_sessions,test_concurrency,test_job1}.py, docs/FORMAT.md, scenarios/run.sh

**Where it stands:**
The state fix is done and checked (unit tests, 01 1/1), not committed. Job 4 is waiting for their answer on the plan.
