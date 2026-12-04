"""Job 4, learn from what went wrong: a failed Bash command, then a similar one that works, becomes a lesson
proposal. Claude decides whether it is a lesson for this project; the hooks only state the pair.

What a failure looks like to the hooks (probe, 2026-12-04):
- a command that exits non-zero arrives as PostToolUseFailure, `error` = "Exit code N\\n" + the whole output;
- a server started with `&` that dies at once arrives as a *successful* PostToolUse, the traceback in stdout.

Kept at project level in state.json `pending_failures` (docs/FORMAT.md 3): the redacted command part, one error
line (never the output), the pairing key, the folder. Not kept: commands whose non-zero exit is an answer
(grep with no match, lsof finding nothing, test being false…), or failures with no error line at all.
"""
import datetime
import os
import re
import shlex
import uuid
from typing import List, Optional, Tuple

from . import redact, rules, store, validate

CONTEXT_MAX = 2000
FIELD_MAX = 160
MAX_PENDING = 20
MAX_AGE_DAYS = 7
RULE_TOOLS = ("Write", "Edit", "MultiEdit")

# Programs whose non-zero exit is an answer, not a failure: Claude runs exactly these while looking around.
ANSWER_PROGRAMS = {
    "grep", "egrep", "fgrep", "rg", "ag", "ack", "lsof", "pgrep", "pkill", "pidof", "ps", "test", "[", "[[",
    "diff", "cmp", "comm", "which", "type", "hash", "whereis", "false", "nc", "ls", "cat", "head", "tail",
    "file", "stat", "find", "fd", "wc", "readlink", "realpath", "jq",
}
GIT_ANSWERS = {"diff", "grep", "merge-base", "show-ref", "rev-parse", "ls-remote", "check-ignore", "cat-file",
               "ls-files", "status", "log", "show", "branch", "config"}
# Programs that only glue a command together; never the thing that failed.
GLUE = {"cd", "pushd", "popd", "echo", "printf", "sleep", "true", ":", "export", "set", "unset", "source", ".",
        "wait", "pwd", "kill", "trap", "exit", "return", "read", "local", "eval", "fi", "done", "esac", "{", "}",
        "else", "for", "case", "select", "function", "in"}
# Shell keywords in front of a command: `if lsof …`, `then echo …`, `! grep …`.
KEYWORDS = {"if", "then", "elif", "while", "until", "do", "!"}
GUARD_RE = re.compile(r"^exit\s+[1-9]")
PREFIXES = {"env", "sudo", "time", "nohup", "exec", "nice", "caffeinate"}
INTERPRETERS = {"python", "node", "bash", "sh", "zsh", "ruby", "perl", "deno", "bun", "tsx", "ts-node", "php"}
SUBCOMMAND_RE = re.compile(r"^[a-z][a-z0-9:_-]*$")
RUN_TOOLS = {"npm", "pnpm", "yarn", "bun"}

# Any error-looking line (a foreground failure); the last one wins, as tracebacks end with the exception.
ERROR_RE = re.compile(r"(?i)\b[A-Za-z]*(Error|Exception)\b|\berror\b|errno|\bin use\b|no such file|not found|"
                      r"permission denied|refused|^fatal:|\bfailed\b|\bcannot\b|can't|could not|EADDRINUSE|ENOENT|"
                      r"\bbusy\b|\btaken\b|\boccupied\b|already (running|in use|exists|listening)")
# Strong signs that a command started in the background died (its tool call still "succeeded").
STRONG_RE = re.compile(r"\b[A-Z]\w*(Error|Exception): |Errno \d+|EADDRINUSE|(?i:address already in use)|"
                       r"command not found|No such file or directory")
EXIT_RE = re.compile(r"^Exit code (\d+)\s*\n?")
# Split a command into parts, also on a lone `&` (background), never on `2>&1`, `&>`, `&&`.
_SPLIT = re.compile(r"\s*(?:&&|\|\||;|\||\n|(?<![&>])&(?![&>]))\s*")
_BG_SPLIT = re.compile(r"(?<![&>])&(?![&>])")
_ENV_WORD = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
NOT_A_LESSON_RE = re.compile(r"(?i)not a lesson")


def _sid(inp: dict) -> Optional[str]:
    return inp.get("session_id")


def _words(part: str) -> List[str]:
    try:
        return shlex.split(part)
    except ValueError:
        return part.split()


def _strip_prefixes(words: List[str]) -> List[str]:
    """Drop `FOO=1`, `env`, `sudo`, `nohup`, `timeout 5` … in front of the real program."""
    i = 0
    while i < len(words):
        w = words[i]
        if _ENV_WORD.match(w):
            i += 1
        elif w in KEYWORDS:
            i += 1
        elif os.path.basename(w) in PREFIXES:
            i += 1
            while i < len(words) and words[i].startswith("-"):
                i += 1
        elif os.path.basename(w) == "timeout" and i + 1 < len(words):
            i += 2
        else:
            break
    return words[i:]


def _program(words: List[str]) -> str:
    p = os.path.basename(words[0]) if words else ""
    return "python" if re.match(r"^python[0-9.]*$", p) else p


_QUOTED = re.compile(r"'[^']*'|\"(?:[^\"\\]|\\.)*\"")
_HIDE = {"&": "\x00", "|": "\x01", ";": "\x02", "\n": "\x03"}
_SHOW = {v: k for k, v in _HIDE.items()}


def _hide_quoted(command: str) -> str:
    """Mask & | ; and newlines inside quotes, so `curl "…?a=1&b"` is not split at its `&`."""
    return _QUOTED.sub(lambda m: "".join(_HIDE.get(c, c) for c in m.group(0)), command or "")


def _show(text: str) -> str:
    return "".join(_SHOW.get(c, c) for c in text)


def parts(command: str) -> List[str]:
    return [_show(p) for p in (x.strip() for x in _SPLIT.split(_hide_quoted(command))) if p]


def background_parts(command: str) -> List[str]:
    """Parts started with a lone `&`: `python3 -m http.server 8766 & sleep 1` -> ["python3 -m http.server 8766"]."""
    out = []
    for line in _hide_quoted(command).split("\n"):
        pieces = _BG_SPLIT.split(line)
        for piece in pieces[:-1]:  # every piece followed by `&`
            sub = parts(_show(piece))
            if sub:
                out.append(sub[-1])
    return out


def is_answer(part: str) -> bool:
    """True when this part's non-zero exit is an answer (no match, not found, false, different)."""
    words = _strip_prefixes(_words(part))
    if not words:
        return True
    prog = _program(words)
    if prog in GLUE:
        return True
    if prog in ANSWER_PROGRAMS:
        return True
    if prog == "command" and "-v" in words[1:2]:
        return True
    if prog == "git":
        sub = next((w for w in words[1:] if not w.startswith("-")), "")
        return sub in GIT_ANSWERS
    return False


def key(part: str) -> Optional[str]:
    """What a later command must share to count as the same attempt. Scripts pair on their base name, so
    `python3 zones.py` run in levels/kitchen and `python3 -I tools/zones.py …` from the root share "zones.py";
    `python3 -m http.server 8766` -> "python -m http.server"; `npm run build` -> "npm run build"; `git push` -> "git push"."""
    words = _strip_prefixes(_words(part))
    if not words:
        return None
    prog = _program(words)
    if prog in INTERPRETERS:
        args = iter(words[1:])
        for w in args:
            if prog == "python" and w == "-m":
                mod = next(args, "")
                return "python -m " + mod if mod else "python -m"
            if w in ("-c", "-e"):
                return prog + " " + w
            if w in ("-W", "-X", "-O") or (prog == "node" and w in ("-r", "--require")):
                next(args, None)
                continue
            if w.startswith("-"):
                continue
            return os.path.basename(w)
        return prog
    if "/" in words[0] or "." in prog:
        return prog  # ./tools/grid.sh, tools/zones.py run directly
    subs = [w for w in words[1:] if not w.startswith("-")]
    if subs and SUBCOMMAND_RE.match(subs[0]):
        if prog in RUN_TOOLS and subs[0] == "run" and len(subs) > 1:
            return "%s run %s" % (prog, subs[1])
        return "%s %s" % (prog, subs[0])
    return prog


def error_line(output: str, strong: bool = False) -> Optional[str]:
    """The one line that matters: the last error-looking line of the output (never the output itself)."""
    rx = STRONG_RE if strong else ERROR_RE
    for line in reversed((output or "").splitlines()):
        line = line.strip()
        if line and rx.search(line):
            return line
    return None


def _short(text: str, secrets) -> str:
    text = " ".join(redact.redact(text, secrets).split())
    return text if len(text) <= FIELD_MAX else text[:FIELD_MAX - 1] + "…"


def _rel_cwd(inp: dict, proj: str) -> str:
    cwd = inp.get("cwd") or proj
    rel = os.path.relpath(os.path.normpath(cwd), proj)
    return "." if rel.startswith("..") else rel


def _prune(state: dict) -> None:
    """Drop entries older than 7 days; keep at most 20, oldest first out."""
    cutoff = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=MAX_AGE_DAYS)
              ).strftime("%Y-%m-%dT%H:%M:%SZ")
    kept = [f for f in state.get("pending_failures", []) if isinstance(f, dict) and (f.get("time") or "") >= cutoff]
    state["pending_failures"] = kept[-MAX_PENDING:]


def _record(inp: dict, proj: str, part: str, err: str) -> None:
    k = key(part)
    if not k:
        return
    secrets = redact.known_secrets(proj)
    entry = {"id": "f-" + uuid.uuid4().hex[:6], "session": _sid(inp), "time": store.now(), "tool": "Bash",
             "key": k, "cwd": _rel_cwd(inp, proj), "command": _short(part, secrets), "error": _short(err, secrets),
             "fixed_by": None, "told": None, "closed": None}
    with store.state_txn(proj) as state:
        _prune(state)
        state["pending_failures"].append(entry)
        state["pending_failures"] = state["pending_failures"][-MAX_PENDING:]


def failed_part(command: str, exit_code: int) -> Optional[str]:
    """The part that most likely failed, or None when the non-zero exit is an answer. The shell's exit status is
    the last part's (or, in an && chain, the first failing one's); we take the last part that is not glue, and skip
    when that part is an answer program, or when every non-glue part is."""
    ps = parts(command)
    real = [p for p in ps if _program(_strip_prefixes(_words(p))) not in GLUE]
    if not real:
        return None
    if all(is_answer(p) for p in real):
        return None
    # `if lsof …8766; then echo busy; exit 1; fi; python3 -m http.server 8766 …`: Claude's own guard stopped the
    # attempt, so what failed is the first real command after the guard, not the last one in the script.
    g = next((i for i, p in enumerate(ps) if GUARD_RE.match(p)), None)
    if g is not None:
        after = [p for p in ps[g + 1:] if p in real and not is_answer(p)]
        if after:
            return after[0]
    last = real[-1]
    if is_answer(last):
        if exit_code == 1:
            return None
        cands = [p for p in real if not is_answer(p)]
        return cands[-1] if cands else None
    return last


def on_failure(inp: dict, proj: str) -> Optional[dict]:
    """PostToolUseFailure: keep a failed Bash command (redacted, one error line) at project level."""
    if inp.get("tool_name") != "Bash" or inp.get("is_interrupt"):
        return None
    command = (inp.get("tool_input") or {}).get("command") or ""
    error = inp.get("error") or ""
    m = EXIT_RE.match(error)
    code = int(m.group(1)) if m else 1
    output = error[m.end():] if m else error
    part = failed_part(command, code)
    if not part:
        return None
    err = error_line(output)
    if not err:
        return None  # no error line: nothing a later session could learn from
    _record(inp, proj, part, err)
    return None


def _output(resp) -> str:
    if isinstance(resp, dict):
        return "\n".join(str(resp.get(k) or "") for k in ("stdout", "stderr"))
    return str(resp or "")


def _rule_for(proj: str, k: str) -> Optional[str]:
    """An active failure rule whose source.command has the same key."""
    for r in rules.list_rules(proj):
        src = r.meta.get("source") if isinstance(r.meta.get("source"), dict) else {}
        if src.get("kind") == "failure" and src.get("command"):
            if any(key(p) == k for p in parts(str(src["command"]))):
                return r.id
    return None


def _pair_text(f: dict, rule_id: Optional[str]) -> str:
    lines = ["never-say-it-twice: earlier in this session `%s` failed (%s), and `%s` then worked."
             % (f["command"], f["error"], f["fixed_by"]),
             "Decide whether this shows how this project or machine works, something a later session would hit "
             "again. If it does, propose a lesson with the `remember` skill (source.kind failure with command, error, "
             "fixed_by), stated as what to check or do first rather than only the value that happened to work. If "
             "it was a one-off (a typo, a flaky network, a wrong guess), say in one line \"not a lesson for this "
             "project: <why>\". Either answer closes this; it will not come up again."]
    if rule_id:
        lines.append("Existing rule %s already covers this command: update it rather than adding a file." % rule_id)
    return "\n".join(lines)


def on_post_tool(inp: dict, proj: str) -> Optional[dict]:
    """PostToolUse: a background start that died is a failure; a success that matches an open failure of this
    session pairs with it (Claude is told once); writing a rule file closes this session's told pairs."""
    tool = inp.get("tool_name")
    ti = inp.get("tool_input") or {}
    sid = _sid(inp)
    if tool in RULE_TOOLS:
        if validate.rule_location(proj, ti.get("file_path", "")) in ("rules", "moments"):
            with store.state_txn(proj) as state:
                for f in state.get("pending_failures", []):
                    if f.get("session") == sid and f.get("told") and not f.get("closed"):
                        f["closed"] = "rule"
        return None
    if tool != "Bash":
        return None
    command = ti.get("command") or ""
    out = _output(inp.get("tool_response"))
    bg = background_parts(command)
    if bg:
        err = error_line(out, strong=True)
        if err:
            part = next((p for p in reversed(bg) if not is_answer(p)), None)
            if part:
                _record(inp, proj, part, err)
                return None  # the start failed; this is no fix for anything
    secrets = redact.known_secrets(proj)
    cwd = _rel_cwd(inp, proj)
    keyed = [(key(p), p) for p in parts(command) if not is_answer(p)]
    keyed = [(k, p) for k, p in keyed if k]
    if not keyed:
        return None
    told = None
    with store.state_txn(proj) as state:
        pend = state.get("pending_failures", [])
        for f in reversed(pend):
            if f.get("session") != sid or f.get("fixed_by") or f.get("closed"):
                continue
            # the primary key only: pairing on any part's key matched `for p in <pids>` loops (04 run, 2026-12-04)
            hit = next((p for k, p in keyed if k == f.get("key")), None)
            if hit is None:
                continue
            fixed = _short(hit, secrets)
            # same text and folder = nothing changed, unless it holds a variable (`$P` may be another port now)
            if fixed == f.get("command") and cwd == f.get("cwd") and "$" not in fixed:
                f["closed"] = "same-command-worked"  # nothing changed: a one-off, not a lesson
                continue
            f["fixed_by"] = fixed
            f["fixed_cwd"] = cwd
            dup = any(g is not f and g.get("closed") and g.get("key") == f["key"] and g.get("error") == f["error"]
                      for g in pend)
            if dup:
                f["closed"] = "already-decided"  # this pair was raised before and answered
                continue
            f["told"] = store.now()
            told = dict(f)
            for g in pend:  # 8766 failed, 8767 failed, 8768 worked: one pair to decide on, not two
                if g is not f and g.get("session") == sid and not g.get("closed") and g.get("key") == f["key"]:
                    g["fixed_by"], g["closed"] = fixed, "same-pair"
            break
    if not told:
        return None
    store.append_log(proj, "paired", trigger="PostToolUse", target=told["fixed_by"], session=sid)
    text = _pair_text(told, _rule_for(proj, told["key"]))
    if len(text) > CONTEXT_MAX:
        text = text[:CONTEXT_MAX - 1] + "…"
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}}


def on_stop(inp: dict, proj: str) -> Optional[dict]:
    """Ask once per told pair that is still open: lesson or not. Closed after this either way. Runs even when
    stop_hook_active (another nudge came first): each pair can block at most once, so it cannot loop."""
    sid = _sid(inp)
    said_no = bool(NOT_A_LESSON_RE.search(inp.get("last_assistant_message") or ""))
    with store.state_txn(proj) as state:
        open_ = [f for f in state.get("pending_failures", [])
                 if f.get("session") == sid and f.get("told") and not f.get("closed")]
        for f in open_:
            f["closed"] = "not-a-lesson" if said_no else "asked-at-stop"
        ask = [dict(f) for f in open_] if not said_no else []
    if not ask:
        return None
    pairs = "; ".join("`%s` failed (%s), `%s` worked" % (f["command"], f["error"], f["fixed_by"]) for f in ask[:3])
    store.append_log(proj, "reminded", trigger="Stop", session=sid)
    return {"decision": "block", "reason": (
        "never-say-it-twice: a failed command was fixed this session and nothing was decided about it: %s. Either "
        "propose a lesson with the `remember` skill (source.kind failure), or say in one line \"not a lesson for "
        "this project: <why>\". Both are fine; this will not be asked again." % pairs)}
