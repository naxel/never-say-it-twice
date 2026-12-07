"""Job 5, keep the instructions clean: facts for Claude before it writes a rule, so it updates instead of adding a
duplicate, supersedes instead of contradicting, and keeps exactly one pointer line in CLAUDE.md.

The hooks only list and flag; Claude decides and the person accepts."""
import os
import re
from typing import List, Optional

from . import decisions, frontmatter, redact, rules, validate

CONTEXT_MAX = 2200
_NEG = re.compile(r"\b(never|no|not|don't|dont|without|avoid|stop)\b", re.I)
_NUM = re.compile(r"(?<![\d-])\d{1,5}(?![\d-])")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
CLAUDE_FILES = ("CLAUDE.md", os.path.join(".claude", "CLAUDE.md"))


def _scope(meta: dict) -> str:
    bits = []
    if meta.get("paths"):
        bits.append("paths " + ", ".join(map(str, meta["paths"])))
    if meta.get("on"):
        bits.append("on " + str(meta["on"]))
    if isinstance(meta.get("enforce"), dict):
        bits.append("enforce " + str(meta["enforce"].get("match")))
    return "; ".join(bits) or "whole project"


_TAIL = re.compile(r"\s*\([^()]*\b(?:said this|failed) on \d{4}-\d{2}-\d{2}(?::|, no reason given)[^()]*\)\.?\s*$")


def _core(body: str) -> str:
    """The body without its closing "(who said this on <date>: <reason>)", which every rule has."""
    return _TAIL.sub("", body.strip())


def _text(meta: dict, body: str) -> str:
    why = str(meta.get("why") or "")
    return " ".join([_core(body), "" if why == "not given" else why, " ".join(map(str, meta.get("paths") or [])),
                     " ".join(map(str, meta.get("refs") or [])), str(meta.get("on") or "")])


def _first(body: str) -> str:
    return next((ln.strip() for ln in body.splitlines() if ln.strip()), "")[:160]


def _numbers(text: str) -> set:
    """The quantities a body states: its numbers, and `all` (all items vs 10 items)."""
    found = set(_NUM.findall(_DATE.sub("", text)))
    if re.search(r"\ball\b", text, re.I):
        found.add("all")
    return found


def _enough(shared: set, need: int) -> bool:
    """Enough in common: `need` distinctive words, where a token with a digit (a port, a version, a count such as
    `8766`) is specific enough to count twice."""
    return sum(2 if re.search(r"\d", w) else 1 for w in shared) >= need


def _same_target(a: dict, b: dict) -> bool:
    """Same `on` (and same enforce match), or the same `paths`."""
    if a.get("on") and a.get("on") == b.get("on"):
        ea, eb = a.get("enforce"), b.get("enforce")
        return (ea or {}).get("match") == (eb or {}).get("match") if (ea or eb) else True
    return bool(a.get("paths")) and sorted(map(str, a.get("paths"))) == sorted(map(str, b.get("paths") or []))


def candidates(proj: str, meta: dict, body: str, exclude: Optional[str] = None, min_shared: int = 2) -> List[dict]:
    """Active rules that cover the same thing as (meta, body): same scope target, or at least two distinctive
    words in common. Each: id, scope, first line, whether it may contradict (a different number, or the opposite
    polarity)."""
    want = decisions.topic_words(_text(meta, body), True)
    out = []
    for r in rules.list_rules(proj):
        if r.id == exclude or r.meta.get("status", "active") != "active":
            continue
        shared = want & decisions.topic_words(_text(r.meta, r.body), True)
        if not _enough(shared, min_shared) and not _same_target(meta, r.meta):
            continue
        a, b = _core(body), _core(r.body)
        na, nb = _numbers(a), _numbers(b)
        contradicts = bool((na and nb and na != nb) or bool(_NEG.search(a)) != bool(_NEG.search(b)))
        out.append({"id": r.id, "scope": _scope(r.meta), "first": _first(r.body), "contradicts": contradicts,
                    "shared": sorted(shared)[:4]})
    return out[:5]


def claude_md_lines(proj: str, text: str, min_shared: int = 2) -> List[str]:
    """`CLAUDE.md:<n>: <line>` for lines of the project's own instructions that share two distinctive words
    (stemmed: "failed" meets "failure") with text; the plugin's pointer line never counts."""
    want = decisions.topic_words(text, True)
    out = []
    for rel in CLAUDE_FILES:
        try:
            with open(os.path.join(proj, rel), encoding="utf-8") as f:
                lines = f.read().splitlines()
        except OSError:
            continue
        for n, line in enumerate(lines, 1):
            if line.strip() == rules.POINTER or not line.strip() or line.lstrip().startswith("#"):
                continue
            if _enough(want & decisions.topic_words(line, True), min_shared):
                out.append("%s:%d: %s" % (rel, n, line.strip()[:160]))
    return out[:4]


def describe(proj: str, meta: dict, body: str, exclude: Optional[str] = None, flag: bool = True,
             min_shared: int = 2) -> List[str]:
    secrets = redact.known_secrets(proj)
    lines = []
    for c in candidates(proj, meta, body, exclude, min_shared):
        tag = " (may CONTRADICT this)" if flag and c["contradicts"] else ""
        lines.append("- %s [%s]%s: %s" % (c["id"], c["scope"], tag, c["first"]))
    lines += ["- " + l for l in claude_md_lines(proj, _text(meta, body), min_shared)]
    return [redact.redact(l, secrets) for l in lines]


ADVICE = ("If one of these covers the same decision, edit THAT file (new body, quote, dates) and say you updated it; "
          "do not add a second file. If the new decision replaces it, write the new rule, then move the old one to "
          ".claude/nsit-archive/ with `status: superseded`, `superseded_by: <new rule id>` and `ended:` (`on`, "
          "`reason`). A CLAUDE.md line (`CLAUDE.md:<n>`) that the person's decision replaces has no who, when or why: "
          "remove that line and write the decision as an nsit rule with the full format (why, source, scope), never "
          "edit it in place and never leave the old one next to the new one. CLAUDE.md lines the person did not "
          "touch stay as they are.")


def on_pre_tool(inp: dict, proj: str) -> Optional[dict]:
    tool = inp.get("tool_name")
    ti = inp.get("tool_input") or {}
    if tool not in ("Write", "Edit", "MultiEdit"):
        return None
    path = ti.get("file_path", "")
    rel = os.path.relpath(os.path.normpath(os.path.join(proj, path)), proj)
    if rel in CLAUDE_FILES:
        return _claude_md(proj, tool, ti)
    loc = validate.rule_location(proj, path)
    if loc not in ("rules", "moments"):
        return None
    text = rules.proposed_content(proj, tool, ti)
    if text is None:
        return None
    try:
        meta, body = frontmatter.split(text)
    except frontmatter.FrontmatterError:
        return None
    rid = os.path.basename(path)[:-3]
    lines = describe(proj, meta, body, exclude=rid)
    if not lines:
        return None
    flagged = [l for l in lines if "CONTRADICT" in l]
    head = "never-say-it-twice: before this rule file is written, these existing instructions cover the same thing:"
    if flagged:
        head = ("never-say-it-twice: this rule may contradict an active one (both named below); resolve it before "
                "writing:")
    out = "\n".join([head] + lines + [ADVICE])
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": out[:CONTEXT_MAX]}}


def _claude_md(proj: str, tool: str, ti: dict) -> Optional[dict]:
    """CLAUDE.md gets exactly one pointer line from the plugin, and never a copy of a rule's text."""
    text = rules.proposed_content(proj, tool, ti)
    if text is None:
        return None
    problems = []
    n = sum(1 for l in text.splitlines() if l.strip() == rules.POINTER)
    if n > 1:
        problems.append("it would hold the plugin's pointer line %d times; keep exactly one" % n)
    flat = " ".join(text.split())
    for r in rules.list_rules(proj):
        body = " ".join(r.body.split())
        if len(body) >= 40 and body in flat:
            problems.append("it copies the text of rule %s; the pointer line is the only thing the plugin adds, "
                            "the rule stays in its own file" % r.id)
    if not problems:
        return None
    reason = "never-say-it-twice: this CLAUDE.md edit was not made because " + "; ".join(problems) + "."
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}
