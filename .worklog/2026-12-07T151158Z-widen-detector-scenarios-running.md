# Widen the detector before the freeze (scenarios still running)

**Their words:**

> Thanks, clear result: on Haiku the hook is the only path to a kept rule, so we widen the detector now, before the freeze tomorrow at 16:00. Keep the change small and measured both ways.
>
> 1. decisions.notice: catch these shapes, with or without a stated reason:
>    a. a prohibition on a named file or folder: "please don't touch deploy.sh", "never edit config/", "do not rename X" (verbs like touch, edit, change, modify, move, rename, delete; the object must look like a path or file name, so "don't worry" and "don't know why" stay out);
>    b. "<file> is frozen / off limits / read-only / locked";
>    c. "<things> go in <path> and nowhere else" or "only in <path>";
>    d. the same clauses after lead-ins like "btw", "heads up", "oh and", "also", "fyi", inside a longer task message;
>    e. a minimal Ukrainian set: ніколи, завжди, відтепер, не чіпай, нічого не міняй у, тільки/лише ... і ніде більше. Only the notice markers, leave job 5 topic matching alone.
>    A third-person bug report must stay out ("deploy.sh never runs", "it always crashes", "the server never starts").
>
> 2. Unit tests: every new positive above, plus at least 15 negatives of ordinary task messages, including the bug report shapes. Also replay the reviewer's sweep (I will give you the file) and report positives and negatives before and after.
>
> 3. remember skill: if the person gave no reason, write why as "not given" and end the body with "(the person said this on <date>, no reason given)". Never invent a reason and never attribute an inferred one to the person; an inferred reason may go in the reply as a question. When a rule has neither paths nor on, add scope: whole project to the frontmatter; keep the validator accepting rules without scope. Update docs/FORMAT.md to match.
>
> 4. Fix the scenario 01 check that looks for "whole chat" so it accepts the reason as Haiku worded it, without making it accept a wrong answer.
>
> 5. Re-measure: the four passing-decision prompts on Haiku again (sessions 1 and 2), then scenario 01 and 05 once each on Sonnet and once on Haiku. Report the same table as last time and the cost.
>
> 6. Unit tests on python 3.9 and the newest python3, ./check 0 FAIL, commit in small steps, push. Do not touch anything else.
>
> Reviewer's sweep file: [removed] (run with /usr/bin/python3 -I sweep.py <repo>/solution/lib). Copy its sentences into the tests, do not import from that path.

**What I did:**
- I widened `decisions.notice`, added shape tests with the reviewer's sentences copied in, and committed. Sweep: 7/20 before, 11/20 after; 0/12 false positives both times.
- I changed the remember skill, validator, `job5` tail stripping, FORMAT.md, one fixture and tests for `why: not given` and `scope: whole project`, and committed.
- I fixed the scenario 01 reason check and committed. 204 unit tests passed on Python 3.9.6 and 3.15.0.
- I re-ran the four Haiku probes, sessions 1 and 2. All four kept a rule.
- I started scenarios 01 and 05 on Sonnet and Haiku in the background.
- One of my first commands tried to open an earlier work-log entry; the permission check denied it and I did not read any entry. A stray `cat` of mine hung and left an empty `/tmp/ignore`.
- I read the previous session's scripts and its final report to reuse the harness and table.

**Files changed:** solution/lib/nsit/decisions.py, solution/lib/nsit/validate.py, solution/lib/nsit/job5.py, solution/skills/remember/SKILL.md, docs/FORMAT.md, solution/tests/test_detector_shapes.py, solution/tests/test_job1.py, solution/tests/fixtures/rules/nsit-dry-run-not-test.md, scenarios/run.sh

**Where it stands:** not finished. Waiting for the four scenario runs; then `./check`, the report and the push.
