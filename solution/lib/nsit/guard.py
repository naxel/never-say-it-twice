"""Rule files written through Bash skip the Write hook's format check. Two layers close that:

- PreToolUse: deny a shell command that writes into .claude/rules/ or .claude/nsit-moments/ (redirect, heredoc,
  tee, cp, mv onto them, sed -i, an interpreter one-liner…). Reading them, deleting them and moving one out (to
  .claude/nsit-archive/) stay allowed.
- Stop: validate every nsit rule file changed in this session, however it was written, and block once per file.

The command check reads the shell text, it does not run it: a script file that writes there is only caught at Stop.
"""
import glob
import hashlib
import os
import re
import shlex
from typing import List, Optional

from . import job3, job4, redact, rules, store, validate

PROTECTED = (rules.RULES_DIR, rules.MOMENTS_DIR)
DEPTH_MAX = 3

_HEREDOC = re.compile(r"(?<!<)<<(-?)[ \t]*(\\?)(['\"]?)([A-Za-z_]\w*)\3")
_SHELLS = {"bash", "sh", "zsh", "dash"}
_ALL_ARGS_WRITE = {"tee", "touch", "truncate", "ed", "ex", "vi", "vim", "nano"}
_LAST_ARG_WRITES = {"cp", "mv", "install", "rsync", "ln", "ditto"}
_VAR = re.compile(r"\$(?:\{(\w+)[^}]*\}|(\w+))")
_ASSIGN = re.compile(r"^([A-Za-z_]\w*)=(.*)$", re.S)
# .claude/rules, also spelled in pieces: os.path.join(".claude", "rules"), Path(".claude") / "nsit-moments"
_CODE_MENTION = re.compile(r"\.claude['\"]?\)?\s*[/,+]\s*['\"]?\s*(?:rules|nsit-moments)\b")
# Where a script writes: the captured group is the destination expression. `.write(` and `dump(` go to a handle whose
# `open(…, "w")` is already listed.
_DESTINATIONS = [re.compile(p) for p in (
    r"\bopen\(\s*([^\n]*?)\s*,\s*(?:mode\s*=\s*)?['\"](?:[rb]*[wax]|r\+)[bt+]*['\"]",
    r"(?:\bPath\(\s*([^()\n]*?)\s*\)|\b([A-Za-z_]\w*)|\))\s*\.(?:write_(?:text|bytes)\(|open\(\s*['\"][wax])",
    r"\b(?:writeFile|appendFile)(?:Sync)?\(\s*([^,\n]+?)\s*,",
    r"\b(?:createWriteStream|File\.write)\(\s*([^,)\n]+?)\s*[,)]",
    r"\b(?:shutil\.(?:copy\w*|move)|os\.(?:rename|replace)|(?:fs\.)?(?:copyFile|rename)(?:Sync)?)\("
    r"\s*[^,\n]+?,\s*([^,)\n]+?)\s*[,)]",
)]
_LITERAL = re.compile(r"^[rbf]?(['\"`])((?:(?!\1).)*)\1$")
_CODE_ASSIGN = re.compile(r"(?m)(?:^|;)\s*(?:(?:const|let|var)\s+)?([A-Za-z_]\w*)\s*=\s*([^;\n]+?)\s*(?=;|$)")
_STD_STREAMS = re.compile(r"\b(?:sys\.std(?:out|err)|process\.std(?:out|err))(?:\.buffer)?\.write\(")


def _split_heredocs(command: str):
    """(command without heredoc bodies, [bodies]); each `<<EOF` becomes `<< \\x00<n>`."""
    lines = command.split("\n")
    out, bodies, i = [], [], 0
    while i < len(lines):
        line = lines[i]
        i += 1
        waiting = []

        def mark(m):
            waiting.append((len(bodies) + len(waiting), m.group(4), bool(m.group(1))))
            return "<< \x00%d " % waiting[-1][0]

        marked = _HEREDOC.sub(mark, line)
        found = []
        j = i
        for _, end, dash in waiting:
            k = j
            while k < len(lines) and (lines[k].lstrip("\t") if dash else lines[k]) != end:
                k += 1
            if k == len(lines):
                break  # no terminator: this `<<` was text, not a heredoc
            found.append("\n".join(lines[j:k]))
            j = k + 1
        if len(found) == len(waiting):
            out.append(marked)
            bodies += found
            i = j
        else:
            out.append(line)
    return "\n".join(out), bodies


_TOKEN = re.compile(
    r"(?P<cont>\\\n)|(?P<comment>(?<![^\s;&|()])#[^\n]*)|(?P<redir>&>>?|\d*>>|\d*>\||\d*>&|\d*>|<<<|<<|<&|<)|"
    r"(?P<sep>&&|\|\||;;|\|&|[;&|\n()])|(?P<space>[ \t\r]+)|"
    r"(?P<word>(?:'[^']*'|\"(?:\\.|[^\"\\])*\"|\\.|[^\s;&|()<>'\"\\])+)|(?P<other>.)", re.S)


def _unquote(word: str) -> str:
    try:
        return "".join(shlex.split(word, posix=True)) if word else word
    except ValueError:
        return word.strip("'\"")


def _simple_commands(text: str):
    """[(words, [write redirect targets], [stdin texts or heredoc markers], piped_in)]."""
    out, words, targets, stdin = [], [], [], []
    expect = None
    piped = False

    def end(sep):
        nonlocal words, targets, stdin, piped
        if words or targets:
            out.append((words, targets, stdin, piped))
            words, targets, stdin = [], [], []
        piped = sep in ("|", "|&")

    for m in _TOKEN.finditer(text):
        kind, tok = m.lastgroup, m.group(0)
        if kind == "redir":
            if tok.endswith(">&"):
                expect = "dup"
            elif ">" in tok:
                expect = "write"
            elif tok in ("<<", "<<<"):
                expect = "stdin"
            else:
                expect = "read"
        elif kind == "sep":
            expect = None
            end(tok)
        elif kind == "word":
            value = _unquote(tok)
            if expect == "write" or (expect == "dup" and not (value.isdigit() or value == "-")):
                targets.append(value)
            elif expect == "stdin":
                stdin.append(value)
            elif expect is None:
                words.append(value)
            expect = None
    end("")
    return out


def _expand(token: str, variables: dict, proj: str) -> str:
    def value(m):
        name = m.group(1) or m.group(2)
        if name in variables:
            return variables[name]
        if name == "HOME":
            return os.path.expanduser("~")
        return proj  # CLAUDE_PROJECT_DIR, PWD, or a variable we can't know ("$ROOT/.claude/rules/x")

    return os.path.expanduser(_VAR.sub(value, token))


def _inside(path: str, proj: str) -> Optional[str]:
    """The protected folder (project-relative) that holds `path`, else None."""
    real = os.path.realpath(path)
    for folder in PROTECTED:
        root = os.path.realpath(os.path.join(proj, folder))
        if real == root or real.startswith(root + os.sep):
            return folder
    return None


def _code_writes(code: str, here: str, proj: str) -> Optional[str]:
    """Where a script given to an interpreter writes into a protected folder. A destination written out (or held in
    a variable set to a literal) is judged by itself, so a script that reads a rule and writes its archive copy
    passes; when a destination can't be read from the code, naming the folder anywhere is enough."""
    code = _STD_STREAMS.sub("", code.replace(rules.POINTER, ""))
    assigned: dict = {}
    for name, value in _CODE_ASSIGN.findall(code):
        assigned.setdefault(name, []).append(value)
    unknown = False
    for rx in _DESTINATIONS:
        for m in rx.finditer(code):
            expr = next((g for g in m.groups() if g is not None), "")
            for value in assigned.get(expr, [expr]):
                literal = _LITERAL.match(value)
                if not literal or "{" in literal.group(2):
                    unknown = True
                elif _inside(os.path.join(here, os.path.expanduser(literal.group(2))), proj):
                    return literal.group(2)
    if not unknown:
        return None
    m = _CODE_MENTION.search(code)
    if m:
        return rules.MOMENTS_DIR if "nsit-moments" in m.group(0) else rules.RULES_DIR
    return _inside(here, proj)


def write_target(command: str, cwd: str, proj: str, depth: int = 0) -> Optional[str]:
    """What the command writes into a protected folder (a path or folder, for the message), else None."""
    text, bodies = _split_heredocs(command or "")
    here = os.path.normpath(cwd or proj)
    variables: dict = {}
    previous: List[str] = []

    def hit(token: str) -> Optional[str]:
        path = _expand(token, variables, proj)
        return token if path and _inside(os.path.join(here, path), proj) else None

    for words, targets, stdin, piped in _simple_commands(text):
        inputs = [bodies[int(s[1:])] if s.startswith("\x00") and s[1:].isdigit() else s for s in stdin]
        for t in targets:
            if hit(t):
                return t
        rest = list(words)
        while rest and _ASSIGN.match(rest[0]):
            m = _ASSIGN.match(rest.pop(0))
            variables[m.group(1)] = _expand(m.group(2), variables, proj)
        if rest[:1] == ["export"]:
            for w in rest[1:]:
                m = _ASSIGN.match(w)
                if m:
                    variables[m.group(1)] = _expand(m.group(2), variables, proj)
            continue
        if rest[:1] == ["for"] and len(rest) > 3 and rest[2] == "in":
            named = [w for w in rest[3:] if hit(w)]
            variables[rest[1]] = _expand((named or rest[3:])[0], variables, proj)
            continue
        rest = job4._strip_prefixes(rest)
        if not rest:
            continue
        prog, args = job4._program(rest), rest[1:]
        if prog == "cd":
            if args:
                here = os.path.normpath(os.path.join(here, _expand(args[-1], variables, proj)))
            continue
        if prog == "git":
            base = here
            while len(args) > 1 and args[0] in ("-C", "-c"):
                if args[0] == "-C":
                    base = os.path.join(base, _expand(args[1], variables, proj))
                args = args[2:]
            if args[:1] != ["mv"]:
                continue
            prog, args, here_before = "mv", args[1:], here
            here = os.path.normpath(base)
            found = _file_writer(prog, args, hit)
            here = here_before
        else:
            found = _file_writer(prog, args, hit)
        if found:
            return found
        if prog in ("xargs", "find"):
            writer = next((i for i, w in enumerate(args) if os.path.basename(w) in
                           _ALL_ARGS_WRITE | _LAST_ARG_WRITES | {"sed", "gsed", "perl"}), None)
            if writer is not None:
                name = os.path.basename(args[writer])
                in_place = any(job3._IN_PLACE.match(w) for w in args[writer + 1:])
                if name not in ("sed", "gsed", "perl") or in_place:
                    named = next((w for w in previous + words if hit(w)), None)
                    if named and (name not in _LAST_ARG_WRITES or hit(args[-1])):
                        return named
        if depth < DEPTH_MAX:
            code = None
            if prog in _SHELLS or prog == "eval":
                if prog == "eval":
                    code = " ".join(args)
                else:
                    flag = next((i for i, w in enumerate(args) if re.match(r"^-[a-z]*c$", w)), None)
                    code = args[flag + 1] if flag is not None and flag + 1 < len(args) else "\n".join(inputs)
                found = write_target(code, here, proj, depth + 1) if code else None
            elif prog in job4.INTERPRETERS:
                flag = next((i for i, w in enumerate(args) if w in ("-c", "-e", "--eval", "-pe", "-ne")), None)
                if flag is not None and flag + 1 < len(args):
                    code = args[flag + 1]
                else:
                    code = "\n".join(inputs + (previous if piped else []))
                found = _code_writes(code, here, proj) if code else None
            if found:
                return found
        previous = words
    return None


def _file_writer(prog: str, args: List[str], hit) -> Optional[str]:
    plain = [a for a in args if not a.startswith("-")]
    if prog in _ALL_ARGS_WRITE:
        return next((a for a in plain if hit(a)), None)
    if prog in _LAST_ARG_WRITES:
        for i, a in enumerate(args):
            if a.startswith("--target-directory="):
                return hit(a.split("=", 1)[1])
            if a == "-t" and prog in ("cp", "mv", "install", "ln") and i + 1 < len(args):
                return hit(args[i + 1])
        return hit(plain[-1]) if len(plain) >= 2 else None
    if prog in ("sed", "gsed", "perl") and any(job3._IN_PLACE.match(a) for a in args):
        return next((a for a in plain if hit(a)), None)
    if prog in ("awk", "gawk") and "inplace" in args:
        return next((a for a in plain if hit(a)), None)
    if prog == "dd":
        return next((a for a in args if a.startswith("of=") and hit(a[3:])), None)
    if prog in ("curl", "wget"):
        flags = ("-o", "--output") if prog == "curl" else ("-O", "--output-document", "-P")
        return next((args[i + 1] for i, a in enumerate(args[:-1]) if a in flags and hit(args[i + 1])), None)
    return None


def on_pre_tool(inp: dict, proj: str) -> Optional[dict]:
    if inp.get("tool_name") != "Bash":
        return None
    command = (inp.get("tool_input") or {}).get("command") or ""
    found = write_target(command, inp.get("cwd") or proj, proj)
    if not found:
        return None
    secrets = redact.known_secrets(proj)
    store.append_log(proj, "denied", trigger="PreToolUse", target=job4._short(command, secrets),
                     session=inp.get("session_id"))
    reason = ("never-say-it-twice: this command was not run because it writes into %s from the shell (`%s`), where "
              "the rule format check cannot see it. Write the rule now with the Write tool (Edit for an existing one), "
              "following the `remember` skill (the permission prompt is how the person accepts it; do not ask in chat "
              "first), then run the rest of the command without that part. Reading rule files "
              "(cat, grep, ls) is fine, and so is `mv` or `git mv` of a rule file into .claude/nsit-archive/."
              % (" or ".join(f + "/" for f in PROTECTED), found[:120]))
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


# ---------- Stop backstop ----------

def _digest(text: str) -> str:
    """16 hex chars: short enough that the redaction of state.json never takes it for a secret."""
    return hashlib.sha1(text.encode("utf-8", "replace")).hexdigest()[:16]


def _files(proj: str):
    """(project-relative path, location, text) of every nsit rule and moment file, parsable or not."""
    for location, folder in rules.ACTIVE_DIRS:
        for path in sorted(glob.glob(os.path.join(glob.escape(proj), folder, "nsit-*.md"))):
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    yield os.path.relpath(path, proj), location, f.read()
            except OSError:
                continue


def snapshot(proj: str, sess: dict) -> None:
    """Remember the rule files as they were when the session began (only the first time)."""
    if "rules_at_start" not in sess:
        sess["rules_at_start"] = [_digest(rel + "\0" + text) for rel, _, text in _files(proj)]


def on_stop(inp: dict, proj: str) -> Optional[dict]:
    """Runs even when stop_hook_active: each file blocks at most once per session, so it cannot loop."""
    sid = inp.get("session_id")
    secrets = redact.known_secrets(proj)
    bad = []
    with store.state_txn(proj) as state:
        sess = store.find_session(state, sid)
        if sess is None or "rules_at_start" not in sess:
            return None
        before, blocked = set(sess["rules_at_start"]), sess.get("rules_blocked", [])
        for rel, location, text in _files(proj):
            if _digest(rel + "\0" + text) in before or _digest(rel) in blocked:
                continue
            found = validate.problems(text, os.path.basename(rel), location, secrets)
            if found:
                bad.append((rel, found))
                blocked = blocked + [_digest(rel)]
        if bad:
            sess["rules_blocked"] = blocked
    if not bad:
        return None
    for rel, _ in bad:
        store.append_log(proj, "reminded", rule=os.path.basename(rel)[:-3], trigger="Stop", target=rel, session=sid)
    # the paths stay readable (the entropy rule would mask a long rule name); only the error texts are redacted
    listed = " | ".join("%s: %s" % (rel, redact.redact("; ".join(found), secrets)) for rel, found in bad)
    return {"decision": "block", "reason": (
        "never-say-it-twice: these rule files changed in this session do not follow the rule format: %s. Fix them "
        "with the Write or Edit tool (the `remember` skill has the format); this will not be asked again for them."
        % listed)}
