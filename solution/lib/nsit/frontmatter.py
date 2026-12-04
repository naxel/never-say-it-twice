"""Parse and serialize the frontmatter subset in docs/FORMAT.md section 1.

Supported: `key: value` scalars, flow lists `["a", "b"]`, and one level of 2-space-indented block
mapping. Unquoted all-digit values are ints; everything else is a string. Key order is kept.
"""
import re
from collections import OrderedDict
from typing import List, Tuple

# Keys whose values are always written double-quoted, so the files read the same as the examples.
ALWAYS_QUOTE = {"expires_when", "on", "match", "quote", "command", "error", "fixed_by", "reason"}
_KEY_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*):(?:\s+(.*))?$")
_SPECIAL_START = set("[]{},&*!|>'\"%@`?")


class FrontmatterError(ValueError):
    pass


def split(text: str) -> Tuple["OrderedDict", str]:
    """Split a rule file into (meta, body). A file without frontmatter has empty meta."""
    if not text.startswith("---\n"):
        return OrderedDict(), text
    end = text.find("\n---\n", 3)
    if end == -1:
        if text.endswith("\n---"):
            end = len(text) - 4
        else:
            raise FrontmatterError("frontmatter is not closed")
    head = text[4:end + 1]
    body = text[end + 5:]
    return parse(head), body


def parse(head: str) -> "OrderedDict":
    meta = OrderedDict()
    current = None  # key of the open block mapping
    for raw in head.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if raw.startswith("  "):
            if current is None:
                raise FrontmatterError("indented line outside a mapping: %r" % raw)
            m = _KEY_RE.match(raw[2:])
            if not m or m.group(2) is None:
                raise FrontmatterError("bad mapping line: %r" % raw)
            meta[current][m.group(1)] = _value(m.group(2))
            continue
        m = _KEY_RE.match(raw)
        if not m:
            raise FrontmatterError("bad line: %r" % raw)
        key, val = m.group(1), m.group(2)
        if val is None or val == "":
            meta[key] = OrderedDict()
            current = key
        else:
            meta[key] = _value(val)
            current = None
    return meta


def _value(s: str):
    s = s.strip()
    if s.startswith("["):
        return _flow_list(s)
    if s.startswith('"'):
        val, rest = _quoted(s, 0)
        if rest.strip():
            raise FrontmatterError("text after quoted value: %r" % s)
        return val
    if s.isdigit():
        return int(s)
    return s


def _quoted(s: str, i: int) -> Tuple[str, str]:
    """Read a double-quoted string starting at s[i]; return (value, rest of s)."""
    out = []
    i += 1
    while i < len(s):
        ch = s[i]
        if ch == "\\" and i + 1 < len(s):
            out.append(s[i + 1])
            i += 2
            continue
        if ch == '"':
            return "".join(out), s[i + 1:]
        out.append(ch)
        i += 1
    raise FrontmatterError("unclosed quote: %r" % s)


def _flow_list(s: str) -> List:
    if not s.endswith("]"):
        raise FrontmatterError("unclosed list: %r" % s)
    inner = s[1:-1].strip()
    items = []
    while inner:
        if inner.startswith('"'):
            val, inner = _quoted(inner, 0)
        else:
            cut = inner.find(",")
            val, inner = (inner, "") if cut == -1 else (inner[:cut], inner[cut:])
            val = val.strip()
            val = int(val) if val.isdigit() else val
        items.append(val)
        inner = inner.strip()
        if inner.startswith(","):
            inner = inner[1:].strip()
        elif inner:
            raise FrontmatterError("bad list: %r" % s)
    return items


def _needs_quote(s: str) -> bool:
    return (
        s == "" or s != s.strip() or ":" in s or "#" in s or s[0] in _SPECIAL_START
        or s.startswith("- ") or s == "-" or s.isdigit()
        or s.lower() in ("true", "false", "null", "yes", "no", "on", "off", "~")
    )


def _q(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _scalar(key: str, v) -> str:
    if isinstance(v, bool):
        raise FrontmatterError("booleans are not part of the subset (%s)" % key)
    if isinstance(v, int):
        return str(v)
    if not isinstance(v, str):
        raise FrontmatterError("unsupported value for %s: %r" % (key, v))
    if "\n" in v:
        raise FrontmatterError("multi-line value for %s" % key)
    return _q(v) if key in ALWAYS_QUOTE or _needs_quote(v) else v


def _list(v: List) -> str:
    return "[" + ", ".join(str(x) if isinstance(x, int) else _q(str(x)) for x in v) + "]"


def dump(meta, body: str = "") -> str:
    lines = ["---"]
    for key, v in meta.items():
        if isinstance(v, dict):
            lines.append("%s:" % key)
            for k2, v2 in v.items():
                if isinstance(v2, (dict, list)):
                    raise FrontmatterError("only one level of nesting (%s.%s)" % (key, k2))
                lines.append("  %s: %s" % (k2, _scalar(k2, v2)))
        elif isinstance(v, list):
            lines.append("%s: %s" % (key, _list(v)))
        else:
            lines.append("%s: %s" % (key, _scalar(key, v)))
    lines.append("---")
    return "\n".join(lines) + "\n" + body
