"""List rule files.

- `.claude/rules/nsit-*.md`: rules Claude Code loads itself (with `paths` on a matching Read; without, every session).
- `.claude/nsit-moments/nsit-*.md`: rules tied to an action (`on`, no `paths`). Claude Code never loads this folder,
  so they reach Claude only through PreToolUse, at the matching moment.
- `.claude/nsit-archive/nsit-*.md`: ended or superseded rules, kept for the record, never loaded.
"""
import glob
import os
from typing import List, NamedTuple

from . import frontmatter

RULES_DIR = os.path.join(".claude", "rules")
MOMENTS_DIR = os.path.join(".claude", "nsit-moments")
ARCHIVE_DIR = os.path.join(".claude", "nsit-archive")
ACTIVE_DIRS = (("rules", RULES_DIR), ("moments", MOMENTS_DIR))
# The one line the plugin adds to CLAUDE.md (docs/FORMAT.md section 2).
POINTER = ("Project decisions and lessons, each with why and where it came from: `.claude/rules/nsit-*.md`, "
           "and `.claude/nsit-moments/nsit-*.md` for ones tied to an action (kept by the never-say-it-twice plugin).")
CLAUDE_MD = ("CLAUDE.md", os.path.join(".claude", "CLAUDE.md"))


def has_pointer(project_dir: str) -> bool:
    for rel in CLAUDE_MD:
        try:
            with open(os.path.join(project_dir, rel), encoding="utf-8") as f:
                if any(line.strip() == POINTER for line in f):
                    return True
        except OSError:
            continue
    return False


class Rule(NamedTuple):
    id: str
    path: str
    meta: dict
    body: str
    archived: bool
    location: str = "rules"  # rules | moments | archive


def _load(path: str, location: str) -> Rule:
    with open(path, encoding="utf-8") as f:
        meta, body = frontmatter.split(f.read())
    return Rule(os.path.basename(path)[:-3], path, meta, body, location == "archive", location)


def _from(project_dir: str, folder: str, location: str) -> List[Rule]:
    out = []
    for path in sorted(glob.glob(os.path.join(project_dir, folder, "nsit-*.md"))):
        try:
            out.append(_load(path, location))
        except (OSError, frontmatter.FrontmatterError):
            continue
    return out


def list_rules(project_dir: str, archived: bool = False) -> List[Rule]:
    """Active rules (.claude/rules/ and .claude/nsit-moments/), or the archive. Unparsable files are skipped."""
    if archived:
        return _from(project_dir, ARCHIVE_DIR, "archive")
    out = []
    for location, folder in ACTIVE_DIRS:
        out += _from(project_dir, folder, location)
    return out


def proposed_content(project_dir: str, tool: str, ti: dict):
    """A file's content after this Write/Edit/MultiEdit, or None if it can't be worked out."""
    if tool == "Write":
        return ti.get("content")
    path = os.path.join(project_dir, ti.get("file_path", ""))
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return None
    edits = ti.get("edits") if tool == "MultiEdit" else [ti]
    for e in edits or []:
        old, new = e.get("old_string", ""), e.get("new_string", "")
        if not old or old not in text:
            return None  # the edit will fail on its own
        text = text.replace(old, new) if e.get("replace_all") else text.replace(old, new, 1)
    return text
