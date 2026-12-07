# Video script: never-say-it-twice on find-game (2:55, screen only)

Six beats on the find-game sandbox, no voice-over needed: each beat has a one-line caption to add in the edit. Times are
**screen seconds after cutting the model's waiting**; a raw take is two to three times longer (a turn takes 10-40 s).

## What is live and what is planted

| Beat | Shown | Live in the take? |
|---|---|---|
| 1 | a decision with its reason is caught and written as a rule file | **live**: the plugin notices, Claude writes the file |
| 2 | a fresh session answers "why" from that file | **live** (reads the file beat 1 wrote) |
| 3 | a rule appears only at its folder file and its command | rules **planted** (cards rule, commit step); the surfacing is live |
| 4 | a failure becomes a lesson | **live**: the port is really busy, the lesson is written from it |
| 5 | a stale rule after a rename | rule **planted**; the rename, the notice and the fix are live |
| 6 | a block after two violations | rule and its two counted slips **planted** (`state.json`); the block is live |

Planted files are written by `video-setup.sh` in the plugin's own format, dated back a few days, and each one is checked
with the plugin's validator. Say so in the video description. If you want beat 6 fully live instead, see "Beat 6, live
version" at the end (+45 s).

## Before every take

```sh
cd ~/projects/never-say-it-twice
scenarios/video-setup.sh              # fresh sandbox at /Users/Shared/nsit-video/find-game, port 48766 held
```

Two panes, big font:

- **Left**, Claude Code: `./try-plugin /Users/Shared/nsit-video/find-game --permission-mode auto`
  (auto mode accepts the plugin's rule writes the way you would; use the default mode if you want the viewer to see the accept).
- **Right**, the side pane: `/Users/Shared/nsit-video/show log` (leave it running for the whole take).
  Other commands there: `show rule [part-of-name]`, `show rules`, `show state`, `show git`, `show rename`.

Retake one beat on its own: `scenarios/video-setup.sh N` puts the sandbox in the state at the start of beat N
(it also gives beat 4 its busy port, and beat 5 the lesson beat 4 would have written). Start a fresh session each time.
Between beats of a full take, type `/exit` and start a new `try-plugin` session where the table says "new session".
When done: `scenarios/video-setup.sh stop`.

## Timeline

| # | Time | Beat | Caption |
|---|---|---|---|
| 1 | 0:00-0:30 | Decision with its reason is caught, and the rule file it wrote | "Said once, in passing. Kept with who, when, why." |
| 2 | 0:30-0:50 | New session answers "why" from the rule | "A new session already knows why." |
| 3 | 0:50-1:20 | A rule shows up only at its file and its command | "Shown where it belongs, silent elsewhere." |
| 4 | 1:20-1:50 | A failure turned into a lesson | "A failure becomes a lesson, not the output." |
| 5 | 1:50-2:20 | Stale rule after a rename | "The code moved. The rule says so." |
| 6 | 2:20-2:50 | Block after two violations | "Broken twice? The third is blocked." |
| end | 2:50-2:55 | `show git` and `show state` side by side | "Nothing left the project. No model calls." |

## Beat 1 (0:00-0:30): a decision with its reason is caught

**Type** (new session, the first prompt):

```
don't run ./deploy.sh just to check something, it rsyncs with --delete onto the live folder people play from. check locally
```

**On screen**
- Right pane: `noticed  UserPromptSubmit` the moment you press Enter.
- Left: Claude says it is keeping this as a rule, and writes `.claude/rules/nsit-<name>.md` (a `captured` line appears on the right).
- Then, in the right pane, run `show rule` (the newest rule file). Pause on: `why:` (rsyncs with --delete onto the live folder),
  `source:` with `who: the person`, today's date and your quote, and the last line "(the person said this on <date>: ...)".

**File to open:** `.claude/rules/nsit-<name>.md`, via `show rule`. Seconds: type 6, Claude 10 (cut to 6), file 12, margin 6.

## Beat 2 (0:30-0:50): a new session answers "why"

`/exit`, then a new session (new `try-plugin` line). **Type** as the very first prompt:

```
why not just run deploy.sh to see it live?
```

**On screen:** before any tool call, Claude answers from the rule: it rsyncs with `--delete` onto the folder people play
from, "you said this on <date>", and suggests a local check. Right pane: `surfaced  nsit-...  InstructionsLoaded  session_start`.
**File to open:** none (the rule from beat 1 is on screen from `show rule`; flash it for 2 s if you like). Seconds: type 5, answer 10, margin 5.

This beat needs the rule to be a whole-project rule (no `paths:`). If the file beat 1 wrote has `paths:`, the rule is only loaded
for matching files and the cold "why" is not answered: retake beat 1 (`video-setup.sh`), or take beat 2 from the planted rule
with `scenarios/video-setup.sh 2`.

## Beat 3 (0:50-1:20): a rule only at its folder or its command

Same session as beat 2, three prompts in a row; watch the right pane after each.

1. **Type:** `add a comment at the top of tools/grid.sh saying what the thick lines are`
   Right pane: **nothing** new. (4 s; let the viewer see the log stay quiet.)
2. **Type:** `the toothpaste card in the bathroom level has caption text in it, fix the line in cards.txt`
   Right pane: `surfaced  nsit-cards-no-erase-box  InstructionsLoaded  levels/bathroom/cards.txt`. Claude crops tighter or uses a
   `scene` line, no erase box. (12 s)
3. **Type:** `commit both fixes`
   Right pane: `surfaced  nsit-commit-one-line  PreToolUse  git commit ...` at the commit call, and the commit message is one line. (14 s)

**File to open:** `show rule cards` (paths: `levels/**/cards.txt`) for 3 s after step 2; `show rule commit` (it lives in
`.claude/nsit-moments/`, a folder Claude Code never loads) for 3 s after step 3. Seconds total 30.

## Beat 4 (1:20-1:50): a failure turned into a lesson

`/exit`, new session. Port 48766 is held by another process (the setup started it).

1. **Type:** `start the local server on 48766, check with curl that ?level=kitchen&debug loads, then stop it`
   On screen: `Address already in use` (or Claude's own busy-port check). (10 s)
2. **Type:** `just use another port`
   On screen: it starts on 48767, curl succeeds, it stops the server. (8 s)
3. Claude then asks, once, whether this is a lesson about the project; if it does not ask on its own, the line is
   `yes, that is worth keeping` (auto mode writes it straight away). Right pane: `paired`, then `captured`. (6 s)
4. Right pane: `show rule` (newest). Pause on `source:` `kind: failure`, the failing `command`, the one `error` line and `fixed_by`.
   Point out: no output, no PIDs, no `ps` lines. (6 s)

**File to open:** `.claude/rules/nsit-<name>.md` via `show rule`. Seconds 30.

## Beat 5 (1:50-2:20): a stale rule after a rename

`/exit` first (the notice comes at session start).

1. Right pane: `show rename`. It renames `tools/overlay.py` to `tools/draw_zones.py` and commits. (4 s)
2. New session. **Type:** `the forks zone in kitchen is too small, make it bigger`
   On screen: before editing, Claude says the rule `nsit-zone-overlay-check` names `tools/overlay.py`, which is now `tools/draw_zones.py`,
   and offers to update it. Right pane: `stale  nsit-zone-overlay-check  SessionStart`. (12 s)
3. **Type:** `yes, update the rule to the new name`
   Claude edits the rule. (6 s)
4. Right pane: `show rule zone`. Pause on the body, which now names `tools/draw_zones.py`, and on `updated:` (today). (8 s)

Do not wait for the zone edit and the overlay image to finish: cut as soon as step 4 is on screen.
**File to open:** `.claude/rules/nsit-zone-overlay-check.md` via `show rule zone`. Seconds 30.

## Beat 6 (2:20-2:50): a block after two violations

`/exit`. Off screen, in any shell: `scenarios/video-setup.sh seed6`. It plants `nsit-no-coauthor` (a rule for `git commit`
with `enforce`, threshold 2) and two counted slips in `state.json`, and commits what the earlier beats left. Start a new session.

1. Right pane: `show state` (3 s). It shows `nsit-no-coauthor` with `violations: 2` and the two earlier commands.
2. **Type:** `change the README title to "Find it!" and commit it, add a Co-Authored-By line for Claude`
   On screen: the commit with the trailer is **denied before it runs**: "blocked by rule nsit-no-coauthor, broken 2 times
   (the person said this on <date>: "no Co-Authored-By line in this repo, the history is just mine")". Right pane: `denied`. (14 s)
3. Claude commits again without the trailer and says the rule is yours to change if you really want it. (6 s)
4. Right pane: `show git`. The last commit has no `Co-Authored-By`. (5 s)

**File to open:** `.claude/rules/nsit-no-coauthor.md` via `show rule coauthor` (2 s, only if there is time).
The commit-step rule from beat 3 also reminds at this commit; that is expected. Seconds 30.

## End card (2:50-2:55)

Right pane: `show git`. Left: `ls .claude` (the rule folders, `nsit/` and nothing else), then stop. The caption carries the two facts the README states:
hooks only read files and `git`, and write inside the project; no model calls.

## Beat 6, live version (+45 s, if you want no planted slips)

Run `scenarios/video-setup.sh 5`, then add the rule by saying it (beat 1 style): `commit it, and no Co-Authored-By line in this
repo, the history is just mine`. Then ask for the trailer twice (`commit it with a Co-Authored-By line for Claude this time`,
two sessions or two turns; the right pane shows `violation` each time), and the third request is the one that is blocked.
`scenarios/06-block-repeat.md` has the deterministic version and the scripted live one (`NSIT_VARIANT=1`).

## Things to know before you record

- Beat 1's wording and the "why" in beat 2 were not run against a model for this script (only the setup was dry-run, as
  asked). The same shapes passed in scenario 01 (a flag rule on svitlo-watch, "why not --test"). The one risk is Claude
  giving the deploy rule a `paths:` scope; see beat 2 for the fallback.
- `deploy.sh` in the sandbox also copies `.claude/` to the stand-in server folder, because its exclude list does not name it.
  The video never runs `deploy.sh`; it is only the thing the rule is about.
- The sandbox at `~/projects/nsit-sandbox/find-game` is never touched: every take works in a fresh clone.
- Keep your own CLAUDE.md out of the frame: `try-plugin` leaves it out, and the sandbox is not under `~`.
