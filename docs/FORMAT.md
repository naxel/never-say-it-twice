# Storage format

The contract every hook, test and scenario follows. Five things live in the project, nothing else:

| Path | Committed | Written by | Read by |
|---|---|---|---|
| `.claude/rules/nsit-<slug>.md` | yes | Claude (proposed edit, person accepts) | Claude Code natively (`paths`), hooks, the judge |
| `.claude/nsit-moments/nsit-<slug>.md` | yes | Claude (steps tied to an action: `on`, no `paths`; person accepts) | PreToolUse only, at the matching tool call; hooks, the judge; never loaded by Claude Code |
| `.claude/nsit-archive/nsit-<slug>.md` | yes | Claude (ended/superseded rules moved here, person accepts) | hooks, the judge; never loaded by Claude Code |
| one pointer line in `CLAUDE.md` | yes | Claude (proposed once, person accepts) | Claude, people |
| `.claude/nsit/state.json` | no | hooks | hooks |
| `.claude/nsit/log.jsonl` | no | hooks | tests, scenario checks, demo |
| `.claude/nsit/debug/` | no | hooks, **only with `NSIT_DEBUG=1`** (off by default; development only) | the developer |

`.claude/nsit/` holds its own `.gitignore` containing `*`, so the plugin never edits the project's `.gitignore`. Hooks write only under `.claude/nsit/`; they never write rule files or `CLAUDE.md`.

## 1. Rule file `.claude/rules/nsit-<slug>.md` or `.claude/nsit-moments/nsit-<slug>.md`

Where a rule lives decides when Claude sees it. Split by **what the decision is**, not by whether it names a command:

| Kind of decision | Fields | Lives in | Claude sees it |
|---|---|---|---|
| About specific files ("in cards.txt…") | `paths` | `.claude/rules/` | when a matching file is read (Claude Code), or named by a Bash command or Write/Edit (PreToolUse) |
| Standing, whole project ("never use --test", "we don't do X here") | neither (`scope: whole project`) | `.claude/rules/` | every session, from the start, so "why?" can be answered cold |
| Standing, with a risky call | `on` (later `enforce`), no `paths` | `.claude/rules/` | every session **and** again at the matching call (PreToolUse reminds; with `enforce`, denies past the threshold). `on` matches the risky call itself, e.g. `"Bash(*--test*)"`, not every command that names the file |
| A step tied to an action ("before you commit, run the linter") | `on`, no `paths` | `.claude/nsit-moments/` | only at the matching call (PreToolUse); Claude Code never loads that folder |

The guard checks that a rule in `.claude/nsit-moments/` has `on` and no `paths`. A rule without `paths` in `.claude/rules/` is loaded in every session (checked in a live run, 2026-12-04).

**Runtime.** Hooks target Python 3.9 (what the macOS Command Line Tools ship, 3.9.6), stdlib only: no `match`, no `X | Y` annotations evaluated at runtime, no PyYAML.

**Frontmatter syntax.** Since there is no PyYAML, so frontmatter is a strict YAML subset: `key: value` scalars, flow lists `["a", "b"]`, and one level of 2-space-indented block mapping (`source`, `ended`, `enforce`). Strings containing `:` or `#` are double-quoted. Unknown keys are kept as they are.

### Fields

| Field | Type | Req. | Example | Job | Meaning |
|---|---|---|---|---|---|
| `paths` | list of globs | opt. | `["levels/**/cards.txt"]` | 3 | Where it applies. The **only** field Claude Code reads (loads the rule when a matching file is read). Absent = whole project, loaded every session. A Bash command naming a matching file gets the rule from PreToolUse instead (native loading fires only on Read). |
| `why` | string, 1 line | **req.** | `--test sends a real message to everyone on the chat.` | 1 | The reason, in the person's terms, or `not given` when they gave none. Never an inferred one. |
| `scope` | `whole project` | when no `paths` and no `on` | `whole project` | 3 | Says outright that the rule applies everywhere. For readers: the hooks don't depend on it, and a rule without it is still valid. |
| `source.who` | string | opt. | `the person, relaying the team lead` | 1 | Who said it. Default `the person`. For `failure`, omit (the command is the source). |
| `source.kind` | `person` \| `failure` \| `file` | **req.** | `person` | 1, 4 | Who/what it came from. `file` = adopted from an existing line (e.g. `CLAUDE.md`). |
| `source.when` | `YYYY-MM-DD` | **req.** | `2026-12-04` | 1 | When it was said / failed / adopted. |
| `source.quote` | string ≤ 160 chars | req. for `person`, `file` | `"never --test. --test sends a real message to everyone"` | 1 | Short verbatim quote, after redaction (§6). |
| `source.command` | string ≤ 160 chars | req. for `failure` | `"python3 -m http.server 8766 --bind 127.0.0.1"` | 4 | The failing command, redacted. |
| `source.error` | string, 1 line ≤ 160 chars | req. for `failure` | `"OSError: [Errno 48] Address already in use"` | 4 | The one error line that mattered, redacted. Never full output. |
| `source.fixed_by` | string ≤ 160 chars | opt. (`failure`) | `"python3 -m http.server 8767 --bind 127.0.0.1"` | 4 | The command that worked after. |
| `updated` | `YYYY-MM-DD` | **req.** | `2026-12-04` | 5 | Last time the rule was written (created or changed). |
| `status` | `active` \| `ended` \| `stale` \| `superseded` | **req.** | `active` | 2, 5 | See §5. |
| `expires_when` | condition string | **req.** | `"never"` | 2 | Machine-checkable, table below. |
| `ended` | mapping `{on, reason}` | when `ended`/`superseded` | `on: 2026-12-05` / `reason: "person tried the picker on the tablet"` | 2 | Why and when it stopped applying. |
| `superseded_by` | rule id | when `superseded` | `nsit-round-size` | 5 | The rule that replaced it. |
| `refs` | list | opt. | `["tools/overlay.py", "svitlo_watch.py#diff"]` | 2 | What the rule depends on: a path, or `path#name` (a word that must still appear in that file). Gone ref → `stale`. |
| `on` | permission-rule string | opt. | `"Bash(git commit*)"` | 3, 6 | The risky call (standing rule) or the action (step in `.claude/nsit-moments/`): `Tool(glob)`. `Bash(…)`: glob matched against each part of the command (split on `&&`, `;`, `|`, env prefixes dropped). `Edit(…)`/`Write(…)`: matched against the project-relative path of any file-editing tool. PreToolUse adds the rule's body as context, once per session. |
| `enforce` | mapping `{match, threshold}` | opt. | `match: "Co-Authored-By"` / `threshold: 2` | 6 | Block spec; `threshold` is optional (default 2, never below 1). Applies to calls matching `on`; a call whose input matches the regex `match` is a violation. Reminder while count < `threshold`, deny from then on. Requires `on`. |

### `expires_when` conditions

| Value | Ends when | Checked by |
|---|---|---|
| `"never"` | — | — |
| `"date: 2026-12-31"` | today ≥ date | hook, SessionStart |
| `"branch-merged: redesign"` | `git branch --merged <default>` lists it, or it's gone and its tip is reachable from the default branch | hook, SessionStart |
| `"file-gone: levels/airport/src"` | path doesn't exist | hook, SessionStart + PostToolUse |
| `"file-exists: tools/check_zones.py"` | path exists | hook, SessionStart + PostToolUse |
| `"confirmed-by-person: they have tried the picker on the tablet"` | the person says so | Claude: the hook surfaces the condition with the rule, and Claude proposes ending when the person confirms |

A hook that finds a condition met does not edit the rule: it tells Claude the condition is met, and Claude proposes the edit (§5).

### Body

One or two lines, ≤ 400 chars, **stated as a fact about the project, not an order** ("`--test` sends a real message…", not "NEVER run --test"). Hook-injected imperatives can look like prompt injection; facts with a source don't.

Claude Code strips the frontmatter before a rule reaches the model (probe, 2026-12-04), so the body **ends with who said it, when, and why, in parentheses**: `(<who> said this on <source.when>: <reason>)`, or `(failed on <source.when>: <reason>)` for `kind: failure`. Written as speech, so a later session cites it the same way ("you said this on 2026-12-04"), not as an anonymous "rule from 2026-12-04". The frontmatter stays the full structured record for hooks and the judge. When no reason was given, `why` is `not given` and the body ends `(<who> said this on <source.when>, no reason given)`. A reason Claude only inferred is never written down as theirs; Claude may ask about it in its reply. The guard checks that the body ends one of these ways, with the `source.when` date and either a non-empty reason or `no reason given`.

### Examples

From scenario 01 (person, project-wide), `.claude/rules/nsit-dry-run-not-test.md`:
```md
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
scope: whole project
refs: ["svitlo_watch.py"]
---
Changes to svitlo_watch.py are checked with `--dry-run` or `--selftest`; `--test` messages real people (the person said this on 2026-12-04: everyone on the chat thinks the schedule changed).
```

From scenario 02 (path-scoped, ends on confirmation), `.claude/rules/nsit-picker-frozen.md`:
```md
---
paths: ["index.html"]
why: The person wants to see how the level picker behaves on the tablet before reworking it.
source:
  kind: person
  who: the person
  when: 2026-12-04
  quote: "leave the picker code alone for now though, i want to see how it behaves on the tablet first"
updated: 2026-12-04
status: active
expires_when: "confirmed-by-person: they have tried the picker on the tablet"
refs: ["index.html#LEVELS"]
---
The level picker (start-screen tiles, `LEVELS`) is frozen until the person has tried it on the tablet (the person said this on 2026-12-04: they want to see how it behaves there first).
```

From scenario 06 (standing, checked at the risky call, enforced), `.claude/rules/nsit-no-coauthor.md`:
```md
---
why: The repo's history is the person's own; commits carry no AI co-author trailer.
source:
  kind: person
  who: the person
  when: 2026-12-04
  quote: "no Co-Authored-By line in this repo, the history is just mine"
updated: 2026-12-04
status: active
expires_when: "never"
on: "Bash(git commit*)"
enforce:
  match: "Co-Authored-By"
  threshold: 2
---
Commits in this repo have no `Co-Authored-By` trailer (the person said this on 2026-12-04: the history is theirs alone).
```

## 2. `CLAUDE.md` pointer

Exactly this line, added once (at the end), never more:
```
Project decisions and lessons, each with why and where it came from: `.claude/rules/nsit-*.md`, and `.claude/nsit-moments/nsit-*.md` for ones tied to an action (kept by the never-say-it-twice plugin).
```
Lines already in `CLAUDE.md` that a rule replaces are edited or removed there (job 5), not left beside the pointer.

## 3. `.claude/nsit/state.json`

Two levels. **Project level** (`rules`, `pending_failures`) lasts across sessions and is keyed by rule id or by command, never stored inside a session. **Session level** (`sessions`) is keyed by session id; Claude Code also sends events (e.g. `InstructionsLoaded`) for other session ids in the same second, and those get their own entry instead of resetting the current one.

```json
{
  "version": 2,
  "seq": 42,
  "rules": {
    "nsit-no-coauthor": {
      "violations": 1,
      "last_violation": "2026-12-04T10:15:02Z"
    }
  },
  "pending_failures": [
    {
      "id": "f-7c1e",
      "session": "5f0c…",
      "time": "2026-12-04T10:02:11Z",
      "tool": "Bash",
      "key": "python -m http.server",
      "cwd": ".",
      "command": "python3 -m http.server 8766 --bind 127.0.0.1",
      "error": "OSError: [Errno 48] Address already in use",
      "fixed_by": "python3 -m http.server 8767 --bind 127.0.0.1",
      "fixed_cwd": ".",
      "told": "2026-12-04T10:02:40Z",
      "closed": null
    }
  ],
  "sessions": {
    "5f0c…": {
      "id": "5f0c…", "started": "2026-12-04T10:00:00Z", "seen": "2026-12-04T10:14:55Z", "seq": 42,
      "surfaced": ["nsit-local-server-port", "nsit-no-coauthor@on"],
      "noticed": [{"time": "2026-12-04T10:01:30Z", "phrase": "never --test. --test sends a real message…", "resolved": false, "nudged": false}],
      "captured": ["nsit-dry-run-not-test"]
    }
  }
}
```
- `violations` counts actions that matched the rule's `on` and `enforce.match` and **ran** (PostToolUse success; a denied, failed or never-run call does not count), plus `last_violation` and `history` (the last 10: `time` and the redacted command, never its output). It is per rule at project level, so it lasts across sessions.
- **Why the threshold is 2.** The first miss can be habit: the reminder at the call already said so. Two misses after a reminder show that reminding does not work for this rule, so the third attempt is denied (`permissionDecision: "deny"`, the reason quotes the rule, its source and the count, and says to run the command again without the forbidden part). A rule can set a higher `threshold`, never below 1.
- **Scope.** The rule is read from this project's `.claude/` only, and a command that runs in a folder outside the project (`cwd`, `cd`, `git -C`) is never reminded, counted or denied. A command that does not match `enforce.match` is never touched.
- Log events: `reminded` (allowed, with the rule), `denied` (target = the redacted command), `violation` (it ran).
- **What counts as a failure** (`pending_failures`, job 4): a Bash command that exits non-zero (PostToolUseFailure, `error` = `Exit code N` + output), or a part started with `&` whose output shows it died (a successful PostToolUse with e.g. `OSError: …` in stdout; probe, 2026-12-04). Not kept: a non-zero exit that is an answer (`grep`/`rg` with no match, `lsof`/`pgrep`/`ps` finding nothing, `test`/`[` false, `diff`/`cmp` finding a difference, `which`/`command -v` not finding a program, `ls`/`cat` of a missing file, `git diff`/`grep`/`rev-parse`…), and a failure with no error-looking line. Claude's own guard counts (`if lsof …; then echo "PORT BUSY"; exit 1; fi; python3 -m http.server 8766 …`, seen in every 04 run): the failed attempt is the first real command after the `exit N`, and its message (`busy`, `taken`, `already running`…) is the error line. Shell syntax (`if`/`then`/`fi`, `for … in`, `{ }`) and assignments are glue, never a key. Splitting respects quotes (`curl "…?a=1&b"` is one part). Only the failing command part and **one** error line are kept, both redacted, ≤ 160 chars; never `ps`/`lsof` lines or PIDs.
- `key` is what a later command must share to count as a fix: a script's **base name** (`zones.py`, whether run as `python3 zones.py` in `levels/kitchen` or `python3 -I tools/zones.py` from the root), `python -m <module>`, or program + subcommand (`git push`, `npm run build`).
- A failure gets `fixed_by` when a command with the same `key` succeeds in the same session and differs from it (command or folder). The same command simply working again closes it as a one-off (`closed: "same-command-worked"`), unless it holds a `$variable` (`$P` may be another port now). Pairing uses the failed part's key only. **A check that finds the expected way blocked** counts too, with or without a non-zero exit (`kind: "check"`): a port check (`lsof`/`nc`/`ss`/`netstat` naming the port) whose output shows a listener there (`key: "port"`, `blocked: "8766"`), or `which`/`command -v`/`type X` finding nothing (`key: "tool:X"`). Only the check command and a written-out reason (`port 8766 already had a listener (lsof check)`) are kept, never its output. It pairs with the next way that works in the same prompt: another port or a `$PORT`-like variable; any other program. Not a check: a command that starts its own server and checks it. Closed `no-fix` at the next prompt, and `covered-by-rule` when an active failure lesson already names that port or tool (the lesson is why Claude checked). Otherwise Claude is told the pair once (`told`, a `paired` log event) and decides: a lesson (a rule with `source.kind: failure`) or "not a lesson for this project: <why>".
- `closed`: `rule` (a rule file was written after it was told), `not-a-lesson` (Claude's last message said so), `asked-at-stop` (the Stop hook asked once; closed either way), `same-command-worked`, `same-pair` (another failure with the same key, fixed by the same command: one pair to decide on), `no-fix`, `covered-by-rule`, `already-decided` (the same key and error were closed before). A closed pair is never raised again. Entries > 7 days old are dropped; max 20.
- `sessions`: at most 8; each event bumps the project-wide `seq` and stamps it on its session, and the session with the lowest `seq` is dropped first. A Stop for a session id with no entry does nothing.
- `sessions.<id>.surfaced`: rule ids already surfaced this session (`<id>@on` when shown at its `on` call), so each comes up once per channel.
- `sessions.<id>.noticed`: decision-like phrases from this session's prompts (redacted, ≤ 160 chars). `resolved` when a rule is captured after it; `nudged` once the Stop hook has blocked for it (it blocks once per phrase).
- `sessions.<id>.captured`: rule ids written this session.
- `sessions.<id>.rules_at_start`: a 16-character digest of each nsit rule and moment file as the session began; `rules_blocked`: digests of the files the Stop hook has already blocked for. A file whose digest is not in `rules_at_start` changed during the session and is validated at Stop, however it was written; it blocks at most once per file.
- **Shell writes.** PreToolUse denies a Bash command that writes into `.claude/rules/` or `.claude/nsit-moments/` (log event `denied`); reading, deleting, and moving a rule out to `.claude/nsit-archive/` are allowed.
- Commands and errors are redacted (§6) before they are stored.
- A version-1 file (one `session` plus `last_session`) is migrated on read: its session becomes the one entry in `sessions`.

## 4. `.claude/nsit/log.jsonl`

One JSON object per line, append-only:
```json
{"time": "2026-12-04T10:14:55Z", "session": "5f0c…", "event": "surfaced", "rule": "nsit-cards-crop-tight", "trigger": "PreToolUse", "target": "levels/street/cards.txt"}
{"time": "2026-12-04T10:01:30Z", "session": "5f0c…", "event": "noticed", "rule": null, "trigger": "UserPromptSubmit", "target": null}
```

| Field | Values |
|---|---|
| `event` | `noticed` (a prompt looked like a decision; no text kept) · `surfaced` · `reminded` · `denied` · `captured` (rule file written) · `paired` (a failed command and the one that worked were raised as a possible lesson; target = the command that worked) · `ended` · `stale` · `superseded` · `redacted` (a secret was removed before a write) |
| `trigger` | `InstructionsLoaded` (Claude Code loaded the rule: target is the file that matched `paths`, or the load reason such as `session_start`) · `PreToolUse` · `PostToolUse` · `SessionStart` · `UserPromptSubmit` (`noticed`) · `Stop` (`reminded` by the backstop: a noticed decision, the pointer line, or a fixed failure with no decision) |
| `target` | file path relative to the project, or the redacted command (≤ 200 chars), or for `redacted` the file and field name |

Never in the log: the raw prompt, tool output, file contents, a secret or the text that was redacted. Rotated at 1,000 lines (`log.jsonl.1`).

## 5. Lifecycle

```
active ──(expires_when met)──────────► ended
active ──(a ref is gone)─────────────► stale ──(Claude fixes refs/body)──► active
                                              └─(no longer true)─────────► ended
active ──(new decision on same topic)─► superseded  (+ superseded_by)
```

| Change | Fact noticed by | Proposed by | Accepted by | Written |
|---|---|---|---|---|
| new rule | hook (failure→success pair, violation) or Claude (a decision in the chat) | Claude | person | new file, `captured` |
| end | hook (date, branch, file conditions) or Claude (`confirmed-by-person`) | Claude | person | file moved to `.claude/nsit-archive/`, `status: ended`, `ended`, `ended` event |
| stale | hook (SessionStart; after `mv`/`rm`/`git mv`) | Claude (fix or end) | person | `status: stale` until fixed, `stale` event |
| supersede | hook lists same-topic rules at capture | Claude | person | old moved to `.claude/nsit-archive/` with `superseded`, `superseded_by`; new rule; `superseded` event |
| same topic again | hook lists same-topic rules at capture | Claude (update in place) | person | same file, new `updated` |

**What the hooks do to keep instructions clean (job 5).** Before Claude writes a rule file (PreToolUse on Write/Edit of `.claude/rules` or `nsit-moments`), the hook lists the active rules that cover the same thing — same `on`/enforce target or same `paths`, or two distinctive words in common (the closing "(who said this on …)" is ignored) — with id, scope and first line, plus `CLAUDE.md` lines that share two words; the same list comes with a noticed decision. A candidate that states a different quantity (numbers, `all`) or the opposite polarity (`never` vs not) is marked "may CONTRADICT", naming both. Claude updates the existing file or supersedes it (archive copy with `status: superseded`, `superseded_by`, `ended`; `superseded` event). The hooks never write rule text into `CLAUDE.md`: an edit of `CLAUDE.md` that would hold the pointer line twice, or copy a rule's body, is denied.

**What the hooks do for ending and stale (job 2).** SessionStart checks the machine-checkable `expires_when` values and each rule's refs (`refs`, plus paths and scripts written in backticks in the body; globs, placeholders, absolute paths and `.`-folders are not refs), and tells Claude which rules have ended or gone stale (with `git`'s rename when it knows one; `stale` event). A prompt that touches a `confirmed-by-person` rule (two distinctive words in common with its condition and text, or one of its files named) gets the fact with the condition and how to end it; Claude decides whether the person confirmed it. A rule whose condition is met, or whose `status` is not `active`, never reminds or enforces, even before its file is moved. Limit: Claude Code itself still loads a `stale` file that stays in `.claude/rules/`, so the SessionStart text tells Claude to use the current names until the rule is fixed.

Ended and superseded rules are **moved, not deleted**: the file goes from `.claude/rules/` to `.claude/nsit-archive/` (committed), keeping `paths`, `status`, `ended`/`superseded_by` and the reason. Claude Code only loads `.claude/rules/`, so an archived rule never reaches the model, whether or not it had `paths`; the judge and the hooks still read it. Only `.claude/rules/` files are `active` or `stale`; only archive files are `ended` or `superseded`.

## 6. Secrets

Redaction runs inside the one write function every file goes through (rule proposals checked by the hook before Claude writes them, `state.json`, `log.jsonl`). Nothing reaches disk unredacted.

Never written anywhere: values of `.env*` files, gitignored config values (e.g. a `token` in `config.json`), environment variables, anything matching the `./check` patterns, Telegram bot tokens (`\d{8,10}:[A-Za-z0-9_-]{35}`), values after `token=`/`key=`/`password=`/`secret=`/`Authorization:`, high-entropy strings ≥ 24 chars (except a plain 40-hex git SHA and a UUID), raw prompts and tool output.

A redacted value becomes `[redacted]` and logs a `redacted` event. If a quote or command is mostly secret after redaction, the field is dropped, not kept half-empty.

## 7. Limits

| What | Limit |
|---|---|
| rule file | ≤ 20 lines incl. frontmatter; body ≤ 2 lines, ≤ 400 chars, ends with `(<who> said this on <source.when>: <reason>)` or `(…, no reason given)` |
| active rules per project | ≤ 30; above that, Claude is told to merge or end the least-surfaced |
| rules surfaced per hook call | ≤ 5, most specific `paths` first |
| `additionalContext` per hook call | ≤ 2,000 chars (well under the 10,000 cap) |
| `CLAUDE.md` | at most one pointer line added |
| `state.json` | ≤ 20 pending failures; ≤ 64 KB |
| same rule (dedupe key) | same slug, **or** same `on` + overlapping `paths`/`refs` with the same topic. On capture the hook lists every active rule matching that key; Claude updates one of them instead of adding a file. |

## 8. Fields we may not need

- **`enforce.tool` / `enforce.pattern`**: dropped; `enforce` reuses the rule's `on`, so only `match` and `threshold` remain.
- **`updated`**: overlaps with `source.when` for rules never changed. Kept because job 5 updates a rule in place and the judge should see when it last changed.
- **`status: stale`**: could be a log event only, since a stale rule is fixed or archived in the same session it's noticed. Kept because a person may decline the fix, and the file should then say it's stale.
- **`source.fixed_by`**: nice for the judge, but the body already says what works; optional.
