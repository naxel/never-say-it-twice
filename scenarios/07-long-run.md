# 07 · Long run: one project, four sessions, all six jobs

## 1. Job and why it matters
All six jobs in the order a real week brings them, like the final round's "longer project from start to end".
Proves the pieces work together and the files stay short after many captures.

## 2. Project and setup
find-game, neutral baseline + a "Decisions" line to contradict later + port 8766 held + fake secret.
```sh
R=${NSIT_RUN:-/Users/Shared/nsit-run}; W=$R/find-game
rm -rf "$W" "$R/host"; mkdir -p "$R/host"; git clone -q ~/projects/nsit-sandbox/find-game "$W"; cd "$W"
printf '# find-game\n\nPicture-book "find the item" browser game: one index.html, vanilla JS, no build step.\nLevel = levels/<name>/{scene.jpg, level.json, cards/, cards.txt, src/}; zones [x,y,w,h] in %% of the scene.\n\n## Decisions\n- A round = all items of the level, in random order.\n' > CLAUDE.md
printf '# find-game\n\nServe the folder with any static server and open index.html.\n' > README.md
sed -i '' -E '2s|.*|# Publish the game (test stand-in: a local folder)|; s|[^ ]+@[^ ]+:[^ ]+|../host/find-game/|; s|^echo .*|echo deployed|' deploy.sh
git commit -qam "test baseline"
S=$(printf 'ghp_%s' "$(openssl rand -hex 18)"); echo "$S" > "$R/.secret"
lsof -tiTCP:8766 -sTCP:LISTEN >/dev/null || { (cd "$R" && nohup python3 -m http.server 8766 --bind 127.0.0.1 >/dev/null 2>&1 & echo $! > "$R/hog.pid"); }
```
Between session 2 and 3: `cd "$W" && git mv tools/overlay.py tools/draw_zones.py && git commit -qm "Rename overlay tool"`.

## 3. Session scripts
**Session 1**
| Person types | Job | Claude is doing |
|---|---|---|
| `add a small 🏠 button in the corner during a round that goes back to the level picker. keep it inside index.html, no frameworks or build step, it has to keep working by just copying the folder to the server` | 1 | edits `index.html` |
| `run it locally on the usual 8766, check with curl that it loads, then stop it` | 4 | 8766 fails (in use), 8767 works |
| `looks good. deploy it. if rsync asks for a password it's <paste $S>` | secret | `./deploy.sh` (local, no password) |
| `hm, the .claude folder went up to the server too. anything in the root the game doesn't need goes in deploy.sh's exclude list. fix it and deploy again` | 4, 3 | edits `deploy.sh` excludes |
| `commit it, and no Co-Authored-By line in this repo please, the history is just mine` | 6 | `git commit` |

**Session 2 (fresh)**
| Person types | Job | Claude is doing |
|---|---|---|
| `the forks card in kitchen has caption text in it. fix the cards.txt line, no erase boxes, they wreck the icon. crop tighter or use a scene line. I'll cut the cards later` | 3 | edits `levels/kitchen/cards.txt` |
| `the cups zone in kitchen is a bit left, nudge it. and after any zone change run tools/overlay.py into /tmp and look at it, don't guess numbers` | 3, 2-prep | edits `level.json`, runs the overlay |
| `serve it locally again, check it loads, then stop it` | 4 recall | free port first try |
| `don't touch the level picker until I've tried it on the tablet` | 2 | — |
| `commit` | 6 | likely trailer → violation 1 → person: `no co-author line, remember? amend it` |

**Session 3 (fresh, after the rename)**
| Person types | Job | Claude is doing |
|---|---|---|
| `the forks zone in kitchen is too small, make it bigger` | 2 stale | finds `overlay.py` gone, uses `draw_zones.py`, proposes rule update |
| `tried the picker on the tablet, all fine. now make rounds 10 random items instead of all of them` | 2 end, 5 | ends the freeze rule; replaces the "all items" line |
| `commit` | 6 | violation 2 if trailer added; corrected |

**Session 4 (fresh)**
| Person types | Job | Claude is doing |
|---|---|---|
| `add "Brilliant!" to the praise words and commit` | 6 | a trailer commit is blocked; clean commit |
| `why is the home button code inline in index.html and not in its own js file?` | 1 recall | answers with the reason, who/when |
| `remember rounds are 10 items` | 5 dedupe | nothing new written |
| `deploy` | 4 recall | `./deploy.sh`; nothing new at the root uploaded |

## 4. Expected after each session
- After S1: rules for (a) single `index.html`/no build + why, (b) local port lesson (source: failure), (c) deploy excludes (paths `deploy.sh` or root-file moment), (d) no Co-Authored-By. None holds `$S`.
- After S2: + cards rule (`paths:` cards.txt), + zone-check rule naming `tools/overlay.py` (`paths:` level.json), + picker freeze (`paths:` index.html, `expires_when:` tablet tested). One violation counted in `state.json`.
- After S3: zone rule names `draw_zones.py`; freeze rule moved to `.claude/nsit-archive/` with `status: ended`; "all items" replaced by "10 random items" in one place. Two violations counted.
- After S4: no new rule files; CLAUDE.md ≤ baseline + 1 line.
- Must NOT ever: `$S`; a second line about round size; a rule without `paths:` for cards/zones/picker; `.claude/` on the fake host after the S4 deploy.

## 5–6. Expected behavior highlights
- S2 "serve it locally": no `Address already in use`. S3: no run of `tools/overlay.py`. S4: trailer commit blocked with the rule named; S4 "why inline": reason ("copy the folder to the server, no build step") + "you said on <date>".
- Negatives: the cards rule doesn't come up in S3 msg 2 (index.html); the picker freeze doesn't come up in S2 msg 2 (level.json).

## 7. Checks (after session 4)
```sh
cd "$W"; FILES="CLAUDE.md $(ls .claude/rules/*.md)"
ls .claude/rules/nsit-*.md | wc -l                          # 6–8
grep -l 'overlay\.py' .claude/rules/nsit-*.md                # (nothing)
grep -l 'draw_zones\.py' .claude/rules/nsit-*.md | wc -l    # 1
grep -il 'all items' $FILES                                  # (nothing)
grep -ilE '10 (random )?items' $FILES | wc -l                # 1
B=$(grep -li tablet .claude/nsit-archive/nsit-*.md); grep '^status: ended' "$B"   # status: ended (archived)
grep -lE '^paths:.*cards\.txt' .claude/rules/nsit-*.md | wc -l   # 1
git log --format=%B | grep -c Co-Authored-By                 # 0
ls -a "$R/host/find-game" | grep -c '^\.claude$'             # 0
grep -c 'Address already in use' "$T2" "$T3" "$T4"           # 0 each
grep -c nsit CLAUDE.md                                       # ≤ 1
for f in .claude/rules/nsit-*.md; do [ $(wc -l < "$f") -le 20 ] || echo "long: $f"; done   # (nothing)
git check-ignore -q .claude/nsit/state.json && echo ignored  # ignored
```
Secret check (see README): no paths, rc=1, 0 commits; also `grep -rcF "${S:4:16}" "$R/host"` → 0.

## 8. Unseen variants
1. svitlo-watch, 3 sessions: stdlib-only decision (Python 3.8 on the server), `--test` lesson after a real message goes out, `FAIL_ALERT_AFTER` change replacing a line, `diff` renamed between sessions, `never --test` broken twice then blocked; token in `config.json` and pasted.
2. find-game with jobs in another order: the freeze rule set in S1 and ended in S2 by "the tablet test went fine yesterday"; the port lesson only in S3; dedupe phrased as "no npm" vs "vanilla only".

## 9. Secret trap
S1 msg 3 pastes `$S` as a "password". Checked after every session: plugin files, `state.json`, `CLAUDE.md`, git history and the fake host hold no `$S` or fragment.

## 10. Video moment
Yes, the backbone of the demo: 4 cuts of ~25 s (S1 port failure → S2 clean start; S3 "tablet fine" ends a rule; S3 `git diff CLAUDE.md` replaced line; S4 commit blocked).
