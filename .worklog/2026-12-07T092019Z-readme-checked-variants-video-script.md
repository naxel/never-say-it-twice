# README checked against the code, variants 01/02/03, video script

## Their words

> Review of 0707eb2, 1753d42 and 8358b41. All good: the stale rule fired live and was fixed after the yes, the one-command install works in a clean profile, 199 tests pass, ./check has no FAIL. No rerun of 07 needed.
>
> The code is done ahead of plan. Freeze is tomorrow at 16:00 Kyiv. Today:
>
> 1. README against the code. Check every factual claim in README.md against the code and fix whichever side is wrong: the limits (8 sessions, 20 failures, 7 days, rotation at 1000 lines, 20 lines per rule, 400 characters per body), the redaction list, "nothing written outside the project", "the only subprocess is git", the block threshold rules, the event names, and the test command, run exactly as written. Report a short list: claim, where in the code, true or fixed.
>
> 2. Work log wording. ./check now WARNs on your 08:51 entry because "[removed]" looks like an email and "[removed]" looks like a personal path. Don't edit old entries. In new ones, write "over SSH to GitHub" and "the shared run folder" instead.
>
> 2b. Unseen variants for 01, 02 and 03. Write runners for variant 1 of each, as described in each scenario's "Unseen variants" section, and run each once in the background. Report checks passed and the cause of each failure. Fix the plugin only for plugin causes.
>
> 3. A video script, not a recording. Max 3 minutes, on my own project (the find-game sandbox), screen only, no voice-over required. Show: a decision with its reason is caught, the rule file it wrote, a new session answering "why" from it, a rule showing up only at its folder or command, a failure turned into a lesson, a stale rule after a rename, and a block after two violations. For each beat, give the exact prompt I type, what should appear on screen, the file to open, and the seconds. Add a setup script that puts the sandbox into the starting state, so I can do several takes. Put it in scenarios/video.md and scenarios/video-setup.sh. Dry-run the setup script only, without a model.
>
> Commit, push, update the work log.

## What I did

- **README check (1).** I read the code for each claim and ran the test command as written from the repo root. Result in the report table in my reply. Two things were wrong: the validator refused an `enforce` rule without `threshold` although the README and the skill say it defaults to 2 (I fixed the validator, added a test), and the README said rule text is redacted, but a rule file is written by Claude, not a hook, so it is refused if it holds a secret (I fixed the README). I also added the redaction forms the README did not list (passwords in URLs, Authorization and Bearer values) and all the event names. I fixed a doubled full stop in the deny message.
- **Work log wording (2).** Done in this entry: I used the wording you gave and did not open or change any earlier entry. A slip of mine: one command of mine also tried to read an old entry; the harness stopped it and I did not retry it.
- **Variants (2b).** I wrote `run_01_v1`, `run_02_v1`, `run_03_v1` in `scenarios/run.sh` (`NSIT_VARIANT=1`) and started the three in the background, one run each. 01: 24 passed, 0 failed. 02: 16 passed, 0 failed. 03: first run 13 passed, 4 failed; the cause was my runner (it wanted the literal `tools/` in `paths:`, the plugin had written `**/*.sh`, which is also correct), so I fixed the runner, not the plugin, and ran 03 once more: 17 passed, 0 failed.
- **Video (3).** I wrote `scenarios/video.md` and `scenarios/video-setup.sh` (modes: a full take, a start-of-beat-N reset, `seed6`, `stop`; it also writes a `show` helper for the side pane). I dry-ran the setup script with no model: beats 1, 2, 4, 5 and 6, `seed6` and `stop`; every planted rule passed the plugin's own validator, and the stale-rule notice and the third-commit deny fired from the planted files when I piped hook input into the hook scripts. I did not run Claude on any of the video prompts. I removed the video folder afterwards.
- `./check`: no FAIL; one WARN, on three old entries I was told not to edit. 200 tests pass on Python 3.9.6 and 3.15.

## Files changed

README.md, docs/FORMAT.md, scenarios/README.md, scenarios/run.sh, scenarios/video.md, scenarios/video-setup.sh, solution/lib/nsit/validate.py, solution/lib/nsit/job6.py, solution/tests/test_job1.py, and this entry.

## Where it stands

Done, to be committed and pushed after this entry. Open for you: the video prompts are untested against a model (beat 1 and 2 depend on the deploy rule coming out without `paths:`; video.md says what to do if it does not), and `./check` still WARNs on old entries.
