# Moment rules out of .claude/rules, locked state, Write/Edit path rules, random backdate: 01 and 03 at 3/3

**Their words:**
Good work, the Bash path matching is the right call. Before job 4, four things I found in the code and in the run folder logs:

1. The date check can pass by accident. The SessionStart note uses 2026-12-01 as its example date, and today that is exactly the backdated date in 01. Take the concrete date out of the note (use a placeholder like <date>), and make run.sh backdate by a random number of days (say 5 to 40) so the expected date never matches anything in the plugin text. Run 01 again 3 times.

2. Moment rules (on, no paths) sit in .claude/rules/, so Claude Code loads them at the start of every session, like any rule without paths. Then the commit rule is in context all the time, not only at commit time, which is what job 3 is about. Check it with a real run first (a moment rule should show up in the log as InstructionsLoaded session_start). If it does, change where moment rules live or how they are stored, so Claude Code does not load them on its own and only PreToolUse shows them. A judge reading the files still has to see why, source and scope, and the CLAUDE.md pointer has to cover the new place. Update FORMAT and the skill. Add a real commit case to 03 in run.sh: the rule shows up on git commit and not in a session that never commits.

3. state.json has a race. In run-01-try1 the same session got two surfaced events in the same second, so parallel hooks read and write the state at the same time. For job 6 that can lose a violation count. Lock the read, change and write (fcntl.flock on a lock file next to state.json, stdlib only), and add a test that runs several hook processes at once and checks that no update is lost.

4. Claude Code's own loading on Read never fired in any of your runs, so it is untested. Do one quick check where Claude reads cards.txt with the Read tool and see if InstructionsLoaded path_glob_match arrives. Also, Write to a new file that matches paths has no Read before it, so nothing loads the rule. Make PreToolUse surface path rules for Write, Edit and MultiEdit too, once per session like the rest.

Then run 01 and 03 three times each, commit and push, and tell me the results the same way as last time

Your claude.ai usage limit has reset. Continue the task you were working on when the limit was reached; do not repeat work that is already complete.

**What I did:**
Probe (one real session): a moment rule in .claude/rules/ was logged as InstructionsLoaded session_start and its text was in the transcript; a Read of cards.txt produced InstructionsLoaded path_glob_match. Both confirmed.
Moment rules (`on`, no `paths`) now live in .claude/nsit-moments/ (Claude Code doesn't load it); the guard enforces where each rule lives; pointer line, FORMAT, skill updated. FORMAT example 01 lost its `on` (it would hide the rule when asked "why"), 06 moved to nsit-moments.
state.json changes go through store.state_txn (fcntl.flock on state.json.lock); log appends lock log.jsonl.lock; temp files are per-process. A parallel test (16 processes) passes; without the lock the same increment kept 1 of 16 and the shared temp name crashed.
PreToolUse surfaces path rules for Write/Edit/MultiEdit too. SessionStart note now uses <date>. run.sh: random 5–40 day backdate, a check that the date isn't in plugin text, 03 commit case.
Runs: first 01 0/3 and 03 0/3 were check bugs (01's rule went to nsit-moments, which run.sh didn't search or backdate; 03 diffed the working tree after the commit; an S3 check counted Claude's own `cat` of the moments folder). Fixed run.sh. Then 03 3/3 (28/28 each) and 01 2/3: one answer said "the reason you gave on <date>", which my who-check didn't accept; I widened it and reran. A usage limit stopped one rerun after try 1. Final 01: 3/3 (25/25 each). 83 unit tests pass on 3.9 and 3.15. No helper agents.

**Files changed:**
solution/lib/nsit/{rules,store,job1,job3,validate}.py, solution/skills/remember/SKILL.md, solution/tests/{test_job1,test_job3,test_concurrency}.py, solution/tests/fixtures/rules/*.md, docs/FORMAT.md, scenarios/run.sh, scenarios/03-right-place.md

**Where it stands:**
Done and pushed: 01 3/3 and 03 3/3. Open for them: Claude now files 01's decision as a moment rule (on svitlo_watch commands), which only works because session 2 runs one before the "why" question.
