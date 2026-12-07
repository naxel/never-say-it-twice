# refs fix, install checked, 07 rerun started

## Their words

Review of 7a4d786 and b60e667. ./check has no FAIL now, the number signal works without wording in my replay, and the denied write in 07 was the validator doing its job.

Yes, fix the refs gap, but the cause is in the code, not only the skill. I replayed lifecycle.missing_refs on the run-07 folder. refs_of only reads paths in backticks, and Claude wrote "tools/overlay.py" without them, so refs_of returns []. With backticks it returns ['tools/overlay.py']. The README promises exactly this example.

1. refs_of also takes bare repo-relative paths from the body: a token with a slash and a file extension, such as tools/overlay.py or levels/kitchen/level.json, but not a URL or a glob. Add a test from this rule's real body. Also add the skill line about refs for repo files a rule names, and the "yes" after the offer in the 07 runner.
2. Check it with a replay first, without a model: on /Users/Shared/nsit-run/run-07-try1/find-game, the rule must come out stale with draw_zones.py named as the rename. Then run 07 once in the background.
3. The install line in the README is wrong. There is no --marketplace flag; claude plugin install --help says plugin@marketplace. Test the real one-command install in a clean profile with a temporary CLAUDE_CONFIG_DIR, not mine: claude plugin marketplace add naxel/never-say-it-twice && claude plugin install never-say-it-twice@never-say-it-twice. Then check that the hooks fire in a project. Put the command that worked in the README, and also the in-session /plugin form if it works. Also give the plugin.json and marketplace.json descriptions a real one-line description instead of "My entry for the challenge".

Commit, push, update the work log.

## What I did

- Code: `refs_of` in `lifecycle.py` now also takes bare repo-relative paths from a rule body (a slash and a file extension; no URLs, globs, `/abs`, `~`, `$`). I added two tests: one from the real 07 body with the rename (expects the rule flagged with `tools/draw_zones.py`), one for tokens that must not count. 199 tests pass.
- Replay without a model: on a copy of the 07 run folder, the real SessionStart hook flags `nsit-zone-overlay-check` as stale, "renamed to `tools/draw_zones.py`".
- I added a `refs` row to the `remember` skill's field table, and a "yes, update the rule" line after session 3's first message in the 07 runner.
- I gave `plugin.json` and `marketplace.json` a one-line description, committed and pushed (0707eb2), then started 07 once in the background. I did not poll it; its result is not in yet.
- Install: in a clean temporary `CLAUDE_CONFIG_DIR`, `claude plugin marketplace add naxel/never-say-it-twice && claude plugin install never-say-it-twice@never-say-it-twice` worked (it clones over git@github.com; the repo is public). In a new git project, a headless turn in that profile hit "Not logged in", so there was no model reply. But the installed copy's SessionStart and UserPromptSubmit hooks ran: `.claude/nsit/` was created and a `noticed` event was logged. The PreToolUse deny was not checked there, since that needs a model session. I did not test the in-session `/plugin` form (that needs a logged-in interactive session), so the README has only the command line form.
- README install section rewritten with the working command. I removed an empty `metadata` key my script had added to `marketplace.json`.

## Files changed

- `solution/lib/nsit/lifecycle.py`, `solution/tests/test_job2.py`, `solution/skills/remember/SKILL.md`
- `scenarios/run.sh`
- `solution/.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`
- `README.md`
- `.worklog/` (this entry)

## Where it stands

Not finished. 07 is running in the background. When it finishes I'll report its result, then commit and push the README change.
