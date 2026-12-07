# never-say-it-twice

A Claude Code plugin that gives a project a memory. When you decide something in passing ("never `--test`, it messages the whole chat"), the plugin has Claude keep it as a small rule file with who said it, when, and why. It brings the rule back in later sessions, at the folder or the command it is for. When a rule has run its course or the code has moved, it says so. When a rule keeps getting broken, it blocks the action instead of repeating the reminder.

**No model calls, no network.** The hooks are stdlib-only Python 3.9. They read hook input, files and `git`, and write files in your project. There is no HTTP client, no API key and no telemetry. The only subprocess is `git`, run locally. Claude itself writes the rule files, in your session, as normal edits you accept.

## Install

```
claude plugin marketplace add naxel/never-say-it-twice && claude plugin install never-say-it-twice@never-say-it-twice
```

That is the whole install. Checked by running exactly this with a clean, temporary `CLAUDE_CONFIG_DIR` (none of the author's own setup): the plugin installed, and in a new git project its `SessionStart` and `UserPromptSubmit` hooks fired from the installed copy (they created `.claude/nsit/` and logged the decision they noticed). The marketplace is cloned from GitHub over git, so `git` must be able to reach `github.com`.

Needs `python3` (3.9 or newer; the macOS Command Line Tools one is fine), `git`, and macOS or Linux. Nothing to configure. To try it on a project without your own setup, from a clone of this repo: `./try-plugin ~/some-project`.

## What it does

| Job | How |
|---|---|
| Remember what was agreed, and why | A hook spots decision-like wording in your message ([the shapes below](#what-the-hook-notices)). Claude then writes `.claude/rules/nsit-<slug>.md` with a quote, who, when and the reason. Standing rules load every session, so "why can't we use `--test`?" is answered from the first message: "you said this on 2026-12-01: it messages everyone." |
| Know when a rule stops applying | Each rule has `expires_when` (a date, a merged branch, a file that goes or appears, or "the person says so"). Rules name what they depend on (`refs`); when `tools/overlay.py` is renamed, the rule goes stale and Claude is told to fix or end it. Ended rules are moved to `.claude/nsit-archive/` with the reason. |
| Apply a rule only where it belongs | A rule with `paths:` is loaded by Claude Code when a matching file is read, and the plugin also shows it when a command or edit names a matching file. A rule tied to an action (`on: "Bash(git commit*)"`) is shown only at that call. Everything else stays out of the context. |
| Learn from what went wrong | A failing command followed by a different one that works (port 8766 busy, then 8767 fine) is paired. Claude is asked once whether it is a lesson about this project. The lesson keeps the failing command and one redacted error line, never the output. |
| Keep the instructions clean | When a new decision touches an existing `CLAUDE.md` line or rule (even with no change phrase: "set the round to 15 items" against "a round = all items"), Claude is shown it. It edits the old rule, or archives it as `superseded` and removes the old line. Restating a decision writes nothing. |
| Stop a rule being broken again | A rule can carry `enforce`. A reminder appears at the matching call; after the rule has been broken twice, the third attempt is denied and the reason quotes the rule, who said it and the count. |

## What the hook notices

A message counts when a sentence in it, not a question, has one of these:

- A standing word: "never …", "always …", "from now on", "going forward", "we agreed", "we decided", "every time", "whenever", "as a rule", "no longer", "stick to", "before you …", "after you …", "remember that …", "let's keep / switch / always …".
- Someone else's decision: "Anna said…", "the team lead wants…".
- A directive with its reason or how long it holds: "don't … because …", "leave the picker code alone for now", "no … in this repo".
- A named file or folder that is forbidden, frozen or the only place, no reason needed: "don't touch deploy.sh", "the legacy/ folder is read-only", "new scripts only go in tools/".
- A prohibition that opens the message: "no build tools please".
- A few Ukrainian markers: "відтепер", "не чіпай", "нічого не міняй у…", "тільки … і ніде більше", "ніколи / завжди" before a command.

A short message with none of these also counts when it changes something already written in `CLAUDE.md` or a rule ("make it 10 items per round" against "a round = all items").

If you gave no reason, Claude is told not to invent one: it writes `why: not given` and ends the rule with "no reason given". A rule with neither `paths` nor `on` is written with `scope: whole project`.

## Rule files written from the shell

The format check runs on Claude's Write and Edit tools, so the shell is guarded separately:

- A Bash command that writes into `.claude/rules/` or `.claude/nsit-moments/` is denied: a redirect or heredoc, `tee`, `cp`, `mv` into them, `sed -i`, `perl -i`, a script passed to `python3`, `node` and the like. Claude is told to use the Write tool instead. This covers every file in those two folders, your own rules included. Reading them (`cat`, `grep`, `ls`), deleting, and moving a rule out to `.claude/nsit-archive/` with `mv` or `git mv` stay allowed.
- As a backstop, when Claude finishes a turn, every `nsit-*.md` rule or moment file that changed during the session is checked, however it was written. A broken one holds the turn once, with the file and what is wrong; the same file is never held twice in a session.

## If a teammate does not have the plugin

Rules in `.claude/rules/` are ordinary project files: commit them and a teammate's Claude Code loads them, even without the plugin. The plugin is needed for the rest: noticing new decisions, the format check, rules in `.claude/nsit-moments/` and reminders at a command, the block after repeated breaks, the stale and ended checks, and the Bash guard.

## What it writes, and where

Everything is inside the project. Nothing is written to your home folder, and nothing outside the project.

| Path | Committed | Written by | What |
|---|---|---|---|
| `.claude/rules/nsit-<slug>.md` | yes | Claude, as an edit you accept | Active rules: standing decisions and lessons (`paths:` ones load only for those files) |
| `.claude/nsit-moments/nsit-<slug>.md` | yes | Claude, you accept | Steps tied to an action ("before you commit, run the linter"). Shown only at the matching tool call; Claude Code never loads this folder |
| `.claude/nsit-archive/nsit-<slug>.md` | yes | Claude, you accept | Ended or superseded rules, with the reason and the date |
| One line in `CLAUDE.md` | yes | Claude, you accept, once | A pointer to the rule folders. No rule text is ever copied into `CLAUDE.md` |
| `.claude/nsit/state.json` | no | hooks | Per-session bookkeeping: what was already shown, noticed phrases (redacted), digests of the rule files at session start, violation counts per rule, failures waiting to be paired (≤ 8 sessions, ≤ 20 failures, 7 days) |
| `.claude/nsit/log.jsonl` | no | hooks | One JSON line per event (`surfaced`, `noticed`, `captured`, `reminded`, `denied`, `violation`, `paired`, `stale`, `ended`, `superseded`, `redacted`). Rotates to `log.jsonl.1` at 1000 lines |
| `.claude/nsit/.gitignore` | — | hooks | Contains `*`, so the folder stays out of git. Your own `.gitignore` is never edited |
| `.claude/nsit/state.json.lock`, `log.jsonl.lock` | no | hooks | Lock files, so parallel hooks do not lose updates |
| `.claude/nsit/debug/` | no | hooks, **only with `NSIT_DEBUG=1`** | Redacted copies of hook input, for development. Off by default |

Hooks never write rule files or `CLAUDE.md`; they only add context for Claude, deny one tool call, or hold the end of a turn once for something left undone. A hook also checks each rule file before the Write or Edit tool writes it and refuses one that breaks the format, listing what to fix.

**Secrets are never kept.** Everything the hooks write (state, log, the quoted command and error of a lesson) is redacted first: known token shapes (GitHub, npm, AWS, Slack, Telegram, `sk-…`, private keys), passwords inside URLs, `Authorization` and `Bearer` values, `key=value` and `--api-key X` forms, long high-entropy strings, and every value the plugin knows to be secret (`.env*` files, secret-named keys in root `*.json` configs, secret-named environment variables, and any 12-character piece of one) are replaced with `[redacted]` before they are written. A rule file is written by Claude, not by a hook, so it is checked instead: one that contains any of the above is refused, and Claude is told to leave it out (a file that got there some other way is flagged at the end of the turn). A rule keeps the lesson, never the credential.

## Rule format

A rule is a markdown file with a small frontmatter and a body of one or two lines that ends with who, when and why (Claude Code strips the frontmatter before the model sees a rule, so the body carries the story):

```md
---
paths: ["levels/**/cards.txt"]
why: The erase box paints over half the icon; cropping tighter or cutting from the scene works.
source:
  kind: person
  who: the person
  when: 2026-12-04
  quote: "don't use the erase box in cards.txt, it paints over half the icon"
updated: 2026-12-04
status: active
expires_when: "never"
---
Cards in cards.txt are cropped tighter or cut with a scene line, never with an erase box (the person said this on 2026-12-04: it paints over half the icon).
```

| Field | Meaning |
|---|---|
| `paths` | Globs where the rule applies. Absent means the whole project, loaded every session |
| `on` | The risky call or the action, `Tool(glob)`, e.g. `"Bash(git commit*)"`. The rule is shown again at that call |
| `enforce` | `match` (a regex over the command) and `threshold` (default 2). Needs `on` |
| `why` | The reason, one line (required). `not given` when none was given; the body then ends "…, no reason given)" |
| `scope` | `whole project`, written when there is neither `paths` nor `on` |
| `source` | `kind` is `person`, `failure` or `file`, plus `who`, `when`, and a short `quote` (or the failing `command` and `error`) |
| `updated`, `status` | Last written; `active`, `ended`, `stale` or `superseded` |
| `expires_when` | `"never"`, `"date: 2026-12-31"`, `"branch-merged: redesign"`, `"file-gone: path"`, `"file-exists: path"`, or `"confirmed-by-person: <what>"` |
| `refs` | Paths or `path#name` the rule depends on; a missing one marks the rule stale |
| `ended`, `superseded_by` | Why, when and by what a rule stopped (archive only) |

Files stay short: a rule file is at most 20 lines. The full contract, with the `state.json` and `log.jsonl` shapes, is in [`docs/FORMAT.md`](docs/FORMAT.md).

## Why the block threshold is 2

The first miss can be habit: the reminder at the call already said so, and one slip does not prove a reminder is useless. Two misses after a reminder show that reminding does not work for this rule, so the third attempt is denied. The denial quotes the rule, who said it and the count, and tells Claude to run the command again without the forbidden part, so the work goes on. Only violations that actually ran count (a denied or failed call does not), and the count lasts across sessions. A rule can set a higher `threshold`, never below 1. A rule is only blockable when the breach is visible in the command (a flag, a trailer, a path); style and "ask me first" rules only remind.

A command that runs outside the project folder (`cd`, `git -C`, another `cwd`) is never reminded, counted or denied. Rules are read from this project's `.claude/` only.

## Tests

```
cd solution && python3 -m unittest discover -s tests -t .
```

The deterministic suite pipes JSON fixtures into each hook script. It needs no Claude session and no quota. It includes a regression set for the decision detector (decisions that must be noticed, ordinary requests that must stay silent). `scenarios/` holds the end-to-end runs: seven scenarios (`scenarios/run.sh <NN>`), one per job plus a four-session long run.

## Limits

- The decision detector is deterministic wording and number logic, not a model. An unusual phrasing can slip past it. The `remember` skill still lets Claude write a rule whenever it recognises one itself.
- A noticed message costs Claude one extra look at the rules. Ordinary requests do not.
- The Bash guard reads the command, it does not run it. A write it cannot see (a script file that writes a rule, `git checkout` of an old one) is not denied; for changed `nsit-*.md` files the end-of-turn check still applies.
- Hooks target Python 3.9 and `fcntl`, so no Windows.
