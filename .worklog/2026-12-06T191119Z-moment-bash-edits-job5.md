# Moment rules on Bash edits, then job 5 (clean instructions)

## Their words
Two things: a gap in moment rules, then job 5.

Step 0, moment rules miss Bash edits. In the 02 run, the zone rule has on: "Edit(levels/*/level.json)", and Claude edited level.json with a python3 heredoc. I replayed job3.on_pre_tool offline, each in a fresh session: Write and Edit fire it, but `python3 - <<'E' ... p='levels/kitchen/level.json' ... open(p,'w')` and `sed -i '' ... levels/kitchen/level.json` don't. It only worked in that run because the stale note made Claude cat the rule files. Make an Edit/Write moment also fire on a Bash command that names a file matching its glob, the same way job 3 already does for path rules. Once per session as now. Unit tests for the heredoc and sed -i cases. Also log the stale event once per session per rule, not on every prompt (it was 4 times in one run).

Job 5, clean instructions without duplicates. Scenario 05 is the acceptance test, FORMAT.md has status superseded and superseded_by.
1. Before writing a rule, the skill looks for an existing one that covers the same thing (same scope and overlapping words, or the same enforce/on target). If found, it updates that rule and says so, instead of adding a second one. If the new decision replaces the old one, the old moves to the archive with status superseded and superseded_by.
2. Make the search cheap and factual: a helper or the hook lists candidate rules with their scope and first line, so Claude decides with facts and doesn't have to read every file.
3. CLAUDE.md keeps exactly one pointer line from the plugin, never more, and the plugin never copies rule text into it.
4. A rule that contradicts another active rule gets flagged to Claude at write time, with both rules named.

Unit tests for: update instead of duplicate, supersede to archive, one pointer line, contradiction flag. Then run 05 once on Sonnet. Commit, push, work log, stop.

Report: commits, test count, what the replay prints now for the heredoc case, 05 result in one line.

## What I did
- Step 0: job3 has a new `command_files` that finds file paths anywhere in a Bash command's text (heredoc bodies, `p='…'` assignments, sed arguments, following `cd`). An Edit/Write/MultiEdit moment now fires on a Bash command naming a file that matches its glob, once per session; path rules use the same extraction. Replay of the real 02 heredoc against the real zone rule now prints the rule ("a project rule applies to this step: - nsit-zone-overlay-check: After any zone in a level.json is moved, run `python3 tools/draw_zones.py …`"). The stale event is logged once per session per rule (marker in the session's `surfaced`). 4 tests (heredoc, sed -i, cd + sed, once per session, other files untouched, stale once).
- Job 5: new `lib/nsit/job5.py`. Before a rule file is written (PreToolUse), and with a noticed decision, it lists candidate instructions with id, scope and first line (same `on`/enforce target or `paths`, or two distinctive words; the "(who said this on…)" tail is ignored) plus CLAUDE.md lines that share words; a candidate with a different number/`all`, or the opposite polarity, is marked "may CONTRADICT", only at write time. CLAUDE.md edits are denied if they would hold the pointer line twice or copy a rule's body. The remember skill: same decision again means edit that file and say so, a replacement means supersede to the archive (`status: superseded`, `superseded_by`, `ended`), CLAUDE.md lines edited in place. `_proposed_content` moved to `rules.proposed_content`. FORMAT.md describes it. 12 new tests in test_job5.py with JSON fixtures. 185 tests pass.
- I added `run_05` to run.sh and ran 05 once on Sonnet: 18 passed, 0 failed.

## Files changed
solution/lib/nsit/job3.py, job2.py, job5.py (new), job1.py, rules.py, hooks/pre_tool_use.py, skills/remember/SKILL.md, docs/FORMAT.md, tests (test_job2.py, test_job1.py, test_job5.py, fixtures/job2, fixtures/job5), scenarios/run.sh, this entry.

## Where it stands
Done and pushed. 05 is green on one run; its unseen variants (svitlo-watch `FAIL_ALERT_AFTER` line replaced, and the same decision restated in other words across two sessions) and 3x runs of everything are left for Monday.
