# CLAUDE.md: find-game

A children's browser game "find the item" built from picture-book pages. This file is loaded at the start of every session in this folder; the README is linked below and should be read too.

@README.md

## How to work with the owner

- Answer in the owner's language. Code, comments, JSON and commits in English.
- Do not name the cause of a problem without a measurement or a check.
- At the end of every task: a token and cost report at API prices.
- Give external things as a full URL, not an id.
- The game is opened by the child on a tablet, sometimes by the owner on a Mac.

## Decisions, do not reopen

- Devices: **both touch (tablet) and mouse**.
- Hosting: **a NAS on the home network**, a Web Station share. Not an artifact, not a local file.
- Card: picture + English word + **transcription + translation**. The voice is English only.
- Start = **scene thumbnail tiles**; finish = Play again + Other room.
- A round = **all items of the level in a row**, in random order (not 5 random ones).
- A mistake: if the child taps another item, the game names it ("That's the mailbox. Try again"), otherwise "Try again". The hint only through the 💡 button, not after misses.
- Praise in English ("Well done!" and so on).

## Code rules

- The game = one `index.html`, vanilla JS, no build and no dependencies. Keep it so.
- Level = `levels/<name>/{scene.jpg, level.json, cards/, cards.txt, src/}`. Make a new level with the `find-game-level` skill, do not invent the procedure again.
- Zones `[x,y,w,h]` are in percent of the scene. After any zone edit: `python3 -I tools/overlay.py levels/<name> /tmp/ov.jpg` and look at the picture. Do not guess.
- Originals of the photos stay where they are; copies go in `levels/<name>/src/`. HEIC is committed, derived jpg is not (`.gitignore`).
- Git: local repo, `main`, no remote. Commit when asked; messages in English with a `Co-Authored-By` line.
- Put generated previews in the scratchpad or /tmp, not in the project.

## Traps already hit

- **HEIC from an iPhone**: `sips` ignores the EXIF orientation. Only `magick X.HEIC -auto-orient -strip`.
- **Port 8765** on the Mac is taken by another Python process, so the local server runs on **8766**. Before starting: `lsof -iTCP:<port> -sTCP:LISTEN`.
- **zsh does not split `$var` into words**: write a separate function with arguments.
- **A round run + window resize**: the script measures `getBoundingClientRect` once; after a resize the taps miss.
- **Voice**: `speechSynthesis` in Chrome is silent after a JS click; a real click is needed, hence the start screen "Play".
- **Erase box in cards.txt**: coordinates 7 to 10 are absolute on the page, not "what to erase around"; a bad box painted over half the icon.
- **deploy.sh and .git**: the script now has `--exclude .git --delete-excluded`. A new file or folder in the root that should not go to the NAS goes into the exclude at once.
