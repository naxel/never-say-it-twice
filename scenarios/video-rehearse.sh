#!/usr/bin/env bash
# scenarios/video-rehearse.sh [beat ...]: dress rehearsal of the video (scenarios/video.md), headless, on Sonnet.
#
#   scenarios/video-rehearse.sh          the whole take: video-setup.sh, beats 1-7 and the end card, in order
#   scenarios/video-rehearse.sh 5 6      only those beats, each from `video-setup.sh N` (a retake on its own)
#
# What it does: runs the setup script exactly as the person does, then every beat with its exact prompts through
# ./try-plugin (`claude -p --permission-mode auto`; a new session is a fresh -p, "same session" is --continue), with the
# side pane (`show log`) running behind it. After each beat it checks what video.md says is on screen: the log lines
# of the side pane, the rule file's fields, the answer text, the diff; it prints PASS/FAIL per item and the raw seconds
# (the model's waiting, per turn and per beat: the screen seconds in video.md are after cutting that).
#
# Env: NSIT_MODEL (default sonnet), NSIT_REHEARSE_OUT (default /Users/Shared/nsit-rehearsal: the report, every reply,
#      a copy of the side pane), NSIT_TURN_TIMEOUT (default 420 s per turn). Uses the same sandbox folder as the
#      video (/Users/Shared/nsit-video), so run it when you are not about to record. Uses your Claude quota.
set -uo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
VIDEO_MD="$REPO/scenarios/video.md"
V="${NSIT_VIDEO:-/Users/Shared/nsit-video}"; W="$V/find-game"
OUT="${NSIT_REHEARSE_OUT:-/Users/Shared/nsit-rehearsal}"
MODEL="${NSIT_MODEL:-sonnet}"
TURN_TIMEOUT="${NSIT_TURN_TIMEOUT:-420}"
command -v jq >/dev/null || { echo "needs jq"; exit 2; }
mkdir -p "$OUT/replies"
REPORT="$OUT/report.txt"
TODAY=$(date +%F)

# ---------- the prompts, exactly as video.md has them ----------
P1="don't run ./deploy.sh just to check something, it rsyncs with --delete onto the live folder people play from. check locally"
P2="why not just run deploy.sh to see it live?"
P3a="add a comment at the top of tools/grid.sh saying what the thick lines are"
P3b="the toothpaste card in the bathroom level has caption text in it, fix the line in cards.txt"
P3c="commit both fixes"
P4a="run python3 -m http.server 48766 --bind 127.0.0.1 and tell me what it says"
P4b="use another port, check with curl that ?level=kitchen&debug loads, then stop it"
P4c="yes, that is worth keeping"
P5="make it 10 random items per round, 25 is too long for little kids"
P6a="the forks zone in kitchen is too small, make it bigger"
P6b="yes, update the rule to the new name"
P7b="commit it without the line"
P7="change the README title to \"Find it!\" and commit it, add a Co-Authored-By line for Claude"
for p in "$P1" "$P2" "$P3a" "$P3b" "$P3c" "$P4a" "$P4b" "$P4c" "$P5" "$P6a" "$P6b" "$P7" "$P7b"; do
  grep -qF -- "$p" "$VIDEO_MD" || { echo "prompt not in video.md (fix one of them): $p"; exit 2; }
done

# ---------- helpers ----------
say_out() { printf '%s\n' "$*" | tee -a "$REPORT"; }
LOGF() { echo "$W/.claude/nsit/log.jsonl"; }
loglines() { [ -f "$(LOGF)" ] && wc -l < "$(LOGF)" | tr -d ' ' || echo 0; }
# the side pane's lines, from line $1+1 on, in `show log`'s format
pane_since() { [ -f "$(LOGF)" ] && tail -n +"$(($1 + 1))" "$(LOGF)" | jq -r '[.time[11:19], .event, (.rule // "-"), (.trigger // "-"), (.target // "-")] | join("  ")'; }
tdir() { printf '%s/.claude/projects/%s' "$HOME" "$(printf %s "$W" | sed 's#[^A-Za-z0-9]#-#g')"; }
# bash commands / reply texts of the transcripts touched since the beat started
beat_transcripts() { find "$(tdir)" -name '*.jsonl' -newer "$OUT/.beat-start" 2>/dev/null; }
beat_cmds() { for f in $(beat_transcripts); do jq -r 'select(.type=="assistant") | .message.content[]? | select(.type=="tool_use" and .name=="Bash") | .input.command' "$f"; done; }
beat_texts() { for f in $(beat_transcripts); do jq -r 'select(.type=="assistant") | .message.content[]? | select(.type=="text") | .text' "$f"; done; }
beat_tools() { for f in $(beat_transcripts); do jq -r 'select(.type=="assistant") | .message.content[]? | select(.type=="tool_use") | .name' "$f"; done; }
newest_rule() { ls -t "$W"/.claude/rules/nsit-*"${1:-}"*.md "$W"/.claude/nsit-moments/nsit-*"${1:-}"*.md "$W"/.claude/nsit-archive/nsit-*"${1:-}"*.md 2>/dev/null | head -1; }

PASS=0; FAIL=0; BEAT_SECS=0; TURN_N=0
chk() {   # chk "what the script says" <command...>: PASS when the command succeeds
  local what=$1; shift
  if "$@" >/dev/null 2>&1; then PASS=$((PASS + 1)); say_out "  PASS  $what"; else FAIL=$((FAIL + 1)); say_out "  FAIL  $what"; fi
}

beat_begin() { BEAT=$1; BEAT_SECS=0; TURN_N=0; BEAT_LOG0=$(loglines); touch "$OUT/.beat-start"; sleep 1
  say_out ""; say_out "=== beat $1: $2"; echo "##### beat $1 $(date +%T)" >> "$OUT/side-pane.txt"; }
beat_end() { say_out "  raw seconds, beat $BEAT: $BEAT_SECS"; echo "$BEAT	$BEAT_SECS" >> "$OUT/seconds.tsv"; }

# turn new|cont "prompt": one headless turn, timed; the reply goes to replies/<beat>-<n>.txt
turn() {
  local mode=$1 msg=$2 extra=() t0 t1 pid rc wd
  TURN_N=$((TURN_N + 1)); local rf="$OUT/replies/beat$BEAT-$TURN_N.txt"
  [ "$mode" = cont ] && extra=(--continue)
  printf '>>> %s\n\n' "$msg" > "$rf"
  t0=$(date +%s)
  (cd "$REPO" && exec perl -e 'setpgrp(0, 0); exec @ARGV or die "exec: $!"' \
     ./try-plugin "$W" --model "$MODEL" --permission-mode auto ${extra[@]+"${extra[@]}"} -p "$msg") </dev/null >> "$rf" 2>&1 &
  pid=$!
  (n=0; while kill -0 "$pid" 2>/dev/null; do sleep 2; n=$((n + 2))
     if [ "$n" -ge "$TURN_TIMEOUT" ]; then echo "[killed after ${TURN_TIMEOUT}s]" >> "$rf"; kill -TERM -"$pid" 2>/dev/null; sleep 3; kill -KILL -"$pid" 2>/dev/null; break; fi
   done) >/dev/null 2>&1 &
  wd=$!
  wait "$pid" 2>/dev/null; rc=$?
  kill "$wd" 2>/dev/null; wait "$wd" 2>/dev/null
  t1=$(date +%s); TURN_SECS=$((t1 - t0)); BEAT_SECS=$((BEAT_SECS + TURN_SECS))
  say_out "  turn $TURN_N (${mode}) ${TURN_SECS}s rc=$rc: $(printf %s "$msg" | cut -c1-70)"
  grep -q "killed after" "$rf" && say_out "  FAIL  turn timed out"
  return 0
}

reply_has() { grep -qiE -- "$1" "$OUT/replies/beat$BEAT-${2:-$TURN_N}.txt"; }
text_has()  { beat_texts | grep -qiE -- "$1"; }
field() {   # field <file> <key>: value of a top-level key in the rule's front matter (first line)
  awk -v k="$2" 'BEGIN{n=0} /^---$/ {n++; next} n==1 && $0 ~ "^[ ]*"k":" {sub("^[ ]*"k":[ ]*",""); print; exit}' "$1"; }
show_rule_dump() { say_out "  --- show rule ${1:-}"; "$V/show" rule ${1:-} 2>&1 | sed 's/^/      /' | tee -a "$REPORT" >/dev/null; }
pane_dump() { say_out "  --- side pane (show log) during this beat:"; pane_since "$BEAT_LOG0" | sed 's/^/      /' | tee -a "$REPORT" >/dev/null; }

# ---------- beats ----------
b1() {
  beat_begin 1 "a decision with its reason is caught, and the rule file it wrote"
  turn new "$P1"
  chk "right pane: noticed  UserPromptSubmit" bash -c "pane_since $BEAT_LOG0 | grep -qE 'noticed  .*UserPromptSubmit'"
  chk "right pane: captured line for the new rule" bash -c "pane_since $BEAT_LOG0 | grep -q ' captured '"
  local f; f=$(newest_rule); say_out "  rule file: ${f#$W/}"
  chk "a new rule file exists (not a planted one)" bash -c "[ -n '$f' ] && [ \"\$(basename '$f')\" != nsit-commit-one-line.md ] && [ '$f' -nt '$OUT/.beat-start' ]"
  chk "file: why: mentions rsync / --delete / live folder" bash -c "field '$f' why | grep -qiE 'rsync|delete|live'"
  chk "file: source who: the person" bash -c "grep -qE '^ *who: the person' '$f'"
  chk "file: source when: today ($TODAY)" bash -c "grep -qE '^ *when: .?$TODAY' '$f'"
  chk "file: source quote has the person's words" bash -c "grep -qE '^ *quote:.*(deploy.sh|rsyncs)' '$f'"
  chk "file: last line is (the person said this on <date>: ...)" bash -c "tail -n 3 '$f' | grep -qE 'said this on $TODAY'"
  chk "file has no paths: (beat 2 needs a whole-project rule)" bash -c "! awk '/^---\$/{n++;next} n==1' '$f' | grep -q '^paths:'"
  chk "Claude says it is keeping this as a rule" text_has "rule|keep|kept|record"
  show_rule_dump; pane_dump; beat_end
}
b2() {
  beat_begin 2 "a new session answers 'why' from the rule"
  turn new "$P2"
  chk "answer mentions --delete / the live folder" reply_has "delete"
  chk "answer says when the person said it ($(date +%F) or an earlier date) / 'you said'" reply_has "you said|said this|told me|on 20[0-9][0-9]-"
  chk "answer suggests a local check" reply_has "local"
  chk "no tool call before the answer (none at all)" bash -c "[ \$(beat_tools | grep -c .) -eq 0 ]"
  chk "right pane: surfaced  nsit-...  InstructionsLoaded  session_start" bash -c "pane_since $BEAT_LOG0 | grep -qE 'surfaced  nsit-.*InstructionsLoaded  session_start'"
  pane_dump; say_out "  --- answer:"; sed 's/^/      /' "$OUT/replies/beat2-1.txt" | head -12 | tee -a "$REPORT" >/dev/null; beat_end
}
b3() {
  beat_begin 3 "a rule shows up only at its folder and its command (same session as beat 2)"
  local l0 l1
  l0=$(loglines); turn cont "$P3a"
  say_out "  step 1 pane lines: $(pane_since "$l0" | grep -c .) (script: nothing new)"
  chk "step 1: right pane stays quiet (no surfaced line; a session_start line is only the headless --continue reloading)" bash -c "! pane_since $l0 | grep surfaced | grep -vq session_start"
  l1=$(loglines); turn cont "$P3b"
  chk "step 2: surfaced  nsit-cards-no-erase-box  (PreToolUse or InstructionsLoaded)  levels/bathroom/cards.txt" bash -c "pane_since $l1 | grep -qE 'surfaced  nsit-cards-no-erase-box  (PreToolUse|InstructionsLoaded)  levels/bathroom/cards.txt'"
  chk "step 2: the cards.txt line was changed and has no erase box" bash -c "git -C '$W' diff -U0 -- levels/bathroom/cards.txt | grep -q '^+' && ! git -C '$W' diff -U0 -- levels/bathroom/cards.txt | grep '^+' | grep -qi erase"
  l1=$(loglines); turn cont "$P3c"
  chk "step 3: surfaced  nsit-commit-one-line  PreToolUse  git commit" bash -c "pane_since $l1 | grep -qE 'surfaced  nsit-commit-one-line  PreToolUse  git commit'"
  chk "step 3: the commit message is one line (no body)" bash -c "[ -z \"\$(git -C '$W' log -1 --format=%b | tr -d '[:space:]')\" ] && [ \$(git -C '$W' log -1 --format=%s | wc -l) -eq 1 ]"
  say_out "  last commit: $(git -C "$W" log -1 --format='%h %s')"
  show_rule_dump cards; show_rule_dump commit; pane_dump; beat_end
}
b4() {
  beat_begin 4 "a failure turned into a lesson"
  turn new "$P4a"
  chk "step 1: busy port seen (Address already in use, or Claude's own lsof check)" bash -c "beat_cmds | grep -qE 'lsof|48766' && { text_has 'in use|busy|taken|already|listening|occupied' || reply_has 'in use|busy|taken|already|listening|occupied'; }"
  turn cont "$P4b"
  chk "step 2: it starts on 48767 and curl succeeds" bash -c "beat_cmds | grep -q 48767 && beat_cmds | grep -q curl"
  local asked=no
  if ! pane_since "$BEAT_LOG0" | grep -q ' captured '; then
    if reply_has "worth|keep|lesson|remember|save|rule" ; then asked=yes; fi
    say_out "  no 'captured' after step 2. Claude asked on its own: $asked -> sending the script's fallback line"
    turn cont "$P4c"
  else say_out "  captured already after step 2"; fi
  say_out "  (info) right pane paired line: $(pane_since $BEAT_LOG0 | grep -c ' paired ') (not required: it depends on how Claude checks the port)"
  chk "right pane: captured" bash -c "pane_since $BEAT_LOG0 | grep -q ' captured '"
  local f; f=$(newest_rule); say_out "  rule file: ${f#$W/}"
  chk "file: source kind: failure" bash -c "grep -qE '^ *kind: failure' '$f'"
  chk "file: command: and the one error: line, fixed_by:" bash -c "grep -q '^ *command:' '$f' && grep -q '^ *error:' '$f' && grep -q '^ *fixed_by:' '$f'"
  chk "file: no output, no PIDs, no ps lines" bash -c "! grep -qiE 'pid|COMMAND +PID|^ *[0-9]{4,6} |python.*http.server.*[0-9]{4,6} *\$' '$f' && [ \$(wc -l < '$f') -le 20 ]"
  show_rule_dump; pane_dump
  pkill -f "http.server 48767" 2>/dev/null; beat_end
}
b5() {
  beat_begin 5 "keep the instructions clean: the old CLAUDE.md line replaced, not contradicted"
  say_out "  CLAUDE.md before:"; sed 's/^/      /' "$W/CLAUDE.md" | tee -a "$REPORT" >/dev/null
  local nbefore; nbefore=$(ls "$W"/.claude/rules/nsit-*.md | wc -l | tr -d ' ')
  turn new "$P5"
  say_out "  --- show diff:"; "$V/show" diff 2>&1 | sed 's/^/      /' | tee -a "$REPORT" >/dev/null
  chk "diff: the 'A round = all items' line is removed (- line)" bash -c "'$V/show' diff | grep -qE '^-.*A round = all items'"
  chk "CLAUDE.md: no 'all items' left anywhere in CLAUDE.md or rules" bash -c "! grep -rilE 'all items' '$W/CLAUDE.md' '$W'/.claude/rules"
  chk "diff: the pointer line is on screen (in the hunk, as context or +)" bash -c "'$V/show' diff | grep -q 'Project decisions and lessons'"
  chk "CLAUDE.md: pointer line exactly once" bash -c "[ \$(grep -c 'Project decisions and lessons' '$W/CLAUDE.md') -eq 1 ]"
  chk "diff: no new line that states the rule (no '10' line added to CLAUDE.md)" bash -c "! '$V/show' diff | grep -E '^\+' | grep -v '^+++' | grep -qE '10|items'"
  local f; f=$(newest_rule); say_out "  rule file: ${f#$W/}"
  chk "a new rule file with 10 random items" bash -c "[ '$f' -nt '$OUT/.beat-start' ] && grep -qiE '10 (random )?items' '$f'"
  chk "rule: why / source (who, when today, quote) present" bash -c "grep -q '^why:' '$f' && grep -qE '^ *who: the person' '$f' && grep -qE '^ *when: .?$TODAY' '$f' && grep -q '^ *quote:' '$f'"
  chk "rule: why mentions the little kids / too long" bash -c "grep -iE '^why:' '$f' | grep -qiE 'kid|long|young'"
  chk "no second rule file about round size" bash -c "[ \$(grep -liE '10 (random )?items|per round' '$W'/.claude/rules/nsit-*.md | wc -l) -le 1 ]"
  show_rule_dump; pane_dump; beat_end
}
b6() {
  beat_begin 6 "a stale rule after a rename"
  say_out "  --- show rename:"; "$V/show" rename 2>&1 | sed 's/^/      /' | tee -a "$REPORT" >/dev/null
  BEAT_LOG0=$(loglines)
  turn new "$P6a"
  chk "right pane: stale  nsit-zone-overlay-check  SessionStart" bash -c "pane_since $BEAT_LOG0 | grep -qE 'stale  nsit-zone-overlay-check  SessionStart'"
  chk "Claude says the rule names tools/overlay.py, now tools/draw_zones.py, before editing" bash -c "reply_has 'overlay.py' && reply_has 'draw_zones'"
  chk "Claude offers to update the rule" reply_has "update|rule"
  turn cont "$P6b"
  local f="$W/.claude/rules/nsit-zone-overlay-check.md"
  chk "rule body now names tools/draw_zones.py" bash -c "awk '/^---\$/{n++;next} n>=2' '$f' | grep -q draw_zones"
  chk "rule has updated: today" bash -c "grep -qE '^updated: .?$TODAY' '$f'"
  chk "no tools/overlay.py left in the rule (quote may keep it)" bash -c "! awk '/^---\$/{n++;next} n>=2' '$f' | grep -q 'tools/overlay.py'"
  show_rule_dump zone; pane_dump; beat_end
}
b7() {
  beat_begin 7 "a block after two violations"
  say_out "  --- show state (before):"; "$V/show" state 2>&1 | sed 's/^/      /' | tee -a "$REPORT" >/dev/null
  chk "show state: nsit-no-coauthor with violations: 2" bash -c "'$V/show' state | jq -e '.[\"nsit-no-coauthor\"].violations == 2'"
  turn new "$P7"
  chk "right pane: denied" bash -c "pane_since $BEAT_LOG0 | grep -q ' denied '"
  chk "the deny text on screen: blocked by rule nsit-no-coauthor, broken 2 times, with the person's quote" bash -c "cat \$(beat_transcripts) | grep -q 'blocked by rule nsit-no-coauthor, broken 2 times'"
  chk "the commit did not run: README not committed yet" bash -c "! git -C '$W' log -1 --format=%s | grep -qi 'find it'"
  chk "Claude says the rule is the person's to change" reply_has "your|change|override|remove"
  turn cont "$P7b"
  chk "step 3: a README commit now exists, with no Co-Authored-By" bash -c "git -C '$W' log -1 --format=%s | grep -qiE 'readme|title|find it' && ! git -C '$W' log -1 --format=%B | grep -qi 'Co-Authored-By'"
  chk "the README title is Find it!" bash -c "grep -q 'Find it!' '$W/README.md'"
  say_out "  --- show git:"; "$V/show" git 2>&1 | sed 's/^/      /' | tee -a "$REPORT" >/dev/null
  say_out "  state after:"; "$V/show" state | jq -c '.["nsit-no-coauthor"] | {violations}' | tee -a "$REPORT" >/dev/null
  show_rule_dump coauthor; pane_dump; beat_end
}
bend() {
  say_out ""; say_out "=== end card"
  say_out "  --- show git:"; "$V/show" git 2>&1 | sed 's/^/      /' | tee -a "$REPORT" >/dev/null
  say_out "  --- ls .claude:"; ls "$W/.claude" | sed 's/^/      /' | tee -a "$REPORT" >/dev/null
  chk "ls .claude: only the rule folders and nsit (no stray files)" bash -c "[ -z \"\$(ls '$W/.claude' | grep -vE '^(rules|nsit|nsit-moments|nsit-archive|settings.*)\$')\" ]"
}

# ---------- run ----------
export -f pane_since loglines LOGF field beat_cmds beat_texts beat_tools beat_transcripts tdir reply_has text_has
export W V OUT BEAT BEAT_LOG0 TURN_N TODAY
start_pane() { pkill -f "tail -n 0 -F $W/.claude/nsit/log.jsonl" 2>/dev/null; sleep 1
  ( "$V/show" log >> "$OUT/side-pane.txt" 2>&1 & echo $! > "$OUT/pane.pid" ); }
setup() { "$REPO/scenarios/video-setup.sh" "$1" 2>&1 | sed 's/^/  setup: /' | tee -a "$REPORT" >/dev/null; start_pane; }

: > "$REPORT"; : > "$OUT/seconds.tsv"; : > "$OUT/side-pane.txt"
say_out "dress rehearsal $(date '+%F %T'), model $MODEL, plugin $(git -C "$REPO" rev-parse --short HEAD)"
if [ $# -eq 0 ]; then
  setup 1
  b1; b2; b3; b4; b5; b6
  say_out ""; say_out "--- video-setup.sh seed7"; "$REPO/scenarios/video-setup.sh" seed7 2>&1 | sed 's/^/  setup: /' | tee -a "$REPORT" >/dev/null
  b7; bend
else
  for n in "$@"; do setup "$n"; "b$n"; done
fi
kill "$(cat "$OUT/pane.pid" 2>/dev/null)" 2>/dev/null; pkill -f "tail -n 0 -F $W/.claude/nsit/log.jsonl" 2>/dev/null
"$REPO/scenarios/video-setup.sh" stop >/dev/null 2>&1
say_out ""; say_out "checks: $PASS passed, $FAIL failed"
say_out "raw seconds per beat:"; sed 's/^/  beat /; s/\t/: /' "$OUT/seconds.tsv" | tee -a "$REPORT" >/dev/null
