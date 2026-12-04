"""never-say-it-twice: shared code for the hook scripts.

Targets Python 3.9, stdlib only (see docs/FORMAT.md). Every file write goes through store.safe_write,
which runs redact() first.
"""
