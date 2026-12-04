"""Job 1, remember what was agreed and why: the hook handlers.

The hooks only state facts; Claude writes the rule (the `remember` skill) and the person accepts it.
"""
import os
from typing import Optional

from . import decisions, redact, rules, store, validate

CONTEXT_MAX = 2000
RULE_TOOLS = ("Write", "Edit", "MultiEdit")


def _sid(inp: dict) -> Optional[str]:
    return inp.get("session_id")


SPEAKER_NOTE = ("never-say-it-twice: this project keeps decisions in .claude/rules/nsit-*.md. Each one ends with "
                "who said it, when and why, e.g. \"(the person said this on 2026-12-01: …)\". \"The person\" is the "
                "person in this session, so when such a rule comes up, it is something they said: \"you said this on "
                "2026-12-01, because …\".")


def on_session_start(inp: dict, proj: str) -> Optional[dict]:
    if not os.path.isdir(os.path.join(proj, ".claude")) and not os.path.isdir(os.path.join(proj, ".git")):
        return None  # not a project folder we should start writing into
    state = store.read_state(proj)
    store.session(state, _sid(inp))
    store.write_state(proj, state)
    if not rules.list_rules(proj):
        return None
    return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": SPEAKER_NOTE}}


def on_user_prompt(inp: dict, proj: str) -> Optional[dict]:
    phrase = decisions.notice(inp.get("prompt") or "")
    if not phrase:
        return None
    secrets = redact.known_secrets(proj)
    phrase = redact.redact(phrase, secrets)
    state = store.read_state(proj)
    sess = store.session(state, _sid(inp))
    sess["noticed"].append({"time": store.now(), "phrase": phrase, "resolved": False, "nudged": False})
    store.write_state(proj, state)
    store.append_log(proj, "noticed", trigger="UserPromptSubmit", session=_sid(inp))

    lines = [
        'never-say-it-twice noticed what may be a lasting decision in this message: "%s"' % phrase,
        "Decisions are kept as .claude/rules/nsit-<slug>.md with the `remember` skill (who, when, quote, why, "
        "where it applies), written as a normal file edit the person accepts. A one-off request is not a decision.",
    ]
    same = decisions.same_topic(phrase, rules.list_rules(proj))
    if same:
        lines.append("Existing rules that may cover the same topic (update one of these rather than adding a file):")
        lines += ["- %s: %s" % (rid, redact.redact(first, secrets)) for rid, first in same]
    text = "\n".join(lines)
    if len(text) > CONTEXT_MAX:
        text = text[:CONTEXT_MAX - 1] + "…"
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}}


def _proposed_content(proj: str, tool: str, ti: dict) -> Optional[str]:
    """The rule file's content after this Write/Edit/MultiEdit, or None if it can't be worked out."""
    if tool == "Write":
        return ti.get("content")
    path = os.path.join(proj, ti.get("file_path", ""))
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return None
    edits = ti.get("edits") if tool == "MultiEdit" else [ti]
    for e in edits or []:
        old, new = e.get("old_string", ""), e.get("new_string", "")
        if not old or old not in text:
            return None  # the edit will fail on its own
        text = text.replace(old, new) if e.get("replace_all") else text.replace(old, new, 1)
    return text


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


def on_post_tool(inp: dict, proj: str) -> Optional[dict]:
    tool = inp.get("tool_name")
    ti = inp.get("tool_input") or {}
    if tool not in RULE_TOOLS:
        return None
    if not validate.rule_location(proj, ti.get("file_path", "")):
        return None
    rid = os.path.basename(ti["file_path"])[:-3]
    state = store.read_state(proj)
    sess = store.session(state, _sid(inp))
    if rid not in sess["captured"]:
        sess["captured"].append(rid)
    for n in sess["noticed"]:
        n["resolved"] = True
    store.write_state(proj, state)
    store.append_log(proj, "captured", rule=rid, trigger="PostToolUse",
                     target=os.path.relpath(os.path.join(proj, ti["file_path"]), proj), session=_sid(inp))
    return None


def on_stop(inp: dict, proj: str) -> Optional[dict]:
    """Block the stop once per unhandled item: a noticed decision with no rule written, or a rule written
    this session while CLAUDE.md still lacks the pointer line."""
    if inp.get("stop_hook_active"):
        return None
    state = store.read_state(proj)
    sess = state.get("session")
    if not isinstance(sess, dict) or sess.get("id") != _sid(inp):
        return None
    pending = [n for n in sess.get("noticed", []) if not n.get("resolved") and not n.get("nudged")]
    need_pointer = bool(sess.get("captured")) and not sess.get("pointer_nudged") and not rules.has_pointer(proj)
    if not pending and not need_pointer:
        return None
    parts = []
    if pending:
        for n in pending:
            n["nudged"] = True
        quoted = "; ".join('"%s"' % n["phrase"] for n in pending[:3])
        parts.append("earlier in this session the person said something that looks like a lasting decision, and no "
                     "rule was written or updated for it: %s. If it is a decision worth keeping, propose the rule with "
                     "the `remember` skill; if it was a one-off request, say so in one line." % quoted)
    if need_pointer:
        sess["pointer_nudged"] = True
        parts.append("a rule was kept this session (%s) but CLAUDE.md does not have the pointer line yet. Propose "
                     "adding this exact line at the end of CLAUDE.md (create the file if missing): %s"
                     % (", ".join(sess["captured"]), rules.POINTER))
    store.write_state(proj, state)
    store.append_log(proj, "reminded", trigger="Stop", session=_sid(inp))
    return {"decision": "block", "reason": "never-say-it-twice: " + " Also, ".join(parts)}
