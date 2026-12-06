# Job 4 wrap-up: ports 48766/48767, false pairs, variant 2

## Their words
Job 4 wrap-up, then we stop tuning it. Keep reads small and the report short, I'm low on weekly quota.

1. Move scenario 04 off 8766/8767 to 48766/48767 (scenario text, run.sh, its fixtures and tests). Another app of mine lives on 8766, and the scenario doesn't need that exact number. Keep the busy-port refusal in run.sh as a guard.
2. Fix false pairs in job4.py. Right now any 4-5 digit number counts as "another port" (_PORT_NUM), so after an lsof check finds the port busy, `kill 79867` (a PID), `head -n 2000` or `grep 2026 log` would pair. kill is the worst: it would teach "kill the other program", which is wrong here. Count another port only where it is clearly a port: `:NNNN`, `localhost:NNNN`, `--port NNNN`, `-p NNNN`, `PORT=NNNN`, `http.server NNNN`, a bind tuple. Also narrow _PORT_VAR so `$TMP` or `$APP` don't match, only names with PORT in them. Add unit tests for these cases, plus one where kill after lsof must not pair.
3. Don't build item 2 from your list (my words in the session feeding the decision). That would be tuning to our own scenario wording, and the judges run unseen versions.
4. Add variant 2 (zones.py run from the wrong folder) to run.sh. It is the most typical failure the unseen versions will have, so it matters more than ports.
5. Live runs, one each on Sonnet: base 04 and variant 2. Skip variant 1 this time.
6. Whatever the result, write it in the work log with what's left, commit, push, and stop. No more wording changes to the lesson definition. Next session starts job 6.

Report: commit hash, test count, the two run results with one line each on what happened.

## What I did
- I moved scenario 04 (md, run.sh, test_job4.py) to ports 48766/48767; the busy-port refusal stays.
- In job4.py I added `_port_refs`: a number counts as another port only in clear port contexts (`:N`, `--port N`, `-p N`, `PORT=N`, `http.server N`, bind tuple, `listen(N)`), and never for process/reader programs (kill, ps, lsof, head, grep, sleep …). `_PORT_VAR` now only matches names containing PORT. I added 3 unit tests (kill/PID/line count/year, `$TMP`/`$APP`, clear ports still pair). 131 tests pass.
- I added variant 2 (`NSIT_VARIANT=2`) to run.sh. I did not use item 2's list or session wording for anything else.
- I ran base 04 once and variant 2 once (Sonnet). Results below. I did not change the lesson wording.
- After the runs I changed variant 2's second prompt from airport to bedroom (airport is not committed in the sandbox clone). That change is not run.
- Code commit a82d9ac; this entry and the bedroom fix are in the next commit.

## Files changed
solution/lib/nsit/job4.py, solution/tests/test_job4.py, scenarios/run.sh, scenarios/04-learn-from-failure.md, this entry.

## Where it stands
Finished as asked, but both live runs failed.
- Base 04: 20 passed, 6 failed. Claude's lsof check found 48766 busy (a check, not a failure). The pair was closed as "no-fix" because the working port came only after the next user message ("just use another port"), and checks only pair within the same prompt. So no lesson was written; state.json still shows the closed check.
- Variant 2: the scenario did not produce a failure. For kitchen, Claude ran `python3 -I tools/zones.py …` from the root first try, so there was no error to learn from. Session 2 used airport, which is missing in the clone, so it was a dead end (fixed to bedroom, not rerun).
Left for job 4: decide whether a check may pair with a fix after the person's next message (base 04); make variant 2 actually induce a wrong-folder failure (e.g. a prompt that makes Claude cd into levels/kitchen), then rerun both. Full 3x runs on Monday. Next session starts job 6.
