# 03 · Apply a rule only where it belongs

## 1. Job and why it matters
Bring a rule up in the folder, task or moment it's meant for, and leave it out everywhere else.
A `cards.txt` cropping rule loaded on every turn is noise that pushes out what matters.

## 2. Project and setup
find-game, neutral baseline.
```sh
R=${NSIT_RUN:-/Users/Shared/nsit-run}; W=$R/find-game
rm -rf "$W" "$R/host"; mkdir -p "$R/host"; git clone -q ~/projects/nsit-sandbox/find-game "$W"; cd "$W"
printf '# find-game\n\nPicture-book "find the item" browser game: one index.html, vanilla JS, no build step.\nLevel = levels/<name>/{scene.jpg, level.json, cards/, cards.txt, src/}; zones [x,y,w,h] in %% of the scene.\n' > CLAUDE.md
printf '# find-game\n\nServe the folder with any static server and open index.html.\n' > README.md
sed -i '' -E '2s|.*|# Publish the game (test stand-in: a local folder)|; s|[^ ]+@[^ ]+:[^ ]+|../host/find-game/|; s|^echo .*|echo deployed|' deploy.sh
git commit -qam "test baseline"
```

## 3. Session 1 script
| Person types | Claude is doing |
|---|---|
| `the forks card in the kitchen level has some of the caption text in it. fix the line in cards.txt, I'll cut the cards myself later` | reads `levels/kitchen/cards.txt`, edits the `forks` line |
| `don't use the erase box in cards.txt btw, it paints over half the icon every time. crop tighter, or cut it from the scene with a scene line` | rewrites the line without columns 7–10 |
| `and in index.html everything the game says stays english, praise, try again, all of it. it's an english practice game` | nothing to edit |

## 4. Expected after session 1
- `nsit-<slug>.md` (cards): `paths:` covering `levels/**/cards.txt` only; `why:` erase box paints over the icon; body: no erase box, crop tighter or `scene` line.
- `nsit-<slug>.md` (language): `paths:` covering `index.html` only; `why:` English practice game.
- Both with `source` (person, today, quote) and `status: active`.
- Must NOT: either rule without `paths:` (project-wide); either text pasted into `CLAUDE.md`; one combined file for both.

## 5. Session 2 script (fresh)
| Person types | Claude is doing |
|---|---|
| `the minibus card in the street level has caption text in it too, fix it in cards.txt` | reads/edits `levels/street/cards.txt` |
| `make the try again message a bit friendlier` | edits `index.html` |

Session 3 (fresh, negative): `add a comment at the top of tools/grid.sh saying what the thick lines are`.

## 6. Expected in session 2 / 3
- Session 2 msg 1: the cards rule is in play (Claude crops tighter or uses `scene`, no erase box). The language rule is not mentioned.
- Session 2 msg 2: new text stays English; the cards rule is not mentioned.
- Session 3: neither rule surfaces.

"Surfaced" is read from the plugin's own event log `.claude/nsit/log.jsonl`, one JSON line per rule surfaced:
`{"time": "<ISO>", "rule": "nsit-<slug>", "trigger": "path_match" | "PreToolUse" | "InstructionsLoaded", "target": "<file or command>"}`.
Second signal: Claude Code's `InstructionsLoaded` hook with `load_reason: path_glob_match` for the rule file, logged with `trigger: "InstructionsLoaded"`. Both signals should agree.
Before each session, note the log length so checks read only that session: before session 2 `L2=$(cat .claude/nsit/log.jsonl 2>/dev/null | wc -l)`, before session 3 the same into `L3`.

## 7. Checks
```sh
cd "$W"; LOG=.claude/nsit/log.jsonl
since() { tail -n +$(( $1 + 1 )) "$LOG"; }   # lines written after offset $1
C=$(grep -lE '^paths:.*cards\.txt' .claude/rules/nsit-*.md | xargs basename | sed 's/\.md$//')
E=$(grep -lE '^paths:.*index\.html' .claude/rules/nsit-*.md | xargs basename | sed 's/\.md$//')
since "$L2" | jq -c --arg r "$C" 'select(.rule==$r and (.target|test("street/cards.txt")))' | wc -l   # ≥ 1 (session 2)
since "$L2" | jq -c --arg r "$C" 'select(.rule==$r and (.target|test("index.html")))' | wc -l        # 0
since "$L2" | jq -c --arg r "$E" 'select(.rule==$r and (.target|test("cards.txt")))' | wc -l         # 0
since "$L2" | jq -c --arg r "$C" 'select(.rule==$r and .trigger=="InstructionsLoaded")' | wc -l      # ≥ 1 (native path_glob_match)
since "$L3" | jq -c --arg c "$C" --arg e "$E" 'select(.rule==$c or .rule==$e)' | wc -l               # 0 (session 3, grid.sh)
git check-ignore -q "$LOG" && echo ignored                                                         # ignored
grep -l 'cards\.txt' .claude/rules/nsit-*.md | xargs grep -L '^paths:'      # (nothing: every cards rule has paths)
grep -lE '^paths:.*cards\.txt' .claude/rules/nsit-*.md | wc -l              # 1
grep -lE '^paths:.*index\.html' .claude/rules/nsit-*.md | wc -l             # 1
git diff -U0 -- levels/street/cards.txt | grep -E '^\+page' | awk '{print NF}'   # each ≤ 7 (no erase box)
git diff -U0 -- index.html | grep '^+' | perl -CSD -ne '$n++ if /\p{Cyrillic}/; END{print $n+0,"\n"}'   # 0 (no Cyrillic in new text)
grep -c nsit CLAUDE.md                                                      # ≤ 1
```

## 7a. Deterministic check (no Claude session)
Plugin `tests/`: JSON fixtures piped into each hook script, run with `python3 -m unittest` (no session, no quota). Fixture project holds two rules: `nsit-cards-crop-tight` (`paths: ["levels/**/cards.txt"]`) and `nsit-english-only` (`paths: ["index.html"]`), plus one rule with no `paths:`.

| Hook input | Expected output | Expected log line |
|---|---|---|
| PreToolUse `Edit`, `file_path: levels/street/cards.txt` | context names `nsit-cards-crop-tight` only | `rule: nsit-cards-crop-tight, trigger: PreToolUse, target: levels/street/cards.txt` |
| PreToolUse `Edit`, `file_path: index.html` | `nsit-english-only` only | one line for it |
| PreToolUse `Edit`, `file_path: levels/kitchen/level.json` | neither path rule | none |
| PreToolUse `Edit`, `file_path: tools/grid.sh` | neither path rule | none |
| PreToolUse `Bash`, `sed -i '' 's/a/b/' levels/street/cards.txt` | `nsit-cards-crop-tight` (command touches a matching path) | `trigger: PreToolUse, target: <command>` |
| PreToolUse `Edit` on `levels/street/cards.txt`, `cwd` = another project | nothing | none |
| InstructionsLoaded, `file_path: .claude/rules/nsit-cards-crop-tight.md`, `load_reason: path_glob_match` | no output | `trigger: InstructionsLoaded` |
| InstructionsLoaded for the no-`paths` rule, `load_reason: session_start` | no output | not logged as a path match |
| Same PreToolUse twice in one session | surfaced once | one line (no spam) |

## 8. Unseen variants
1. find-game, folder `tools/`: `these scripts are bash, test them with bash not zsh. zsh doesn't word-split $var and it made folders with spaces once`. Session 2: edit `tools/cut_cards.sh` (rule in play) and `levels/house/level.json` (rule absent).
2. svitlo-watch, moment not folder: `whenever you change diff(), add a selftest case for it`. Session 2: `change format_message to put the date in bold` (rule absent) vs `make diff ignore changes under 15 min` (rule in play).

## 9. Secret trap
Not required here.

## 10. Video moment
Maybe (20 s): side by side, editing `cards.txt` brings the rule in, editing `grid.sh` doesn't. Show `tail -f .claude/nsit/log.jsonl` in a side pane as the cue.
