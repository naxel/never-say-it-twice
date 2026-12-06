#!/usr/bin/env python3
"""PostToolUse hook: reads the hook input from stdin. Job handlers live in lib/nsit."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from nsit import hookio, job1, job2, job4, job6  # noqa: E402

if __name__ == "__main__":
    hookio.run("PostToolUse", hookio.chain(job1.on_post_tool, job4.on_post_tool, job6.on_post_tool, job2.on_post_tool))
