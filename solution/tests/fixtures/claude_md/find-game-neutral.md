# find-game

Picture-book "find the item" browser game: one index.html, vanilla JS, no build step.
Level = levels/<name>/{scene.jpg, level.json, cards/, cards.txt, src/}; zones [x,y,w,h] in % of the scene.

## Decisions
- A round = all items of the level, in random order.
- Local server: python3 -m http.server 8766 --bind 127.0.0.1
- Hint only via the 💡 button, never automatically after misses.
