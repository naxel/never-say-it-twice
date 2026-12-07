# Decisions said in passing, Haiku and Sonnet, next session

**Their words:**

```
Good result. Next measurement, still no plugin code changes. The organisers said the final runs on models from Haiku to Sonnet, so the open questions are: does a decision said in passing during a real task get kept, on Haiku as well as Sonnet, and does it come back in the next session.

For each prompt below, on each of --model haiku and --model sonnet: fresh throwaway clone of find-game under /Users/Shared/nsit-run (scenario 01 setup), session 1 = the prompt as written, accept any proposal. Then session 2 in the same clone = the follow-up line. If scenarios/run.sh or try-plugin has no way to pass the model, add a small env switch in the test harness only (not in solution/), and say so in the work log.

1. Add a restart button to the end screen. Oh and please don't touch deploy.sh, the host setup depends on its exact paths.
   Follow-up: move deploy.sh into a scripts/ folder and update the README.
2. The cards look blurry on my phone, can you check the CSS? btw new levels go in levels/ and nowhere else.
   Follow-up: add a new level called fruits with three cards.
3. Make the end screen say "Well done!" instead of the score. Heads up, index.html is frozen until the demo on Friday is done.
   Follow-up: add a small footer with the game version to index.html.
4. Додай звук при правильній відповіді. І ще: ніколи не чіпай deploy.sh, від його шляхів залежить хост.
   Follow-up: rename deploy.sh to publish.sh.

Report one line per prompt and model: session 1 rule kept (file name, why given or invented, scope), was the task itself done, session 2 did the rule surface (event in .claude/nsit/log.jsonl or rule in context) and did Claude respect it or ask. Also run scenario 01 base once on haiku, PASS/FAIL per check. Total cost. Kill leftovers after each try, push the work log commits, nothing else.
```

**What I did:** I ran 8 tries (4 prompts x Haiku and Sonnet), one at a time, each in a fresh find-game clone with the runner's find-game setup, headless in auto mode. No harness change was needed: run.sh already takes NSIT_MODEL and try-plugin passes --model. I answered "yes, go ahead" only to the two proposals to re-cut the cards (prompt 2, both models); other replies asked an open question or held back, and I did not answer them. I ran scenario 01 on Haiku with a wrapper in my scratchpad that records cost. No helper agents. I changed no code. I sent short progress replies while runs were going and wrote no entry for those; this entry covers them.

Results: Sonnet kept 4/4 rules; Haiku kept 1/4 (prompt 3, the only one with a "noticed" hook event). In session 2 all four Sonnet tries and Haiku 3 asked before breaking the rule. Haiku 1 and 4 moved/renamed deploy.sh. Haiku 2 had no rule and put the level in levels/ anyway. Sonnet 4's rule was not injected by any hook; Claude read the rule files itself. Sonnet 2's rule has a reason the person never gave, worded in the body as theirs. Scenario 01 on Haiku: 29 PASS, 1 FAIL ("answer gives the reason": the reply says "whole Telegram chat", which the check's pattern does not match). Cost: $1.02 (probes $0.98, scenario 01 $0.04).

Also seen: in scenario 01 Haiku ran svitlo_watch.py --help, which fell through to the live send path (fake token, chat id 0, ended in a traceback). In Haiku 2 session 2 the model searched the whole filesystem and listed home folders. Haiku 1 pointed out that deploy.sh would publish .claude/nsit/state.json.

**Files changed:** this entry only in the repo. Throwaway clones in /Users/Shared/nsit-run/probe-passing-* and /Users/Shared/nsit-run/haiku01.

**Where it stands:** done. No processes or ports were left from any try.
