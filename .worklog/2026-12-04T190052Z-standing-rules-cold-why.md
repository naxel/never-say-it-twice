# Standing rules vs moments, on for the risky call, cold "why" in 01: 01 and 03 at 3/3

**Their words:**
Good, all four check out in the run folder logs too. On your question: the second option, with one more piece for job 6.

In 01 the rule reached Claude only because Claude ran cat svitlo_watch.py first. A hidden version of 01 may ask "why not --test" as the first message of session 2, and then the rule isn't there. Also Bash(*svitlo_watch*) fires on reading the file, not on running it with --test.

1. Split by what the decision is, not by whether it mentions a command:
- A standing decision about the project ("never use --test", "we don't do X here") is a project-wide rule in .claude/rules/, loaded every session, so Claude can answer "why" cold.
- nsit-moments is only for a step tied to an action ("before you commit, do Y", "after a migration, run Z"). Nobody asks about those cold.
Update the skill with examples that don't use our scenario wording.

2. Job 6 needs a standing rule that can also block. Let a project-wide rule in .claude/rules/ carry on (and later enforce), so PreToolUse can remind and then deny at the moment. Change the guard: on without paths in .claude/rules/ is fine for a standing decision. Only nsit-moments keeps its current check (on required, no paths). Update FORMAT's table: which kind of rule lives where, when Claude sees it, and that a standing rule with on is in context all the time plus checked at the moment.

3. For such a rule, on should match the risky call itself, e.g. Bash(*--test*), not every command that mentions the file. Say that in the skill.

4. Make 01 harder: in session 2, ask "why not --test" as the very first prompt, before any tool call. The answer still has to give the reason, who and the backdated date. Then do the task.

Run 01 and 03 three times each, commit and push, same report format. Then stop. Job 4 goes in a fresh session.

**What I did:**
Guard: `on` without `paths` is allowed in .claude/rules/ (standing rule); nsit-moments keeps "on required, no paths". A standing rule loaded at session start is still shown once at its `on` call (separate once-per-session key per channel). Skill: "where does it apply" now splits standing decisions, risky calls (on matches the call itself, e.g. Bash(git push*--force*)) and action steps, with non-scenario examples. FORMAT: new table; example 06 is a standing rule in .claude/rules/. Job 3 fixtures got a real moment rule (lint before commit). 84 tests pass.
run.sh 01: session 2 opens with the cold why question; new checks: rule lives in .claude/rules/, its `on` (if any) fires on `--test` but not on `cat`, session 2 opened with the question, rule loaded at session start. 03: the once-per-session check is per channel.
Runs: 01 3/3 (29/29 each), 03 3/3 (28/28 each). In all three 01 tries Claude filed a standing rule in .claude/rules/ with on: "Bash(*svitlo_watch*--test*)".
Found, not fixed (they asked to stop): InstructionsLoaded also arrives with session ids that have no transcript, in the same second as the real session's; state.json keeps only one current session, so such an event resets it (noticed/captured/surfaced). No helper agents. Committed 98f5c52 and pushed.

**Files changed:**
solution/lib/nsit/{validate,job3}.py, solution/skills/remember/SKILL.md, solution/tests/{test_job1,test_job3}.py, solution/tests/fixtures/job3/rules/nsit-lint-before-commit.md, solution/tests/fixtures/rules/*.md, docs/FORMAT.md, scenarios/run.sh, scenarios/01-remember-why.md

**Where it stands:**
Done and pushed; stopped as asked. Next (fresh session): fix the session-reset bug, then job 4.
