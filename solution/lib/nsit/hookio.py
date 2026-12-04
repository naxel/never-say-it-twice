"""Hook plumbing: read the input, find the project, run a handler, never break the session."""
import json
import os
import sys
import time
from typing import Callable, Optional

from . import store


def read_input(stream=None) -> dict:
    stream = sys.stdin if stream is None else stream
    try:
        data = json.loads(stream.read() or "{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def project_dir(inp: dict) -> Optional[str]:
    """CLAUDE_PROJECT_DIR when Claude Code sets it, else the hook's cwd."""
    d = os.environ.get("CLAUDE_PROJECT_DIR") or inp.get("cwd")
    return d if d and os.path.isdir(d) else None


def _debug_dump(event: str, inp: dict, proj: Optional[str]) -> None:
    """With NSIT_DEBUG=1, keep a redacted copy of each hook input in .claude/nsit/debug/ (for probes only)."""
    if os.environ.get("NSIT_DEBUG") != "1" or not proj:
        return
    store.ensure_dir(proj)
    path = os.path.join(store.nsit_dir(proj), "debug", "%d-%s.json" % (time.time_ns(), event))
    store.safe_write(proj, path, json.dumps(inp, ensure_ascii=False, indent=1) + "\n")


def run(event: str, handler: Optional[Callable[[dict, str], Optional[dict]]] = None) -> None:
    """Read stdin, call handler(input, project_dir), print its JSON output if any. Always exit 0."""
    try:
        inp = read_input()
        proj = project_dir(inp)
        _debug_dump(event, inp, proj)
        out = handler(inp, proj) if handler and proj else None
        if out:
            sys.stdout.write(json.dumps(out))
    except Exception as e:  # a plugin bug must never block the person's session
        sys.stderr.write("never-say-it-twice %s: %s\n" % (event, e))
    sys.exit(0)
