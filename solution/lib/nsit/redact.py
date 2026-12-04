"""Secret redaction (docs/FORMAT.md section 6). Runs before every write.

No pattern's character class includes a double quote or a backslash, so redacting serialized JSON
keeps it valid JSON.
"""
import json
import math
import os
import re
from typing import Iterable, List, Optional, Tuple

MASK = "[redacted]"

# Whole-match patterns: the ./check patterns plus Telegram bot tokens.
_WHOLE = [
    ("private-key", r"-----BEGIN [A-Z ]*PRIVATE KEY-----(?:[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----)?"),
    ("anthropic-openai", r"sk-(?:ant-)?[A-Za-z0-9_-]{20,}"),
    ("github", r"(?:ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{30,}"),
    ("github-pat", r"github_pat_[A-Za-z0-9_]{30,}"),
    ("npm", r"npm_[A-Za-z0-9]{30,}"),
    ("aws", r"AKIA[0-9A-Z]{16}"),
    ("slack", r"xox[abprs]-[A-Za-z0-9-]{10,}"),
    ("telegram", r"(?<![0-9])[0-9]{8,10}:[A-Za-z0-9_-]{35}(?![A-Za-z0-9_-])"),
]
# Value-only patterns: group 1 is kept, group 2 is masked.
_VALUE = [
    ("url-credentials", r"([a-z][a-z0-9+.-]*://[^/\s:@\"\\]+:)([^/\s@\"\\]+)(?=@)"),
    ("authorization", r"(?i)(authorization:\s*(?:bearer|basic|token)?\s*)([^\s\"'\\]{6,})"),
    ("bearer", r"([Bb]earer\s+)([A-Za-z0-9._~+/-]{20,})"),
    ("key-value", r"(?i)(\b(?:token|key|password|passwd|secret|api[_-]?key|access[_-]?key|auth)\s*=\s*)([^\s\"'\\,;&]{4,})"),
    # a value given as its own word after a secret-named flag: `--api-key X`, `--token X`, `-password X`
    ("flag-value", r"(?i)(\s--?[a-z0-9-]*(?:token|key|password|passwd|secret|auth)\s+)([^\s\"'\\,;&-][^\s\"'\\,;&]{3,})"),
    ("key-colon", r"(?i)(\b(?:token|password|secret|api[_-]?key)\s*:\s*)([^\s\"'\\,;&]{8,})"),
]
_WHOLE_RE = [(n, re.compile(p)) for n, p in _WHOLE]
_VALUE_RE = [(n, re.compile(p)) for n, p in _VALUE]

_TOKEN_RE = re.compile(r"[A-Za-z0-9+/=_-]{24,}")
_SHA_RE = re.compile(r"[0-9a-f]{40}")
_UUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
ENTROPY_BITS = 3.5

SECRET_NAME_RE = re.compile(r"(?i)(token|secret|password|passwd|api[_-]?key|access[_-]?key|private[_-]?key|credential)")
FRAGMENT = 12  # a copied piece of a known secret this long is still redacted


def _entropy(s: str) -> float:
    counts = {}
    for ch in s:
        counts[ch] = counts.get(ch, 0) + 1
    n = len(s)
    return -sum(c / n * math.log2(c / n) for c in counts.values())


def _looks_random(tok: str) -> bool:
    if _SHA_RE.fullmatch(tok) or _UUID_RE.fullmatch(tok) or tok == MASK:
        return False
    if not (re.search(r"[0-9]", tok) and re.search(r"[A-Za-z]", tok)):
        return False
    return _entropy(tok) >= ENTROPY_BITS


def known_secrets(project_dir: Optional[str], environ=None) -> List[str]:
    """Values that must never be written: .env* values, secret-named keys in root JSON configs,
    and secret-named environment variables."""
    found = set()
    env = os.environ if environ is None else environ
    for name, val in env.items():
        if SECRET_NAME_RE.search(name) and isinstance(val, str) and len(val) >= 8:
            found.add(val)
    if project_dir and os.path.isdir(project_dir):
        for fn in os.listdir(project_dir):
            path = os.path.join(project_dir, fn)
            if not os.path.isfile(path):
                continue
            if fn.startswith(".env") and not fn.endswith((".example", ".sample", ".template")):
                found.update(_env_values(path))
            elif fn.endswith(".json"):
                found.update(_json_secret_values(path))
    return sorted((s for s in found if len(s) >= 8), key=len, reverse=True)


def _env_values(path: str) -> Iterable[str]:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                val = line.split("=", 1)[1].strip().strip("'\"")
                if val:
                    yield val
    except OSError:
        return


def _json_secret_values(path: str) -> Iterable[str]:
    try:
        if os.path.getsize(path) > 256 * 1024:
            return []
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    out = []

    def walk(obj, key=""):
        if isinstance(obj, dict):
            for k, v in obj.items():
                walk(v, str(k))
        elif isinstance(obj, list):
            for v in obj:
                walk(v, key)
        elif isinstance(obj, str) and SECRET_NAME_RE.search(key):
            out.append(obj)

    walk(data)
    return out


def redact_count(text: str, secrets: Iterable[str] = ()) -> Tuple[str, int]:
    """Return (redacted text, number of redactions)."""
    if not text:
        return text, 0
    n = 0
    for s in secrets:
        if s in text:
            n += text.count(s)
            text = text.replace(s, MASK)
        for i in range(0, len(s) - FRAGMENT + 1):
            frag = s[i:i + FRAGMENT]
            if frag in text:
                n += text.count(frag)
                text = text.replace(frag, MASK)
    for _, rx in _WHOLE_RE:
        text, k = rx.subn(MASK, text)
        n += k
    for _, rx in _VALUE_RE:
        text, k = rx.subn(lambda m: m.group(1) + MASK, text)
        n += k

    def tok(m):
        nonlocal n
        if _looks_random(m.group(0)):
            n += 1
            return MASK
        return m.group(0)

    text = _TOKEN_RE.sub(tok, text)
    return text, n


def redact(text: str, secrets: Iterable[str] = ()) -> str:
    return redact_count(text, secrets)[0]


def redact_obj(obj, secrets: Iterable[str] = ()):
    """Redact every string inside a JSON-like object. Returns (new object, count)."""
    secrets = list(secrets)
    if isinstance(obj, str):
        return redact_count(obj, secrets)
    if isinstance(obj, list):
        total, out = 0, []
        for v in obj:
            r, k = redact_obj(v, secrets)
            out.append(r)
            total += k
        return out, total
    if isinstance(obj, dict):
        total, out = 0, {}
        for key, v in obj.items():
            r, k = redact_obj(v, secrets)
            out[key] = r
            total += k
        return out, total
    return obj, 0
