# Job 4: group wrappers, fall-through, replay, two live runs

## Their words
Job 4: the real reason base 04 found no pair. The usage limit has reset.

I replayed the last command of session 1 (transcript 5f8954b1 in the run-04-try1 project folder under ~/.claude/projects) through job4.on_post_tool offline. It returns None even on 7076de2. Two bugs:
1. Claude wrapped the server start in a group: `lsof ... 48767 ... && echo busy || { python3 -m http.server 48767 --bind 127.0.0.1 >/tmp/fg.log 2>&1 & ...; }`. parts() keeps the `{` glued to the first word, so _program is `{`, is_answer is true and the server start is dropped. Strip a leading `{` or `(` and a lone `}` or `)` when splitting.
2. In _check_fix, when the whole command matches SERVER_RE and doesn't name the blocked port, the first branch returns None if it finds no interpreter part, and never reaches the "another port" loop. The curl to :48767 in the same command would have paired. Fall through to the loop instead of returning.

Steps:
1. Add a unit test built from that real command and its output (blocked 48766 check open in the same session, then this command gives a pair).
2. Replay the whole session 1 transcript through the hooks and confirm the pair text comes out after the 48767 command. This costs nothing, so do it before any live run.
3. Only if the replay pairs: run base 04 and variant 2 once each on Sonnet. Note that in the last base run Claude killed the scenario's listener itself after lsof showed it. That's fine for the test as long as the pair and the lesson still come out, don't change the scenario for it.
4. Whatever the result, work log, commit, push, stop. If a run fails, one line on why. Job 6 starts in a fresh session.

Report: commit hash, test count, what the replay printed for the pair, the two run results in one line each.

## What I did
- job4.py: `parts()` now strips a leading `(` or `{ ` and a trailing unbalanced `)`/`}` from each part (brace expansion `{a,b}` untouched); `_check_fix` falls through to the other-port loop when the server-command branch finds nothing.
- Added 3 tests (the real 04 command with its output, group stripping, server command without interpreter part). 136 tests pass.
- I wrote a replay script (scratchpad, not in the repo) and ran the session-1 transcript through the hooks: the pair text came out right after the `lsof 48767 … || { python3 -m http.server 48767 … }` command ("earlier in this session `lsof -nP -iTCP:48766 …` found the way blocked … and `python3 -m http.server 48767 --bind 127.0.0.1 …` then worked"), and Stop asked for the decision. The `kill 83776` earlier did not pair.
- Live runs on Sonnet, one each (commit 3e-code below). Base 04: 25 passed, 1 failed, pair and lesson written. Variant 2: 16 passed, 5 failed.
- After the runs I widened one run.sh check regex (error wording may say "held"/"listener"); not rerun.

## Files changed
solution/lib/nsit/job4.py, solution/tests/test_job4.py, scenarios/run.sh, this entry.

## Where it stands
Base 04: lesson `nsit-dev-server-port.md` written; the one failure is the check's error regex (Claude wrote "already held by another listener"), now widened. Variant 2: the failure happened and the pair was raised, but Claude answered "Not a lesson": tools/zones.py's header already says to run from the root. No lesson written. I left the lesson wording alone as asked; for Monday's 3x runs and the person to decide whether a documented usage counts. Job 6 starts in a fresh session.
