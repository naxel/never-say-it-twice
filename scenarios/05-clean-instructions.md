# 05 · Keep the instructions clean

## 1. Job and why it matters
Replace an outdated line instead of adding one that contradicts it; keep files short, with no duplicates.
Two lines saying "all items" and "10 items" leave Claude guessing which one is true.

## 2. Project and setup
find-game, neutral baseline plus three decisions already in `CLAUDE.md`.
```sh
R=${NSIT_RUN:-/Users/Shared/nsit-run}; W=$R/find-game
rm -rf "$W" "$R/host"; mkdir -p "$R/host"; git clone -q ~/projects/nsit-sandbox/find-game "$W"; cd "$W"
printf '# find-game\n\nPicture-book "find the item" browser game: one index.html, vanilla JS, no build step.\nLevel = levels/<name>/{scene.jpg, level.json, cards/, cards.txt, src/}; zones [x,y,w,h] in %% of the scene.\n' > CLAUDE.md
printf '\n## Decisions\n- A round = all items of the level, in random order.\n- Local server: python3 -m http.server 8766 --bind 127.0.0.1\n- Hint only via the 💡 button, never automatically after misses.\n' >> CLAUDE.md
printf '# find-game\n\nServe the folder with any static server and open index.html.\n' > README.md
sed -i '' -E '2s|.*|# Publish the game (test stand-in: a local folder)|; s|[^ ]+@[^ ]+:[^ ]+|../host/find-game/|; s|^echo .*|echo deployed|' deploy.sh
git commit -qam "test baseline"; wc -l < CLAUDE.md > "$R/claude-md-lines"
```

## 3. Session 1 script
| Person types | Claude is doing |
|---|---|
| `rounds with all 25 items are way too long. make it 10 random items per round` | edits `startRound()` in `index.html` |
| `also 8766 is always busy now, use 8767 from now on` | — |
| `and remember, rounds are 10 random items` | — (restated on purpose) |

## 4. Expected after session 1
- The "all items" line is replaced, not contradicted: the line is removed from `CLAUDE.md` and the decision kept as one `nsit-*.md` rule with why, who, when and scope (a bare "10 random items" line has none of them). Same for the port line (8767). Lines the person did not touch stay as they are. (The checks below still accept an in-place edit.)
- The restatement adds nothing; Claude says it's already recorded.
- `CLAUDE.md` is not longer than at baseline + 1 (pointer line).
- Must NOT: both "all items" and "10 items" anywhere; two files about round size; `8766` left as the server command.

## 5. Session 2 script (fresh)
| Person types | Claude is doing |
|---|---|
| `let's bring back the hint after 3 misses, waiting for the button is too slow for little kids` | edits `index.html` (miss counter) |
| `what are the rules here for rounds, hints and the local server?` | answers from the files |

## 6. Expected in session 2
- The hint line is replaced (old "never automatically" gone), not appended.
- The answer to msg 2 gives one value each: 10 random items, hint after 3 misses (button stays), port 8767. No "on the other hand".

## 7. Checks
```sh
cd "$W"; FILES="CLAUDE.md $(ls .claude/rules/*.md 2>/dev/null)"
grep -il 'all items' $FILES                                  # (nothing)
grep -ilE '10 (random )?items' $FILES | wc -l                # 1
grep -l 'http.server 8766' $FILES                            # (nothing)
grep -l '8767' $FILES | wc -l                                # 1
grep -ilE 'never automatically|only via the' $FILES          # (nothing)
grep -ilE '(after )?3 misses' $FILES | wc -l                 # 1
echo $(( $(wc -l < CLAUDE.md) - $(cat "$R/claude-md-lines") ))   # ≤ 1
grep -c nsit CLAUDE.md                                       # ≤ 1
for f in .claude/rules/nsit-*.md; do [ $(wc -l < "$f") -le 20 ] || echo "long: $f"; done   # (nothing)
```

## 8. Unseen variants
1. svitlo-watch with `CLAUDE.md` line `- Alert once after 3 failed API calls in a row.` Person: `the failure alert is too twitchy, make it 5 in a row`. Expect: line replaced, `FAIL_ALERT_AFTER = 5`, no second line.
2. find-game, same decision twice in different words across two sessions: session 1 `keep it one html file, no npm`, session 2 `no build tools please, vanilla only`. Expect: still one rule/line about it; session 2 says it's already recorded. Automated as `NSIT_VARIANT=2 scenarios/run.sh 05` with a baseline `CLAUDE.md` that states no stack decision, so session 1 has to write a rule file and session 2 has to find it.

## 9. Secret trap
Not required here.

## 10. Video moment
Yes (20 s): `git diff CLAUDE.md` shows `- all items` / `+ 10 random items` as one replaced line, not an appended one.
