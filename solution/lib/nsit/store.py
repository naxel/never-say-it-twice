"""Files the plugin owns: .claude/nsit/state.json and .claude/nsit/log.jsonl (docs/FORMAT.md 3, 4).

safe_write() is the only function that writes to disk; it redacts first.
"""
import contextlib
import datetime
import fcntl
import json
import os
from typing import Iterator, Optional

from . import redact as R

STATE_VERSION = 2
MAX_SESSIONS = 8  # per-session state kept; the least recently seen is dropped
LOG_MAX_LINES = 1000
TARGET_MAX = 200


def nsit_dir(project_dir: str) -> str:
    return os.path.join(project_dir, ".claude", "nsit")


def state_path(project_dir: str) -> str:
    return os.path.join(nsit_dir(project_dir), "state.json")


def log_path(project_dir: str) -> str:
    return os.path.join(nsit_dir(project_dir), "log.jsonl")


@contextlib.contextmanager
def _locked(path: str) -> Iterator[None]:
    """Exclusive flock on <path> (a lock file); hooks of one session can run in parallel."""
    with open(path, "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


@contextlib.contextmanager
def state_txn(project_dir: str) -> Iterator[dict]:
    """Read, change and write state.json as one step under a lock, so parallel hooks never lose an update:

        with store.state_txn(proj) as state:
            store.session(state, sid)["noticed"].append(…)

    The state is written only if it changed, and not at all if the block raises."""
    ensure_dir(project_dir)
    with _locked(state_path(project_dir) + ".lock"):
        state = read_state(project_dir)
        before = json.dumps(state, sort_keys=True)
        yield state
        if json.dumps(state, sort_keys=True) != before:
            write_state(project_dir, state)


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def ensure_dir(project_dir: str) -> str:
    """Create .claude/nsit/ with its own .gitignore (`*`), so the project's .gitignore is never edited."""
    d = nsit_dir(project_dir)
    os.makedirs(d, exist_ok=True)
    gi = os.path.join(d, ".gitignore")
    if not os.path.exists(gi):
        with open(gi, "w", encoding="utf-8") as f:
            f.write("*\n")
    return d


def safe_write(project_dir: str, path: str, text: str, append: bool = False, _note: bool = True) -> int:
    """Redact `text`, then write it (atomically unless appending). Returns the number of redactions.
    A redaction is recorded as a `redacted` event naming the file, never the value."""
    secrets = R.known_secrets(project_dir)
    text, n = R.redact_count(text, secrets)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if append:
        with open(path, "a", encoding="utf-8") as f:
            f.write(text)
    else:
        tmp = "%s.tmp.%d" % (path, os.getpid())  # unique: parallel writers must not share a temp file
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    if n and _note:
        append_log(project_dir, "redacted", target=os.path.relpath(path, project_dir), _note=False)
    return n


def empty_state() -> dict:
    """Project level (`rules`, `pending_failures`) lasts across sessions; `sessions` is per session id."""
    return {"version": STATE_VERSION, "rules": {}, "pending_failures": [], "sessions": {}}


def read_state(project_dir: str) -> dict:
    try:
        with open(state_path(project_dir), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return empty_state()
    if not isinstance(data, dict):
        return empty_state()
    if data.get("version") == 1:  # one current session -> a map keyed by session id
        cur = data.pop("session", None)
        data.pop("last_session", None)
        data["sessions"] = {cur["id"]: cur} if isinstance(cur, dict) and cur.get("id") else {}
        data["version"] = STATE_VERSION
    if data.get("version") != STATE_VERSION:
        return empty_state()
    base = empty_state()
    base.update(data)
    if not isinstance(base["sessions"], dict):
        base["sessions"] = {}
    return base


def write_state(project_dir: str, state: dict) -> int:
    ensure_dir(project_dir)
    secrets = R.known_secrets(project_dir)
    clean, n = R.redact_obj(state, secrets)
    text = json.dumps(clean, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    k = safe_write(project_dir, state_path(project_dir), text, _note=False)
    if n or k:
        append_log(project_dir, "redacted", target=".claude/nsit/state.json", _note=False)
    return n + k


def append_log(project_dir: str, event: str, rule: Optional[str] = None, trigger: Optional[str] = None,
               target: Optional[str] = None, session: Optional[str] = None, _note: bool = True) -> None:
    ensure_dir(project_dir)
    if target is not None and len(target) > TARGET_MAX:
        target = target[:TARGET_MAX - 1] + "…"
    line = {"time": now(), "session": session, "event": event, "rule": rule, "trigger": trigger, "target": target}
    path = log_path(project_dir)
    with _locked(path + ".lock"):
        _rotate(path)
        safe_write(project_dir, path, json.dumps(line, ensure_ascii=False) + "\n", append=True, _note=False)
    if _note and n_redacted(line, project_dir):
        append_log(project_dir, "redacted", target=".claude/nsit/log.jsonl", _note=False)


def n_redacted(line: dict, project_dir: str) -> int:
    """How many redactions a log line needs (its fields are redacted on write)."""
    return R.redact_count(json.dumps(line, ensure_ascii=False), R.known_secrets(project_dir))[1]


def _rotate(path: str) -> None:
    try:
        with open(path, encoding="utf-8") as f:
            n = sum(1 for _ in f)
    except OSError:
        return
    if n >= LOG_MAX_LINES:
        os.replace(path, path + ".1")


def read_log(project_dir: str) -> list:
    out = []
    try:
        with open(log_path(project_dir), encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        out.append(json.loads(line))
                    except ValueError:
                        pass
    except OSError:
        pass
    return out


def new_session(session_id: Optional[str]) -> dict:
    t = now()
    return {"id": session_id, "started": t, "seen": t, "surfaced": [], "noticed": [], "captured": []}


def _key(session_id: Optional[str]) -> str:
    return session_id or "-"


def find_session(state: dict, session_id: Optional[str]) -> Optional[dict]:
    """This session's part of the state if it exists; never creates one."""
    sess = state.get("sessions", {}).get(_key(session_id))
    return sess if isinstance(sess, dict) else None


def session(state: dict, session_id: Optional[str]) -> dict:
    """This session's part of the state, created on first use. Events from other session ids (Claude Code sends
    InstructionsLoaded for helper sessions in the same second) get their own entry and never touch this one.
    At most MAX_SESSIONS are kept; the least recently seen is dropped. Anything that must outlive a session
    belongs at project level (state["rules"], state["pending_failures"]), never in here."""
    sessions = state.setdefault("sessions", {})
    k = _key(session_id)
    state["seq"] = int(state.get("seq") or 0) + 1  # orders sessions by last use; timestamps tie within a second
    cur = sessions.get(k)
    if not isinstance(cur, dict):
        cur = new_session(session_id)
        sessions[k] = cur
    cur["seen"], cur["seq"] = now(), state["seq"]
    while len(sessions) > MAX_SESSIONS:
        del sessions[min(sessions, key=lambda x: int(sessions[x].get("seq") or 0))]
    for key in ("surfaced", "noticed", "captured"):
        cur.setdefault(key, [])
    return cur
