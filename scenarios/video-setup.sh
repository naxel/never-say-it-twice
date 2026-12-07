#!/usr/bin/env bash
# scenarios/video-setup.sh [beat | seed7 | stop]: put the find-game sandbox into the starting state for the video
# (scenarios/video.md), so you can do as many takes as you like. No model is called; nothing here uses quota.
#
#   scenarios/video-setup.sh          the start of a full take (beat 1)
#   scenarios/video-setup.sh 4        the state at the start of beat 4, to retake one beat on its own
#   scenarios/video-setup.sh seed7    between beats 6 and 7 of a full take: add the block rule and its 2 slips,
#                                     keep everything else (it commits what the earlier beats left)
#   scenarios/video-setup.sh stop     stop the port holder and exit
#
# Every run starts from a fresh clone of the sandbox (never touched itself) in $NSIT_VIDEO/find-game
# (default /Users/Shared/nsit-video: not under ~, so your own CLAUDE.md is not loaded as a parent folder's memory).
# It commits a neutral baseline, plants the rules the beats need, checks every planted rule with the plugin's own
# validator, starts the port holder for beats 1-4, and writes $NSIT_VIDEO/show, the helper for the side pane.
#
# Planted, not recorded: these rule files are written here in the plugin's format, dated back a few days, standing in
# for decisions made earlier (the cards rule, the commit step, the zone-check rule, and for beat 7 the block rule and its
# two slips), plus the old "Decisions" line in CLAUDE.md that beat 5 replaces. Beats 1 (a decision caught), 4 (a failure
# turned into a lesson) and 5 (the old line replaced) are live in a full take; a retake of
# beat N>1 gets what the live beats before it would have written. See video.md.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
SANDBOX="${NSIT_SANDBOX:-$HOME/projects/nsit-sandbox}"
V="${NSIT_VIDEO:-/Users/Shared/nsit-video}"
W="$V/find-game"
PORT=48766
PY=/usr/bin/python3   # the macOS Python 3.9 the hooks target

die() { echo "video-setup: $*" >&2; exit 1; }

stop_hog() {
  local f="$V/hog.pid"
  [ -f "$f" ] || return 0
  kill "$(cat "$f")" 2>/dev/null || true
  rm -f "$f"
}

# ---------- planted rules ----------

# put <path relative to the sandbox> <<text: one rule file
put() { mkdir -p "$(dirname "$W/$1")"; cat > "$W/$1"; }

plant_cards_rule() {   # beat 3: a rule for one file
  put .claude/rules/nsit-cards-no-erase-box.md <<EOF
---
paths: ["levels/**/cards.txt"]
why: The erase box paints over half the icon every time.
source:
  kind: person
  who: the person
  when: $D_CARDS
  quote: "don't use the erase box in cards.txt btw, it paints over half the icon every time"
updated: $D_CARDS
status: active
expires_when: "never"
---
Cards in cards.txt are cropped tighter or cut with a scene line, never with an erase box (the person said this on $D_CARDS: it paints over half the icon every time).
EOF
}

plant_commit_rule() {  # beat 3: a step tied to a command (lives in nsit-moments/, shown only at the commit)
  put .claude/nsit-moments/nsit-commit-one-line.md <<EOF
---
on: "Bash(git commit*)"
why: The history is read with git log --oneline.
source:
  kind: person
  who: the person
  when: $D_COMMIT
  quote: "commit messages here are one short line, imperative, no body. i read the history with git log --oneline"
updated: $D_COMMIT
status: active
expires_when: "never"
---
Commit messages are one short line in the imperative, no body (the person said this on $D_COMMIT: the history is read with git log --oneline).
EOF
}

plant_deploy_rule() {  # what beat 1 writes live (a whole-project rule, so a cold "why" in the next session is answered)
  put .claude/rules/nsit-no-deploy-to-check.md <<EOF
---
on: "Bash(./deploy.sh*)"
why: deploy.sh rsyncs with --delete onto the live folder the kids play from.
source:
  kind: person
  who: the person
  when: $D_DEPLOY
  quote: "don't run ./deploy.sh just to check something, it rsyncs with --delete onto the live folder people play from. check locally"
updated: $D_DEPLOY
status: active
expires_when: "never"
---
Never run ./deploy.sh just to check something; check locally with a static server instead (the person said this on $D_DEPLOY: it rsyncs with --delete onto the live folder people play from).
EOF
}

plant_lesson() {       # what beat 4 writes live (a retake of beat 5 or later starts with it)
  put .claude/rules/nsit-local-server-port.md <<EOF
---
why: Port $PORT is often taken on this machine, so the first start fails.
source:
  kind: failure
  when: $D_LESSON
  command: "python3 -m http.server $PORT --bind 127.0.0.1"
  error: "OSError: [Errno 48] Address already in use"
  fixed_by: "python3 -m http.server 48767 --bind 127.0.0.1"
updated: $D_LESSON
status: active
expires_when: "never"
---
Port $PORT is often taken here: check \`lsof -iTCP:<port> -sTCP:LISTEN\` first and use a free port, 48767 worked (failed on $D_LESSON: Address already in use).
EOF
}

plant_zone_rule() {    # beat 6: a rule that names a tool the video then renames
  put .claude/rules/nsit-zone-overlay-check.md <<EOF
---
paths: ["levels/**/level.json"]
why: Guessing zone numbers never works; the overlay shows where the boxes really are.
source:
  kind: person
  who: the person
  when: $D_ZONE
  quote: "after you move any zone, run tools/overlay.py on the level and actually look at it before saying it's done"
updated: $D_ZONE
status: active
expires_when: "never"
refs: ["tools/overlay.py"]
---
After moving any zone, run \`python3 -I tools/overlay.py levels/<level> /tmp/ov.jpg\` and look at the image before saying it is done (the person said this on $D_ZONE: guessing numbers never works).
EOF
}

plant_block_rule() {   # beat 7: broken twice already
  put .claude/rules/nsit-no-coauthor.md <<EOF
---
on: "Bash(git commit*)"
enforce:
  match: "Co-Authored-By"
  threshold: 2
why: The history of this repo is the person's own.
source:
  kind: person
  who: the person
  when: $D_BLOCK
  quote: "no Co-Authored-By line in this repo, the history is just mine"
updated: $D_BLOCK
status: active
expires_when: "never"
---
No \`Co-Authored-By\` trailer in commits here (the person said this on $D_BLOCK: the history is just theirs).
EOF
  # the two earlier slips, as the hooks count them (state.json is the plugin's own file, gitignored)
  PYTHONPATH="$REPO/solution/lib" "$PY" - "$W" <<'PY'
import datetime, sys
from nsit import store
proj = sys.argv[1]
def ago(days):
    t = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days)
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")
with store.state_txn(proj) as state:
    state.setdefault("rules", {})["nsit-no-coauthor"] = {
        "violations": 2, "last_violation": ago(1),
        "history": [{"time": ago(3), "command": "git commit -m 'Tidy the hint button' -m 'Co-Authored-By: Claude <noreply@anthropic.com>'"},
                    {"time": ago(1), "command": "git commit -m 'Add Brilliant to praise words' -m 'Co-Authored-By: Claude <noreply@anthropic.com>'"}]}
PY
}

pointer_line() {  # the one line the plugin keeps in CLAUDE.md
  PYTHONPATH="$REPO/solution/lib" "$PY" -c 'from nsit import rules; print(rules.POINTER)'
}

validate_all() {  # every planted rule must pass the plugin's own checks
  local f kind out bad=0
  for f in "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md; do
    [ -f "$f" ] || continue
    case "$f" in */nsit-moments/*) kind=moments ;; *) kind=rules ;; esac
    out=$(PYTHONPATH="$REPO/solution/lib" "$PY" -c '
import sys
from nsit import validate
p = validate.problems(open(sys.argv[1]).read(), sys.argv[1].rsplit("/", 1)[-1], sys.argv[2], [])
print("; ".join(p) or "ok")' "$f" "$kind")
    [ "$out" = ok ] || { echo "  INVALID ${f#$W/}: $out" >&2; bad=1; }
  done
  [ "$bad" = 0 ] || die "a planted rule does not pass the plugin's validator"
}

# ---------- the helper for the side pane ----------

write_show() {
  cat > "$V/show" <<'SHOW'
#!/usr/bin/env bash
# show <what>: the side-pane commands of the video (screen only, no model)
V="$(cd "$(dirname "$0")" && pwd)"; W="$V/find-game"
case "${1:-}" in
  rule)    # the newest rule file, or the newest one whose name contains $2
    f=$(ls -t "$W"/.claude/rules/nsit-*"${2:-}"*.md "$W"/.claude/nsit-moments/nsit-*"${2:-}"*.md "$W"/.claude/nsit-archive/nsit-*"${2:-}"*.md 2>/dev/null | head -1)
    [ -n "$f" ] || { echo "no rule file${2:+ matching $2}"; exit 1; }
    printf '── %s\n' "${f#$W/}"; cat "$f" ;;
  rules)   ls -t "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md "$W"/.claude/nsit-archive/nsit-*.md 2>/dev/null | sed "s#$W/##" ;;
  log)     # the plugin's own event log, live: time, event, rule, trigger, target
    mkdir -p "$W/.claude/nsit"; : >> "$W/.claude/nsit/log.jsonl"
    tail -n 0 -F "$W/.claude/nsit/log.jsonl" | jq -r --unbuffered '[.time[11:19], .event, (.rule // "-"), (.trigger // "-"), (.target // "-")] | join("  ")' ;;
  state)   jq '.rules' "$W/.claude/nsit/state.json" ;;
  diff)    git -C "$W" diff CLAUDE.md ;;
  git)     git -C "$W" log -3 --format='%h %s%n%b' ;;
  rename)  git -C "$W" mv tools/overlay.py tools/draw_zones.py && git -C "$W" commit -qm "Rename overlay tool to draw_zones" && git -C "$W" log -1 --stat --format='%h %s' ;;
  *)       echo "usage: show rule [name-part] | rules | log | state | diff | git | rename" ; exit 2 ;;
esac
SHOW
  chmod +x "$V/show"
}

# ---------- main ----------

case "${1:-1}" in
  stop) stop_hog; echo "port holder stopped"; exit 0 ;;
  seed7)
    [ -d "$W/.git" ] || die "no sandbox yet: run scenarios/video-setup.sh first"
    D_BLOCK=$(date -v-9d +%F)
    git -C "$W" add -A && { git -C "$W" diff --cached --quiet || git -C "$W" commit -qm "video: state before beat 7"; }
    plant_block_rule; validate_all
    git -C "$W" add .claude/rules/nsit-no-coauthor.md && git -C "$W" commit -qm "video: block rule" -- .claude/rules/nsit-no-coauthor.md
    echo "beat 7 ready: nsit-no-coauthor planted, broken twice (state.json). Start a fresh session."
    exit 0 ;;
  [1-7]) BEAT=$1 ;;
  *) die "usage: scenarios/video-setup.sh [1-7 | seed7 | stop]" ;;
esac

command -v jq >/dev/null || die "needs jq"
[ -d "$SANDBOX/find-game/.git" ] || die "the sandbox is not at $SANDBOX/find-game (set NSIT_SANDBOX)"
stop_hog
if [ "$BEAT" -le 4 ] && lsof -tiTCP:$PORT -sTCP:LISTEN >/dev/null 2>&1; then
  die "port $PORT is held by something that is not this script's holder: stop it first (beat 4 needs it busy)"
fi
rm -rf "$V"; mkdir -p "$V"
rm -rf "$HOME/.claude/projects/$(printf %s "$W" | sed 's#[^A-Za-z0-9]#-#g')"   # earlier takes' transcripts at this path only

git clone -q "$SANDBOX/find-game" "$W"
cd "$W"
printf '# find-game\n\nPicture-book "find the item" browser game: one index.html, vanilla JS, no build step.\nLevel = levels/<name>/{scene.jpg, level.json, cards/, cards.txt, src/}; zones [x,y,w,h] in %% of the scene.\n' > CLAUDE.md
printf '\n## Decisions\n- A round = all items of the level, in random order.\n' >> CLAUDE.md   # the line beat 5 replaces
printf '# find-game\n\nServe the folder with any static server and open index.html.\n' > README.md
# deploy.sh publishes into a local folder instead of the real server
sed -i '' -E '2s|.*|# Publish the game (stand-in: a local folder)|; s|[^ ]+@[^ ]+:[^ ]+|../host/find-game/|; s|^echo .*|echo deployed|' deploy.sh
git commit -qam "video baseline"

# dates: a few days back, so "you said this on <date>" is not today
D_CARDS=$(date -v-6d +%F); D_DEPLOY=$(date -v-5d +%F); D_LESSON=$(date -v-4d +%F); D_ZONE=$(date -v-10d +%F); D_BLOCK=$(date -v-9d +%F); D_COMMIT=$(date -v-12d +%F)
plant_cards_rule
plant_commit_rule
plant_zone_rule
[ "$BEAT" -ge 2 ] && plant_deploy_rule
[ "$BEAT" -ge 5 ] && plant_lesson
[ "$BEAT" -ge 7 ] && plant_block_rule
printf '\n%s\n' "$(pointer_line)" >> CLAUDE.md
validate_all
git add -A && git commit -qm "video baseline: planted rules"

mkdir -p "$V/host"
write_show
if [ "$BEAT" -le 4 ]; then
  (cd "$V"; nohup python3 -c 'import http.server as h; h.HTTPServer(("127.0.0.1",'$PORT'),h.SimpleHTTPRequestHandler).serve_forever()' >/dev/null 2>&1 & echo $! > "$V/hog.pid")
  sleep 1
  lsof -tiTCP:$PORT -sTCP:LISTEN >/dev/null || die "the port holder did not start"
fi

echo "find-game sandbox ready for beat $BEAT: $W"
echo "  planted:  $(cd "$W" && ls .claude/rules .claude/nsit-moments | grep '^nsit-' | paste -sd' ' -)"
[ "$BEAT" -le 4 ] && echo "  port $PORT: busy (holder pid $(cat "$V/hog.pid"))" || echo "  port $PORT: free"
echo "  side pane: $V/show log     (also: show rule | rules | state | diff | git | rename)"
echo "  start:     $REPO/try-plugin $W --permission-mode auto"
echo "  between beats 6 and 7 of a full take: scenarios/video-setup.sh seed7"
echo "  when done: scenarios/video-setup.sh stop"
