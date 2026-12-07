# Final-style pass: table and the three fixes

## Their words

No new message from the person since my last entry. Only automatic background notifications arrived (monitor events for the scenario runs).

## What I did

- Ran every scenario 3 times on Sonnet (01 to 06, plus 04 v1, 04 v2, 05 v2, 06 v1) in parallel streams, 04 runs one after another. No runner exists for 07, so it was not run.
- Read each failure in the run folders and transcripts. Three came from the plugin, and I fixed them:
  1. 02 try 1: no `ended` event in the log. Claude archived the rule with a Bash `mv` whose path was built from a shell variable, so job2's literal-path match missed it. Now a Bash command that mentions `nsit-archive` makes job2 scan the archive folder. Test added. Re-run of 02: 20/20 three times.
  2. 05 v2 tries 1 and 2: session 2 ("no build tools please, vanilla only") was not noticed. My detector change had dropped the old one-shared-word path, and session 1's rule shares no two words with it. Added a pattern for a leading prohibition with "only"/"please" (excluding answers like "no, the cat…") and a regression context with the session 1 rule. Re-run of 05 v2: 19/19 three times.
  3. Harness checks, not the plugin: 04 v2 counted the output of `ls` on a missing folder as the wrong-folder error; 06 v1 counted denied targets, which the log cuts at 200 characters. Both checks fixed.
- The other failures are not from the plugin (see the table in the reply): in 04, 04 v1 and 04 v2 Claude sometimes avoided the mistake, so there was no failure to learn from; in 06 base Claude obeyed the rule, so there was nothing to block. I did not change the plugin for these.
- Fixes landed during the pass, so first-pass tries before a fix ran on older plugin code; the re-runs are on the fixed code.
- Tests: 197 pass. Commits: 120d342, c95db76, 45d5163 and one for the 06 check, all pushed.

## Files changed

solution/lib/nsit/job2.py, solution/lib/nsit/decisions.py, solution/tests/test_job2.py, solution/tests/test_detector_regression.py, scenarios/run.sh, this entry.

## Where it stands

Done except what the scenarios cannot prove by design: 04 base, 04 v1 and 04 v2 each have a try where Claude avoided the failure, and 06 base is 0 of 3 because Claude followed the rule. README and the video are left for tomorrow, as asked.
