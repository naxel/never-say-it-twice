# Wording change made, re-measure started

## Their words

> Verified: guard, README and the 211 tests are in, ./check 0 FAIL. The Haiku causes you found are real, and two of them come from our own hook wording, so yes to one text-only change, then a re-measure, then the code stays frozen.
>
> 1. Wording, in the hook messages and the remember skill, no logic changes:
>    a. Replace "propose the rule" style wording with: write the rule file now with the Write tool (Edit for an existing one); the permission prompt for that edit is how the person accepts it, so do not ask in chat first. Same for ending, updating and stale fixes.
>    b. Replace "A one-off request is not a decision" with wording that keeps temporary decisions: something that holds "for now" or "until X" is a rule with expires_when; only a request that is fully done in this turn is a one-off.
>    c. Skill: never keep PIDs, timestamps, temporary paths or other values that are only true right now; keep the stable fact (which port, which command works).
>    Update any unit tests that assert the old wording.
>
> 2. Re-measure: 02, 04, 06 and 07 three times each on Haiku, NSIT_VARIANT=1 of 06 once on Haiku, and 01, 02, 04 and 06 once each on Sonnet to make sure Sonnet did not get worse. Same table as last time, cause of every FAIL, cost.
>
> 3. The video: beat 4 relied on Claude asking "keep this?". Run the dress rehearsal for the beats this wording can change (scenarios/video-rehearse.sh, Sonnet) and update scenarios/video.md if what the person types or accepts is now different.
>
> 4. Unit tests on 3.9 and the newest python3, ./check 0 FAIL, small commits, push. After this, no more code changes unless I say so; the freeze is tomorrow 16:00 Kyiv.

## What I did

- I changed the wording in the hook messages (job1, job2, job4 and the Bash guard's deny text) and in the remember skill, with no logic changes. I kept "ask once" for the case where it is unclear whether a confirmed-by-person condition is met.
- No unit test asserted the old wording. 211 tests passed on 3.9.6 and 3.15.0.
- I made two commits (not pushed yet).
- I started the scenario runs in three background groups. No helper agents.

## Files changed

- solution/lib/nsit/job1.py, job2.py, job4.py, guard.py
- solution/skills/remember/SKILL.md

## Where it stands

Not finished: scenario runs are going; then the table and cost, the video rehearsal, video.md, ./check and push.
