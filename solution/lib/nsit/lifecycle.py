"""Job 2, when a rule stops applying: the checks the hooks run. Nothing here edits a rule; the hooks only state
facts (a condition is met, a path is gone) and Claude proposes the edit, the person accepts.

- `condition_met`: the machine-checkable `expires_when` values (date, file-gone, file-exists, branch-merged).
- `missing_refs`: what a rule names (`refs`, or a script/path in its body, in backticks or bare) that no longer exists.
- `touched_by`: a `confirmed-by-person` rule whose topic a prompt touches (only the person can confirm it).
- `live`: a rule that still applies: active, and its condition not met. Reminders, path hints and enforce use it.
"""
import datetime
import os
import re
import subprocess
from typing import List, Optional

_WORD = re.compile(r"[a-zA-Z][a-zA-Z0-9_-]{3,}")
_STOP = set("this that with from have been were what when then than them they your will would should could into "
            "only also just very more most some such over under until after before about again there their which "
            "while where these those being does done make made like each same other using used".split())
_BACKTICK = re.compile(r"`([^`]+)`")
_SCRIPT_EXT = (".py", ".sh", ".js", ".rb", ".ts", ".mjs", ".pl")


def _git(proj: str, *args: str) -> Optional[str]:
    try:
        r = subprocess.run(["git", "-C", proj] + list(args), capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def _default_branch(proj: str) -> Optional[str]:
    head = _git(proj, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    if head and head.strip():
        return head.strip()
    for name in ("main", "master"):
        if _git(proj, "rev-parse", "--verify", "-q", name):
            return name
    return None


def _branch_merged(proj: str, name: str) -> bool:
    default = _default_branch(proj)
    if not default or name == default:
        return False
    merged = _git(proj, "branch", "--merged", default, "--format=%(refname:short)")
    if merged is not None and name in merged.split():
        return True
    exists = _git(proj, "rev-parse", "--verify", "-q", "refs/heads/" + name) or _git(
        proj, "rev-parse", "--verify", "-q", "refs/remotes/origin/" + name)
    if exists:
        return False
    # the branch is gone: met when a merge into the default branch names it
    log = _git(proj, "log", default, "--merges", "--format=%s", "--grep", name, "-n", "1")
    return bool(log and log.strip())


def condition(rule) -> str:
    return str(rule.meta.get("expires_when") or "never")


def condition_met(rule, proj: str, today: Optional[str] = None) -> Optional[str]:
    """A short reason when the rule's machine-checkable condition is met, else None."""
    exp = condition(rule)
    kind, _, arg = exp.partition(":")
    arg = arg.strip()
    if kind == "date":
        today = today or datetime.date.today().isoformat()
        return "the date %s has passed" % arg if today >= arg else None
    if kind == "file-gone":
        return "%s is gone" % arg if not os.path.exists(os.path.join(proj, arg)) else None
    if kind == "file-exists":
        return "%s now exists" % arg if os.path.exists(os.path.join(proj, arg)) else None
    if kind == "branch-merged":
        return "branch %s is merged" % arg if _branch_merged(proj, arg) else None
    return None


def live(rule, proj: str) -> bool:
    """Active and not ended by its condition: the only rules that may remind or enforce."""
    return rule.meta.get("status", "active") == "active" and condition_met(rule, proj) is None


def _real_path(token: str) -> Optional[str]:
    """A token from a rule that is clearly a project path or script, else None."""
    token = token.strip("\"'(),;:")
    if not token or token.startswith(("-", "/", "~", "$", "http", "<", ".")) and not token.startswith("./"):
        return None
    if any(c in token for c in "*?[]{}<>$=|&"):
        return None
    if "/" not in token and not token.endswith(_SCRIPT_EXT):
        return None
    return token[2:] if token.startswith("./") else token


_BARE_PATH = re.compile(r"^[\w.-]+(?:/[\w.-]+)*/[\w-][\w.-]*\.[A-Za-z0-9]{1,6}$")


def _bare_path(token: str) -> Optional[str]:
    """A repo-relative path written without backticks: a slash and a file extension ("tools/overlay.py"),
    never a URL or a glob."""
    token = token.strip("\"'(),;:!?").rstrip(".")
    if "://" in token or not _BARE_PATH.match(token):
        return None
    return _real_path(token)


def refs_of(rule) -> List[str]:
    """What the rule depends on: `refs` entries (`path` or `path#name`), plus paths and scripts in backticks,
    plus bare repo-relative paths in the body (a slash and a file extension)."""
    out = [str(r) for r in rule.meta.get("refs") or []]
    body = rule.body or ""
    for span in _BACKTICK.findall(body):
        for word in span.split():
            p = _real_path(word)
            if p and p not in out:
                out.append(p)
    for word in _BACKTICK.sub(" ", body).split():
        p = _bare_path(word)
        if p and p not in out:
            out.append(p)
    return out


def missing_refs(rule, proj: str) -> List[str]:
    """Refs that no longer exist: a path that is gone, or `path#name` where `name` no longer appears in it."""
    gone = []
    for ref in refs_of(rule):
        path, _, name = ref.partition("#")
        full = os.path.join(proj, path)
        if not os.path.exists(full):
            gone.append(ref)
        elif name and os.path.isfile(full):
            try:
                with open(full, encoding="utf-8", errors="replace") as f:
                    if not re.search(r"\b%s\b" % re.escape(name), f.read()):
                        gone.append(ref)
            except OSError:
                continue
    return gone


def renamed_to(proj: str, path: str) -> Optional[str]:
    """Where git says `path` was renamed to (recent history), else None."""
    out = _git(proj, "log", "-n", "30", "--name-status", "--diff-filter=R", "--format=")
    for line in (out or "").splitlines():
        cols = line.split("\t")
        if len(cols) == 3 and cols[0].startswith("R") and cols[1] == path:
            return cols[2]
    return None


def _words(text: str) -> set:
    return {w.lower() for w in _WORD.findall(text or "")} - _STOP


def touched_by(rule, prompt: str) -> bool:
    """A `confirmed-by-person` rule whose topic the prompt touches: it shares at least two distinctive words with
    the rule's condition and text (`picker`, `tablet`), or names one of the rule's `paths`/`refs` files."""
    if not condition(rule).startswith("confirmed-by-person"):
        return False
    low = (prompt or "").lower()
    for ref in list(rule.meta.get("paths") or []) + list(rule.meta.get("refs") or []):
        base = os.path.basename(str(ref).split("#")[0])
        if base and "*" not in base and base.lower() in low:
            return True
    topic = _words(condition(rule)) | _words(rule.body) | _words(str(rule.meta.get("why") or ""))
    return len(_words(prompt) & topic) >= 2
