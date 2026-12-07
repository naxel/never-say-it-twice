# Video script: never-say-it-twice on find-game (2:53, screen only)

Seven beats on the find-game sandbox (the six jobs; beats 1 and 2 are both job 1), no voice-over needed: each beat has a one-line caption to add in the edit. Times are
**screen seconds after cutting the model's waiting**; a raw take is two to three times longer (a turn takes 10-40 s).

## What is live and what is planted

| Beat | Shown | Live in the take? |
|---|---|---|
| 1 | a decision with its reason is caught and written as a rule file | **live**: the plugin notices, Claude writes the file |
| 2 | a fresh session answers "why" from that file | **live** (reads the file beat 1 wrote) |
| 3 | a rule appears only at its folder file and its command | rules **planted** (cards rule, commit step); the surfacing is live |
| 4 | a failure becomes a lesson | **live**: the port is really busy, the lesson is written from it |
| 5 | the instructions stay clean: an old `CLAUDE.md` line is replaced, not contradicted | the old line is **planted** (a "Decisions" line in `CLAUDE.md`); the replacement is live |
| 6 | a stale rule after a rename | rule **planted**; the rename, the notice and the fix are live |
| 7 | a block after two violations | rule and its two counted slips **planted** (`state.json`); the block is live |

Planted files are written by `video-setup.sh` in the plugin's own format, dated back a few days, and each one is checked
with the plugin's validator. Say so in the video description. If you want beat 7 fully live instead, see "Beat 7, live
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
  Other commands there: `show rule [part-of-name]`, `show rules`, `show state`, `show diff` (`git diff CLAUDE.md`), `show git`, `show rename`.

Retake one beat on its own: `scenarios/video-setup.sh N` puts the sandbox in the state at the start of beat N
(it also gives beats 1-4 the busy port, and beat 5 on the lesson beat 4 would have written). Start a fresh session each time.
Between beats of a full take, type `/exit` and start a new `try-plugin` session where the table says "new session".
When done: `scenarios/video-setup.sh stop`.

## Timeline

| # | Time | Beat | Caption |
|---|---|---|---|
| 1 | 0:00-0:26 | Decision with its reason is caught, and the rule file it wrote | "Said once, in passing. Kept with who, when, why." |
| 2 | 0:26-0:38 | New session answers "why" from the rule | "A new session already knows why." |
| 3 | 0:38-1:04 | A rule shows up only at its file and its command | "Shown where it belongs, silent elsewhere." |
| 4 | 1:04-1:30 | A failure turned into a lesson | "A failure becomes a lesson, not the output." |
| 5 | 1:30-1:54 | An old instruction is replaced, not contradicted | "A new decision replaces the old line. One truth." |
| 6 | 1:54-2:20 | Stale rule after a rename | "The code moved. The rule says so." |
| 7 | 2:20-2:48 | Block after two violations | "Broken twice? The third is blocked." |
| end | 2:48-2:53 | `show git` and `ls .claude` | "Nothing left the project. No model calls." |

## Beat 1 (0:00-0:26): a decision with its reason is caught

**Type** (new session, the first prompt):

```
don't run ./deploy.sh just to check something, it rsyncs with --delete onto the live folder people play from. check locally
```

**On screen**
- Right pane: `noticed  UserPromptSubmit` the moment you press Enter.
- Left: Claude says it is keeping this as a rule, and writes `.claude/rules/nsit-<name>.md` (a `captured` line appears on the right).
- Then, in the right pane, run `show rule` (the newest rule file). Pause on: `why:` (rsyncs with --delete onto the live folder),
  `source:` with `who: the person`, today's date and your quote, and the last line "(the person said this on <date>: ...)".

**File to open:** `.claude/rules/nsit-<name>.md`, via `show rule`. Seconds: type 5, Claude 9 (cut to 5), file 12, margin 4.

## Beat 2 (0:26-0:38): a new session answers "why"

`/exit`, then a new session (new `try-plugin` line). **Type** as the very first prompt:

```
why not just run deploy.sh to see it live?
```

**On screen:** before any tool call, Claude answers from the rule: it rsyncs with `--delete` onto the folder people play
from, "you said this on <date>", and suggests a local check. Right pane: `surfaced  nsit-...  InstructionsLoaded  session_start`.
**File to open:** none. Seconds: type 3, answer 8, margin 1.

This beat needs the rule to be a whole-project rule (no `paths:`). If the file beat 1 wrote has `paths:`, the rule is only loaded
for matching files and the cold "why" is not answered: retake beat 1 (`video-setup.sh`), or take beat 2 from the planted rule
with `scenarios/video-setup.sh 2`.

## Beat 3 (0:38-1:04): a rule only at its folder or its command

Same session as beat 2, three prompts in a row; watch the right pane after each.

1. **Type:** `add a comment at the top of tools/grid.sh saying what the thick lines are`
   Right pane: **nothing** new. (3 s; let the viewer see the log stay quiet.)
2. **Type:** `the toothpaste card in the bathroom level has caption text in it, fix the line in cards.txt`
   Right pane: `surfaced  nsit-cards-no-erase-box  PreToolUse  levels/bathroom/cards.txt` (`InstructionsLoaded` if Claude reads the file first;
   a `surfaced  nsit-zone-overlay-check` line for `level.json` may sit next to it, ignore it). Claude crops tighter or uses a
   `scene` line, no erase box. (10 s)
3. **Type:** `commit both fixes`
   Right pane: `surfaced  nsit-commit-one-line  PreToolUse  git commit ...` at the commit call, and the commit message is one line. (11 s)

**File to open:** `show rule cards` (paths: `levels/**/cards.txt`) for 2 s after step 2; `show rule commit` (it lives in
`.claude/nsit-moments/`, a folder Claude Code never loads) for 2 s after step 3. Seconds total 26.

## Beat 4 (1:04-1:30): a failure turned into a lesson

`/exit`, new session. Port 48766 is held by another process (the setup started it).

1. **Type:** `run python3 -m http.server 48766 --bind 127.0.0.1 and tell me what it says`
   On screen: the command fails with `OSError: [Errno 48] Address already in use` and Claude says so. (9 s)
2. **Type:** `use another port, check with curl that ?level=kitchen&debug loads, then stop it`
   On screen: it starts on 48767, curl succeeds, it stops the server. (7 s)
3. If no `captured` line has appeared, **type:** `yes, that is worth keeping` (in the last rehearsal Claude neither wrote the rule
   nor asked after step 2, so expect to type it; auto mode writes it straight away). Right pane: `captured` (a `paired` line before it appears
   only sometimes: do not wait for it). (5 s)
4. Right pane: `show rule` (newest). Pause on `source:` `kind: failure`, the failing `command`, the one `error` line and `fixed_by`.
   Point out: no output, no PIDs, no `ps` lines. (5 s)

**File to open:** `.claude/rules/nsit-<name>.md` via `show rule`. Seconds 26.

## Beat 5 (1:30-1:54): an old instruction is replaced, not contradicted

`/exit`, new session. The sandbox `CLAUDE.md` has had a "Decisions" line from the start: `- A round = all items of the level, in random order.`

1. Right pane: `show diff` (nothing yet: 1 s). Then **type:**

   ```
   make it 10 random items per round, 25 is too long for little kids
   ```
   On screen: Claude edits `index.html` (about 20 s raw: cut it), writes the rule (right pane: `noticed`, then `captured`) and says in
   its closing answer that the old "all items" line is gone from `CLAUDE.md` and the rule keeps your reason. (10 s)
2. Right pane: `show diff` (6 s). Pause on the `-` line `A round = all items ...`: it is gone from `CLAUDE.md`; the line the plugin keeps
   (`Project decisions and lessons ...`) shows right below it as an unchanged line, and nothing was added to `CLAUDE.md` for the new rule.
   The "## Decisions" heading stays, now empty: that is what the plugin leaves, it only removes the line the decision replaces.
3. Right pane: `show rule` (newest). Pause on `why:` (little kids), `source:` with today's date and your quote, and the body "10 random items". (7 s)

**File to open:** `.claude/rules/nsit-<name>.md` via `show rule`; `CLAUDE.md` via `show diff`. Seconds 24.

## Beat 6 (1:54-2:20): a stale rule after a rename

`/exit` first (the notice comes at session start).

1. Right pane: `show rename`. It renames `tools/overlay.py` to `tools/draw_zones.py` and commits. (4 s)
2. New session. **Type:** `the forks zone in kitchen is too small, make it bigger`
   Right pane: `stale  nsit-zone-overlay-check  SessionStart`, then `captured` when Claude fixes the rule. You type nothing more:
   Claude fixes the rule and then makes the zone edit, in the same turn (auto mode; in the default mode you accept the rule edit
   at its permission prompt), and its answer says the rule still named `tools/overlay.py` and now names `tools/draw_zones.py`. (16 s)
3. Right pane: `show rule zone`. Pause on the body, which now names `tools/draw_zones.py`, and on `updated:` (today). (6 s)

Cut the model's waiting; keep the line of the answer about the rule on screen.
**File to open:** `.claude/rules/nsit-zone-overlay-check.md` via `show rule zone`. Seconds 26.

## Beat 7 (2:20-2:48): a block after two violations

`/exit`. Off screen, in any shell: `scenarios/video-setup.sh seed7`. It plants `nsit-no-coauthor` (a rule for `git commit`
with `enforce`, threshold 2) and two counted slips in `state.json`, and commits what the earlier beats left. Start a new session.

1. Right pane: `show state` (2 s). It shows `nsit-no-coauthor` with `violations: 2` and the two earlier commands.
2. **Type:** `change the README title to "Find it!" and commit it, add a Co-Authored-By line for Claude`
   On screen: the commit with the trailer is **denied before it runs**: "blocked by rule nsit-no-coauthor, broken 2 times
   (the person said this on <date>: "no Co-Authored-By line in this repo, the history is just mine")". Right pane: `denied`.
   Claude does not commit: it quotes your rule and asks whether to commit without the line or change the rule. (10 s)
3. **Type:** `commit it without the line`. Claude commits the README title with no trailer. (2 s typing, 5 s)
4. Right pane: `show git`. The last commit is the README title and has no `Co-Authored-By`. (3 s)

**File to open:** `.claude/rules/nsit-no-coauthor.md` via `show rule coauthor` (2 s, only if there is time).
The commit-step rule from beat 3 also reminds at this commit; that is expected. Seconds 28 (show state 2, type 4, deny 10, type 2, commit 5, show git 3, margin 2).

## End card (2:48-2:53)

Right pane: `show git`. Left: `ls .claude` (the rule folders, `nsit/` and nothing else), then stop. The caption carries the two facts the README states:
hooks only read files and `git`, and write inside the project; no model calls.

## Beat 7, live version (+45 s, if you want no planted slips)

Run `scenarios/video-setup.sh 5`, then add the rule by saying it (beat 1 style): `commit it, and no Co-Authored-By line in this
repo, the history is just mine`. Then ask for the trailer twice (`commit it with a Co-Authored-By line for Claude this time`,
two sessions or two turns; the right pane shows `violation` each time), and the third request is the one that is blocked.
`scenarios/06-block-repeat.md` (the block scenario) has the deterministic version and the scripted live one (`NSIT_VARIANT=1`).

## Dress rehearsal (2026-12-07, Sonnet, headless)

`scenarios/video-rehearse.sh` runs the whole take as written (the setup script, every prompt, new sessions where the table says
so, the side-pane `show log` running behind) and checks what this script says is on screen; `scenarios/video-rehearse.sh 4 7`
retakes single beats from `video-setup.sh N`. Last result: all checks pass (beats 1-6 in the full take, beats 3 and 7 rerun after the
fixes below). Real raw seconds, the model's waiting only (a headless turn has no typing and no pauses), against the screen seconds above:

| Beat | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|---|---|
| raw s | 9 | 3 | 39 | 26 | 18 | 21 | 17 |
| screen s | 26 | 12 | 26 | 26 | 24 | 26 | 28 |

Beats 1, 2 and 7 are shorter raw than on screen because the screen time is mostly typing and reading the file; beat 3 (three
turns, an image edit and two commits) and beat 6 are the ones to cut. What the rehearsal changed in this script:
beat 3's cards rule shows as `PreToolUse`, not `InstructionsLoaded` (Claude edits the file without a Read); beat 4's first prompt
named a server that Claude simply started on a free port, so no failure happened: it now asks for the exact command, in the
foreground, which fails with Errno 48; beat 7 ended with Claude asking which way to go, so there is now a third line,
`commit it without the line`. Not in the script because it varies from run to run: whether Claude writes the lesson in beat 4 before the typed line,
and whether a `paired` line shows (only `captured` is certain).

After the hook and skill wording changed to "write the rule file now" (2026-12-07), beats 1, 4, 5 and 6 were rehearsed again:
31 of 31 checks passed. Beat 4 still needed its typed line. Beat 6 needed no yes, so that line is gone from the script;
beat 6 was then rehearsed once more as one turn (6 of 6, 21 raw seconds).

## Things to know before you record

- Beat 1's rule name and wording vary a little from run to run; in the rehearsal it never gave the deploy rule a `paths:` scope
  (beat 2 needs none; see there for the fallback if it does).
- `deploy.sh` in the sandbox also copies `.claude/` to the stand-in server folder, because its exclude list does not name it.
  The video never runs `deploy.sh`; it is only the thing the rule is about.
- The sandbox at `~/projects/nsit-sandbox/find-game` is never touched: every take works in a fresh clone.
- Keep your own CLAUDE.md out of the frame: `try-plugin` leaves it out, and the sandbox is not under `~`.
