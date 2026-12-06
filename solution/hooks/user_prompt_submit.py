#!/usr/bin/env python3
"""UserPromptSubmit hook: reads the hook input from stdin. Job handlers live in lib/nsit."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from nsit import hookio, job1, job2, job4  # noqa: E402

if __name__ == "__main__":
    hookio.run("UserPromptSubmit", hookio.chain(job4.on_user_prompt, job1.on_user_prompt, job2.on_user_prompt))
