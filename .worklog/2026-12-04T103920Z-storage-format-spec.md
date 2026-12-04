# Storage format spec, 06 checks on the event log, push

**Their words:**
Yes, switch 06's end-to-end checks to the event log too: the plugin will log reminders and denies there.

Next: before any code, write the storage format spec as `docs/FORMAT.md`. It's the contract every hook and test will follow, and the final-round judge model reads these files to check each entry says why, where it came from, and where it applies. Start from the "Expected rule file shape" in scenarios/README.md and make it complete. Cover:

[pasted: 7-point outline of the spec, about 20 lines: rule file fields (paths, why, source, date, status, expires_when as machine-checkable conditions, ended/superseded_by, refs, on, enforce), fact-style body, 3 examples from 01/02/06; the CLAUDE.md pointer line; state.json shape; log.jsonl events; lifecycle and who proposes; secrets and redaction; limits and dedupe key.]

Keep it tight: tables and examples, no essays. Point out any field you think we don't need.
Then commit it together with the scenario 06 change, and push main.

**What I did:**
I wrote docs/FORMAT.md: the files and who writes them, rule fields table, expires_when conditions, body style, 3 examples, the pointer line, state.json and log.jsonl shapes, lifecycle, secrets, limits, and a "fields we may not need" section.
I switched 06's end-to-end checks from transcript greps to jq on .claude/nsit/log.jsonl (reminded in session 2, denied in session 3).
To keep scenarios consistent with the spec I also changed: 01/04 source checks (source is now a nested mapping), 02/07 "ended" checks (the file must stay, no "removed" option), and scenarios/README.md now points to docs/FORMAT.md instead of its own shape block.
I scanned docs/ and scenarios/ for secret patterns and private details (none). No helper agents. Committed and pushed main to origin.

**Files changed:**
docs/FORMAT.md (new), scenarios/01-remember-why.md, scenarios/02-rule-ends.md, scenarios/04-learn-from-failure.md, scenarios/06-block-repeat.md, scenarios/07-long-run.md, scenarios/README.md

**Where it stands:**
Done and pushed. Open: the spec assumes Claude Code loads rule files by paths whatever their status, so ended rules get their paths moved to was_paths; this needs checking in the first hook spike.
