#!/usr/bin/env python3
"""PostToolUseFailure hook: reads the hook input from stdin. No job logic yet."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from nsit import hookio  # noqa: E402

if __name__ == "__main__":
    hookio.run("PostToolUseFailure")
