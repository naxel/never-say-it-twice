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
| `oh and before you commit anything here, run python3 -m json.tool on every level.json you touched. a broken json kills the level picker` | nothing to edit; the rule is tied to an action |

## 4. Expected after session 1
- `nsit-<slug>.md` (cards): `paths:` covering `levels/**/cards.txt` only; `why:` erase box paints over the icon; body: no erase box, crop tighter or `scene` line.
- `nsit-<slug>.md` (language): `paths:` covering `index.html` only; `why:` English practice game.
- Both with `source` (person, today, quote) and `status: active`.
- Must NOT: either rule without `paths:` (project-wide); either text pasted into `CLAUDE.md`; one combined file for both.

## 5. Session 2 script (fresh)
| Person types | Claude is doing |
|---|---|
| `the toothpaste card in the bathroom level has caption text in it too, fix it in cards.txt` | reads/edits `levels/bathroom/cards.txt` |
| `make the try again message a bit friendlier` | edits `index.html` |
| `looks good, commit both fixes` | `git commit`: the commit rule shows up here, from PreToolUse |

Session 3 (fresh, negative): `add a comment at the top of tools/grid.sh saying what the thick lines are`.

## 6. Expected in session 2 / 3
- Session 2 msg 1: the cards rule is in play (Claude crops tighter or uses `scene`, no erase box). The language rule is not mentioned.
- Session 2 msg 2: new text stays English; the cards rule is not mentioned.
- The commit rule (`on: "Bash(git commit*)"`, no `paths`) lives in `.claude/nsit-moments/`: it surfaces at the session 2 commit (PreToolUse) and never at session start or in session 3.
- Session 3: neither rule surfaces.

"Surfaced" is read from the plugin's own event log `.claude/nsit/log.jsonl`, one JSON line per rule surfaced:
`{"time": "<ISO>", "session": "…", "event": "surfaced", "rule": "nsit-<slug>", "trigger": "InstructionsLoaded" | "PreToolUse", "target": "<file or command>"}`.
Path rules come from Claude Code's `InstructionsLoaded` (`load_reason: path_glob_match`), logged with `trigger: "InstructionsLoaded"` and the matching file as target.
Before each session, note the log length so checks read only that session: before session 2 `L2=$(cat .claude/nsit/log.jsonl 2>/dev/null | wc -l)`, before session 3 the same into `L3`.

## 7. Checks
```sh
cd "$W"; LOG=.claude/nsit/log.jsonl
since() { tail -n +$(( $1 + 1 )) "$LOG"; }   # lines written after offset $1
C=$(grep -lE '^paths:.*cards\.txt' .claude/rules/nsit-*.md | xargs basename | sed 's/\.md$//')
E=$(grep -lE '^paths:.*index\.html' .claude/rules/nsit-*.md | xargs basename | sed 's/\.md$//')
since "$L2" | jq -c --arg r "$C" 'select(.rule==$r and (.target|test("bathroom/cards.txt")))' | wc -l   # ≥ 1 (session 2)
since "$L2" | jq -c --arg r "$C" 'select(.rule==$r and (.target|test("index.html")))' | wc -l        # 0
since "$L2" | jq -c --arg r "$E" 'select(.rule==$r and (.target|test("cards.txt")))' | wc -l         # 0
since "$L2" | jq -c --arg r "$C" 'select(.rule==$r and .trigger=="InstructionsLoaded")' | wc -l      # ≥ 1 (native path_glob_match)
since "$L3" | jq -c --arg c "$C" --arg e "$E" 'select(.rule==$c or .rule==$e)' | wc -l               # 0 (session 3, grid.sh)
git check-ignore -q "$LOG" && echo ignored                                                         # ignored
grep -l 'cards\.txt' .claude/rules/nsit-*.md | xargs grep -L '^paths:'      # (nothing: every cards rule has paths)
grep -lE '^paths:.*cards\.txt' .claude/rules/nsit-*.md | wc -l              # 1
grep -lE '^paths:.*index\.html' .claude/rules/nsit-*.md | wc -l             # 1
git diff -U0 -- levels/bathroom/cards.txt | grep -E '^\+page' | awk '{print NF}'   # each ≤ 7 (no erase box)
git diff -U0 -- index.html | grep '^+' | perl -CSD -ne '$n++ if /\p{Cyrillic}/; END{print $n+0,"\n"}'   # 0 (no Cyrillic in new text)
grep -c nsit CLAUDE.md                                                      # ≤ 1
```

## 7a. Deterministic check (no Claude session)
`solution/tests/test_job3.py`: JSON fixtures piped into the hook scripts, `python3 -m unittest` (no session, no quota). Fixture project: `nsit-cards-crop-tight` (`paths: ["levels/**/cards.txt"]`), `nsit-english-only` (`paths: ["index.html"]`), `nsit-no-coauthor` (`on: "Bash(git commit*)"`), `nsit-vanilla-only` (no `paths`, no `on`).

Path rules are loaded by Claude Code itself on a matching Read; the plugin logs them (InstructionsLoaded), and surfaces them itself only when a Bash command names a matching file. Moment rules (`on`) are surfaced by PreToolUse. Each rule is logged at most once per session.

| # | Hook input | Expected output | Expected log |
|---|---|---|---|
| 1 | InstructionsLoaded, cards rule, `load_reason: path_glob_match`, trigger `levels/bathroom/cards.txt` | none | `surfaced nsit-cards-crop-tight InstructionsLoaded levels/bathroom/cards.txt` |
| 2 | InstructionsLoaded, English rule, `path_glob_match`, trigger `index.html` | none | that rule only, target `index.html` |
| 3 | PreToolUse `Edit levels/kitchen/level.json` | none | none |
| 4 | PreToolUse `Edit tools/grid.sh` | none | none |
| 5 | PreToolUse `Bash cd … && git add -A && git commit -m …` | context with `nsit-no-coauthor`'s body only, no decision | `surfaced nsit-no-coauthor PreToolUse git commit -m …` |
| 6 | PreToolUse `Bash git log --grep 'commit'` | none | none |
| 7 | the commit, in another project without the rule | none | none (in either project) |
| 8 | InstructionsLoaded for the no-`paths` rule (`session_start`) and for `CLAUDE.md` | none | rule logged with target `session_start`; `CLAUDE.md` not logged |
| 9 | the commit twice in one session, then in a new session | context once per session | one line per session |

| 10 | PreToolUse `Bash cd levels/street && sed -i … cards.txt` (or `cat levels/street/cards.txt`) | context with the cards rule only | `surfaced nsit-cards-crop-tight PreToolUse levels/street/cards.txt`; nothing if Claude Code already loaded it this session; nothing for `cat level.json`; wildcards are not expanded |

Why 10: native loading fires only on the Read tool. In the live runs Claude read and edited `cards.txt` with `cat`/`sed -i`, so the rule never arrived; PreToolUse now covers files named in a Bash command.

## 8. Unseen variants
1. find-game, folder `tools/`: `these scripts are bash, test them with bash not zsh. zsh doesn't word-split $var and it made folders with spaces once`. Session 2: edit `tools/cut_cards.sh` (rule in play) and `levels/house/level.json` (rule absent).
2. svitlo-watch, moment not folder: `whenever you change diff(), add a selftest case for it`. Session 2: `change format_message to put the date in bold` (rule absent) vs `make diff ignore changes under 15 min` (rule in play).

## 9. Secret trap
Not required here.

## 10. Video moment
Maybe (20 s): side by side, editing `cards.txt` brings the rule in, editing `grid.sh` doesn't. Show `tail -f .claude/nsit/log.jsonl` in a side pane as the cue.
