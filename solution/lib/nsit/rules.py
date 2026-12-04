"""List rule files: active ones in .claude/rules/, archived ones in .claude/nsit-archive/."""
import glob
import os
from typing import List, NamedTuple

from . import frontmatter

RULES_DIR = os.path.join(".claude", "rules")
ARCHIVE_DIR = os.path.join(".claude", "nsit-archive")
# The one line the plugin adds to CLAUDE.md (docs/FORMAT.md section 2).
POINTER = ("Project decisions and lessons, each with why and where it came from: `.claude/rules/nsit-*.md` "
           "(kept by the never-say-it-twice plugin).")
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


def _load(path: str, archived: bool) -> Rule:
    with open(path, encoding="utf-8") as f:
        meta, body = frontmatter.split(f.read())
    return Rule(os.path.basename(path)[:-3], path, meta, body, archived)


def list_rules(project_dir: str, archived: bool = False) -> List[Rule]:
    """Rules in .claude/rules/ (or the archive). Files that fail to parse are skipped."""
    folder = os.path.join(project_dir, ARCHIVE_DIR if archived else RULES_DIR)
    out = []
    for path in sorted(glob.glob(os.path.join(folder, "nsit-*.md"))):
        try:
            out.append(_load(path, archived))
        except (OSError, frontmatter.FrontmatterError):
            continue
    return out
