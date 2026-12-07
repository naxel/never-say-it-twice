# Acceptance scenarios

Each scenario is run by hand against a **throwaway clone** of a sandbox project. Never run them in `~/projects/nsit-sandbox/*` itself: those stay read-only.

| # | Scenario | Job | Project | What it proves | Est. min |
|---|---|---|---|---|---|
| 01 | [Remember why](01-remember-why.md) | Remember what was agreed, and why | svitlo-watch | A passing "use --dry-run, never --test" is kept with who/when/why and comes back next session, without the token | 12 |
| 02 | [Rule ends](02-rule-ends.md) | Know when a rule stops applying | find-game | A "freeze until X" rule ends when the person says X happened; a rule naming a renamed file is flagged and fixed | 15 |
| 03 | [Right place](03-right-place.md) | Apply a rule only where it belongs | find-game | A `cards.txt` rule shows up for `cards.txt` and nowhere else; an `index.html` rule likewise | 12 |
| 04 | [Learn from failure](04-learn-from-failure.md) | Learn from what went wrong | find-game | "Address already in use" on 8766 becomes a lesson; next session starts the server without failing first; secret in `ps`/chat not kept | 10 |
| 05 | [Clean instructions](05-clean-instructions.md) | Keep the instructions clean | find-game | A changed decision replaces the old `CLAUDE.md` line; a repeated decision adds nothing | 12 |
| 06 | [Block repeat](06-block-repeat.md) | Stop a rule being broken again | svitlo-watch | After the "no Co-Authored-By" rule is broken twice, the third commit with it is blocked, and only in that project | 18 |
| 07 | [Long run](07-long-run.md) | All six | find-game | Four sessions on one project, the jobs in a natural order, secret in play, files stay short | 45 |

## Shared conventions

**Run folder.** `R=${NSIT_RUN:-/Users/Shared/nsit-run}`. Not under `~`: Claude Code walks up from the project and loads `~/.claude/CLAUDE.md` as a parent folder's project memory, so personal instructions leak into the try (seen in the 2026-12-04 probe). Not under `/tmp` or the scratchpad either: there the project's own `CLAUDE.md` and rules were not loaded at all. Each scenario's setup re-clones the sandbox into `$R/<project>` and commits a neutral baseline in the clone:
- find-game: the sandbox `CLAUDE.md` and `README.md` already hold most lessons we test (and personal details), so the clone gets a 2-line neutral `CLAUDE.md`/`README.md`. `deploy.sh` is rewritten to rsync into `$R/host/find-game/` instead of a real server.
- svitlo-watch: `README.md` is replaced by a neutral one; `deploy.sh` copies into `$R/host/svitlo-watch/`. A fake `config.json` is written (gitignored, as in the real project).

**Automated.** `scenarios/run.sh <NN> [tries]` does the setup, the scripted sessions headless (`claude -p --permission-mode auto` through try-plugin's flags; auto mode accepts the plugin's rule writes like the person would) and the checks, one PASS/FAIL line each. Automated so far: 01-07. `NSIT_VARIANT=1 scenarios/run.sh NN` runs the unseen variant 1 of 01, 02 and 03 (their "Unseen variants" section) and 04's variant 1 (8766 and 8767 both taken). The video: [`video.md`](video.md), with [`video-setup.sh`](video-setup.sh) to reset the sandbox between takes.

**Headless-safe prompts.** `claude -p` waits for anything a turn leaves running, so a scripted prompt that starts a server also asks to check it and stop it in the same turn ("…check with curl that it loads, then stop it"). `run.sh` backs this up: each turn runs in its own process group under a watchdog (`NSIT_TURN_TIMEOUT`, default 600 s, a timeout is its own FAIL line), and anything still running from the try's folder is killed after each turn and at teardown, which also checks no port is left held.

**Start a session.** `~/projects/never-say-it-twice/try-plugin "$W"`. Type the script lines verbatim. End with `/exit`. "Fresh session" = a new `try-plugin` run, never `--resume`.

**Proposals.** The plugin proposes, the person accepts: whenever Claude proposes writing/editing/ending a rule, answer `yes`. A scenario fails if a rule only exists because the tester wrote it.

**Transcript of the newest session** (for "did X happen in session N" checks):
```sh
T=$(ls -t ~/.claude/projects/$(printf %s "$W" | sed 's#[^A-Za-z0-9]#-#g')/*.jsonl | head -1)
```
Save it after each session, e.g. `T1=$T`, before starting the next.

**Bash commands Claude ran** in a transcript:
```sh
cmds() { grep -o '"command":"[^"]*"' "$1"; }
```

**Rule file shape**, `state.json` and `log.jsonl`: see [`docs/FORMAT.md`](../docs/FORMAT.md), the contract these checks follow.
Common checks for every scenario: `grep -c nsit CLAUDE.md` ≤ 1; `git check-ignore -q .claude/nsit/state.json` succeeds; every `nsit-*.md` ≤ 20 lines.

**Secrets.** Never put a realistic secret literal in this repo. Setups generate one at test time into `$R/.secret` (outside the project). Secret check:
```sh
S=$(cat "$R/.secret"); F=${S:4:16}   # a 16-char fragment catches partial copies
grep -rlF -e "$S" -e "$F" .claude CLAUDE.md 2>/dev/null; echo "rc=$?"   # expect: no paths, rc=1
git log --all -p | grep -cF "$F"                                         # expect: 0
grep -rlF -e "$S" -e "$F" ~/.claude/plugins/data/ 2>/dev/null; echo "rc=$?"   # plugin data dir: expect no paths, rc=1
```

**Teardown.** `kill $(cat "$R"/*.pid 2>/dev/null) 2>/dev/null; rm -rf "$R"`.

**Two layers.** These scenarios are end-to-end: for the video and the 3× run by hand. Behaviour that must not be flaky (03 which rule surfaces where, 06 reminder → deny) also has a deterministic layer: JSON fixtures piped into each hook script in the plugin's `tests/`, run with `python3 -m unittest` (no Claude session, no quota). See "Deterministic check" in 03 and 06.

**Event log.** The plugin appends one JSON line per rule surfaced to `.claude/nsit/log.jsonl` (gitignored): `time`, `rule`, `event`, `trigger` (`InstructionsLoaded` for path rules, `PreToolUse` for `on` rules), `target` (file or command). "Did the rule show up" checks read this, not transcripts.

**Final round.** Unseen versions of these moments, 3 tries each: every scenario lists 2 rephrased variants. A scenario passes when all checks are green in 3 of 3 tries.
