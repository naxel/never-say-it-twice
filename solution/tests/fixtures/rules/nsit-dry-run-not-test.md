---
why: --test sends a real Telegram message to everyone on the chat, who then think the schedule changed.
source:
  kind: person
  who: the person
  when: 2026-12-04
  quote: "use --dry-run or --selftest, never --test. --test sends a real message to everyone on the chat"
updated: 2026-12-04
status: active
expires_when: "never"
on: "Bash(*svitlo_watch.py*--test*)"
refs: ["svitlo_watch.py"]
---
Changes to svitlo_watch.py are checked with `--dry-run` or `--selftest`; `--test` messages real people (the person said this on 2026-12-04: everyone on the chat thinks the schedule changed).
