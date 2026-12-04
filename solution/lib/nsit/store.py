"""Files the plugin owns: .claude/nsit/state.json and .claude/nsit/log.jsonl (docs/FORMAT.md 3, 4).

safe_write() is the only function that writes to disk; it redacts first.
"""
import datetime
import json
import os
from typing import Optional

from . import redact as R

STATE_VERSION = 1
LOG_MAX_LINES = 1000
TARGET_MAX = 200


def nsit_dir(project_dir: str) -> str:
    return os.path.join(project_dir, ".claude", "nsit")


def state_path(project_dir: str) -> str:
    return os.path.join(nsit_dir(project_dir), "state.json")


def log_path(project_dir: str) -> str:
    return os.path.join(nsit_dir(project_dir), "log.jsonl")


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
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    if n and _note:
        append_log(project_dir, "redacted", target=os.path.relpath(path, project_dir), _note=False)
    return n


def empty_state() -> dict:
    return {"version": STATE_VERSION, "rules": {}, "pending_failures": [], "session": None, "last_session": None}


def read_state(project_dir: str) -> dict:
    try:
        with open(state_path(project_dir), encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and data.get("version") == STATE_VERSION:
            base = empty_state()
            base.update(data)
            return base
    except (OSError, ValueError):
        pass
    return empty_state()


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
    _rotate(path)
    safe_write(project_dir, path, json.dumps(line, ensure_ascii=False) + "\n", append=True, _note=_note)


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
    return {"id": session_id, "started": now(), "surfaced": [], "noticed": [], "captured": []}


def session(state: dict, session_id: Optional[str]) -> dict:
    """This session's part of the state; starts a new one (and records the last) when the id changes."""
    cur = state.get("session")
    if not isinstance(cur, dict) or (session_id and cur.get("id") != session_id):
        if isinstance(cur, dict) and cur.get("id"):
            state["last_session"] = {"id": cur["id"], "ended": now()}
        cur = new_session(session_id)
        state["session"] = cur
    for key in ("surfaced", "noticed", "captured"):
        cur.setdefault(key, [])
    return cur
