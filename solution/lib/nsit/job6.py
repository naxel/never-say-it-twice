"""Job 6, stop a rule being broken again: a rule with `enforce` reminds below its threshold, denies from it.

A violation is a command that matched the rule's `on` and `enforce.match` and actually ran (PostToolUse). A denied
or failed command is never counted. The count lives per rule at project level in state.json; the rule is looked up
in this project only, and a command run in another folder is never touched.
"""
import os
import re
from typing import List, Optional, Tuple

from . import job3, job4, lifecycle, redact, rules, store

DEFAULT_THRESHOLD = 2
HISTORY_MAX = 10


def _sid(inp: dict) -> Optional[str]:
    return inp.get("session_id")


def _threshold(rule) -> int:
    t = (rule.meta.get("enforce") or {}).get("threshold", DEFAULT_THRESHOLD)
    return t if isinstance(t, int) and t >= 1 else DEFAULT_THRESHOLD


def _hits(inp: dict, proj: str) -> List[Tuple[object, "re.Match"]]:
    """Active rules with `enforce` whose `on` and `match` both fit this Bash command, run inside this project."""
    if inp.get("tool_name") != "Bash":
        return []
    ti = inp.get("tool_input") or {}
    command = ti.get("command") or ""
    out = []
    for r in rules.list_rules(proj):
        enf = r.meta.get("enforce")
        if not lifecycle.live(r, proj) or not isinstance(enf, dict) or not r.meta.get("on"):
            continue
        if not job3.on_matches(str(r.meta["on"]), "Bash", ti, proj):
            continue
        try:
            m = re.search(str(enf.get("match") or "\x00"), command, re.IGNORECASE)
        except re.error:
            continue
        if m and job3.runs_here(inp, proj, command):
            out.append((r, m))
    return out


def _source(rule, secrets) -> str:
    src = rule.meta.get("source") if isinstance(rule.meta.get("source"), dict) else {}
    who = src.get("who") or "the person"
    bits = ["%s said this" % who if src.get("kind") == "person" else "source: %s" % (src.get("kind") or "unknown")]
    if src.get("when"):
        bits.append("on %s" % src["when"])
    text = " ".join(bits)
    if src.get("quote"):
        text += ': "%s"' % src["quote"]
    return redact.redact(text, secrets)


def on_pre_tool(inp: dict, proj: str) -> Optional[dict]:
    hits = _hits(inp, proj)
    if not hits:
        return None
    secrets = redact.known_secrets(proj)
    state = store.read_state(proj)
    lines, denied = [], None
    for r, m in hits:
        count = int((state.get("rules", {}).get(r.id) or {}).get("violations") or 0)
        threshold = _threshold(r)
        why = redact.redact(str(r.meta.get("why") or ""), secrets)
        body = redact.redact(" ".join(r.body.split()), secrets)
        if count >= threshold:
            denied = denied or (r, m, count)
            continue
        lines.append("- %s: %s Why: %s (%s). Broken %d time%s so far; from %d it is blocked."
                     % (r.id, body, why, _source(r, secrets), count, "" if count == 1 else "s", threshold))
    command = (inp.get("tool_input") or {}).get("command") or ""
    if denied:
        r, m, count = denied
        store.append_log(proj, "denied", rule=r.id, trigger="PreToolUse", session=_sid(inp),
                         target=job4._short(command, secrets))
        reason = ("never-say-it-twice: blocked by rule %s, broken %d times (%s). Rule: %s Why: %s. "
                  "Run the command again without the part the rule forbids (it matched `%s`). If the person asked for "
                  "it on purpose, tell them the rule is theirs to end or change if they have changed their mind "
                  "(%s): say so and it is archived or edited, then the command goes through."
                  % (r.id, count, _source(r, secrets), redact.redact(" ".join(r.body.split()), secrets),
                     redact.redact(str(r.meta.get("why") or ""), secrets).rstrip(" ."), m.group(0),
                     os.path.relpath(r.path, proj)))
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": reason}}
    for r, _ in hits:
        store.append_log(proj, "reminded", rule=r.id, trigger="PreToolUse", session=_sid(inp),
                         target=job4._short(command, secrets))
    text = "never-say-it-twice: this command breaks a rule of this project:\n" + "\n".join(lines)
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": text}}


def on_post_tool(inp: dict, proj: str) -> Optional[dict]:
    hits = _hits(inp, proj)
    if not hits:
        return None
    secrets = redact.known_secrets(proj)
    command = job4._short((inp.get("tool_input") or {}).get("command") or "", secrets)
    notes = []
    with store.state_txn(proj) as state:
        for r, _ in hits:
            entry = state.setdefault("rules", {}).setdefault(r.id, {})
            entry["violations"] = int(entry.get("violations") or 0) + 1
            entry["last_violation"] = store.now()
            hist = entry.setdefault("history", [])
            hist.append({"time": entry["last_violation"], "command": command})
            entry["history"] = hist[-HISTORY_MAX:]
            notes.append((r, entry["violations"]))
    for r, n in notes:
        store.append_log(proj, "violation", rule=r.id, trigger="PostToolUse", session=_sid(inp), target=command)
    r, n = notes[0]
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext":
            "never-say-it-twice: that command broke rule %s (%d time%s now; from %d it is blocked). Tell the person "
            "it slipped through, and if they ask for it to be undone, do it without what the rule forbids."
            % (r.id, n, "" if n == 1 else "s", _threshold(r))}}
