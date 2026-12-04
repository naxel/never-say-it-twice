# Review fixes (self-contained skill, reason in body, pointer backstop) and the narrow-allow probe

**Their words:**
Review:
1. Bug: the plugin ships only solution/, so `docs/FORMAT.md` doesn't exist where the plugin is installed. The remember skill and the guard's deny reason both point to it. Make the skill self-contained (everything Claude needs to write a valid rule is in SKILL.md) and make the deny reason list the problems without referring to any file. Code comments can keep the reference.
2. The guard must require the reason inside the parentheses: `(who, YYYY-MM-DD: reason)`. The judge checks "why".
3. The CLAUDE.md pointer line must be deterministic: if a rule was captured this session and CLAUDE.md lacks the pointer, the Stop backstop names that too (same once-only rule).
4. Headless runs: no bypassPermissions. Try a narrow allow in the throwaway clone only: `.claude/settings.local.json` with allow rules for Write/Edit/MultiEdit on `.claude/rules/**` and `.claude/nsit-archive/**` and Edit on `CLAUDE.md`, plus `--permission-mode acceptEdits`. Measure whether Claude Code's .claude/ protection still prompts. Report exactly what happened. If it still prompts, stop there: I'll run the scenarios by hand.
5. If the narrow allow works, run scenario 01 fully (both sessions, the negative and the secret checks) 3 times with --model sonnet and report each check per run.

Add tests for 1–3. Commit and push.

**What I did:**
I rewrote skills/remember/SKILL.md to be self-contained (frontmatter subset, every field, expires_when forms, body rule, pointer line), and I swapped its examples for neutral ones because the old description used our scenario examples. The deny reason now lists problems without naming any file.
The guard now requires the body to end with (who, YYYY-MM-DD: reason) with a non-empty reason and the source.when date. The Stop backstop also names a missing CLAUDE.md pointer when a rule was captured this session, once per session, together with any noticed decision.
I added 8 tests (skill has no outside references, has every field, its example passes the guard, has no scenario words; reason/date cases; pointer once; pointer in .claude/CLAUDE.md counts; decision and pointer together). 57 pass on Python 3.9 and 3.15. Committed as 1615462.
Probe: a fresh scenario 01 clone with the narrow settings.local.json and acceptEdits, session 1 messages 1–2. Claude Code warned that Write(...) and MultiEdit(...) rules are not matched by file checks (only Edit(path) rules are). The hook noticed the decision; Claude wrote a rule that passes the guard (no secret in it), but the write was refused as "a sensitive file". CLAUDE.md with the pointer line was written fine. The Stop hook reminded once. I stopped there as asked: steps 5 (three full runs) not done. No helper agents.

**Files changed:**
solution/skills/remember/SKILL.md, solution/lib/nsit/{validate,rules,job1}.py, solution/tests/test_job1.py, docs/FORMAT.md

**Where it stands:**
Code done and pushed. Scenarios: blocked on the .claude/ sensitive-file prompt; the person runs them by hand.
