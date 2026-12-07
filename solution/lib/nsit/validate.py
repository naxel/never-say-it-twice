"""Check a proposed rule file against docs/FORMAT.md before it is written."""
import os
import re
from typing import List, Optional

from . import frontmatter, redact

SLUG_RE = re.compile(r"^nsit-[a-z0-9-]{3,40}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
EXPIRES_RE = re.compile(r"^(never|date: \d{4}-\d{2}-\d{2}|branch-merged: \S+|file-gone: \S.*|file-exists: \S.*|"
                        r"confirmed-by-person: \S.*)$")
ON_RE = re.compile(r"^[A-Za-z]+\(.+\)$")
# Body ends with "(<who> said this on <YYYY-MM-DD>: <reason>)" (who may contain commas), or for a failure
# "(failed on <YYYY-MM-DD>: <reason>)". Written as speech so a later session cites who said it. When no reason was
# given it ends "(<who> said this on <YYYY-MM-DD>, no reason given)".
SAID_TAIL_RE = re.compile(r"\(([^()]*\S) said this on (\d{4}-\d{2}-\d{2})(?:: [^()]*\w[^()]*|, no reason given)\)\.?\s*$")
FAILED_TAIL_RE = re.compile(r"\((failed) on (\d{4}-\d{2}-\d{2}): ([^()]*\w[^()]*)\)\.?\s*$")
KINDS = ("person", "failure", "file")
ACTIVE = ("active", "stale")
ARCHIVED = ("ended", "superseded")
BODY_MAX = 400
BODY_LINES = 2
FILE_LINES = 20


def rule_location(project_dir: str, file_path: str) -> Optional[str]:
    """'rules', 'moments' or 'archive' when file_path is an nsit rule file of this project, else None."""
    if not file_path:
        return None
    path = os.path.normpath(os.path.join(project_dir, file_path))
    rel = os.path.relpath(path, project_dir)
    folder, name = os.path.split(rel)
    if not (name.startswith("nsit-") and name.endswith(".md")):
        return None
    if folder == os.path.join(".claude", "rules"):
        return "rules"
    if folder == os.path.join(".claude", "nsit-moments"):
        return "moments"
    if folder == os.path.join(".claude", "nsit-archive"):
        return "archive"
    return None


def problems(text: str, file_name: str, location: str = "rules", secrets=()) -> List[str]:
    """Everything wrong with a proposed rule file; empty list when it is valid."""
    out = []
    rid = os.path.basename(file_name)[:-3] if file_name.endswith(".md") else file_name
    if not SLUG_RE.match(rid):
        out.append("file name must be nsit-<slug>.md with slug [a-z0-9-]{3,40}, naming the topic")
    _, n = redact.redact_count(text, secrets)
    if n:
        out.append("the content contains what looks like a secret (token, key, password or a value from "
                   "the project's config/.env); leave it out or describe it generically")
    try:
        meta, body = frontmatter.split(text)
    except frontmatter.FrontmatterError as e:
        return out + ["frontmatter does not parse: %s" % e]
    if not meta:
        return out + ["missing frontmatter (--- block with why, source, updated, status, expires_when)"]
    if len(text.rstrip("\n").splitlines()) > FILE_LINES:
        out.append("file is longer than %d lines" % FILE_LINES)

    if not isinstance(meta.get("why"), str) or not meta.get("why", "").strip():
        out.append("`why` is required: the reason, in the person's terms")
    src = meta.get("source")
    when = None
    kind = None
    if not isinstance(src, dict):
        out.append("`source` is required: a mapping with kind, who, when and quote (or command + error)")
    else:
        kind = src.get("kind")
        if kind not in KINDS:
            out.append("`source.kind` must be one of: %s" % ", ".join(KINDS))
        when = src.get("when")
        if not isinstance(when, str) or not DATE_RE.match(when):
            out.append("`source.when` must be a date YYYY-MM-DD")
            when = None
        if kind in ("person", "file") and not str(src.get("quote") or "").strip():
            out.append("`source.quote` is required for kind %s: a short verbatim quote" % kind)
        if kind == "failure" and not (src.get("command") and src.get("error")):
            out.append("`source.command` and `source.error` are required for kind failure")
        for k in ("quote", "command", "error", "fixed_by"):
            if len(str(src.get(k) or "")) > 160:
                out.append("`source.%s` is longer than 160 chars" % k)
    if not isinstance(meta.get("updated"), str) or not DATE_RE.match(meta.get("updated", "")):
        out.append("`updated` must be a date YYYY-MM-DD")
    status = meta.get("status")
    allowed = ARCHIVED if location == "archive" else ACTIVE
    if status not in allowed:
        out.append("`status` in .claude/%s/ must be one of: %s" % (
            {"rules": "rules", "moments": "nsit-moments", "archive": "nsit-archive"}.get(location, location),
            ", ".join(allowed)))
    # Where a rule lives decides when Claude sees it: .claude/rules/ is loaded by Claude Code (every session when
    # there are no paths; a standing rule there may also carry `on`, checked again at the risky call), while
    # .claude/nsit-moments/ holds steps tied to an action, shown only at the matching tool call.
    if location == "moments":
        if not meta.get("on"):
            out.append("a rule in .claude/nsit-moments/ needs `on`; a rule without one belongs in .claude/rules/")
        if meta.get("paths"):
            out.append("a rule with `paths` belongs in .claude/rules/ (Claude Code loads it on a matching file)")
    if location == "archive":
        if status == "ended" and not (isinstance(meta.get("ended"), dict) and meta["ended"].get("reason")):
            out.append("an ended rule needs `ended` with `on` and `reason`")
        if status == "superseded" and not meta.get("superseded_by"):
            out.append("a superseded rule needs `superseded_by`")
    exp = meta.get("expires_when")
    if not isinstance(exp, str) or not EXPIRES_RE.match(exp):
        out.append('`expires_when` must be "never", "date: YYYY-MM-DD", "branch-merged: <name>", '
                   '"file-gone: <path>", "file-exists: <path>" or "confirmed-by-person: <what they must say>"')
    for key in ("paths", "refs"):
        if key in meta and not (isinstance(meta[key], list) and all(isinstance(x, str) for x in meta[key])):
            out.append("`%s` must be a list of strings" % key)
    if "on" in meta and not (isinstance(meta["on"], str) and ON_RE.match(meta["on"])):
        out.append('`on` must look like "Tool(pattern)", e.g. "Bash(git commit*)"')
    if "enforce" in meta:
        enf = meta["enforce"]
        if "on" not in meta:
            out.append("`enforce` needs `on`")
        if not isinstance(enf, dict) or not isinstance(enf.get("match"), str):
            out.append("`enforce` needs `match` (a regex)")
        else:
            try:
                re.compile(enf["match"])
            except re.error as e:
                out.append("`enforce.match` is not a valid regex: %s" % e)
            t = enf.get("threshold", 2)  # optional: absent means the default, 2
            if isinstance(t, bool) or not isinstance(t, int) or t < 1:
                out.append("`enforce.threshold` must be a whole number ≥ 1 (or left out: the default is 2)")

    lines = [ln for ln in body.splitlines() if ln.strip()]
    if not lines:
        out.append("the body is empty: one or two lines stating the fact, ending with (who, date: reason)")
    else:
        if len(lines) > BODY_LINES:
            out.append("the body has %d lines; keep it to %d" % (len(lines), BODY_LINES))
        if len(body.strip()) > BODY_MAX:
            out.append("the body is %d chars; keep it under %d" % (len(body.strip()), BODY_MAX))
        date = when or "YYYY-MM-DD"
        if kind == "failure":
            m = FAILED_TAIL_RE.search(body.strip())
            want = "(failed on %s: <reason>)" % date
        else:
            m = SAID_TAIL_RE.search(body.strip())
            want = ("(<who> said this on %s: <reason>), e.g. (the person said this on %s: …), or when no reason was "
                    "given (<who> said this on %s, no reason given)" % (date, date, date))
        if not m:
            out.append("the body must end with who said it, when and why, in parentheses: " + want)
        elif when and m.group(2) != when:
            out.append("the date in the body's closing parentheses (%s) must be source.when (%s)" % (m.group(2), when))
    return out
