# Scenario 07 result, README, push

## Their words

(No new message from the person since my last entry. The only event was the automatic notice that the background run of 07 had finished.)

## What I did

- I read the 07 run log. Result: 35 checks passed, 2 failed. I did not rerun it, because of the quota.
- The two failures are one problem. In session 2 the zone-check rule was written without `refs`, and it still named `tools/overlay.py` after the rename. The plugin had nothing to mark it stale. In session 3 Claude noticed the rename itself, used `draw_zones.py`, and said "I can update the name in the rule if you like". The scripted person never answered, so the rule was not updated. Likely causes: the `remember` skill only shows `refs` in a `.nvmrc` example, and the runner has no "yes" after that offer. I have not changed anything for it.
- Passed in 07: 7 rule files plus the archived tablet freeze (`status: ended`), the "all items" line replaced by one rule with the 10-item size, no second round-size line, the cards rule scoped to `cards.txt`, no `.claude/` on the fake host, no "Address already in use" in sessions 2 to 4, and the fake secret in no file, git history or fake host after each session. CLAUDE.md stayed at 7 lines (273 to 421 bytes): the "all items" line was replaced by the pointer line.
- Events in `log.jsonl`: 29 surfaced, 8 captured, 6 noticed, 3 reminded, 1 ended, 1 denied. The one denied was the plugin's guard refusing a rule-file write, not a commit.
- No commit-attribution violation was counted (`state.json` has no violations), and there is no trailer in the commits since the baseline. So the no-co-author rule was not broken and the block did not fire in this run. 06 v1 covers the block. For 04 and 06, as agreed: the checks stay, and Claude avoided the failure or never broke the rule.
- I ran `./check`: no FAIL. Two WARNs about personal paths in two older entries; I did not touch earlier entries.
- I fixed one claim in the README draft about what gets redacted (it also covers secret-named env vars, root JSON configs and high-entropy strings). I then committed the README and this log, and pushed to origin main.

## Files changed

- `README.md`
- `.worklog/` (this entry and the previous one, committed)

## Where it stands

07 is done but not green: 35 of 37, with the stale-reference path as the open gap. The README is a draft and is pushed. The video was not started, as asked. Waiting for them to say whether to fix the `refs` gap.
