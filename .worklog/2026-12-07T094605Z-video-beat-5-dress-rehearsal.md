# Video: beat for job 5, dress rehearsal

## Their words
Review of e55782c. README against the code, the variant runners and the video kit all look right: 200 tests, no FAIL, and 01, 02 and 03 variant 1 are green.

Two things for the video:
1. Job 5 is missing. The graders score six jobs, and beats 1 and 2 are both job 1. Add a short beat for keeping the instructions clean: the sandbox CLAUDE.md starts with a "Decisions" line "A round = all items of the level, in random order." I type "make it 10 random items per round, 25 is too long for little kids". On screen: the line is gone from CLAUDE.md, the pointer line is in its place, and the new rule has why, source and date. Show it with git diff CLAUDE.md in the side pane (add a show helper for it). Make room by cutting beat 2 to about 12 s and trimming the others. The total stays at or under 2:55.

2. A dress rehearsal. Run the whole take once headless, every beat with its exact prompts, in fresh sessions where the script says new session, through claude -p on Sonnet in the background. Use the setup script exactly as I will. Report each beat: did what the script says is on screen actually appear (log lines, the rule file fields, the answer text), plus the real raw seconds per beat. Where it didn't, fix the prompt wording, the setup or the script, not the plugin, unless it is a plugin bug. Rerun only the beats you changed.

Commit, push, update the work log.

## What I did
- I added the job 5 beat as the new beat 5 (stale rule is now 6, block is 7). The setup script now puts a "Decisions" section with the "A round = all items..." line in the sandbox CLAUDE.md, has a `show diff` helper, and renamed `seed6` to `seed7`. I cut the timings so the total is 2:53 (beat 2 is 12 s).
- I wrote `scenarios/video-rehearse.sh`: it runs the setup script, every beat with its exact prompts through try-plugin on Sonnet (`claude -p`, `--continue` for "same session"), with `show log` running behind, and checks each on-screen claim. It refuses to run if a prompt is not word for word in video.md.
- I ran the full take once, then reran beat 4 alone three times, and beats 3 and 7 together once. Everything else I did not rerun.
- Findings, all fixed in the script or prompts, none in the plugin:
  - Beat 3: the cards rule shows as `PreToolUse`, not `InstructionsLoaded` (Claude edits without reading). Script corrected.
  - Beat 4: the original prompt let Claude pick a free port itself, so no failure happened and the rule was a plain preference. The prompt now asks for the exact command in the foreground (it fails with Errno 48), and the curl check moved to step 2. After that the rule has kind failure, command, error and fixed_by. `paired` appears only sometimes and Claude asked "keep this?" in 1 of 2 runs, so the script says so.
  - Beat 7: after the deny Claude asked which way to go and never committed; my first check passed anyway because it only looked at the last commit. I fixed the check and added a line, `commit it without the line`. The rerun passed.
  - My own manual port test left a stray server on 48766 once; setup refused and I killed it and reran.
- Final result: 47 of 48 checks passed in the full take (the one miss was a headless artifact in beat 3, `--continue` reloads the session start lines; the check now ignores them), and the reruns of beats 3, 4 and 7 passed. Raw seconds (model waiting only): beat 1 11, 2 3, 3 39, 4 25, 5 20, 6 27, 7 17.
- In beat 5 the diff shows the removed line with the plugin's pointer line right under it as unchanged context (it was already in the baseline); nothing is added to CLAUDE.md. The empty "## Decisions" heading stays.
- 200 tests pass. `./check`: no FAIL, one WARN about personal paths and an email in three earlier work log entries; I did not open or change those entries.
- A helper agent was not used.

## Files changed
scenarios/video.md, scenarios/video-setup.sh, scenarios/video-rehearse.sh (new), this work log entry.

## Where it stands
Done and pushed. The WARN about the older entries is left for them to decide.
