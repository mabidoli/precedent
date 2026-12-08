"""Secret scrubbing. Every write into anything the plugin keeps goes through scrub().

Kept files must never hold a secret: a value from the project's .env files, a key, a token,
a password in a URL. We replace what we find with [secret removed] and report that we did.
"""
import glob
import math
import os
import re

MARK = "[secret removed]"

# (pattern, keep_prefix): when keep_prefix, group 1 is kept and the rest is replaced.
_PATTERNS = [
    (r"sk-(?:ant-)?[A-Za-z0-9_-]{20,}", False),
    (r"(?:ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{30,}", False),
    (r"github_pat_[A-Za-z0-9_]{30,}", False),
    (r"npm_[A-Za-z0-9]{30,}", False),
    (r"AKIA[0-9A-Z]{16}", False),
    (r"xox[abprs]-[A-Za-z0-9-]{10,}", False),
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)", False),
    (r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}", False),  # JWT
    (r"(://[^/\s:@]+:)[^/\s@]+(?=@)", True),  # password in a URL
    (r"(?i)(bearer\s+)[A-Za-z0-9._~+/-]{16,}", True),
    (r"(?i)(authorization:\s*)\S{12,}", True),
    # KEY=value / KEY: value where the key name says secret
    (r"(?i)((?:password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key)[\"']?\s*(?:=|:|\bis\b)\s*)[\"']?[^\s\"',;]{6,}", True),
]
_RX = [(re.compile(p), keep) for p, keep in _PATTERNS]
_TOKEN = re.compile(r"[A-Za-z0-9+_=-]{32,}")  # no "/": paths and URLs are not keys


def _entropy(s):
    counts = {}
    for ch in s:
        counts[ch] = counts.get(ch, 0) + 1
    n = float(len(s))
    return -sum(c / n * math.log(c / n, 2) for c in counts.values())


def _looks_random(tok):
    """A long token that mixes letters and digits with high entropy: likely a key."""
    if not (re.search(r"[A-Za-z]", tok) and re.search(r"\d", tok)):
        return False
    if re.fullmatch(r"[0-9a-f]{40}", tok):  # a git commit hash is not a secret
        return False
    return _entropy(tok) >= 4.0


def env_values(root):
    """Values set in the project's .env files (not .example/.sample/.template)."""
    vals = set()
    for path in glob.glob(os.path.join(root, ".env*")) + glob.glob(os.path.join(root, "*", ".env*")):
        if re.search(r"\.(example|sample|template)$", path) or not os.path.isfile(path):
            continue
        try:
            with open(path, errors="ignore") as f:
                for line in f:
                    m = re.match(r"\s*(?:export\s+)?[A-Za-z_][A-Za-z0-9_]*\s*=\s*(.*)$", line)
                    if m:
                        v = m.group(1).strip().strip("\"'")
                        if len(v) >= 6:
                            vals.add(v)
        except OSError:
            pass
    return vals


def scrub(text, root=None):
    """Return (clean_text, removed_count)."""
    if not text:
        return text, 0
    n = 0
    if root:
        for v in sorted(env_values(root), key=len, reverse=True):
            if v in text:
                n += text.count(v)
                text = text.replace(v, MARK)
    for rx, keep in _RX:
        text, k = rx.subn((lambda m: m.group(1) + MARK) if keep else MARK, text)
        n += k

    def _tok(m):
        return MARK if _looks_random(m.group(0)) else m.group(0)

    new = _TOKEN.sub(_tok, text)
    if new != text:
        n += new.count(MARK) - text.count(MARK)
        text = new
    return text, n


def has_secret(text, root=None):
    return scrub(text, root)[1] > 0
