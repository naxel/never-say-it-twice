"""Job 3, apply a rule only where it belongs.

Path rules (`paths`) are loaded by Claude Code itself when a matching file is read with the Read tool; the
InstructionsLoaded hook only logs that. A Bash command that names a matching file (`cat`, `sed -i`) or a
Write/Edit with no Read before it bypasses that, so PreToolUse surfaces the path rule then. Moment rules live in
.claude/nsit-moments/, which Claude Code never loads, so only PreToolUse shows them. Moment rules (`on: "Tool(pattern)"`) are surfaced here, by PreToolUse, and
only for a tool call that matches. Each rule is logged as `surfaced` at most once per session.
"""
import fnmatch
import os
import re
import shlex
from typing import List, Optional

from . import lifecycle, redact, rules, store

ON_RE = re.compile(r"^\s*([A-Za-z]+)\((.*)\)\s*$")
FILE_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
MAX_RULES = 5
CONTEXT_MAX = 2000
_SPLIT = re.compile(r"\s*(?:&&|\|\||;|\||\n)\s*")
_ENV_PREFIX = re.compile(r"^(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)+")


def _sid(inp: dict) -> Optional[str]:
    return inp.get("session_id")


def _rel(proj: str, path: str) -> str:
    if not path:
        return ""
    full = os.path.normpath(os.path.join(proj, path))
    rel = os.path.relpath(full, proj)
    return "" if rel.startswith("..") else rel


def command_parts(command: str) -> List[str]:
    """`cd x && FOO=1 git commit -m y` -> ["cd x", "git commit -m y"] (env prefixes dropped)."""
    out = []
    for part in _SPLIT.split(command or ""):
        part = _ENV_PREFIX.sub("", part.strip())
        if part:
            out.append(part)
    return out


def on_matches(on: str, tool: str, tool_input: dict, proj: str) -> Optional[str]:
    """The matched target (command part or file path) when `on` matches this tool call, else None."""
    m = ON_RE.match(on or "")
    if not m:
        return None
    want, pattern = m.group(1), m.group(2).strip()
    if want == "Bash":
        if tool != "Bash":
            return None
        for part in command_parts(tool_input.get("command", "")):
            if fnmatch.fnmatchcase(part, pattern):
                return part
        return None
    if want in FILE_TOOLS:
        if tool not in FILE_TOOLS:
            return None
        rel = _rel(proj, tool_input.get("file_path") or tool_input.get("notebook_path") or "")
        return rel if rel and fnmatch.fnmatchcase(rel, pattern) else None
    if want == tool:  # any other tool, matched on its name only
        return tool
    return None


def _globs_match(globs, rel: str) -> bool:
    """`levels/**/cards.txt` style globs; `**/` may also match no folder at all."""
    for g in globs or []:
        g = str(g)
        if fnmatch.fnmatchcase(rel, g) or fnmatch.fnmatchcase(rel, g.replace("**/", "")):
            return True
    return False


def bash_paths(command: str, cwd: str, proj: str) -> List[str]:
    """Project-relative paths of files named in a Bash command, following `cd` inside it:
    `cd levels/bathroom; sed -i … cards.txt` -> ["levels/bathroom/cards.txt"]."""
    out = []
    here = cwd or proj
    for part in command_parts(command):
        try:
            words = shlex.split(part)
        except ValueError:
            words = part.split()
        if not words:
            continue
        if words[0] == "cd" and len(words) > 1:
            here = os.path.normpath(os.path.join(here, os.path.expanduser(words[1])))
            continue
        for w in words[1:]:
            if w.startswith("-") or any(c in w for c in "*?[]$`"):
                continue
            full = os.path.normpath(os.path.join(here, os.path.expanduser(w)))
            rel = _rel(proj, full)
            if rel and os.path.isfile(full) and rel not in out:
                out.append(rel)
    return out


def runs_here(inp: dict, proj: str, command: str) -> bool:
    """False when the command runs in a folder outside this project (a `cd` or `git -C` on the way, or cwd)."""
    here = os.path.realpath(inp.get("cwd") or proj)
    root = os.path.realpath(proj)

    def inside(path: str) -> bool:
        return path == root or path.startswith(root + os.sep)

    if not inside(here):
        return False
    for part in command_parts(command):
        words = part.split()
        if words[:1] == ["cd"] and len(words) > 1:
            here = os.path.realpath(os.path.join(here, os.path.expanduser(words[1])))
            if not inside(here):
                return False
        elif "-C" in words[:4] and words[0] == "git" and words.index("-C") + 1 < len(words):
            target = os.path.realpath(os.path.join(here, os.path.expanduser(words[words.index("-C") + 1])))
            if not inside(target):
                return False
    return True


_TOKEN = re.compile(r"[A-Za-z0-9_./~-]+")


def command_files(command: str, cwd: str, proj: str) -> List[str]:
    """Project-relative paths a Bash command names anywhere in its text, also inside a heredoc or an assignment
    (`p='levels/kitchen/level.json'`, `sed -i '' s/a/b/ levels/kitchen/level.json`), following a `cd`. Files need
    not exist yet. Only tokens that look like paths (a `/` or an extension)."""
    here = os.path.normpath(cwd or proj)
    bases = [here]
    for part in command_parts(command):
        words = part.split()
        if words[:1] == ["cd"] and len(words) > 1:
            here = os.path.normpath(os.path.join(here, os.path.expanduser(words[1])))
            bases.append(here)
    out = []
    for tok in _TOKEN.findall(command or ""):
        if "/" not in tok and "." not in tok.strip("."):
            continue
        tok = tok[2:] if tok.startswith("./") else tok
        for base in bases:
            rel = _rel(proj, os.path.join(base, os.path.expanduser(tok)))
            if rel and rel not in out:
                out.append(rel)
    return out


_SHELL_WRITER = re.compile(r"^(?:sed|gsed|perl)$")
_IN_PLACE = re.compile(r"^-[A-Za-z]*i|^--in-place")
_REDIRECT = re.compile(r"(?<![0-9&<])>>?(?![>&])\s*[\'\"]?([^\s\'\"|;&<>()]+)")
_SCRIPT_WRITE = re.compile(
    r"open\([^()]*[\'\"](?:[rb]*[wax]|r\+)[bt+]*[\'\"]|\bwrite\(|\bdump\(|\bwrite_(?:text|bytes)\(")


def written_files(command: str, cwd: str, proj: str) -> List[str]:
    """Project-relative paths a Bash command WRITES: `sed -i` / `perl -pi` on it, `> f` / `>> f`, `tee f`, `mv`/`cp`
    onto it, or, when a script in the command opens a file for writing / calls write( or dump(, every file the
    command names. A read (`cat`, `grep`, `git diff`, `python3 -c json.load`) writes nothing."""
    out: List[str] = []

    def add(files):
        out.extend(f for f in files if f not in out)

    here = os.path.normpath(cwd or proj)
    for part in command_parts(command):
        try:
            words = shlex.split(part)
        except ValueError:
            words = part.split()
        if not words:
            continue
        if words[0] == "cd" and len(words) > 1:
            here = os.path.normpath(os.path.join(here, os.path.expanduser(words[1])))
            continue
        flags = [w for w in words[1:] if w.startswith("-")]
        args = [w for w in words[1:] if not w.startswith("-")]
        named = []
        if _SHELL_WRITER.match(os.path.basename(words[0])) and any(_IN_PLACE.match(f) for f in flags):
            named = args
        elif words[0] == "tee":
            named = args
        elif words[0] in ("mv", "cp", "install") and len(args) >= 2:
            named = args[-1:]
        for m in _REDIRECT.finditer(part):
            named.append(m.group(1))
        for w in named:
            add(command_files(w, here, proj))
    if _SCRIPT_WRITE.search(command or ""):
        add(command_files(command, cwd or proj, proj))
    return out


def _mark(state: dict, sid: Optional[str], rid: str) -> bool:
    """Record rid as surfaced this session; False if it already was. Keys: "<id>" when the rule's text reached
    Claude (native load, path match), "<id>@on" when its `on` moment was hit, so a standing rule loaded at session
    start is still shown again at its risky call, once."""
    sess = store.session(state, sid)
    if rid in sess["surfaced"]:
        return False
    sess["surfaced"].append(rid)
    return True


def on_pre_tool(inp: dict, proj: str) -> Optional[dict]:
    tool = inp.get("tool_name") or ""
    ti = inp.get("tool_input") or {}
    active = [r for r in rules.list_rules(proj) if lifecycle.live(r, proj)]
    hits = []  # (rule, target, surfaced key)
    cmd_files = None
    for r in active:
        if r.meta.get("on") and not r.meta.get("enforce"):  # an enforced rule's `on` moment belongs to job 6
            target = on_matches(str(r.meta["on"]), tool, ti, proj)
            if not target and tool == "Bash":
                # an Edit/Write moment also fires on a shell command that WRITES a file matching its glob (a read does not)
                m = ON_RE.match(str(r.meta["on"]))
                if m and m.group(1) in FILE_TOOLS:
                    if cmd_files is None:
                        cmd_files = written_files(ti.get("command", ""), inp.get("cwd") or proj, proj)
                    target = next((f for f in cmd_files if fnmatch.fnmatchcase(f, m.group(2).strip())), None)
            if target and (tool != "Bash" or runs_here(inp, proj, ti.get("command", ""))):
                hits.append((r, target, r.id + "@on"))
    # A path rule reaches Claude natively only when the file is read with Read. A Bash command that names a
    # matching file (cat, sed -i, …), or a Write/Edit with no Read before it (a new file), gets the rule here.
    files = []
    if any(r.meta.get("paths") for r in active):
        if tool == "Bash":
            files = bash_paths(ti.get("command", ""), inp.get("cwd") or proj, proj)
            files += [f for f in command_files(ti.get("command", ""), inp.get("cwd") or proj, proj) if f not in files]
        elif tool in FILE_TOOLS:
            f = _rel(proj, ti.get("file_path") or ti.get("notebook_path") or "")
            files = [f] if f else []
    if files:
        for r in active:
            if r.meta.get("paths") and not any(h[0].id == r.id for h in hits):
                f = next((f for f in files if _globs_match(r.meta["paths"], f)), None)
                if f:
                    hits.append((r, f, r.id))
    if not hits:
        return None
    with store.state_txn(proj) as state:
        fresh = [(r, target) for r, target, key in hits[:MAX_RULES] if _mark(state, _sid(inp), key)]
    if not fresh:
        return None
    secrets = redact.known_secrets(proj)
    lines = []
    for r, target in fresh:
        body = " ".join(r.body.split())
        lines.append("- %s: %s" % (r.id, redact.redact(body, secrets)))
        store.append_log(proj, "surfaced", rule=r.id, trigger="PreToolUse", target=target, session=_sid(inp))
    text = "never-say-it-twice: a project rule applies to this step:\n" + "\n".join(lines)
    if len(text) > CONTEXT_MAX:
        text = text[:CONTEXT_MAX - 1] + "…"
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": text}}


def on_instructions_loaded(inp: dict, proj: str) -> Optional[dict]:
    """Log an nsit rule that Claude Code loaded: target = the file that triggered it, or the load reason."""
    path = inp.get("file_path") or ""
    rel = _rel(proj, path)
    folder, name = os.path.split(rel)
    if folder != rules.RULES_DIR or not (name.startswith("nsit-") and name.endswith(".md")):
        return None
    rid = name[:-3]
    with store.state_txn(proj) as state:
        fresh = _mark(state, _sid(inp), rid)
    if not fresh:
        return None
    reason = inp.get("load_reason") or ""
    target = _rel(proj, inp.get("trigger_file_path") or "") if reason == "path_glob_match" else reason
    store.append_log(proj, "surfaced", rule=rid, trigger="InstructionsLoaded", target=target or reason,
                     session=_sid(inp))
    return None
