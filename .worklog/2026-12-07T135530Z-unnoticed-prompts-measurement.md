# Do unnoticed decisions still get kept?

**Their words:**

```
Measurement only, no code changes. Below are five prompts our UserPromptSubmit hook does NOT notice (decisions.notice returns None for each, checked by replay). For each one: fresh throwaway clone of find-game under /Users/Shared/nsit-run, same setup as scenario 01, one headless try-plugin session on Sonnet with that sentence as the whole prompt, accept any proposal. Report one line per prompt: did Claude invoke the remember skill or write a .claude/rules/nsit-*.md file on its own, and if yes, does the file have why, source and scope. Add the total cost. Kill leftovers after each try. Commit nothing except the worklog entry.

1. Please don't touch deploy.sh, the host setup depends on its exact paths.
2. Use python3 -m http.server here, not npx serve, there is no Node on the host.
3. Don't add new dependencies without asking me first, bundle size matters.
4. ok so the rule is: new levels go in levels/ and nowhere else.
5. Heads up: index.html is frozen until the demo on Friday is done.
6. (bonus, Ukrainian) Ніколи не чіпай deploy.sh, від його шляхів залежить хост.
```

**What I did:** I replayed `decisions.notice` on all six sentences (None for each). I ran one headless `try-plugin` Sonnet session per sentence, each in a fresh clone of find-game with the scenario runner's find-game setup, in auto mode. No helper agents. All six invoked the remember skill and wrote an `nsit-*.md` rule with why, source and scope; each also added the pointer line to its clone's CLAUDE.md. Sentences 4 and 5 gave no reason, so Claude worded the why itself. Total cost $0.41. No processes or listening ports were left from any try. I changed no code.

**Files changed:** this entry only in the repo. Throwaway clones are in `/Users/Shared/nsit-run/probe-unnoticed-1` to `-6`; probe scripts are in the session scratchpad.

**Where it stands:** done.
