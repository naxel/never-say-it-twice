"""Job 2, a rule that ends and a rule that goes stale: the hook handlers. They only state facts; Claude proposes
the edit (end: move the file to .claude/nsit-archive/ with `ended`; stale: update what it names), the person accepts."""
import os
import re
from typing import List, Optional

from . import frontmatter, lifecycle, redact, rules, store

CONTEXT_MAX = 2500

END_HOW = ("To end a rule: write it to .claude/nsit-archive/<same file name> with `status: ended` and `ended:` "
           "(`on: <today>`, `reason: <the person's words or the condition>`), keep the rest, then delete the old file "
           "in .claude/rules/ (never delete it without the archive copy). Make these edits now with the Write tool: "
           "the permission prompt for them is how the person accepts, so do not ask in chat first. Then go on with "
           "what they asked.")
STALE_HOW = ("Fix it now with the Edit tool: update the rule in place so it names what exists now (keep `status: active`), "
             "or end it if it no longer applies. The permission prompt for that edit is how the person accepts it, so do "
             "not ask in chat first; if they decline, set `status: stale` and say so. Until it is fixed, keep to the "
             "rule's intent using the current names.")


def _active(proj: str) -> list:
    return [r for r in rules.list_rules(proj) if r.meta.get("status", "active") in ("active", "stale")]


def session_facts(inp: dict, proj: str) -> List[str]:
    """Lines for SessionStart: rules whose condition is met, and rules that name something that is gone."""
    secrets = redact.known_secrets(proj)
    ended, stale = [], []
    for r in _active(proj):
        met = lifecycle.condition_met(r, proj)
        if met:
            ended.append("- %s: %s (expires_when: %s)" % (r.id, met, lifecycle.condition(r)))
            continue
        gone = lifecycle.missing_refs(r, proj)
        if gone:
            bits = []
            for ref in gone:
                new = lifecycle.renamed_to(proj, ref.split("#")[0])
                bits.append("`%s`%s" % (ref, " (git: renamed to `%s`)" % new if new else ""))
            stale.append("- %s names %s, which no longer exists" % (r.id, ", ".join(bits)))
            with store.state_txn(proj) as state:
                sess = store.session(state, inp.get("session_id"))
                fresh = r.id + "@stale" not in sess["surfaced"]
                if fresh:
                    sess["surfaced"].append(r.id + "@stale")
            if fresh:  # once per session per rule, not on every turn's SessionStart
                store.append_log(proj, "stale", rule=r.id, trigger="SessionStart", target=", ".join(gone)[:200],
                                 session=inp.get("session_id"))
    out = []
    if ended:
        out.append("never-say-it-twice: these rules have ended (their condition is met); end them now:")
        out += ended
        out.append(END_HOW)
    if stale:
        out.append("never-say-it-twice: these rules have gone stale:")
        out += stale
        out.append(STALE_HOW)
    return [redact.redact(line, secrets) for line in out]


def on_user_prompt(inp: dict, proj: str) -> Optional[dict]:
    """A prompt that touches a `confirmed-by-person` rule gets the fact: the rule, its condition, how to end it."""
    prompt = inp.get("prompt") or ""
    hit = [r for r in _active(proj) if lifecycle.touched_by(r, prompt)]
    if not hit:
        return None
    secrets = redact.known_secrets(proj)
    lines = ["never-say-it-twice: this message touches a rule that only the person can end:"]
    for r in hit[:3]:
        lines.append("- %s: ends when %s. Rule: %s" % (
            r.id, lifecycle.condition(r).partition(":")[2].strip(), " ".join(r.body.split())))
    lines.append("If this message says the condition is met (or the person confirms it), end the rule before the "
                 "edit. If it is not clear, ask once whether it is. If the message is about something else, ignore "
                 "this. " + END_HOW)
    text = redact.redact("\n".join(lines), secrets)
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                   "additionalContext": text[:CONTEXT_MAX]}}


_ARCHIVE_PATH = re.compile(r"nsit-archive/(nsit-[a-z0-9-]{3,40})\.md")


def on_post_tool(inp: dict, proj: str) -> Optional[dict]:
    """A rule moved into the archive with a shell command (`mv`, `git mv`, a heredoc) never passes the Write hook:
    log `ended`/`superseded` for it, once."""
    if inp.get("tool_name") != "Bash":
        return None
    command = (inp.get("tool_input") or {}).get("command") or ""
    ids = list(dict.fromkeys(_ARCHIVE_PATH.findall(command)))
    if "nsit-archive" in command:  # the path may be built from a variable (`mv x .claude/nsit-archive/$f`)
        try:
            ids += [fn[:-3] for fn in sorted(os.listdir(os.path.join(proj, rules.ARCHIVE_DIR)))
                    if re.fullmatch(r"nsit-[a-z0-9-]{3,40}\.md", fn) and fn[:-3] not in ids]
        except OSError:
            pass
    for rid in ids:
        path = os.path.join(proj, rules.ARCHIVE_DIR, rid + ".md")
        try:
            with open(path, encoding="utf-8") as f:
                meta = frontmatter.split(f.read())[0]
        except (OSError, frontmatter.FrontmatterError):
            continue
        event = "superseded" if meta.get("status") == "superseded" else "ended"
        if any(e.get("rule") == rid and e.get("event") == event for e in store.read_log(proj)):
            continue
        store.append_log(proj, event, rule=rid, trigger="PostToolUse", target=os.path.join(rules.ARCHIVE_DIR, rid + ".md"),
                         session=inp.get("session_id"))
    return None
