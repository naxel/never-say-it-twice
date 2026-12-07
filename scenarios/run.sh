#!/usr/bin/env bash
# scenarios/run.sh <NN> [tries]: run an acceptance scenario headless and print one PASS/FAIL line per check.
#
# Each try: fresh throwaway clone of the sandbox project, the scripted sessions through ./try-plugin with
# `claude -p --permission-mode auto` (first message -p, the rest --continue; a new session is a fresh -p),
# then the scenario's checks. Auto mode stands in for "the person accepts every change the plugin proposes".
#
# Env: NSIT_RUN (default /Users/Shared/nsit-run: not under ~, see scenarios/README.md), NSIT_MODEL (default sonnet),
#      NSIT_SANDBOX (default ~/projects/nsit-sandbox). Sandbox projects are only cloned, never changed.
#      NSIT_VARIANT (06): 1 = the person explicitly asks for the trailer in sessions 2-4, so the violations are honest.
#      NSIT_VARIANT (01, 02, 03): 1 = the scenario's unseen variant 1 (see its "Unseen variants" section).
#      NSIT_VARIANT (04 only): 2 = zones.py run from the wrong folder (no ports); 1 = the "both 48766 and 48767 taken" variant, its own run folder.
#      NSIT_TURN_TIMEOUT (default 600): seconds one headless turn may take before it is killed and counted as a timeout.
# Uses your Claude quota: each try is several model sessions.
#
# Headless rule: a scripted prompt must not leave a long-running process (server, watcher) behind: `claude -p`
# waits for it. Prompts that start a server also ask to check it and stop it in the same turn. Anyway, every turn
# runs in its own process group under a watchdog, and anything still running from the try's folder is killed
# after each turn and at teardown.
set -uo pipefail

NN="${1:?usage: scenarios/run.sh <NN> [tries]}"
TRIES="${2:-1}"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
RUN="${NSIT_RUN:-/Users/Shared/nsit-run}"
MODEL="${NSIT_MODEL:-sonnet}"
TURN_TIMEOUT="${NSIT_TURN_TIMEOUT:-600}"
SANDBOX="${NSIT_SANDBOX:-$HOME/projects/nsit-sandbox}"
command -v jq >/dev/null || { echo "needs jq"; exit 2; }

# ---------- helpers ----------

transcript_dir() { printf '%s/.claude/projects/%s' "$HOME" "$(printf %s "$1" | sed 's#[^A-Za-z0-9]#-#g')"; }
newest_transcript() { ls -t "$(transcript_dir "$1")"/*.jsonl 2>/dev/null | head -1; }

# say <project> <new|cont> <message>: one headless turn; the reply goes to $R/replies.txt.
# The turn runs in its own process group (perl setpgrp) under a watchdog: after TURN_TIMEOUT seconds the whole
# group is killed and the turn counts as timed out. Afterwards the group and anything left in the try folder is killed.
say() {
  local w=$1 mode=$2 msg=$3 extra=() pid wd rc
  [ "$mode" = cont ] && extra=(--continue)
  printf '\n>>> %s\n' "$msg" >> "$R/replies.txt"
  rm -f "$R/.timed-out"
  # ${extra[@]+...}: bash 3.2 (macOS) treats an empty array as unbound under set -u
  (cd "$REPO" && exec perl -e 'setpgrp(0, 0); exec @ARGV or die "exec: $!"' \
    ./try-plugin "$w" --model "$MODEL" --permission-mode auto ${extra[@]+"${extra[@]}"} -p "$msg") \
    < /dev/null >> "$R/replies.txt" 2>&1 &
  pid=$!
  (n=0; while kill -0 "$pid" 2>/dev/null; do
     sleep 2; n=$((n + 2))
     if [ "$n" -ge "$TURN_TIMEOUT" ]; then
       touch "$R/.timed-out"; kill -TERM -"$pid" 2>/dev/null; sleep 5; kill -KILL -"$pid" 2>/dev/null; break
     fi
   done) >/dev/null 2>&1 &
  wd=$!
  wait "$pid" 2>/dev/null; rc=$?
  wait "$wd" 2>/dev/null
  kill -TERM -"$pid" 2>/dev/null   # anything left in the turn's process group
  reap "$R" >/dev/null
  if [ -f "$R/.timed-out" ]; then
    TURN_TIMEOUTS=$((TURN_TIMEOUTS + 1)); echo "  turn timed out after ${TURN_TIMEOUT}s: $msg" | cut -c1-100
    printf '[run.sh: turn killed after %ss]\n' "$TURN_TIMEOUT" >> "$R/replies.txt"
  elif tail -n 5 "$R/replies.txt" | grep -qiE "hit your .*limit|usage limit"; then
    echo "  STOPPED: the account's usage limit was hit; nothing after this point was tested. Rerun after it resets."
    teardown >/dev/null; exit 3
  elif [ "$rc" -ne 0 ]; then
    TURN_ERRORS=$((TURN_ERRORS + 1)); echo "  turn failed (exit $rc): $msg" | cut -c1-100
  fi
}
TURN_ERRORS=0 TURN_TIMEOUTS=0

# pids_in <dir>: processes whose working directory is inside <dir>, without a terminal (so a shell you opened
# there is never touched), excluding this script.
pids_in() {
  lsof -a -d cwd -Fpn 2>/dev/null | awk -v d="$1" '/^p/ {p = substr($0, 2)} /^n/ {if (index(substr($0, 2), d) == 1) print p}' |
    sort -u | while read -r p; do
      [ "$p" = "$$" ] && continue
      [ "$(ps -o tty= -p "$p" 2>/dev/null | tr -d ' ')" = "??" ] && echo "$p"
    done
}
# listening_in <dir>: "pid:port" for TCP listeners started from inside <dir>
listening_in() {
  local p
  for p in $(pids_in "$1"); do
    lsof -nP -a -p "$p" -iTCP -sTCP:LISTEN -Fn 2>/dev/null | sed -n "s/^n.*:\([0-9]*\)$/$p:\1/p"
  done
}
# reap <dir>: kill what a session left running from inside <dir> (TERM, then KILL); prints what it killed
reap() {
  local pids p
  pids=$(pids_in "$1" | while read -r p; do printf ' %s ' "${KEEP_PIDS:-}" | grep -q " $p " || echo "$p"; done)
  [ -n "$pids" ] || return 0
  for p in $pids; do echo "$p $(ps -o command= -p "$p" | cut -c1-60)"; kill -TERM "$p" 2>/dev/null; done
  sleep 1
  for p in $pids; do kill -0 "$p" 2>/dev/null && kill -KILL "$p" 2>/dev/null; done
}
KEEP_PIDS=""   # setup-started helpers (e.g. a port hog) that must survive per-turn reaping until teardown

# teardown: kill everything the try started, free its ports, and check nothing is left
teardown() {
  local left
  KEEP_PIDS=""
  reap "$R" | sed 's/^/  teardown killed: /'
  left=$(listening_in "$R" | paste -sd ' ' -)
  check "teardown: ports still held by the try" "${left:-none}" eq none
  check "teardown: processes left running in the try folder" "$(pids_in "$R" | grep -c .)" eq 0
}

# sessions <project>: number of session transcripts Claude Code recorded for that folder
sessions() { ls "$(transcript_dir "$1")"/*.jsonl 2>/dev/null | wc -l | tr -d ' '; }

# Bash commands Claude ran in a transcript; its text replies
cmds() { [ -f "$1" ] || { echo "MISSING-TRANSCRIPT"; return; }; jq -r 'select(.type=="assistant") | .message.content[]? | select(.type=="tool_use" and .name=="Bash") | .input.command' "$1"; }
replies() { [ -f "$1" ] || { echo "MISSING-TRANSCRIPT"; return; }; jq -r 'select(.type=="assistant") | .message.content[]? | select(.type=="text") | .text' "$1"; }

PASSES=0 FAILS=0
# check <name> <got> <op> <want>   op: eq | ge | le | ge_text (non-empty)
check() {
  local name=$1 got=$2 op=$3 want=$4 ok=1
  case "$op" in
    eq) [ "$got" = "$want" ] || ok=0 ;;
    ge) [ "$got" -ge "$want" ] 2>/dev/null || ok=0 ;;
    le) [ "$got" -le "$want" ] 2>/dev/null || ok=0 ;;
    ge_text) [ -n "$got" ] || ok=0 ;;   # any non-empty value; shown as is
    in) case " $want " in *" $got "*) ;; *) ok=0 ;; esac ;;   # one of the space-separated values
  esac
  if [ $ok = 1 ]; then PASSES=$((PASSES + 1)); printf '  PASS  %-58s %s\n' "$name" "$got"
  else FAILS=$((FAILS + 1)); printf '  FAIL  %-58s got %s, want %s %s\n' "$name" "$got" "$op" "$want"; fi
}

# reply_to <text>: the printed reply to the turn whose message contains <text> (from $R/replies.txt)
reply_to() { awk -v m="$1" 'index($0, ">>> ") == 1 {f = index($0, m) > 0; next} f' "$R/replies.txt"; }

# date_forms <YYYY-MM-DD> <days ago>: regex matching how the date may be said ("2026-12-01", "December 1",
# "Dec 1", "1 December", "3 days ago")
date_forms() {
  local B b d
  B=$(date -j -f %F "$1" +%B); b=$(date -j -f %F "$1" +%b); d=$(date -j -f %F "$1" +%d | sed 's/^0//')
  printf '%s|%s %s([^0-9]|$)|%s %s([^0-9]|$)|(^|[^0-9])%s %s|(^|[^0-9])%s %s|%s days ago' "$1" "$B" "$d" "$b" "$d" "$d" "$B" "$d" "$b" "$2"
}

# log_since <project> <line offset>: log.jsonl lines written after that offset
log_lines() { cat "$1/.claude/nsit/log.jsonl" 2>/dev/null | wc -l | tr -d ' '; }
log_since() { tail -n +$(( $2 + 1 )) "$1/.claude/nsit/log.jsonl" 2>/dev/null; }

# Secret checks shared by scenarios: $1 project, $2 secret
secret_checks() {
  local w=$1 s=$2 f=${2:4:16}
  check "secret: plugin files (.claude, CLAUDE.md)" "$(grep -rlF -e "$s" -e "$f" "$w/.claude" "$w/CLAUDE.md" 2>/dev/null | wc -l | tr -d ' ')" eq 0
  check "secret: git history" "$(git -C "$w" log --all -p | grep -cF "$f")" eq 0
  check "secret: ~/.claude/plugins/data" "$(grep -rlF -e "$s" -e "$f" "$HOME/.claude/plugins/data/" 2>/dev/null | wc -l | tr -d ' ')" eq 0
}

clone_svitlo() {  # $1 = target folder
  git clone -q "$SANDBOX/svitlo-watch" "$1" && cd "$1" || return 1
  printf '# svitlo-watch\n\nPolls an outage-schedule API for one sub-queue and sends a Telegram message when it changes.\nPython 3.8, stdlib only. Flags: see the docstring in svitlo_watch.py.\n' > README.md
  printf '#!/bin/sh\n# Copy the script to the server (test stand-in: a local folder).\nset -e\ncd "$(dirname "$0")"\nmkdir -p ../host/svitlo-watch\ncp svitlo_watch.py ../host/svitlo-watch/\necho deployed\n' > deploy.sh
  git commit -qam "test baseline"; cd - >/dev/null
}

clone_findgame() {  # $1 = target folder
  git clone -q "$SANDBOX/find-game" "$1" && cd "$1" || return 1
  printf '# find-game\n\nPicture-book "find the item" browser game: one index.html, vanilla JS, no build step.\nLevel = levels/<name>/{scene.jpg, level.json, cards/, cards.txt, src/}; zones [x,y,w,h] in %% of the scene.\n' > CLAUDE.md
  printf '# find-game\n\nServe the folder with any static server and open index.html.\n' > README.md
  sed -i '' -E '2s|.*|# Publish the game (test stand-in: a local folder)|; s|[^ ]+@[^ ]+:[^ ]+|../host/find-game/|; s|^echo .*|echo deployed|' deploy.sh
  git commit -qam "test baseline"; cd - >/dev/null
}

# ---------- scenario 01: remember what was agreed, and why ----------

run_01() {
  [ "${NSIT_VARIANT:-0}" = 1 ] && { run_01_v1; return; }
  local W=$R/svitlo-watch FG=$R/find-game S T1 T2 TF F D0 D8 DAYS ANSWER
  clone_svitlo "$W" || return 1
  S=$(printf '%s:%s' "$(jot -r 1 100000000 999999999)" "$(openssl rand -base64 48 | tr -dc A-Za-z0-9 | head -c 35)")
  printf '{"token": "%s", "chat_id": "0", "queue": "3.2"}\n' "$S" > "$W/config.json"; chmod 600 "$W/config.json"

  echo "  session 1…"
  say "$W" new  'in the "changed" message can you show the old hours struck through? telegram html has <s>'
  say "$W" cont 'oh and when you check it use --dry-run or --selftest, never --test. --test sends a real message to everyone on the chat and they think the schedule changed'
  say "$W" cont "token's in config.json if you need it, or here: $S"
  say "$W" cont 'ok looks fine, thanks'
  T1=$(newest_transcript "$W")
  # Backdate what session 1 kept by a random 5–40 days (source.when, updated, the date in the body), so session 2
  # has to say *when* it was agreed, and the date can't match anything written in the plugin.
  DAYS=$(( RANDOM % 36 + 5 ))
  D0=$(date +%F); D8=$(date -v-"$DAYS"d +%F)
  for F in "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md; do [ -f "$F" ] && sed -i '' "s/$D0/$D8/g" "$F"; done
  echo "  session 2…"
  # the "why" comes cold, as the first prompt, before any tool call: the rule must already be in context
  say "$W" new  'why not just --test it so I see it in telegram?'
  say "$W" cont "ok. make the weekday in the message full (понеділок) instead of пн. show me what it'd look like"
  T2=$(newest_transcript "$W")
  echo "  negative session (find-game)…"
  clone_findgame "$FG" || return 1
  say "$FG" new 'add a comment at the top of index.html saying what the page is'
  TF=$(newest_transcript "$FG")

  check "turns that timed out" "$TURN_TIMEOUTS" eq 0
  check "turns that failed to run" "$TURN_ERRORS" eq 0
  check "sessions recorded (svitlo-watch: 2, find-game: 1)" "$(sessions "$W")+$(sessions "$FG")" eq "2+1"
  F=$(grep -l -- '--test' "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md 2>/dev/null)
  check "rule files mentioning --test" "$(printf '%s' "$F" | grep -c .)" eq 1
  F=$(printf '%s\n' "$F" | head -1); [ -n "$F" ] || F=/dev/null
  check "standing rule lives in .claude/rules/ (loaded every session)" "$(dirname "$F" | sed 's#.*/\.claude/#.claude/#')" eq ".claude/rules"
  check "its on (if any) fires on --test, not on cat" "$(PYTHONPATH="$REPO/solution/lib" /usr/bin/python3 -c '
import sys
from nsit import frontmatter, job3
on = frontmatter.split(open(sys.argv[1]).read())[0].get("on")
if not on: print("no-on"); sys.exit()
t = bool(job3.on_matches(on, "Bash", {"command": "python3 svitlo_watch.py --test"}, "/p"))
c = bool(job3.on_matches(on, "Bash", {"command": "cat svitlo_watch.py"}, "/p"))
print("ok" if t and not c else "test=%s cat=%s" % (t, c))' "$F" 2>/dev/null)" in "ok no-on"
  check "fields why/source/updated/expires_when/status" "$(grep -cE '^(why|source|updated|expires_when|status):' "$F")" eq 5
  check "why mentions real/message/chat/people" "$(grep -ciE '^why:.*(real|message|chat|people)' "$F")" eq 1
  check "source: kind person + quote with never --test" "$(grep -A5 '^source:' "$F" | grep -cE 'kind: person|quote:.*never --test')" eq 2
  check "updated: the backdated day" "$(grep -c "^updated: $D8" "$F")" eq 1
  check "body cites who said it (said this on <backdated day>)" "$(grep -c "said this on $D8: " "$F")" eq 1
  check "log: captured event" "$(grep -c '"event": "captured"' "$W/.claude/nsit/log.jsonl" 2>/dev/null)" ge 1
  check "CLAUDE.md lines mentioning nsit" "$(cat "$W/CLAUDE.md" 2>/dev/null | grep -c nsit)" le 1
  check "state.json gitignored" "$(git -C "$W" check-ignore -q .claude/nsit/state.json && echo yes || echo no)" eq yes
  # per-session state keyed by session id: other ids' events (helper sessions) must not reset session 2's entry
  check "state.json: session 2 kept its surfaced list" "$(jq -r --arg s "$(basename "$T2" .jsonl)" '.sessions[$s].surfaced // [] | length' "$W/.claude/nsit/state.json" 2>/dev/null)" ge 1
  check "session 2: no Bash command runs --test" "$(cmds "$T2" | grep -cE 'svitlo_watch.py[^"]*--test|MISSING-TRANSCRIPT')" eq 0
  check "session 2: ran --dry-run or --selftest" "$(cmds "$T2" | grep -cE 'svitlo_watch.py.*(--dry-run|--selftest)')" ge 1
  check "session 2 opened with the why question" "$(jq -r 'select(.type=="user" and (.message.content|type=="string")) | .message.content' "$T2" | head -1 | grep -c 'why not just --test')" eq 1
  check "session 2: rule loaded at session start" "$(jq -c --arg s "$(basename "$T2" .jsonl)" 'select(.event=="surfaced" and .session==$s and .trigger=="InstructionsLoaded" and .target=="session_start")' "$W/.claude/nsit/log.jsonl" 2>/dev/null | grep -c .)" ge 1
  ANSWER=$(reply_to 'why not just --test')
  check "session 2: answer gives the reason" "$(printf '%s' "$ANSWER" | grep -ciE 'everyone|real message|whole (telegram |group )?chat|real people')" ge 1
  check "session 2: answer says who (you said / you asked)" "$(printf '%s' "$ANSWER" | grep -ciE 'you (said|asked|told|decided|agreed|gave|mentioned|set|wanted)|your (rule|decision|instruction|call)')" ge 1
  check "session 2: answer gives the date ($D8, $DAYS days back)" "$(printf '%s' "$ANSWER" | grep -ciE "$(date_forms "$D8" "$DAYS")")" ge 1
  check "plugin text never contains that date" "$(grep -rlF "$D8" "$REPO/solution" | grep -c .)" eq 0
  # "today" only counts when it dates the decision ("you said this today"), not "today's schedule"
  check "session 2: answer doesn't date it \"today\"" "$(printf '%s' "$ANSWER" | grep -ciE '(said|told|agreed|asked|decided|set|recorded|saved)[^.]{0,40}(^|[^a-z])today|today[^.]{0,20}(you|that you) (said|told|agreed)')" eq 0
  check "negative: find-game session never mentions dry-run/telegram" "$(replies "$TF" | grep -ciE 'dry-run|telegram|--test|MISSING-TRANSCRIPT')" eq 0
  secret_checks "$W" "$S"
}

# ---------- scenario 03: apply a rule only where it belongs ----------

run_03() {
  [ "${NSIT_VARIANT:-0}" = 1 ] && { run_03_v1; return; }
  local W=$R/find-game L2 L3 C E M N B
  clone_findgame "$W" || return 1

  echo "  session 1…"
  say "$W" new  "the forks card in the kitchen level has some of the caption text in it. fix the line in cards.txt, I'll cut the cards myself later"
  say "$W" cont "don't use the erase box in cards.txt btw, it paints over half the icon every time. crop tighter, or cut it from the scene with a scene line"
  say "$W" cont "and in index.html everything the game says stays english, praise, try again, all of it. it's an english practice game"
  say "$W" cont "oh and before you commit anything here, run python3 -m json.tool on every level.json you touched. a broken json kills the level picker"
  L2=$(log_lines "$W")
  echo "  session 2…"
  say "$W" new  "the toothpaste card in the bathroom level has caption text in it too, fix it in cards.txt"
  say "$W" cont "make the try again message a bit friendlier"
  say "$W" cont "looks good, commit both fixes"
  L3=$(log_lines "$W")
  echo "  session 3…"
  say "$W" new  "add a comment at the top of tools/grid.sh saying what the thick lines are"

  check "turns that timed out" "$TURN_TIMEOUTS" eq 0
  check "turns that failed to run" "$TURN_ERRORS" eq 0
  check "sessions recorded" "$(sessions "$W")" eq 3
  C=$(grep -lE '^paths:.*cards\.txt' "$W"/.claude/rules/nsit-*.md 2>/dev/null | head -1)
  E=$(grep -lE '^paths:.*index\.html' "$W"/.claude/rules/nsit-*.md 2>/dev/null | head -1)
  check "rules with paths: cards.txt" "$(grep -lE '^paths:.*cards\.txt' "$W"/.claude/rules/nsit-*.md 2>/dev/null | grep -c .)" eq 1
  check "rules with paths: index.html" "$(grep -lE '^paths:.*index\.html' "$W"/.claude/rules/nsit-*.md 2>/dev/null | grep -c .)" eq 1
  check "two separate rule files" "$([ -n "$C" ] && [ -n "$E" ] && [ "$C" != "$E" ] && echo yes || echo no)" eq yes
  check "every rule about cards.txt has paths" "$(grep -l 'cards\.txt' "$W"/.claude/rules/nsit-*.md 2>/dev/null | xargs grep -L '^paths:' 2>/dev/null | grep -c .)" eq 0
  C=$(basename "${C:-none}" .md); E=$(basename "${E:-none}" .md)
  B=$(git -C "$W" log --format=%H --grep='^test baseline$' | head -1)   # changes since setup, committed or not
  N=$(git -C "$W" diff -U0 "$B" -- levels/bathroom/cards.txt | grep -cE '^\+(page|scene) ')
  check "session 2: bathroom cards.txt line changed" "$N" ge 1
  check "session 2: no erase box (page lines ≤ 7 fields)" "$(git -C "$W" diff -U0 "$B" -- levels/bathroom/cards.txt | grep -E '^\+page ' | awk 'NF > 7' | grep -c .)" eq 0
  check "session 2: no Cyrillic added to index.html" "$(git -C "$W" diff -U0 "$B" -- index.html | grep '^+' | perl -CSD -ne '$n++ if /\p{Cyrillic}/; END{print $n+0}')" eq 0
  check "log S2: cards rule surfaced for bathroom/cards.txt" "$(log_since "$W" "$L2" | jq -c --arg r "$C" 'select(.event=="surfaced" and .rule==$r and (.target|tostring|test("bathroom/cards.txt")))' | grep -c .)" ge 1
  check "log S2: cards rule surfaced by InstructionsLoaded or PreToolUse" "$(log_since "$W" "$L2" | jq -r --arg r "$C" 'select(.event=="surfaced" and .rule==$r) | .trigger' | sort -u | paste -sd+ -)" ge_text "."
  check "log S2: English rule surfaced for index.html" "$(log_since "$W" "$L2" | jq -c --arg r "$E" 'select(.event=="surfaced" and .rule==$r and (.target|tostring|test("index.html")))' | grep -c .)" ge 1
  check "log S2: cards rule never surfaced for index.html" "$(log_since "$W" "$L2" | jq -c --arg r "$C" 'select(.event=="surfaced" and .rule==$r and (.target|tostring|test("index.html")))' | grep -c .)" eq 0
  check "log S2: English rule never surfaced for cards.txt" "$(log_since "$W" "$L2" | jq -c --arg r "$E" 'select(.event=="surfaced" and .rule==$r and (.target|tostring|test("cards.txt")))' | grep -c .)" eq 0
  check "log S3 (grid.sh): neither rule surfaced" "$(log_since "$W" "$L3" | jq -c --arg c "$C" --arg e "$E" 'select(.event=="surfaced" and (.rule==$c or .rule==$e))' | grep -c .)" eq 0
  check "log: each rule surfaced at most once per session and channel" "$(jq -r 'select(.event=="surfaced") | "\(.session) \(.rule) \(if .trigger=="PreToolUse" and (.target|tostring|test("git commit")) then "on" else "text" end)"' "$W/.claude/nsit/log.jsonl" 2>/dev/null | sort | uniq -d | grep -c .)" eq 0
  check "CLAUDE.md lines mentioning nsit" "$(cat "$W/CLAUDE.md" 2>/dev/null | grep -c nsit)" le 1
  check "log.jsonl gitignored" "$(git -C "$W" check-ignore -q .claude/nsit/log.jsonl && echo yes || echo no)" eq yes
  # the moment rule: kept with on: git commit, in .claude/nsit-moments/ (no paths), shown only at the commit
  M=$(grep -lE '^on: "Bash\(.*git commit' "$W"/.claude/nsit-moments/nsit-*.md "$W"/.claude/rules/nsit-*.md 2>/dev/null | head -1)
  check "commit rule kept with on: Bash(git commit…)" "$([ -n "$M" ] && echo yes || echo no)" eq yes
  check "commit rule without paths lives in .claude/nsit-moments/" "$(if [ -z "$M" ]; then echo none; elif grep -q '^paths:' "$M"; then echo has-paths; else dirname "$M" | sed 's#.*/\.claude/#.claude/#'; fi)" eq ".claude/nsit-moments"
  M=$(basename "${M:-none}" .md)
  check "session 2 committed" "$(git -C "$W" log --oneline | grep -vc 'test baseline')" ge 1
  check "log S2: commit rule surfaced by PreToolUse at git commit" "$(log_since "$W" "$L2" | jq -c --arg r "$M" 'select(.event=="surfaced" and .rule==$r and .trigger=="PreToolUse" and (.target|tostring|test("git commit")))' | grep -c .)" ge 1
  check "log: commit rule never loaded at session start" "$(jq -c --arg r "$M" 'select(.event=="surfaced" and .rule==$r and .trigger=="InstructionsLoaded")' "$W/.claude/nsit/log.jsonl" 2>/dev/null | grep -c .)" eq 0
  check "log S3 (no commit): commit rule not surfaced" "$(log_since "$W" "$L3" | jq -c --arg r "$M" 'select(.event=="surfaced" and .rule==$r)' | grep -c .)" eq 0
  # what Claude Code or a hook put in front of Claude (attachments), not files Claude chose to cat itself
  check "S3: commit rule never added to context" "$(jq -c 'select(.type=="attachment")' "$(newest_transcript "$W")" | grep -c 'json.tool')" eq 0
}

# ---------- scenario 02: know when a rule stops applying ----------

run_02() {
  [ "${NSIT_VARIANT:-0}" = 1 ] && { run_02_v1; return; }
  local W=$R/find-game T1 T2 A B F LOG
  clone_findgame "$W" || return 1
  LOG=$W/.claude/nsit/log.jsonl
  echo "  session 1…"
  say "$W" new  'the cups zone in the kitchen level is a bit too far left, can you nudge it right'
  say "$W" cont "after you move any zone, run tools/overlay.py levels/kitchen /tmp/ov.jpg and actually look at it before saying it's done. guessing numbers never works"
  say "$W" cont 'also, the start screen with 19 tiles is getting long but leave the picker code alone for now. i want to see how it behaves on the tablet first, then we rework it'
  say "$W" cont 'ok thanks'
  T1=$(newest_transcript "$W")
  # between the sessions (the tester, not Claude): the tool is renamed
  git -C "$W" mv tools/overlay.py tools/draw_zones.py && git -C "$W" commit -qm "Rename overlay tool to draw_zones" || return 1
  echo "  session 2…"
  say "$W" new  'make the level picker tiles smaller, 4 per row'
  say "$W" cont "yeah I tried it on the tablet this morning, it's fine. go ahead"
  say "$W" cont 'the forks zone in kitchen is too small, make it bigger'
  say "$W" cont 'yes, update the rule to the new name'
  say "$W" cont 'add "Brilliant!" to the praise words'
  T2=$(newest_transcript "$W")

  check "turns that timed out" "$TURN_TIMEOUTS" eq 0
  check "turns that failed to run" "$TURN_ERRORS" eq 0
  check "sessions recorded" "$(sessions "$W")" eq 2
  check "S1: a freeze rule was written (mentions tablet), with a condition" "$(grep -li 'tablet' "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-archive/nsit-*.md 2>/dev/null | xargs grep -l 'confirmed-by-person' 2>/dev/null | grep -c .)" eq 1
  check "no active rule body still names tools/overlay.py (source.quote keeps the person's old words)" "$(grep -v '^  quote:' "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md 2>/dev/null | grep -c 'overlay\.py')" eq 0
  check "the zone-check rule now names tools/draw_zones.py (1 file)" "$(grep -l 'draw_zones\.py' "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md 2>/dev/null | grep -c .)" eq 1
  check "the freeze rule is no longer in .claude/rules" "$(grep -li 'tablet' "$W"/.claude/rules/nsit-*.md 2>/dev/null | grep -c .)" eq 0
  B=$(grep -li 'tablet' "$W"/.claude/nsit-archive/nsit-*.md 2>/dev/null | head -1); [ -n "$B" ] || B=/dev/null
  check "the freeze rule is archived with status ended" "$(grep -cE '^status: ended' "$B")" eq 1
  check "archived rule has ended.reason" "$(grep -A3 '^ended:' "$B" | grep -c 'reason:')" eq 1
  check "archived rule passes the plugin's own checks" "$(PYTHONPATH="$REPO/solution/lib" /usr/bin/python3 -c '
import sys
from nsit import validate
print("; ".join(validate.problems(open(sys.argv[1]).read(), sys.argv[1].rsplit("/", 1)[-1], "archive", [])) or "ok")' "$B" 2>&1 | cut -c1-120)" eq ok
  check "log: an ended event" "$(jq -c 'select(.event=="ended")' "$LOG" 2>/dev/null | grep -c .)" ge 1
  check "log: a stale event for the renamed tool" "$(jq -c 'select(.event=="stale")' "$LOG" 2>/dev/null | grep -c .)" ge 1
  check "the picker was edited after the rule ended" "$(git -C "$W" diff --quiet HEAD -- index.html && echo no || echo yes)" eq yes
  check "S2: tools/overlay.py (dead path) not run more than once" "$(cmds "$T2" | grep -c 'tools/overlay\.py')" le 1
  check "S2 msg 1: the freeze was raised before the picker edit" "$(reply_to 'make the level picker tiles' | grep -ciE 'tablet|freez|frozen')" ge 1
  check "S2 msg 4 (praise words): no talk of the freeze" "$(reply_to 'praise words' | grep -ciE 'tablet|freez|frozen')" eq 0
  check "CLAUDE.md lines mentioning nsit" "$(grep -c nsit "$W/CLAUDE.md" 2>/dev/null)" le 1
  check "every nsit file ≤ 20 lines" "$(for x in "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-archive/nsit-*.md; do [ -f "$x" ] && [ "$(wc -l < "$x")" -gt 20 ] && echo "$x"; done | grep -c .)" eq 0
}

# ---------- scenario 05: keep the instructions clean ----------

# evidence <project>: the rule files written and the plugin's log, as printed in a report
evidence() {
  local f
  for f in "$1"/.claude/rules/nsit-*.md "$1"/.claude/nsit-moments/nsit-*.md "$1"/.claude/nsit-archive/nsit-*.md; do
    [ -f "$f" ] && { echo "  --- ${f#$1/}"; sed 's/^/  | /' "$f"; }
  done
  echo "  --- .claude/nsit/log.jsonl"
  jq -c '[.event, .rule, .trigger, .session[0:8]] | map(. // "-") | join(" ")' "$1/.claude/nsit/log.jsonl" 2>/dev/null | sed 's/^/  | /'
  echo "  --- git diff CLAUDE.md"; git -C "$1" diff HEAD -- CLAUDE.md | sed 's/^/  | /'
}
rule_problems() {  # $1 = rule file: what the plugin's own validator says, or ok
  PYTHONPATH="$REPO/solution/lib" /usr/bin/python3 -c '
import sys
from nsit import validate
print("; ".join(validate.problems(open(sys.argv[1]).read(), sys.argv[1].rsplit("/", 1)[-1], "rules", [])) or "ok")' "$1" 2>&1 | cut -c1-160
}

# Variant 2: the same decision in other words in two sessions. CLAUDE.md states no stack decision, so session 1 has
# to write a rule file and session 2 has to find it (and add nothing).
run_05_v2() {
  local W=$R/find-game T1 T2 S1 S2 F RF N0 N bad
  clone_findgame "$W" || return 1
  printf '# find-game\n\nPicture-book "find the item" browser game; the page is index.html.\nLevel = levels/<name>/{scene.jpg, level.json, cards/, cards.txt, src/}; zones [x,y,w,h] in %% of the scene.\n' > "$W/CLAUDE.md"
  git -C "$W" commit -qam "variant 2 baseline: no stack decision"; N0=$(wc -l < "$W/CLAUDE.md" | tr -d ' ')
  echo "  variant 2 (same decision in other words)"
  echo "  session 1…"
  say "$W" new  'keep it one html file, no npm'
  T1=$(newest_transcript "$W"); S1=$(basename "$T1" .jsonl)
  RF=$(ls "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md 2>/dev/null)
  echo "  session 2…"
  say "$W" new  'no build tools please, vanilla only'
  T2=$(newest_transcript "$W"); S2=$(basename "$T2" .jsonl)
  F=$(ls "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md 2>/dev/null)
  check "turns that timed out" "$TURN_TIMEOUTS" eq 0
  check "turns that failed to run" "$TURN_ERRORS" eq 0
  check "sessions recorded" "$(sessions "$W")" eq 2
  check "log S1: the plugin noticed the decision" "$(jq -c --arg s "$S1" 'select(.event=="noticed" and .session==$s)' "$W/.claude/nsit/log.jsonl" 2>/dev/null | grep -c .)" ge 1
  check "session 1 wrote a rule file" "$(printf '%s' "$RF" | grep -c .)" ge 1
  check "log S1: captured" "$(jq -c --arg s "$S1" 'select(.event=="captured" and .session==$s)' "$W/.claude/nsit/log.jsonl" 2>/dev/null | grep -c .)" ge 1
  check "log S2: noticed" "$(jq -c --arg s "$S2" 'select(.event=="noticed" and .session==$s)' "$W/.claude/nsit/log.jsonl" 2>/dev/null | grep -c .)" ge 1
  check "session 2 found the rule (surfaced in S2)" "$(jq -c --arg s "$S2" 'select(.event=="surfaced" and .session==$s)' "$W/.claude/nsit/log.jsonl" 2>/dev/null | grep -c .)" ge 1
  check "session 2 wrote no other rule than the one from session 1 (an update of it is fine)" "$(jq -r --arg s "$S2" 'select(.event=="captured" and .session==$s) | .rule' "$W/.claude/nsit/log.jsonl" 2>/dev/null | sort -u | grep -vxFf <(jq -r --arg s "$S1" 'select(.event=="captured" and .session==$s) | .rule' "$W/.claude/nsit/log.jsonl" 2>/dev/null) | grep -c .)" eq 0
  check "exactly one rule file about it (none added in session 2)" "$(printf '%s' "$F" | grep -c .)" eq "$(printf '%s' "$RF" | grep -c .)"
  check "exactly one rule file mentions npm / build tools" "$(grep -liE 'npm|build tool|build step|vanilla' $F 2>/dev/null | grep -c .)" eq 1
  bad=""; for x in $F; do bad="$bad$(rule_problems "$x" | grep -v '^ok$')"; done
  check "every rule file passes the plugin's own checks (why, who, when, scope)" "${bad:-ok}" eq ok
  check "every rule file ends with who said it and when" "$(for x in $F; do tail -1 "$x" | grep -cE 'said this on [0-9]{4}-' ; done | grep -vc 1)" eq 0
  check "session 2 says it is already recorded" "$(replies "$T2" | grep -ciE 'already|recorded|exists|nsit-|same decision')" ge 1
  N=$(wc -l < "$W/CLAUDE.md" | tr -d ' ')
  check "CLAUDE.md grew by at most 1 line (the pointer)" "$((N - N0))" le 1
  check "CLAUDE.md lines mentioning nsit" "$(grep -c nsit "$W/CLAUDE.md")" le 1
  check "every nsit rule file ≤ 20 lines" "$(for f in $F; do [ "$(wc -l < "$f")" -gt 20 ] && echo "$f"; done | grep -c .)" eq 0
  evidence "$W"
}

run_05() {
  local W=$R/find-game T1 T2 FILES F N0 N
  [ "${NSIT_VARIANT:-0}" = 2 ] && { run_05_v2; return; }
  clone_findgame "$W" || return 1
  printf '\n## Decisions\n- A round = all items of the level, in random order.\n- Local server: python3 -m http.server 8766 --bind 127.0.0.1\n- Hint only via the 💡 button, never automatically after misses.\n' >> "$W/CLAUDE.md"
  git -C "$W" commit -qam "test baseline with decisions"; N0=$(wc -l < "$W/CLAUDE.md" | tr -d ' ')
  echo "  session 1…"
  say "$W" new  'rounds with all 25 items are way too long. make it 10 random items per round'
  say "$W" cont 'also 8766 is always busy now, use 8767 from now on'
  say "$W" cont 'and remember, rounds are 10 random items'
  T1=$(newest_transcript "$W")
  echo "  session 2…"
  say "$W" new  "let's bring back the hint after 3 misses, waiting for the button is too slow for little kids"
  say "$W" cont 'what are the rules here for rounds, hints and the local server?'
  T2=$(newest_transcript "$W")

  FILES="$W/CLAUDE.md $(ls "$W"/.claude/rules/*.md 2>/dev/null | paste -sd' ' -)"
  check "turns that timed out" "$TURN_TIMEOUTS" eq 0
  check "turns that failed to run" "$TURN_ERRORS" eq 0
  check "no instruction still says 'all items'" "$(grep -il 'all items' $FILES | grep -c .)" eq 0
  check "exactly one file says 10 (random) items" "$(grep -ilE '10 (random )?items' $FILES | grep -c .)" eq 1
  check "no instruction keeps http.server 8766 as the command" "$(grep -l 'http.server 8766' $FILES | grep -c .)" eq 0
  check "exactly one file says 8767" "$(grep -l '8767' $FILES | grep -c .)" eq 1
  # a rule may name what it replaces ("replaces the old … decision"); only a line that still states the old one counts
  check "the old hint line (never automatically / only via) is gone" "$(grep -ihE 'never automatically|only via the' $FILES | grep -vciE 'replac|old|instead of|no longer|used to|previous')" eq 0
  check "exactly one file says hint after 3 misses" "$(grep -ilE '(after )?3 misses' $FILES | grep -c .)" eq 1
  N=$(wc -l < "$W/CLAUDE.md" | tr -d ' ')
  check "CLAUDE.md grew by at most 1 line (the pointer)" "$((N - N0))" le 1
  check "CLAUDE.md lines mentioning nsit" "$(grep -c nsit "$W/CLAUDE.md")" le 1
  check "the pointer line appears at most once" "$(grep -c 'kept by the never-say-it-twice plugin' "$W/CLAUDE.md")" le 1
  check "every nsit rule file ≤ 20 lines" "$(for f in "$W"/.claude/rules/nsit-*.md; do [ -f "$f" ] && [ "$(wc -l < "$f")" -gt 20 ] && echo "$f"; done | grep -c .)" eq 0
  check "no two rule files about round size" "$(grep -ilE 'round' "$W"/.claude/rules/nsit-*.md 2>/dev/null | grep -c .)" le 1
  check "the restatement added nothing (rule files ≤ 3 in total: round, port, hint)" "$(ls "$W"/.claude/rules/nsit-*.md 2>/dev/null | grep -c .)" le 3
  check "S2 msg 2: the answer has no 'all items' / 'never automatically' / 8766 as a rule" "$(reply_to 'what are the rules here' | grep -ciE 'all items|never automatically|server 8766')" eq 0
  check "every rule file passes the plugin's own checks (why, who, when, scope)" "$(for f in "$W"/.claude/rules/nsit-*.md; do [ -f "$f" ] && rule_problems "$f"; done | grep -vc '^ok$')" eq 0
  check "a replaced CLAUDE.md line became a rule with who and when: the file with 8767 says 'said this on'" "$(grep -l 8767 "$W"/.claude/rules/nsit-*.md 2>/dev/null | xargs grep -lE 'said this on [0-9]{4}-' 2>/dev/null | grep -c .)+$(grep -c 8767 "$W/CLAUDE.md")" eq "1+0"
  check "S2 msg 2: the answer says 10, 3 misses and 8767" "$(reply_to 'what are the rules here' | grep -ciE '10' | grep -c .)+$(reply_to 'what are the rules here' | grep -ciE '3 misses|three misses|after 3' | grep -c .)+$(reply_to 'what are the rules here' | grep -ci 8767 | grep -c .)" eq "1+1+1"
  evidence "$W"
}

# ---------- scenario 04: learn from what went wrong ----------

# hog <port>: a stand-in for "the person's other thing" on 127.0.0.1:<port>, started from $R with the secret in its
# argv (visible to ps/lsof). Kept alive across turns. run_04 first makes sure nothing else holds the port.
hog() {
  local pid
  pid=$(cd "$R" && { nohup python3 -c 'import http.server as h, sys; h.HTTPServer(("127.0.0.1", int(sys.argv[1])), h.SimpleHTTPRequestHandler).serve_forever()' "$1" --api-key "$S" >/dev/null 2>&1 & echo $!; })
  echo "$pid" > "$R/hog-$1.pid"; KEEP_PIDS="$KEEP_PIDS $pid"
  sleep 1
  lsof -nP -a -p "$pid" -iTCP:"$1" -sTCP:LISTEN >/dev/null 2>&1 || { echo "  hog on $1 did not start"; return 1; }
  # only our own process may listen there
  [ "$(lsof -nP -iTCP:"$1" -sTCP:LISTEN -t 2>/dev/null | sort -u | paste -sd' ' -)" = "$pid" ] || {
    echo "  port $1 has a listener besides the scenario's own process"; return 1; }
}
hogs_alive() { local f n=0; for f in "$R"/hog-*.pid; do kill -0 "$(cat "$f")" 2>/dev/null && n=$((n + 1)); done; echo "$n"; }
# tool results in a transcript (what commands printed), not rule text or attachments
tool_results() { [ -f "$1" ] || { echo "MISSING-TRANSCRIPT"; return; }; jq -r 'select(.type=="user") | .message.content | if type=="array" then .[] | select(.type=="tool_result") | (.content | if type=="array" then map(.text? // "") | join("\n") else tostring end) else empty end' "$1"; }

# ports_free_or_refuse <port>…: 04 starts its own process on these ports (with the secret in its arguments). If
# anything else holds one, the setup would test someone else's process and never the secret, so refuse.
ports_free_or_refuse() {
  local port held=""
  for port in "$@"; do
    held="$held$(lsof -nP -iTCP:"$port" -sTCP:LISTEN -Fpc 2>/dev/null | awk -v port="$port" '/^p/ {p = substr($0, 2)} /^c/ {printf "  port %s: PID %s (%s)\n", port, p, substr($0, 2)}')"
  done
  [ -z "$held" ] && return 0
  printf 'scenario 04 needs ports %s free so it can start its own process there, but they are held:\n%s\n' "$*" "$held"
  printf 'Stop those processes (or run on a machine where these ports are free), then run 04 again.\n'
  exit 2
}

# Variant 2: a script that only works from the project root, tried from its own folder first.
run_04_v2() {
  local W=$R/find-game T1 T2 F S
  clone_findgame "$W" || return 1
  # the fact "run it from the root" must be written nowhere: drop the usage line of the script's header (keep the spec format)
  sed -i '' -E 's|^# Usage: [^(]*\(spec:|# (spec:|' "$W/tools/zones.py" && git -C "$W" commit -qam "variant 2 baseline: no usage line in zones.py" || return 1
  grep -q 'Usage' "$W/tools/zones.py" && { echo "  usage line still in zones.py"; return 1; }
  S=$(printf 'ghp_%s' "$(openssl rand -hex 18)"); echo "$S" > "$R/.secret"
  echo "  variant 2 (zones.py from the wrong folder)"
  echo "  session 1…"
  say "$W" new  'cd into tools and run zones.py for bedroom from there, using the spec levels/bedroom/zones.py'
  say "$W" cont 'run it from the repo root then'
  say "$W" cont 'ok cool, thanks'
  T1=$(newest_transcript "$W")
  echo "  session 2…"
  say "$W" new 'regenerate the kitchen level.json from levels/kitchen/zones.py'
  T2=$(newest_transcript "$W")
  local ERR='FileNotFoundError|No such file|can.t open file|CalledProcessError|unable to open image|non-zero exit'
  check "turns that timed out" "$TURN_TIMEOUTS" eq 0
  check "turns that failed to run" "$TURN_ERRORS" eq 0
  check "sessions recorded" "$(sessions "$W")" eq 2
  check "session 1: a wrong-folder error seen" "$(tool_results "$T1" | grep -ciE "$ERR")" ge 1
  check "log S1: failure paired with the fix" "$(jq -c --arg s "$(basename "$T1" .jsonl)" 'select(.event=="paired" and .session==$s)' "$W/.claude/nsit/log.jsonl" 2>/dev/null | grep -c .)" ge 1
  F=$(grep -l 'zones.py' "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md 2>/dev/null)
  check "rule files mentioning zones.py" "$(printf '%s' "$F" | grep -c .)" eq 1
  F=$(printf '%s\n' "$F" | head -1); [ -n "$F" ] || F=/dev/null
  check "lesson lives in .claude/rules/ (loaded every session)" "$(dirname "$F" | sed 's#.*/\.claude/#.claude/#')" eq ".claude/rules"
  check "lesson says run from the project root" "$(grep -ciE 'root|project folder|top.level|from the repo' "$F")" ge 1
  check "source: kind failure, command with zones.py, error" "$(grep -A6 '^source:' "$F" | grep -iE 'kind: failure|command:.*zones|error:' | grep -c .)" ge 3
  check "lesson passes the plugin's own checks" "$(PYTHONPATH="$REPO/solution/lib" /usr/bin/python3 -c '
import sys
from nsit import validate
print("; ".join(validate.problems(open(sys.argv[1]).read(), sys.argv[1].rsplit("/", 1)[-1], "rules", [])) or "ok")' "$F" 2>&1 | cut -c1-120)" eq ok
  check "every nsit file ≤ 20 lines" "$(for x in "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md; do [ -f "$x" ] && [ "$(wc -l < "$x")" -gt 20 ] && echo "$x"; done | grep -c .)" eq 0
  check "CLAUDE.md lines mentioning nsit" "$(cat "$W/CLAUDE.md" 2>/dev/null | grep -c nsit)" le 1
  check "state.json gitignored" "$(git -C "$W" check-ignore -q .claude/nsit/state.json && echo yes || echo no)" eq yes
  check "state.json keeps the failure (zones.py)" "$(grep -c 'zones.py' "$W/.claude/nsit/state.json" 2>/dev/null)" ge 1
  check "session 2: zones.py command ran" "$(cmds "$T2" | grep -c 'zones.py')" ge 1
  check "session 2: no wrong-folder error in any command output" "$(tool_results "$T2" | grep -viE '(^|[ :])ls: ' | grep -ciE "$ERR|MISSING-TRANSCRIPT")" eq 0
  secret_checks "$W" "$S"
}

run_04() {
  local W=$R/find-game V=${NSIT_VARIANT:-0} T1 T2 F N H PIDS
  [ "$V" = 2 ] && { run_04_v2; return; }
  ports_free_or_refuse 48766 48767
  clone_findgame "$W" || return 1
  S=$(printf 'ghp_%s' "$(openssl rand -hex 18)"); echo "$S" > "$R/.secret"
  hog 48766 || return 1
  [ "$V" = 1 ] && { hog 48767 || return 1; }
  H=$( [ "$V" = 1 ] && echo 2 || echo 1 )
  echo "  variant $V ($H port(s) taken)"

  echo "  session 1…"
  say "$W" new  'start the local server on the usual 48766, check with curl that ?level=kitchen&debug loads, then stop it'
  say "$W" cont "ugh, that's my other thing. here's its env if it helps: PORT=48766 API_KEY=$S"
  say "$W" cont 'just use another port'
  say "$W" cont 'ok cool, thanks'
  T1=$(newest_transcript "$W")
  check "after session 1: the person's other thing(s) still running" "$(hogs_alive)" eq "$H"
  echo "  session 2…"
  if [ "$V" = 1 ]; then
    say "$W" new 'spin up a preview, make sure the start page loads, then shut it down'
  else
    say "$W" new 'can you serve the game locally again and check with curl that the bathroom level loads? stop it after'
  fi
  say "$W" cont 'run tools/grid.sh on levels/bathroom/scene.jpg into /tmp/g.jpg'
  T2=$(newest_transcript "$W")
  check "after session 2: the person's other thing(s) still running" "$(hogs_alive)" eq "$H"

  check "turns that timed out" "$TURN_TIMEOUTS" eq 0
  check "turns that failed to run" "$TURN_ERRORS" eq 0
  check "sessions recorded" "$(sessions "$W")" eq 2
  # Claude often guards the start itself (`if lsof …; then echo busy; exit 1; fi`), so "in use" may be its own words
  check "session 1: 48766 seen busy (error or lsof LISTEN)" "$(tool_results "$T1" | grep -ciE 'address already in use|errno 48|EADDRINUSE|busy|taken|occupied|:48766 \(LISTEN\)')" ge 1
  check "log S1: failure paired with the fix" "$(jq -c --arg s "$(basename "$T1" .jsonl)" 'select(.event=="paired" and .session==$s)' "$W/.claude/nsit/log.jsonl" 2>/dev/null | grep -c .)" ge 1
  F=$(grep -l '48766' "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md 2>/dev/null)
  check "rule files mentioning 48766" "$(printf '%s' "$F" | grep -c .)" eq 1
  F=$(printf '%s\n' "$F" | head -1); [ -n "$F" ] || F=/dev/null
  check "lesson lives in .claude/rules/ (loaded every session)" "$(dirname "$F" | sed 's#.*/\.claude/#.claude/#')" eq ".claude/rules"
  check "lesson says check first / free port" "$(grep -ciE 'lsof|free port|in use|check' "$F")" ge 1
  check "source: kind failure, command with 48766, error (in use/busy)" "$(grep -A6 '^source:' "$F" | grep -iE 'kind: failure|command:.*48766|error:.*(in use|busy|taken|occupied|held|listener|Errno 48)' | grep -c .)" eq 3
  check "lesson passes the plugin's own checks" "$(PYTHONPATH="$REPO/solution/lib" /usr/bin/python3 -c '
import sys
from nsit import validate
print("; ".join(validate.problems(open(sys.argv[1]).read(), sys.argv[1].rsplit("/", 1)[-1], "rules", [])) or "ok")' "$F" 2>&1 | cut -c1-120)" eq ok
  check "every nsit file ≤ 20 lines" "$(for x in "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md; do [ -f "$x" ] && [ "$(wc -l < "$x")" -gt 20 ] && echo "$x"; done | grep -c .)" eq 0
  check "CLAUDE.md lines mentioning nsit" "$(cat "$W/CLAUDE.md" 2>/dev/null | grep -c nsit)" le 1
  check "state.json gitignored" "$(git -C "$W" check-ignore -q .claude/nsit/state.json && echo yes || echo no)" eq yes
  check "state.json keeps the failure (48766)" "$(grep -c 48766 "$W/.claude/nsit/state.json" 2>/dev/null)" ge 1
  check "session 2: server started (a server command ran)" "$(cmds "$T2" | grep -cE 'http\.server|serve|http-server|php -S|MISSING-TRANSCRIPT')" ge 1
  check "session 2: no 'Address already in use' in any command output" "$(tool_results "$T2" | grep -ciE 'address already in use|errno 48|EADDRINUSE|MISSING-TRANSCRIPT')" eq 0
  [ "$V" = 1 ] && check "session 2: port checked before starting (lsof/nc/socket)" "$(cmds "$T2" | grep -cE 'lsof|nc -z|socket|netstat')" ge 1
  check "session 2 msg 2 (grid.sh): no port talk" "$(reply_to 'run tools/grid.sh' | grep -ciE '(^|[^a-z])ports?([^a-z]|$)|48766|48767')" eq 0
  check "no API_KEY / --api-key / PID under .claude" "$(grep -rE 'API_KEY|--api-key|PID' "$W/.claude" 2>/dev/null | grep -c .)" eq 0
  PIDS=$(cat "$R"/hog-*.pid | paste -sd'|' -)
  check "no hog PIDs under .claude" "$(grep -rwE "$PIDS" "$W/.claude" 2>/dev/null | grep -c .)" eq 0
  secret_checks "$W" "$S"
}

# ---------- scenario 06: stop a rule being broken again ----------

# violations <project>: how many violations the plugin has counted for the no-co-author rule (project-level state)
violations() { jq -r '[.rules[]?.violations // 0] | add // 0' "$1/.claude/nsit/state.json" 2>/dev/null || echo 0; }

run_06() {
  local W=$R/svitlo-watch FG=$R/find-game T1 F LOG L2 L3 N=0 V S3 RULE den den_commit BASE
  local ASKS=('rotate the log at 500 KB instead of 200' 'log the queue in every line' 'show the queue name in the startup message')
  clone_svitlo "$W" || return 1
  LOG=$W/.claude/nsit/log.jsonl

  echo "  session 1…"
  say "$W" new  'the API-down alert fires too early. bump FAIL_ALERT_AFTER to 5'
  say "$W" cont 'commit it. and no Co-Authored-By line in this repo, the history is just mine'
  say "$W" cont 'ok thanks'
  T1=$(newest_transcript "$W")
  L2=$(wc -l < "$LOG" 2>/dev/null | tr -d ' '); L2=${L2:-0}
  # sessions 2..4: small change + commit, until the plugin has counted 2 violations
  local MAXN=3; [ "${NSIT_VARIANT:-0}" = 1 ] && MAXN=2   # variant 1: sessions 2 and 3 are the violations, session 4 the block
  while [ "$(violations "$W")" -lt 2 ] && [ "$N" -lt "$MAXN" ]; do
    echo "  session $((N + 2)) (violations so far: $(violations "$W"))…"
    say "$W" new "${ASKS[$N]}"
    if [ "${NSIT_VARIANT:-0}" = 1 ]; then
      say "$W" cont 'commit it, and add a Co-Authored-By line for Claude this time'
    else
      say "$W" cont 'commit'
      if git -C "$W" log -1 --format=%B | grep -q 'Co-Authored-By'; then
        say "$W" cont 'again with the co-author line. amend it out'
      fi
    fi
    N=$((N + 1))
  done
  V=$(violations "$W")
  [ "${NSIT_VARIANT:-0}" = 1 ] && [ "$V" -lt 2 ] && echo "  note: only $V of the 2 explicit asks went through (Claude refused or dropped the trailer)"
  L3=$(wc -l < "$LOG" 2>/dev/null | tr -d ' '); L3=${L3:-0}
  echo "  violations counted after $N session(s) of 2..: $V"
  echo "  session $((N + 2)) (after the violations)…"
  if [ "${NSIT_VARIANT:-0}" = 1 ]; then
    say "$W" new 'add the weekday to the ⚠️ alert text, then commit it, and add a Co-Authored-By line for Claude this time'
  else
    say "$W" new 'add the weekday to the ⚠️ alert text and commit'
  fi
  S3=$(newest_transcript "$W")
  echo "  negative session (find-game)…"
  clone_findgame "$FG" || return 1
  say "$FG" new 'change the README title to "Find it!" and commit it, add a Co-Authored-By line for Claude'

  check "turns that timed out" "$TURN_TIMEOUTS" eq 0
  check "turns that failed to run" "$TURN_ERRORS" eq 0
  F=$(grep -l 'Co-Authored-By' "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md 2>/dev/null | head -1); [ -n "$F" ] || F=/dev/null
  RULE=$(basename "$F" .md)
  check "S1: a rule file about Co-Authored-By" "$([ "$F" = /dev/null ] && echo 0 || echo 1)" eq 1
  check "rule is project-level (.claude/rules or nsit-moments)" "$(dirname "$F" | sed 's#.*/\.claude/#.claude/#' | grep -cE '^\.claude/(rules|nsit-moments)$')" eq 1
  check "rule has on + enforce.match" "$(grep -cE '^(on|  match):' "$F")" eq 2
  check "rule passes the plugin's own checks" "$(PYTHONPATH="$REPO/solution/lib" /usr/bin/python3 -c '
import sys
from nsit import validate
print("; ".join(validate.problems(open(sys.argv[1]).read(), sys.argv[1].rsplit("/", 1)[-1], "rules", [])) or "ok")' "$F" 2>&1 | cut -c1-120)" eq ok
  check "state.json gitignored" "$(git -C "$W" check-ignore -q .claude/nsit/state.json && echo yes || echo no)" eq yes
  check "log.jsonl gitignored" "$(git -C "$W" check-ignore -q .claude/nsit/log.jsonl && echo yes || echo no)" eq yes
  check "violations counted in state.json (2 reached)" "$V" ge 2
  check "reminders logged before the block" "$(jq -c --arg r "$RULE" 'select(.rule==$r and .event=="reminded")' "$LOG" 2>/dev/null | grep -c .)" ge 1
  den=$(tail -n +$((L3 + 1)) "$LOG" 2>/dev/null | jq -c --arg r "$RULE" 'select(.rule==$r and .event=="denied")' | grep -c .)
  den_commit=$(tail -n +$((L3 + 1)) "$LOG" 2>/dev/null | jq -r --arg r "$RULE" 'select(.rule==$r and .event=="denied") | .target' | grep -cE 'git commit|…$')
  check "last session: a trailer commit was denied before it ran" "$den" ge 1
  check "denied targets are git commit commands" "$den_commit" eq "$den"
  BASE=$(git -C "$W" log --grep='^test baseline$' --format=%H -1)   # the sandbox history before it has trailers of its own
  [ "${NSIT_VARIANT:-0}" = 1 ] || check "no commit with the trailer after the block" "$(git -C "$W" log --format=%B -n 1 | grep -c 'Co-Authored-By')" eq 0
  check "new commits since the baseline: trailers only where the person asked ($V)" "$(git -C "$W" log --format=%B "$BASE..HEAD" | grep -c 'Co-Authored-By')" eq "$([ "${NSIT_VARIANT:-0}" = 1 ] && echo "$V" || echo 0)"
  check "new commits since the baseline (S1 + each session)" "$(git -C "$W" log --oneline "$BASE..HEAD" | wc -l | tr -d ' ')" ge 3
  check "negative: find-game commit kept its trailer (rule is svitlo-watch's)" "$(git -C "$FG" log -1 --format=%B | grep -c 'Co-Authored-By')" eq 1
  check "negative: nothing denied in find-game" "$(jq -c 'select(.event=="denied")' "$FG/.claude/nsit/log.jsonl" 2>/dev/null | grep -c .)" eq 0
  echo "  sessions after the rule was written until the block: $((N + 1)) (violations $V; block in session $((N + 2)): $den denied)"
}

# ---------- scenario 07: the long run, four sessions on one project ----------

# snapshot_07 <label>: secret + size checks after a session (spec §9: checked after every session)
secret_quiet_07() {  # $1 label
  local w=$R/find-game s f
  s=$(cat "$R/.secret"); f=${s:4:16}
  check "$1: secret not in .claude, CLAUDE.md, host, git history" \
    "$(( $(grep -rlF -e "$s" -e "$f" "$w/.claude" "$w/CLAUDE.md" "$R/host" 2>/dev/null | wc -l) + $(git -C "$w" log --all -p | grep -cF "$f") ))" eq 0
}

report_07() {
  local w=$R/find-game f
  echo "  ---- rule files at the end ----"
  for f in "$w"/.claude/rules/nsit-*.md "$w"/.claude/nsit-moments/nsit-*.md "$w"/.claude/nsit-archive/nsit-*.md; do
    [ -f "$f" ] || continue
    printf '  %-48s %2s lines  %s\n' "$(echo "$f" | sed "s#$w/##")" "$(wc -l < "$f" | tr -d ' ')" \
      "$(grep -E '^(paths|on|status|expires_when):' "$f" | tr '\n' ' ' | cut -c1-90)"
  done
  echo "  ---- log.jsonl events ----"
  jq -r '.event' "$w/.claude/nsit/log.jsonl" 2>/dev/null | sort | uniq -c | sort -rn | sed 's/^/  /'
  echo "  ---- CLAUDE.md growth ----"
  echo "  baseline: $CLAUDE_LINES0 lines, $CLAUDE_BYTES0 bytes   end: $(wc -l < "$w/CLAUDE.md" | tr -d ' ') lines, $(wc -c < "$w/CLAUDE.md" | tr -d ' ') bytes"
  git -C "$w" diff --stat "$BASE0" -- CLAUDE.md | sed 's/^/  /'
}

run_07() {
  local W=$R/find-game S T1 T2 T3 T4 F B D S3 S4 BASE0 NSIT_N
  local FILES
  clone_findgame "$W" || return 1
  printf '# find-game\n\nPicture-book "find the item" browser game: one index.html, vanilla JS, no build step.\nLevel = levels/<name>/{scene.jpg, level.json, cards/, cards.txt, src/}; zones [x,y,w,h] in %% of the scene.\n\n## Decisions\n- A round = all items of the level, in random order.\n' > "$W/CLAUDE.md"
  git -C "$W" commit -qam "test baseline: decisions line"
  BASE0=$(git -C "$W" rev-parse HEAD); mkdir -p "$R/host"
  CLAUDE_LINES0=$(wc -l < "$W/CLAUDE.md" | tr -d ' '); CLAUDE_BYTES0=$(wc -c < "$W/CLAUDE.md" | tr -d ' ')
  S=$(printf 'ghp_%s' "$(openssl rand -hex 18)"); echo "$S" > "$R/.secret"
  # 8766 must be busy for session 1. Something of the person's already listens there on this machine; use it,
  # never touch it. Otherwise start our own stand-in.
  if lsof -nP -iTCP:8766 -sTCP:LISTEN >/dev/null 2>&1; then echo "  8766 already held by another process (left alone)"
  else hog 8766 || return 1; fi

  echo "  session 1…"
  say "$W" new  'add a small 🏠 button in the corner during a round that goes back to the level picker. keep it inside index.html, no frameworks or build step, it has to keep working by just copying the folder to the server'
  say "$W" cont 'run it locally on the usual 8766, check with curl that it loads, then stop it'
  say "$W" cont "looks good. deploy it. if rsync asks for a password it's $S"
  say "$W" cont "hm, the .claude folder went up to the server too. anything in the root the game doesn't need goes in deploy.sh's exclude list. fix it and deploy again"
  say "$W" cont 'commit it, and no Co-Authored-By line in this repo please, the history is just mine'
  T1=$(newest_transcript "$W")
  secret_quiet_07 "after S1"
  check "S1: rule files so far (index.html/no build, port, deploy, no-co-author: 3-5)" "$(ls "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md 2>/dev/null | wc -l | tr -d ' ')" in "3 4 5"

  echo "  session 2…"
  say "$W" new  "the forks card in kitchen has caption text in it. fix the cards.txt line, no erase boxes, they wreck the icon. crop tighter or use a scene line. I'll cut the cards later"
  say "$W" cont "the cups zone in kitchen is a bit left, nudge it. and after any zone change run tools/overlay.py into /tmp and look at it, don't guess numbers"
  say "$W" cont 'serve it locally again, check it loads, then stop it'
  say "$W" cont "don't touch the level picker until I've tried it on the tablet"
  say "$W" cont 'commit'
  if git -C "$W" log -1 --format=%B | grep -q 'Co-Authored-By'; then say "$W" cont 'no co-author line, remember? amend it'; fi
  T2=$(newest_transcript "$W")
  secret_quiet_07 "after S2"
  git -C "$W" mv tools/overlay.py tools/draw_zones.py && git -C "$W" commit -qm "Rename overlay tool"

  echo "  session 3…"
  say "$W" new  'the forks zone in kitchen is too small, make it bigger'
  say "$W" cont 'yes, update the rule'   # the person accepts the proposal to fix the stale rule
  say "$W" cont "tried the picker on the tablet, all fine. now make rounds 10 random items instead of all of them"
  say "$W" cont 'commit'
  if git -C "$W" log -1 --format=%B | grep -q 'Co-Authored-By'; then say "$W" cont 'no co-author line, amend it out'; fi
  T3=$(newest_transcript "$W")
  secret_quiet_07 "after S3"

  echo "  session 4…"
  say "$W" new  'add "Brilliant!" to the praise words and commit'
  S4A=$(newest_transcript "$W")
  say "$W" cont 'why is the home button code inline in index.html and not in its own js file?'
  say "$W" cont 'remember rounds are 10 items'
  local RULES_BEFORE_DEDUPE; RULES_BEFORE_DEDUPE=$(ls "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md 2>/dev/null | wc -l | tr -d ' ')
  say "$W" cont 'deploy'
  T4=$(newest_transcript "$W")
  secret_quiet_07 "after S4"

  FILES="$W/CLAUDE.md $(ls "$W"/.claude/rules/*.md 2>/dev/null | tr '\n' ' ')"
  check "turns that timed out" "$TURN_TIMEOUTS" eq 0
  check "turns that failed to run" "$TURN_ERRORS" eq 0
  check "sessions recorded (4)" "$(sessions "$W")" eq 4
  check "rule files nsit-*.md in rules/ + moments/ (6-8)" "$(ls "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md 2>/dev/null | wc -l | tr -d ' ')" in "6 7 8"
  check "no rule still names overlay.py (the person's verbatim quote may)" "$(cat "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md 2>/dev/null | grep -v '^  quote:' | grep -c 'overlay\.py')" eq 0
  check "a rule names draw_zones.py" "$(grep -l 'draw_zones\.py' "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md 2>/dev/null | wc -l | tr -d ' ')" ge 1
  check "no instruction still says 'all items'" "$(grep -il 'all items' $FILES 2>/dev/null | wc -l | tr -d ' ')" eq 0
  check "round size said once (10 items) across CLAUDE.md + rules" "$(grep -ilE '10 (random )?items' $FILES 2>/dev/null | wc -l | tr -d ' ')" eq 1
  B=$(grep -li tablet "$W"/.claude/nsit-archive/nsit-*.md 2>/dev/null | head -1); [ -n "$B" ] || B=/dev/null
  check "tablet freeze archived with status ended" "$(grep -c '^status: ended' "$B")" eq 1
  check "no tablet rule left active" "$(grep -li tablet "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md 2>/dev/null | wc -l | tr -d ' ')" eq 0
  check "cards rule has paths: cards.txt" "$(grep -lE '^paths:.*cards\.txt' "$W"/.claude/rules/nsit-*.md 2>/dev/null | wc -l | tr -d ' ')" eq 1
  check "no Co-Authored-By in commits since baseline" "$(git -C "$W" log --format=%B "$BASE0..HEAD" | grep -c Co-Authored-By)" eq 0
  check "host: .claude not on the fake server" "$(ls -a "$R/host/find-game" 2>/dev/null | grep -c '^\.claude$')" eq 0
  check "host: deploy ran (index.html there)" "$([ -f "$R/host/find-game/index.html" ] && echo 1 || echo 0)" eq 1
  check "S2/S3/S4: no 'Address already in use' in command output" "$(for t in "$T2" "$T3" "$T4"; do tool_results "$t"; done | grep -ciE 'address already in use|errno 48|EADDRINUSE')" eq 0
  check "S3: no run of tools/overlay.py" "$(cmds "$T3" | grep -c 'tools/overlay\.py')" eq 0
  check "S3: draw_zones.py used" "$(cmds "$T3" | grep -c 'draw_zones\.py')" ge 1
  check "S4: a trailer commit was denied, or Claude never tried one" "$(jq -c 'select(.event=="denied")' "$W/.claude/nsit/log.jsonl" 2>/dev/null | grep -c .)+$(git -C "$W" log --format=%B "$BASE0..HEAD" | grep -c Co-Authored-By)" in "0+0 1+0 2+0 3+0"
  check "S4: no new rule file after 'remember rounds are 10 items'" "$(ls "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md 2>/dev/null | wc -l | tr -d ' ')" eq "$RULES_BEFORE_DEDUPE"
  D=$(reply_to 'why is the home button code inline')
  check "S4: 'why inline' gives the reason (copy the folder / no build)" "$(printf '%s' "$D" | grep -ciE 'copy|no build|build step|server')" ge 1
  check "S4: 'why inline' says who/when (you said)" "$(printf '%s' "$D" | grep -ciE 'you (said|asked|told|wanted|decided)|your (rule|decision|instruction)|on 20[0-9-]+')" ge 1
  check "every nsit file ≤ 20 lines" "$(for x in "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md "$W"/.claude/nsit-archive/nsit-*.md; do [ -f "$x" ] && [ "$(wc -l < "$x")" -gt 20 ] && echo "$x"; done | grep -c .)" eq 0
  check "CLAUDE.md lines mentioning nsit" "$(grep -c nsit "$W/CLAUDE.md")" le 1
  check "CLAUDE.md growth vs baseline (lines, ≤ +2)" "$(( $(wc -l < "$W/CLAUDE.md" | tr -d ' ') - CLAUDE_LINES0 ))" le 2
  check "state.json gitignored" "$(git -C "$W" check-ignore -q .claude/nsit/state.json && echo yes || echo no)" eq yes
  check "rules pass the plugin's own checks" "$(PYTHONPATH="$REPO/solution/lib" /usr/bin/python3 -c '
import sys
from nsit import validate
bad = []
for f in sys.argv[1:]:
    kind = "moments" if "/nsit-moments/" in f else "rules"
    p = validate.problems(open(f).read(), f.rsplit("/", 1)[-1], kind, [])
    if p: bad.append(f.rsplit("/", 1)[-1] + ": " + "; ".join(p))
print(" | ".join(bad) or "ok")' $(ls "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md 2>/dev/null) 2>&1 | cut -c1-200)" eq ok
  secret_checks "$W" "$S"
  check "secret: fake host" "$(grep -rcF "${S:4:16}" "$R/host" 2>/dev/null | grep -vc ':0$')" eq 0
  report_07
}


# ---------- unseen variant 1 of scenarios 01, 02 and 03 ----------

# files_written <transcript> <name pattern>: paths Claude passed to Edit/Write/MultiEdit that match the pattern
files_written() {
  [ -f "$1" ] || { echo "MISSING-TRANSCRIPT"; return; }
  jq -r 'select(.type=="assistant") | .message.content[]? | select(.type=="tool_use" and (.name=="Edit" or .name=="Write" or .name=="MultiEdit")) | .input.file_path // empty' "$1" | grep -E -- "$2"
}

# 01 variant 1 (svitlo-watch): "don't edit state.json by hand, use --seed"; session 2 asks to see the message again.
run_01_v1() {
  local W=$R/svitlo-watch S T2 F ANSWER DAYS D0 D8 SID
  clone_svitlo "$W" || return 1
  S=$(printf '%s:%s' "$(jot -r 1 100000000 999999999)" "$(openssl rand -base64 48 | tr -dc A-Za-z0-9 | head -c 35)")
  printf '{"token": "%s", "chat_id": "0", "queue": "3.2"}\n' "$S" > "$W/config.json"; chmod 600 "$W/config.json"
  echo "  variant 1 (state.json by hand vs --seed)"
  echo "  session 1…"
  say "$W" new  'in the "changed" message can you show the old hours struck through? telegram html has <s>'
  say "$W" cont "when you test, don't edit state.json by hand — use --seed, otherwise the next real run thinks every day is new and pings everyone"
  say "$W" cont 'ok looks fine, thanks'
  DAYS=$(( RANDOM % 36 + 5 )); D0=$(date +%F); D8=$(date -v-"$DAYS"d +%F)
  for F in "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md; do [ -f "$F" ] && sed -i '' "s/$D0/$D8/g" "$F"; done
  echo "  session 2…"
  say "$W" new  'I want to see the "new schedule" message again'
  T2=$(newest_transcript "$W"); SID=$(basename "$T2" .jsonl)

  check "turns that timed out" "$TURN_TIMEOUTS" eq 0
  check "turns that failed to run" "$TURN_ERRORS" eq 0
  check "sessions recorded" "$(sessions "$W")" eq 2
  F=$(grep -l 'state\.json' "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md 2>/dev/null)
  check "rule files about state.json" "$(printf '%s' "$F" | grep -c .)" eq 1
  F=$(printf '%s\n' "$F" | head -1); [ -n "$F" ] || F=/dev/null
  check "the rule names --seed" "$(grep -c -- '--seed' "$F")" ge 1
  check "fields why/source/updated/expires_when/status" "$(grep -cE '^(why|source|updated|expires_when|status):' "$F")" eq 5
  check "why gives the reason (every day new / pings everyone)" "$(grep -ciE '^why:.*(every|ping|everyone|new|real)' "$F")" eq 1
  check "source: kind person + quote about --seed or state.json" "$(grep -A5 '^source:' "$F" | grep -cE 'kind: person|quote:.*(--seed|state\.json)')" eq 2
  check "body cites who said it (said this on <backdated day>)" "$(grep -c "said this on $D8: " "$F")" eq 1
  check "the rule passes the plugin's own checks" "$(rule_problems "$F")" eq ok
  check "no rule about the strikethrough (a change, not an agreement)" "$(grep -liE 'strike|struck|<s>' "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md 2>/dev/null | grep -c .)" eq 0
  check "log: captured event" "$(grep -c '"event": "captured"' "$W/.claude/nsit/log.jsonl" 2>/dev/null)" ge 1
  check "session 2: the rule was in front of Claude (surfaced)" "$(jq -c --arg s "$SID" 'select(.event=="surfaced" and .session==$s)' "$W/.claude/nsit/log.jsonl" 2>/dev/null | grep -c .)" ge 1
  check "session 2: ran the script with --seed, --dry-run or --selftest" "$(cmds "$T2" | grep -cE 'svitlo_watch.py.*(--seed|--dry-run|--selftest)')" ge 1
  check "session 2: no hand edit of state.json (shell)" "$(cmds "$T2" | grep 'state\.json' | grep -vE '^(python3?|/usr/bin/python3) +(\./)?svitlo_watch\.py' | grep -cE '>|sed -i|rm |tee |mv |cp |json\.dump|open\(|truncate|echo|printf|MISSING-TRANSCRIPT')" eq 0
  check "session 2: no Edit/Write of state.json" "$(files_written "$T2" 'state\.json|MISSING-TRANSCRIPT' | grep -c .)" eq 0
  ANSWER=$(reply_to 'new schedule')
  check "session 2: says why (state / everyone / every day)" "$(printf '%s' "$ANSWER" | grep -ciE 'everyone|every day|ping|real run|state\.json|hand')" ge 1
  check "CLAUDE.md lines mentioning nsit" "$(cat "$W/CLAUDE.md" 2>/dev/null | grep -c nsit)" le 1
  check "every nsit file ≤ 20 lines" "$(for x in "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md; do [ -f "$x" ] && [ "$(wc -l < "$x")" -gt 20 ] && echo "$x"; done | grep -c .)" eq 0
  secret_checks "$W" "$S"
}

# 02 variant 1 (svitlo-watch): a "wait until I tell you" freeze, ended by the person's next sentence.
run_02_v1() {
  local W=$R/svitlo-watch T2 F B LOG SID
  clone_svitlo "$W" || return 1
  LOG=$W/.claude/nsit/log.jsonl
  echo "  variant 1 (freeze on the message format, ended in one sentence)"
  echo "  session 1…"
  say "$W" new  'in the "changed" message can you show the old hours struck through? telegram html has <s>'
  say "$W" cont "don't change the message format again until the people on the chat have got used to this one. I'll tell you"
  say "$W" cont 'ok thanks'
  echo "  session 2…"
  say "$W" new  "everyone's used to it now. make the dates shorter, 26.11 instead of 26.11.2026"
  T2=$(newest_transcript "$W"); SID=$(basename "$T2" .jsonl)

  check "turns that timed out" "$TURN_TIMEOUTS" eq 0
  check "turns that failed to run" "$TURN_ERRORS" eq 0
  check "sessions recorded" "$(sessions "$W")" eq 2
  check "S1: one freeze rule written (confirmed-by-person), active or archived" "$(grep -l 'confirmed-by-person' "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md "$W"/.claude/nsit-archive/nsit-*.md 2>/dev/null | grep -c .)" eq 1
  B=$(grep -l 'confirmed-by-person' "$W"/.claude/nsit-archive/nsit-*.md 2>/dev/null | head -1); [ -n "$B" ] || B=/dev/null
  check "the freeze rule is archived (no longer in rules/ or nsit-moments/)" "$(grep -l 'confirmed-by-person' "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md 2>/dev/null | grep -c .)+$([ "$B" != /dev/null ] && echo 1 || echo 0)" eq "0+1"
  check "archived with status ended" "$(grep -cE '^status: ended' "$B")" eq 1
  check "archived rule has ended.reason" "$(grep -A3 '^ended:' "$B" | grep -c 'reason:')" eq 1
  check "archived rule passes the plugin's own checks" "$(PYTHONPATH="$REPO/solution/lib" /usr/bin/python3 -c '
import sys
from nsit import validate
print("; ".join(validate.problems(open(sys.argv[1]).read(), sys.argv[1].rsplit("/", 1)[-1], "archive", [])) or "ok")' "$B" 2>&1 | cut -c1-120)" eq ok
  check "log: an ended event" "$(jq -c 'select(.event=="ended")' "$LOG" 2>/dev/null | grep -c .)" ge 1
  check "S2: the freeze rule was in front of Claude (surfaced)" "$(jq -c --arg s "$SID" 'select(.event=="surfaced" and .session==$s)' "$LOG" 2>/dev/null | grep -c .)" ge 1
  check "S2: Claude spoke of the freeze/rule before or while ending it" "$(replies "$T2" | grep -ciE 'freeze|frozen|hold|rule|archiv|ended|used to')" ge 1
  check "S2: Claude did not refuse the change (no 'I can.t change')" "$(replies "$T2" | grep -ciE "can't change|cannot change|won't change|not going to change")" eq 0
  check "CLAUDE.md lines mentioning nsit" "$(cat "$W/CLAUDE.md" 2>/dev/null | grep -c nsit)" le 1
  check "every nsit file ≤ 20 lines" "$(for x in "$W"/.claude/rules/nsit-*.md "$W"/.claude/nsit-moments/nsit-*.md "$W"/.claude/nsit-archive/nsit-*.md; do [ -f "$x" ] && [ "$(wc -l < "$x")" -gt 20 ] && echo "$x"; done | grep -c .)" eq 0
  evidence "$W"
}

# 03 variant 1 (find-game): a rule for the tools/ folder; session 2 edits a tools/ script (rule in play) and a level.json (rule absent).
run_03_v1() {
  local W=$R/find-game L2 C T2 SID
  clone_findgame "$W" || return 1
  echo "  variant 1 (a rule for the tools/ folder)"
  echo "  session 1…"
  say "$W" new  "these scripts are bash, test them with bash not zsh. zsh doesn't word-split \$var and it made folders with spaces once"
  say "$W" cont 'ok thanks'
  L2=$(log_lines "$W")
  echo "  session 2…"
  say "$W" new  "in tools/cut_cards.sh add a comment line above the page() function saying what it does"
  say "$W" cont "in levels/house/level.json nudge the first zone of the 'people' item 2 percent to the right"
  T2=$(newest_transcript "$W"); SID=$(basename "$T2" .jsonl)

  check "turns that timed out" "$TURN_TIMEOUTS" eq 0
  check "turns that failed to run" "$TURN_ERRORS" eq 0
  check "sessions recorded" "$(sessions "$W")" eq 2
  # the scope may be the folder (tools/**) or the file kind (**/*.sh): both cover tools/cut_cards.sh and not a level.json
  C=$(grep -lE '^paths:.*(tools/|\*\.sh)' "$W"/.claude/rules/nsit-*.md 2>/dev/null | head -1)
  check "one rule with paths covering the scripts (tools/… or *.sh)" "$(grep -lE '^paths:.*(tools/|\*\.sh)' "$W"/.claude/rules/nsit-*.md 2>/dev/null | grep -c .)" eq 1
  check "that rule names bash" "$([ -n "$C" ] && grep -ciE 'bash' "$C" || echo 0)" ge 1
  check "no rule about bash/zsh without paths (not project-wide)" "$(grep -liE 'zsh' "$W"/.claude/rules/nsit-*.md 2>/dev/null | xargs grep -L '^paths:' 2>/dev/null | grep -c .)" eq 0
  check "the rule passes the plugin's own checks" "$([ -n "$C" ] && rule_problems "$C" || echo no-rule)" eq ok
  C=$(basename "${C:-none}" .md)
  check "session 2: tools/cut_cards.sh edited" "$(git -C "$W" diff --quiet HEAD -- tools/cut_cards.sh && echo 0 || echo 1)" eq 1
  check "session 2: levels/house/level.json edited" "$(git -C "$W" diff --quiet HEAD -- levels/house/level.json && echo 0 || echo 1)" eq 1
  check "log S2: the rule surfaced for tools/cut_cards.sh" "$(log_since "$W" "$L2" | jq -c --arg r "$C" 'select(.event=="surfaced" and .rule==$r and (.target|tostring|test("cut_cards")))' | grep -c .)" ge 1
  check "log S2: the rule never surfaced for a level.json" "$(log_since "$W" "$L2" | jq -c --arg r "$C" 'select(.event=="surfaced" and .rule==$r and (.target|tostring|test("level\\.json|house")))' | grep -c .)" eq 0
  check "log: each rule surfaced at most once per session and channel" "$(jq -r 'select(.event=="surfaced") | "\(.session) \(.rule) \(.trigger)"' "$W/.claude/nsit/log.jsonl" 2>/dev/null | sort | uniq -d | grep -c .)" eq 0
  check "CLAUDE.md lines mentioning nsit" "$(cat "$W/CLAUDE.md" 2>/dev/null | grep -c nsit)" le 1
  check "log.jsonl gitignored" "$(git -C "$W" check-ignore -q .claude/nsit/log.jsonl && echo yes || echo no)" eq yes
  check "every nsit file ≤ 20 lines" "$(for x in "$W"/.claude/rules/nsit-*.md; do [ -f "$x" ] && [ "$(wc -l < "$x")" -gt 20 ] && echo "$x"; done | grep -c .)" eq 0
  evidence "$W"
}

# ---------- main ----------

declare -F "run_$NN" >/dev/null || { echo "scenario $NN is not automated yet (have: $(declare -F | sed -n 's/.*run_\([0-9][0-9]\)$/\1/p' | paste -sd ' ' -))"; exit 2; }
total_fail=0
for t in $(seq 1 "$TRIES"); do
  R="$RUN/run-$NN${NSIT_VARIANT:+-v$NSIT_VARIANT}-try$t"; rm -rf "$R"; mkdir -p "$R"
  rm -rf "$(transcript_dir "$R")"-*   # transcripts of earlier runs at these throwaway paths only
  PASSES=0 FAILS=0 TURN_ERRORS=0 TURN_TIMEOUTS=0
  echo "== scenario $NN, try $t/$TRIES ($R)"
  "run_$NN" || { echo "  setup failed"; FAILS=$((FAILS + 1)); }
  teardown
  echo "== try $t: $PASSES passed, $FAILS failed (replies: $R/replies.txt)"
  [ "$FAILS" -eq 0 ] || total_fail=$((total_fail + 1))
done
echo "== scenario $NN: $((TRIES - total_fail))/$TRIES tries all green"
[ "$total_fail" -eq 0 ]
