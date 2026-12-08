"""Lane: hygiene (job 5). See nsit/hook.py for the contract.

Wave 0 ships similar(), used by `nsit add` to show near-duplicates so Claude can supersede
instead of append. Wave 1 extends this lane (contradiction hints, length budget, merges).
"""
import re

_STOP = set("a an the to of in on for and or is are be it this that with as at by not no never always use".split())


def _words(s):
    return {w for w in re.findall(r"[a-z0-9_./-]+", s.lower()) if w not in _STOP and len(w) > 1}


def similarity(a, b):
    wa, wb = _words(a), _words(b)
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / float(len(wa | wb))


def similar(items, text, threshold=0.25, limit=5):
    scored = [(similarity(text, it.text), it) for it in items]
    scored = [s for s in scored if s[0] >= threshold]
    scored.sort(key=lambda s: -s[0])
    return [it for _, it in scored[:limit]]


def handle(event, payload, ctx):
    return None
