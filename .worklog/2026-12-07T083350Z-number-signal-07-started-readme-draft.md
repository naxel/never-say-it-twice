# Number change signal, scenario 07 started, README draft

## Their words

Review of the final pass (f867b17). 197 tests pass, nothing is left running, and the fake secret is in no saved file in any run. Agreed on 04 and 06 base: leave those checks as they are, and say in the work log that Claude avoided the failure or never broke the rule, with 06 v1 covering the block

The detector has 0 false positives on 20 prompts I replayed, 10 of them new to your set. But it only catches a changed value through the phrases in _CHANGE. With the 05 baseline CLAUDE.md these are silent:
- "make rounds 15 items, 10 is too short now"
- "rounds should be 15 items, 10 is too short"
- "set the round to 15 items"
The graders run unseen variants, so they will phrase it differently. Add a change signal that doesn't depend on wording: the prompt states a number, and the line it touches holds a different number or "all". "just for this test", "this time" and "for now" turn it off. Add the three prompts as positives and "make the round 5 items just for this test" as a negative, then run the regression set. No live run for this change.

Then scenario 07, the long run, which is closest to the graders' longer project. Write its runner and run it once on Sonnet. Report the rule files at the end, the event counts from log.jsonl, the CLAUDE.md growth, and the checks.

Quota: yesterday's 3x pass took more than half of a 5-hour window. From now on, run only the scenarios a change touches, once. Run them in the background and wait for one notification at the end, with no Monitor that fires on every line.

After 07, start a README draft in place of the brief. Cover what the plugin does, the one-command install, what it writes and where (every file and folder), the rule format, why the block threshold is 2, and the line "no model calls, no network". Don't do the video yet. Commit, push, update the work log.

## What I did

- I added a wording-free change signal in `decisions.py` and `job1.py`. A prompt that states a number (an id like "round 2" doesn't count) now counts as a changed decision when it shares two topic words with an instruction line holding a different number or "all". Bug words ("crashes", "broken", "doesn't") and one-off markers ("just for this test", "this time", "for now") turn it off. The one-off markers also turn off the old phrase path, so "this time use 3 items per round" is silent.
- I added the three prompts as positives and "make the round 5 items just for this test" as a negative in the regression set. The suite passes (197 tests). I also ran a few extra prompts by hand: "round 2 of the kitchen level is broken" and "the round of 20 items crashes" are silent, "level 2 has 19 items in a round" still fires (a known edge case). No live run for this change, as asked.
- I wrote the 07 runner (`run_07` in `scenarios/run.sh`), following the four sessions and checks in `07-long-run.md`. It prints the rule files, the event counts from `log.jsonl` and the CLAUDE.md growth at the end. Port 8766 is already held by a process of yours (PID 57325), so the runner uses it as the busy port and leaves it alone.
- I committed the detector and runner (7a4d786) and started 07 once on Sonnet in the background. I'm waiting for its single notification; I did not poll it.
- While it runs I replaced the brief in `README.md` with a draft: what it does per job, the install command, every file and folder it writes, the rule format, why the threshold is 2, and the "no model calls, no network" line. I checked the claim against the imports (stdlib only; the only subprocess is `git`).
- I have not pushed yet, and have not run `./check`. No video.
- About 04 and 06 as you agreed: the checks stay as they are. In the final report I'll say that Claude avoided the failure in 04 and never broke the rule in 06, with 06 v1 covering the block.

## Files changed

- `solution/lib/nsit/decisions.py`
- `solution/lib/nsit/job1.py`
- `solution/tests/test_detector_regression.py`
- `scenarios/run.sh`
- `README.md`
- `.worklog/` (this entry)

## Where it stands

Not finished. Scenario 07 is running in the background; its result, the final report, the README check, the commit with the README and the push come after it finishes.
