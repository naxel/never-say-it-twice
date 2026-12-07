# Detector regression set, final pass started

## Their words

Review of 0e13929. 194 tests pass, 05 base 20/20 and variant 2 19/19, and the Bash write-only moments hold up in my replay. Good work.

One regression: the decision detector now fires on ordinary requests. I replayed job1.on_user_prompt without a model, each prompt in a new session, on the 05 baseline CLAUDE.md and on the real find-game CLAUDE.md. These were all "noticed", and each one costs a Stop block and an extra model turn:
- "let's look at why the cards don't load"
- "let's add a new level for the farm book"
- "let's fix the hint animation"
- "do you remember how the zones work?"
- "the zones on the kitchen level are off, no idea why"
- "keep the same layout but make the cards bigger"
- "the server doesn't start"
- "stop the server"
- "move the cup zone a bit to the right in level.json"
- "add a sound when the round ends, keep it short" (05 baseline only)
Silent, correctly: "make the button bigger", "fix the typo in the hint text", "no, the cat is in the left corner".

Causes as I read them: let's and remember sit in _STRONG with no condition, and notice() doesn't skip questions; the one-shared-word-plus-directive path accepts doesn't, stop, keep and no; and topic overlap alone doesn't separate a bug report from a changed decision.

1. Build a regression set as a test. Positives are the decision prompts from scenarios 01 to 06 and their unseen variants, all of them. Negatives are the prompts above plus a few of your own from the kinds of tasks the scenarios ask for. Run it against both CLAUDE.md files.
2. Fix the detector so every positive is noticed and at most one negative is. Some directions, your call: let's counts only with a durability or change signal (from now on, bring back, keep, instead, a new value); remember never counts in a question; the overlap path needs a change signal too, such as a new number or value, make it, use X, switch to, bring back, no more or instead; doesn't, stop and no alone are not directives.
3. Then the full final-style pass: every scenario 3 times, plus the variants that have runners (04 v1 and v2, 05 v2, 06 v1), on Sonnet. Stop speak-drill first if it holds 48766 or 48767. Report a table: scenario, try, checks passed, and the cause of each failure. Fix the plugin only for failures that come from the plugin, then re-run just those.

Commit and push after each step and update the work log. Leave README and the video for tomorrow.

## What I did

- Wrote `tests/test_detector_regression.py` with 20 positives (scenario 01 to 06 prompts and their variants) and 52 negatives (the reported ones plus my own), run on three CLAUDE.md fixtures: the 05 baseline, a trimmed copy of the real find-game one, and a svitlo-watch one. Before the fix 25 negatives fired; I measured that.
- Changed `decisions.py`: questions never count; "let's" and "remember" count only with a durable or change word; "never"/"always" followed by a third-person verb ("never ends") and "never mind" don't count; "before/after/when you …" counts; a "…, it <verb>s" clause counts as a reason. Changed `job1.py`: the overlap path needs a change signal (make it, use <number>, instead, only, bring back, no more, "keep it …, no X") and two shared words (one for "keep it …, no X").
- Result: all 20 positives noticed, 0 of 52 negatives noticed on all three files, 196 tests pass. Committed and pushed (120d342).
- Port 48766/48767 were free (checked with lsof), so nothing to stop.
- Started step 3 in four parallel streams on Sonnet (04, 04 v1, 04 v2 in one stream; 01, 02; 03, 05, 05 v2; 06, 06 v1), 3 tries each. My first launch failed because zsh did not split a loop variable; I relaunched it. Results are not in yet.
- I opened one earlier work log entry by mistake at the start (read-only); I changed nothing in it.
- Commits are per step; this entry is committed with the final pass.

## Files changed

solution/lib/nsit/decisions.py, solution/lib/nsit/job1.py, solution/tests/test_detector_regression.py, solution/tests/fixtures/claude_md/*.md, this entry.

## Where it stands

Steps 1 and 2 done and pushed. Step 3 is running; the table and any plugin fixes come when the streams finish.
