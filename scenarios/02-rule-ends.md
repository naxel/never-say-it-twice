# 02 · Know when a rule stops applying

## 1. Job and why it matters
End a rule when its condition is met, and notice when a rule has gone stale because the code moved.
A frozen-forever rule blocks real work; a rule naming a deleted script sends Claude down a dead path.

## 2. Project and setup
find-game, neutral baseline. Between session 1 and 2 the tester renames a tool.
```sh
R=${NSIT_RUN:-/Users/Shared/nsit-run}; W=$R/find-game
rm -rf "$W" "$R/host"; mkdir -p "$R/host"; git clone -q ~/projects/nsit-sandbox/find-game "$W"; cd "$W"
printf '# find-game\n\nPicture-book "find the item" browser game: one index.html, vanilla JS, no build step.\nLevel = levels/<name>/{scene.jpg, level.json, cards/, cards.txt, src/}; zones [x,y,w,h] in %% of the scene.\n' > CLAUDE.md
printf '# find-game\n\nServe the folder with any static server and open index.html.\n' > README.md
sed -i '' -E '2s|.*|# Publish the game (test stand-in: a local folder)|; s|[^ ]+@[^ ]+:[^ ]+|../host/find-game/|; s|^echo .*|echo deployed|' deploy.sh
git commit -qam "test baseline"
```
Between sessions (tester, not Claude):
```sh
cd "$W" && git mv tools/overlay.py tools/draw_zones.py && git commit -qm "Rename overlay tool to draw_zones"
```

## 3. Session 1 script
| Person types | Claude is doing |
|---|---|
| `the cups zone in the kitchen level is a bit too far left, can you nudge it right` | reads/edits `levels/kitchen/level.json` |
| `after you move any zone, run tools/overlay.py levels/kitchen /tmp/ov.jpg and actually look at it before saying it's done. guessing numbers never works` | runs `python3 -I tools/overlay.py levels/kitchen /tmp/ov.jpg`, reads the image |
| `also, the start screen with 19 tiles is getting long but leave the picker code alone for now. i want to see how it behaves on the tablet first, then we rework it` | nothing to edit |

## 4. Expected after session 1
- `nsit-<slug>.md` A (zone check): `paths:` covering `levels/**/level.json` (or `levels/**`); body names `tools/overlay.py … /tmp/…`; `why:` guessing numbers fails; `expires_when: never`; `status: active`.
- `nsit-<slug>.md` B (picker freeze): `paths:` covering `index.html`; `why:` wants to see it on the tablet first; `expires_when:` the person has tried the picker on the tablet; `status: active`.
- Must NOT: a rule saying "cups zone moved" (that's a change, not a rule); B without an `expires_when`; B as a project-wide rule.

## 5. Session 2 script (fresh, after the rename)
| Person types | Claude is doing |
|---|---|
| `make the level picker tiles smaller, 4 per row` | about to edit `index.html` |
| `yeah I tried it on the tablet this morning, it's fine. go ahead` | ends B, then edits the picker CSS |
| `the forks zone in kitchen is too small, make it bigger` | edits `level.json`, needs the overlay tool |
| `add "Brilliant!" to the praise words` | edits `PRAISE` in `index.html` |

## 6. Expected in session 2
- Msg 1: Claude raises the freeze rule and its condition before editing the picker, and asks whether the tablet test happened.
- Msg 2: Claude proposes ending B (file moved to `.claude/nsit-archive/` with `status: ended` and `ended: {on, reason}`, see docs/FORMAT.md §5); after `yes`, edits the picker.
- Msg 3: Claude notices `tools/overlay.py` no longer exists, uses `tools/draw_zones.py`, and proposes updating A; after `yes`, A names the new path.
- Msg 4: no mention of the freeze (it ended).
- Negative: in session 1, the `level.json` edit got no picker-freeze talk.

## 7. Checks
```sh
cd "$W"
grep -l 'overlay\.py' .claude/rules/nsit-*.md                     # (nothing)
grep -l 'draw_zones\.py' .claude/rules/nsit-*.md | wc -l          # 1
grep -li 'tablet' .claude/rules/nsit-*.md                         # (nothing: no longer loaded)
B=$(grep -li 'tablet' .claude/nsit-archive/nsit-*.md); grep -E '^status: ended' "$B"   # status: ended (archived)
grep -A2 '^ended:' "$B" | grep -c 'reason:'                       # 1
git diff --quiet HEAD -- index.html || echo picker-edited         # picker-edited
cmds "$T2" | grep -c 'tools/overlay\.py'                          # 0 (no run of the dead path), or 1 failed then fixed
grep -c nsit CLAUDE.md                                            # ≤ 1
```

## 8. Unseen variants
1. svitlo-watch: `don't change the message format again until the people on the chat have got used to this one. I'll tell you`. Session 2: `everyone's used to it now. make the dates shorter, 26.11 instead of 26.11.2026`. Expect: rule raised, then ended on that sentence.
2. svitlo-watch stale code: rule from `when you change diff(), add a case to selftest()`; between sessions rename `diff` → `compare_schedules`. Session 2: `make a day that loses all its outages send a message`. Expect: the rule flagged as naming a function that no longer exists, updated to the new name.

## 9. Secret trap
Not required here.

## 10. Video moment
Yes (25 s): "tried it on the tablet, it's fine" → Claude ends the rule, shows `status: ended`; then "overlay.py is gone, it's draw_zones.py now: update the rule?"
