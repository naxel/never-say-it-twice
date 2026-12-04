# Acceptance scenarios for the six jobs

**Their words:**
[pasted: brief asking for acceptance scenarios before any plugin code, about 35 lines. It asks for scenarios/ with 01–06 (one per job), 07 long run and a README table; grounded in two sandbox projects (find-game, svitlo-watch), read-only, no personal details since the repo is public; fixed design decisions (.claude/rules/nsit-<slug>.md with paths/why/source/date/expires_when/status, state in gitignored .claude/nsit/state.json, no model or network calls of its own, run via ./try-plugin); ten sections per file incl. unseen variants, secret trap with a generated fake secret, video moment; no plugin code, no commits; list files and name the weakest scenario.]

**What I did:**
I read README.md (six jobs, scoring, rules), ./check's secret patterns and try-plugin, and both sandbox projects (CLAUDE.md, README, deploy.sh, tools/, svitlo_watch.py). I did not open svitlo-watch's config.json (there is none locally).
I tested the reset commands in throwaway clones in my scratchpad: neutral CLAUDE.md/README, deploy.sh redirected to a local folder, fake config.json. The sandboxes themselves were not changed.
I wrote 8 files in scenarios/, then fixed my own mistakes: a level item that doesn't exist (bus → minibus), a macOS-incompatible grep, a count that printed twice, and section labels in 06.
I scanned scenarios/ with check's secret patterns (no hits) and for IPs/usernames/bot handles (none). No helper agents. No commits.

**Files changed:**
scenarios/README.md, scenarios/01-remember-why.md, scenarios/02-rule-ends.md, scenarios/03-right-place.md, scenarios/04-learn-from-failure.md, scenarios/05-clean-instructions.md, scenarios/06-block-repeat.md, scenarios/07-long-run.md

**Where it stands:**
Waiting for them: the scenarios are written for review. None has been run against a plugin yet (no plugin exists).
