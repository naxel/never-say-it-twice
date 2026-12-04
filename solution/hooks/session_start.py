#!/usr/bin/env python3
"""SessionStart hook: reads the hook input from stdin. Job handlers live in lib/nsit."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from nsit import hookio, job1  # noqa: E402

if __name__ == "__main__":
    hookio.run("SessionStart", job1.on_session_start)
