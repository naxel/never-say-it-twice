# Deterministic test layer for 03 and 06, plugin-data secret check, commit

**Their words:**
Two changes, then commit:

[pasted: change 1, about 1 paragraph. Keep 03 and 06 as end-to-end scenarios but add a deterministic layer: plugin tests/ with JSON fixtures piped into each hook script via python3 -m unittest. 06 gets a "Deterministic check" section with PreToolUse git commit cases (trailer at violation count 0/1/2 → reminder/reminder/deny with rule id and source; no trailer → allow; other project → allow). 03 gets the same for which rule surfaces where, and its "did the rule appear" checks read .claude/nsit/log.jsonl (time, rule id, trigger, file or command) instead of transcripts, with InstructionsLoaded load_reason: path_glob_match as a second signal.]

2. Extend the README secret check to also grep `~/.claude/plugins/data/` for the secret and its fragment.

Then commit scenarios/ and .worklog/ together with a short message. Don't push yet.

**What I did:**
In 03 I replaced the transcript grep with jq checks on .claude/nsit/log.jsonl (per-session offsets L2/L3), described the log line shape and the InstructionsLoaded path_glob_match signal, and added a "7a. Deterministic check" fixture table (9 cases). I changed its video line to use tail -f on the log.
In 06 I added a "7a. Deterministic check" table: trailer commit at count 0/1/2, the heredoc form, no trailer, amend, another project, a non-commit git command, plus how the count should change.
In scenarios/README.md I added the plugin data dir to the secret check and short notes on the two test layers and the event log.
I tested one jq check against a sample log. No helper agents. I committed scenarios/ and .worklog/ on main; not pushed.

**Files changed:**
scenarios/03-right-place.md, scenarios/06-block-repeat.md, scenarios/README.md

**Where it stands:**
Done and committed locally, not pushed (as asked). The fixtures themselves don't exist yet; they come with the plugin.
