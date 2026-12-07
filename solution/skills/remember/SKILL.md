---
name: remember
description: Use when the person states a decision, a constraint, or a preference with a reason ("never push straight to main, CI only runs on PRs", "keep the API v1 routes untouched until the mobile release ships", "no lodash in this repo"), or relays someone else's ("Anna from design said…", "the team lead wants…"), or when a never-say-it-twice hook says it noticed one, or reports that something did not work and another way did (a possible lesson about how the project or machine works). Keeps it as a project rule in .claude/rules/nsit-<slug>.md with who said it, when, why and where it applies, so the next session knows.
---

# Remember a decision

Keep a decision as one small rule file that Claude Code loads in later sessions. Everything needed to write a valid file is on this page; a hook checks each rule file before it is written and refuses one that breaks these rules, listing what to fix.

## Is it a decision?

Yes: something meant to hold beyond this message. "never", "always", "from now on", "until …", "in this repo", a reason ("because …", "it breaks …"), or someone else's decision passed on.
Temporary decisions count: something that holds "for now" or "until X" ("don't touch the picker until the designer has seen it") is a rule, with `expires_when` saying when it ends.
No: a request that is fully done in this turn ("make the button bigger"), a code change you just made (the diff already records it), a question. Only such a finished request is a one-off. Don't write a rule for those; if a hook flagged one, say in one line that it was a one-off.

## Look before you write

1. The hook lists the instructions that may cover the same thing, each with its scope and first line: rules (`nsit-…  [scope]: first line`) and `CLAUDE.md` lines (`CLAUDE.md:<n>: …`). Read only those, not every file. If it listed none, list `.claude/rules/nsit-*.md` and `.claude/nsit-moments/nsit-*.md` once yourself.
2. **Same decision again** (same scope, same subject, even in other words, or only restated) → **edit that file** (new body, quote, dates) and say "updated nsit-<slug>"; if nothing changed, say it is already recorded and write nothing. Never add a second file.
3. **A new decision that replaces an old one** ("10 items per round" after "all items") → write or edit the rule with the new value, then move the old rule to `.claude/nsit-archive/` with `status: superseded`, `superseded_by: <the new rule id>` and `ended:` (`on: <today>`, `reason: <what replaced it>`), and delete the old file. A changed decision never sits next to the old one. When the hook says a rule "may CONTRADICT", two rules disagree: resolve it this way before writing, naming both.
4. **A line in `CLAUDE.md`** that the person's decision replaces or contradicts (`CLAUDE.md:<n>` in the hook's list): **remove that line** (Edit it out of `CLAUDE.md`) **and write the decision as an nsit rule** with the full format below. Do not rewrite the line in place: a bare line such as "Local server: python3 -m http.server 8767" has no who, when or why, and the rule has all three. Lines the person did not touch stay exactly as they are; never tidy or move the others. Never copy a rule's text into `CLAUDE.md`; the only thing the plugin adds there is the one pointer line (below), once.

## Where does it apply?

Decide by **what the decision is**, not by whether it mentions a command:

- **About specific files or folders** ("in the CSS files…", "anything under migrations/") → `paths`, in `.claude/rules/`.
- **A standing decision** about how the project works ("we never force-push to main", "no lodash in this repo", "don't call the payment API from tests") → no `paths`, in `.claude/rules/`. It is loaded in every session, so a later "why?" can be answered right away, before anything else happens.
  - If one tool call is the risky one, add `on` matching **that call itself**: `"Bash(git push*--force*)"`, `"Bash(*npm install*lodash*)"`. Not every command that mentions the file: `"Bash(*deploy.sh*)"` would also fire on `cat deploy.sh`. The rule is then shown again right at that call.
  - If the decision forbids something a command visibly contains (a flag, a trailer, a path), and Claude's own habit may push against it, add `enforce` next to `on`: `match` is a regex over the Bash command, and after the rule has been broken twice the plugin blocks that command (before that it only reminds). Example: "no `--force` pushes, ever" → `on: "Bash(git push*)"`, `enforce: {match: "--force|-f ", threshold: 2}`. Do **not** add `enforce` when nothing in the command shows the breach (style, naming, "ask me first"), when the rule is about files rather than commands, or when the person said "usually" or "try to": a block must never fire on a judgment call.
- **A step tied to an action** ("before you commit, run the linter", "after a migration, regenerate the schema dump") → `on` matching the action, no `paths`, and the file goes in **`.claude/nsit-moments/`**. It is shown only at that call; nobody needs it otherwise.

## The file

Path: `.claude/rules/nsit-<slug>.md`, or `.claude/nsit-moments/nsit-<slug>.md` for a step tied to an action. The slug names the **topic**, not the value (`nsit-round-size`, not `nsit-ten-items`): lowercase letters, digits and `-`, 3–40 characters.

```md
---
paths: ["db/migrations/**"]
why: Merged migrations have already run on the shared staging database; changing one leaves it out of sync.
source:
  kind: person
  who: the person, relaying the team lead
  when: 2026-11-30
  quote: "the team lead said never touch a migration once it's merged, add a new one"
updated: 2026-11-30
status: active
expires_when: "never"
---
Merged migrations in db/migrations/ are never edited; a change is a new migration (the team lead, via the person, said this on 2026-11-30: staging already ran them).
```

### Frontmatter

Between two `---` lines. Only this YAML subset: `key: value`, lists written inline as `["a", "b"]` with double-quoted items, and one level of mapping indented by two spaces (`source:`). Double-quote any value containing `:` or `#`.

| Field | Required | What to put |
|---|---|---|
| `paths` | when it is about specific files or folders | Globs relative to the project root: `["src/api/v1/**"]`, `["package.json"]`, `["content/**/*.md"]`. Claude Code then loads the rule only when a matching file is read. Leave it out only for a decision about the whole project. |
| `refs` | when the rule names a file or script of the repo | List every repo file or script the body names, as paths from the project root: `refs: ["tools/overlay.py", "levels/kitchen/level.json"]` (`path#name` when it depends on a function or word in that file). When one is renamed or deleted, a hook flags the rule as stale; without `refs` that only works for paths written in the body. |
| `on` | for a risky call or a step tied to an action | `"Tool(pattern)"` matching the call itself: `"Bash(git push*--force*)"` (the risky call of a standing rule), `"Bash(git commit*)"` (a step before committing), `"Bash(*migrate*)"` (after migrations), `"Edit(db/schema.sql)"` (editing one file). Always double-quoted. |
| `enforce` | only with `on`, for a forbidden thing a command shows | `enforce:` with two indented lines, `match: "<regex over the Bash command>"` (always double-quoted) and optional `threshold: 2` (the default: the first break can be habit, two breaks after a reminder show a reminder is not enough). Without `on` it is not valid. |
| `why` | yes | The reason in the person's terms, one line. If they gave none, write `not given`: never invent one. |
| `scope` | when there is neither `paths` nor `on` | `scope: whole project` |
| `source.kind` | yes | `person` for something said in the chat. (`failure` is for lessons from a failed command; `file` for a line adopted from an existing file.) |
| `source.who` | recommended | `the person` by default. Relayed: `the person, relaying Anna from design`. No emails or handles. |
| `source.when` | yes | Today's date, `YYYY-MM-DD`. |
| `source.quote` | yes for `person` | Their words, verbatim, at most 160 characters, in double quotes. Cut the rest with `…`. |
| `updated` | yes | Today's date, `YYYY-MM-DD`. |
| `status` | yes | `active`. |
| `expires_when` | yes | Always double-quoted. `"never"`, or when it stops applying: `"date: 2026-12-31"`, `"branch-merged: redesign"`, `"file-gone: <path>"`, `"file-exists: <path>"`, or `"confirmed-by-person: <what they must say>"` (for "until the designer has signed off"). |

### Body

After the closing `---`:
- One or two lines, at most 400 characters.
- **Only the current decision.** Never quote or name the value it replaced ("this replaces 'all items'", "was port 8766"): the old value must not appear anywhere in the active instructions. The history is in the archive file or in git.
- **A fact about the project, not an order**: "Merged migrations are never edited", not "NEVER EDIT MIGRATIONS".
- **No reason given:** end with `(<who> said this on <YYYY-MM-DD>, no reason given)` instead, and `why: not given`. Never invent a reason, and never present one you inferred as theirs, in `why`, the body or later. If you have a likely one, ask in your reply ("Is that because …?") and record it only once they say so.
- **Ends with who said it, when, and why, in parentheses: `(<who> said this on <YYYY-MM-DD>: <reason>)`**, with the same date as `source.when`: `(the person said this on 2026-12-04: …)`, `(Anna from design, via the person, said this on 2026-12-04: …)`. Claude Code shows only the body in later sessions, so who said it and why must be there.
- When a rule comes up later, cite it the way it reads: "you said this on 2026-12-04, because …" (or "Anna from design said, via you, …"), not "the project rule from 2026-12-04".

The whole file stays under 20 lines.

## A lesson from something that did not work

A hook may report a pair: something did not work (a command failed, or a check found the usual way blocked), then another way did. Decide whether it is a lesson.

**A lesson is a fact about how this project or this machine works that the next session would otherwise find out again the hard way.** Examples:
- the integration tests need the database container started first (`docker compose up -d db`);
- the migration script only runs from `backend/`, because it reads `./alembic.ini`;
- `npm run build` here needs `NODE_OPTIONS=--max-old-space-size=4096`, or it runs out of memory;
- `sed` here is the BSD one (macOS), so an in-place edit is `sed -i ''`, not `sed -i`.
- another program on this machine already holds what the project expects by default (its usual socket path, a lock file, a well-known port), so the project's tools must check and pick another. That counts even though the cause is a running process: assume it will be in the way next session too, unless you know it was temporary.

**Not a lesson:** a typo in a flag, a one-off network timeout, a file you had not created yet, a guess you corrected at once. Say in one line `not a lesson for this project: <why>` and keep nothing. Extra rules make the real ones harder to find.

A lesson is a standing rule in `.claude/rules/` (loaded from the start, so the next session doesn't fail first), with `source.kind: failure`:

```md
---
why: The test suite uses syntax the system Node 18 can't parse; the project pins Node 20 in .nvmrc.
source:
  kind: failure
  when: 2026-11-30
  command: "npm test"
  error: "SyntaxError: Unexpected token '??='"
  fixed_by: "nvm use && npm test"
updated: 2026-11-30
status: active
expires_when: "never"
scope: whole project
refs: [".nvmrc"]
---
Tests here need the Node version in .nvmrc; run `nvm use` first, the system Node fails to parse them (failed on 2026-11-30: SyntaxError on `??=` under Node 18).
```

- `source.command`, `source.error` (the one line that mattered, never full output) and optionally `source.fixed_by`, each at most 160 characters, with no secrets: drop tokens, keys and anything after `--api-key`, `--token`, `password=`.
- No `source.quote` or `source.who`: the command is the source.
- The body says **what to check or do first**, not only the value that happened to work: "start the db container before the integration tests", not "it worked at 14:02". The value that worked can follow as an example.
- It ends with `(failed on <source.when>: <reason>)`.
- Add `on` only if one call is where it bites, matching that call: `"Bash(*npm test*)"`.
- A rule for the same command already exists (the hook names it) → update that file.

## When a rule ends or goes stale

The hooks only state facts; you make the edit now with the Write or Edit tool. The permission prompt for that edit is how the person accepts it, so do not ask in chat first. Act on these facts as soon as you get them, before the work they asked for.

- **A rule's condition is met** (SessionStart names the rules whose date passed, file appeared or went, or branch merged; or, for `confirmed-by-person: …`, the hook shows the rule when the person's message touches it and they say it is done, e.g. "the designer signed it off, go ahead"). End it: write the same file to `.claude/nsit-archive/` with `status: ended` and `ended:` (`on: <today>`, `reason: <their words or the condition>`), then delete the old file from `.claude/rules/` (or `nsit-moments/`). Never delete a rule without the archive copy. Then do what they asked. If their message does not say the condition is met, ask once instead of ending it.
- **A rule names something that is gone** (SessionStart: "names `scripts/lint.py`, which no longer exists", with the new name when git knows it). Say so in one line and update the rule in place now (`updated:` today, keep `status: active`), then keep following it with the new name. If the thing is gone for good, end the rule. If they decline the edit, set `status: stale`; never delete it silently.
- A rule that still holds stays in force through all of this: ending one rule never loosens another.

## Never

- Never keep PIDs, timestamps, temporary paths or other values that are only true right now. Keep the stable fact (which port, which command works). `source.when` and `updated` are the only dates a rule needs.
- Never put a secret in the file: tokens, keys, passwords, values from `config.json` or `.env`, even if the person pasted one right next to the decision. Describe it instead ("the bot token in config.json").
- Never add more than one pointer line to `CLAUDE.md`. When you keep the first rule in a project, add this exact line as the new last line of `CLAUDE.md`, right after the old last line with no blank line before it, so the file grows by exactly one line (create the file if there is none), unless it is already there:
  ``Project decisions and lessons, each with why and where it came from: `.claude/rules/nsit-*.md`, and `.claude/nsit-moments/nsit-*.md` for ones tied to an action (kept by the never-say-it-twice plugin).``

## Write it now

Write the rule file now with the Write tool (Edit for an existing one). The permission prompt for that edit is how the person sees and accepts it, so do not ask in chat first ("shall I keep this?"). This is the same for a new rule, an update, an ending and a stale fix. Then say in one line what you kept and why ("Kept as `nsit-migrations-immutable`: staging already ran them."), or that no reason was given. If the hook refuses the file, fix what its reason lists and write it again.
