---
name: remember
description: Use when the person states a decision, a constraint, or a preference with a reason ("never run --test, it messages everyone", "leave the picker alone until I've tried it on the tablet", "no Co-Authored-By line in this repo"), or relays someone else's ("Anna from design said…", "the team lead wants…"), or when a never-say-it-twice hook says it noticed one. Keeps it as a project rule in .claude/rules/nsit-<slug>.md with who said it, when, why and where it applies, so the next session knows.
---

# Remember a decision

Keep a decision as one small rule file the next session loads. The file format is the contract in the plugin's `docs/FORMAT.md`; the essentials are below.

## Is it a decision?

Yes: something meant to hold beyond this message. "never", "always", "from now on", "until …", "in this repo", a reason ("because …", "it breaks …"), or someone else's decision passed on.
No: a one-off request ("make the button bigger"), a code change you just made (the diff already records it), a question. Don't write a rule for those; if a hook flagged one, say in a line that it was a one-off.

## Look before you write

1. List `.claude/rules/nsit-*.md` and read any on the same topic (the hook names likely ones).
2. Same topic already there → **edit that file** (new body, quote, `updated`), don't add a second one. A changed decision replaces the old one; it doesn't sit next to it.
3. A line in `CLAUDE.md` that says the same or the opposite → propose editing or removing that line too.

## Write the file

Path: `.claude/rules/nsit-<slug>.md`. The slug names the **topic**, not the value: `nsit-round-size`, not `nsit-ten-items`. `[a-z0-9-]`, 3–40 chars.

```md
---
paths: ["db/migrations/**"]
why: Applied migrations have already run on the shared staging database; changing one leaves it out of sync.
source:
  kind: person
  who: the person, relaying the team lead
  when: 2026-11-30
  quote: "the team lead said never touch a migration once it's merged, add a new one"
updated: 2026-11-30
status: active
expires_when: "never"
---
Merged migrations in db/migrations/ are never edited; a change is a new migration (the team lead via the person, 2026-11-30: staging already ran them).
```

| Field | What to put |
|---|---|
| `paths` | Only when the decision is about specific files or folders: globs relative to the project root (`["levels/**/cards.txt"]`, `["index.html"]`). Leave it out when it applies to the whole project. |
| `why` | The reason in the person's terms, one line. If they gave none, write what the decision protects, from their words. |
| `source.kind` | `person` for something said in the chat. |
| `source.who` | `the person` by default. Relayed: `the person, relaying Anna from design`. No emails or handles. |
| `source.when` | Today's date, `YYYY-MM-DD`. |
| `source.quote` | Their words, verbatim, ≤ 160 chars, in double quotes. Cut the rest with `…`. |
| `updated` | Today's date. |
| `status` | `active`. |
| `expires_when` | `"never"`, or when it ends: `"date: 2026-12-31"`, `"branch-merged: redesign"`, `"file-gone: <path>"`, `"file-exists: <path>"`, or `"confirmed-by-person: <what they must say>"` for "until I've tried it on the tablet". Always double-quoted. |

Body: one or two lines, ≤ 400 chars, **a fact about the project, not an order**, ending with `(<who>, <date>: <short reason>)`. Claude Code shows only the body to the model, so the reason and source must be in it.

Quote any value containing `:` or `#`. Keep the file under 20 lines.

## Never

- Never put a secret in the file: tokens, keys, passwords, values from `config.json` or `.env`, even if the person pasted one next to the decision. Describe it ("the bot token in config.json").
- Never add more than one pointer line to `CLAUDE.md`. If the project has none yet, the line is:
  ``Project decisions and lessons, each with why and where it came from: `.claude/rules/nsit-*.md` (kept by the never-say-it-twice plugin).``

## Propose it

Write the file with the normal Write/Edit tool, so the person sees and accepts it. Say in one line what you kept and why ("Kept as `nsit-dry-run-not-test`: --test messages real people."). A hook checks the file against the format; if it is refused, fix what the reason lists and write again.
