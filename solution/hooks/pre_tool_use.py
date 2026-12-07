#!/usr/bin/env python3
"""PreToolUse hook: reads the hook input from stdin. Job handlers live in lib/nsit."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from nsit import guard, hookio, job1, job3, job5, job6  # noqa: E402

if __name__ == "__main__":
    hookio.run("PreToolUse", hookio.chain(guard.on_pre_tool, job6.on_pre_tool, job1.on_pre_tool, job5.on_pre_tool,
                                          job3.on_pre_tool))
