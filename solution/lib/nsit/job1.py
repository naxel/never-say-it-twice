"""Job 1, remember what was agreed and why: the hook handlers.

The hooks only state facts; Claude writes the rule (the `remember` skill) and the person accepts it.
"""
import os
import re
from typing import Optional

from . import decisions, frontmatter, guard, job2, job5, redact, rules, store, validate

CONTEXT_MAX = 2000
RULE_TOOLS = ("Write", "Edit", "MultiEdit")


def _sid(inp: dict) -> Optional[str]:
    return inp.get("session_id")


SPEAKER_NOTE = ("never-say-it-twice: this project keeps decisions as rule files (.claude/rules/nsit-*.md, "
                ".claude/nsit-moments/nsit-*.md). Each one ends with who said it, when and why: \"(the person said "
                "this on <date>: <reason>)\". \"The person\" is the person in this session, so when such a rule comes "
                "up, it is something they said: \"you said this on <date>, because <reason>\".")


def on_session_start(inp: dict, proj: str) -> Optional[dict]:
    if not os.path.isdir(os.path.join(proj, ".claude")) and not os.path.isdir(os.path.join(proj, ".git")):
        return None  # not a project folder we should start writing into
    with store.state_txn(proj) as state:
        guard.snapshot(proj, store.session(state, _sid(inp)))
    if not rules.list_rules(proj):
        return None
    text = "\n".join([SPEAKER_NOTE] + job2.session_facts(inp, proj))
    return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}


TOUCH_MAX = 400  # a longer prompt is a task description, not a decision that restates an instruction


def _touching(prompt: str, proj: str):
    """A short prompt with no decision marker that still talks about an existing CLAUDE.md line or active rule
    and carries a change signal ("make it 5", "use 8767", "instead", "only", "keep it …, no X"): two shared topic
    words (one for "keep it …, no X"). Topic overlap alone is a bug report or a plain request. Returns
    (phrase, lines naming what it touches) or (None, [])."""
    text = " ".join(prompt.split())
    if not text or len(text) > TOUCH_MAX or "?" in text:  # a question about the rules is not a decision
        return None, []
    if decisions.one_off(text):  # "just for this test", "this time", "for now": not a lasting change
        return None, []
    need = decisions.change_signal(text)
    if not need:
        # No change phrase: a stated number against a line holding a different number (or "all") is still a change.
        if not decisions.states_number(text):
            return None, []
        lines = [l for l in job5.describe(proj, {}, text, flag=False, min_shared=2)
                 if decisions.value_differs(text, _line_text(l))]
    else:
        lines = job5.describe(proj, {}, text, flag=False, min_shared=need)
    return (text[:decisions.PHRASE_MAX], lines) if lines else (None, [])


def _line_text(described: str) -> str:
    """The instruction itself from a `describe` line ("- id [scope]: text" or "- CLAUDE.md:3: text")."""
    return re.sub(r"^- (?:\S+:\d+|\S+ \[[^\]]*\](?: \(may CONTRADICT[^)]*\))?): ", "", described, count=1)


def on_user_prompt(inp: dict, proj: str) -> Optional[dict]:
    prompt = inp.get("prompt") or ""
    phrase = decisions.notice(prompt)
    touched = []
    if not phrase:
        phrase, touched = _touching(prompt, proj)
    if not phrase:
        return None
    secrets = redact.known_secrets(proj)
    phrase = redact.redact(phrase, secrets)
    with store.state_txn(proj) as state:
        sess = store.session(state, _sid(inp))
        sess["noticed"].append({"time": store.now(), "phrase": phrase, "resolved": False, "nudged": False})
    store.append_log(proj, "noticed", trigger="UserPromptSubmit", session=_sid(inp))

    lines = [
        'never-say-it-twice noticed what may be a lasting decision in this message: "%s"' % phrase,
        "Decisions are kept as .claude/rules/nsit-<slug>.md (or .claude/nsit-moments/ when tied to an action) with the `remember` skill (who, when, quote, why, "
        "where it applies). If it is one, write the rule file now with the Write tool (Edit for an existing one): the "
        "permission prompt for that edit is how the person accepts it, so do not ask in chat first. Something that holds "
        "\"for now\" or \"until X\" is a rule with `expires_when`; only a request fully done in this turn is a one-off.",
    ]
    same = touched or job5.describe(proj, {}, phrase, flag=False)
    if same:
        lines.append("Existing instructions that may cover the same thing (update one of these, or supersede it, "
                     "rather than adding a second file or a contradicting line):")
        lines += same
        lines.append(job5.ADVICE)
    text = "\n".join(lines)
    if len(text) > CONTEXT_MAX:
        text = text[:CONTEXT_MAX - 1] + "…"
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}}


_proposed_content = rules.proposed_content


def on_pre_tool(inp: dict, proj: str) -> Optional[dict]:
    tool = inp.get("tool_name")
    ti = inp.get("tool_input") or {}
    if tool not in RULE_TOOLS:
        return None
    loc = validate.rule_location(proj, ti.get("file_path", ""))
    if not loc:
        return None
    text = _proposed_content(proj, tool, ti)
    if text is None:
        return None
    found = validate.problems(text, os.path.basename(ti["file_path"]), loc, redact.known_secrets(proj))
    if not found:
        return None
    rid = os.path.basename(ti["file_path"])[:-3]
    store.append_log(proj, "denied", rule=rid, trigger="PreToolUse",
                     target=os.path.relpath(os.path.join(proj, ti["file_path"]), proj), session=_sid(inp))
    reason = ("never-say-it-twice: this rule file was not written because: " + "; ".join(found)
              + ". Fix these and write it again.")
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


def _meta(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            return frontmatter.split(f.read())[0]
    except (OSError, frontmatter.FrontmatterError):
        return {}


def on_post_tool(inp: dict, proj: str) -> Optional[dict]:
    tool = inp.get("tool_name")
    ti = inp.get("tool_input") or {}
    if tool not in RULE_TOOLS:
        return None
    if not validate.rule_location(proj, ti.get("file_path", "")):
        return None
    rid = os.path.basename(ti["file_path"])[:-3]
    with store.state_txn(proj) as state:
        sess = store.session(state, _sid(inp))
        if rid not in sess["captured"]:
            sess["captured"].append(rid)
        for n in sess["noticed"]:
            n["resolved"] = True
    event = "captured"
    if validate.rule_location(proj, ti["file_path"]) == "archive":
        meta = _meta(os.path.join(proj, ti["file_path"]))
        event = "superseded" if meta.get("status") == "superseded" else "ended"
    store.append_log(proj, event, rule=rid, trigger="PostToolUse",
                     target=os.path.relpath(os.path.join(proj, ti["file_path"]), proj), session=_sid(inp))
    return None


def on_stop(inp: dict, proj: str) -> Optional[dict]:
    """Block the stop once per unhandled item: a noticed decision with no rule written, or a rule written
    this session while CLAUDE.md still lacks the pointer line."""
    if inp.get("stop_hook_active"):
        return None
    with store.state_txn(proj) as state:
        sess = store.find_session(state, _sid(inp))
        if sess is None:
            return None
        pending = [n for n in sess.get("noticed", []) if not n.get("resolved") and not n.get("nudged")]
        need_pointer = bool(sess.get("captured")) and not sess.get("pointer_nudged") and not rules.has_pointer(proj)
        for n in pending:
            n["nudged"] = True
        if need_pointer:
            sess["pointer_nudged"] = True
        captured = list(sess.get("captured", []))
    if not pending and not need_pointer:
        return None
    parts = []
    if pending:
        quoted = "; ".join('"%s"' % n["phrase"] for n in pending[:3])
        parts.append("earlier in this session the person said something that looks like a lasting decision, and no "
                     "rule was written or updated for it: %s. If it holds beyond that turn (\"for now\" and \"until X\" too: "
                     "a rule with `expires_when`), write the rule file now with the Write tool (Edit for an existing one), "
                     "following the `remember` skill: the permission prompt for that edit is how the person accepts it, so "
                     "do not ask in chat first. Only if the request was fully done in that turn is it a one-off: say so "
                     "in one line." % quoted)
    if need_pointer:
        parts.append("a rule was kept this session (%s) but CLAUDE.md does not have the pointer line yet. With "
                     "Edit or Write now (the permission prompt is how the person accepts it; do not ask in chat first), "
                     "add this exact line as the new last line of CLAUDE.md, right after the old last line with no "
                     "blank line between (create the file if missing): %s"
                     % (", ".join(captured), rules.POINTER))
    store.append_log(proj, "reminded", trigger="Stop", session=_sid(inp))
    return {"decision": "block", "reason": "never-say-it-twice: " + " Also, ".join(parts)}
