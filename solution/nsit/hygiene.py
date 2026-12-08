"""Lane: hygiene (job 5): replace an outdated line instead of adding one that contradicts it;
no duplicates; short files. See nsit/hook.py for the contract.

  similar(items, text)   same-subject rules (near duplicates AND contradictions) for `precedent add`
  contradicts(a, b)      same subject, opposite polarity or different value
  handle()               SessionStart: one notice about duplicates, contradictions, length and
                         never-used rules. PreToolUse Edit/Write on CLAUDE.md or .claude/rules:
                         deny a new line that duplicates or contradicts an existing one.
"""
import os
import re

from . import store as store_mod

_STOP = set("a an the to of in on for and or is are be it this that with as at by we our you your should must "
            "use using run running do does can will from when then so if all any".split())
_NEG = {"not", "never", "no", "dont", "avoid", "without", "stop", "nothing", "instead"}
_ALWAYS = {"always", "every", "must"}
_ALTERNATIVES = [
    {"npm", "pnpm", "yarn", "bun"}, {"tab", "space"}, {"jest", "vitest", "mocha", "pytest", "unittest"},
    {"single", "double"}, {"black", "autopep8", "yapf"}, {"eslint", "biome", "prettier"},
    {"pip", "uv", "poetry", "pipenv"}, {"main", "master", "develop"}, {"rebase", "merge", "squash"},
    {"postgres", "mysql", "sqlite", "mongo"}, {"camelcase", "snake_case", "kebab-case"},
    {"cent", "dollar", "float"}, {"ts", "js"}, {"typescript", "javascript"},
]
_TOKEN = re.compile(r"[a-z0-9_][a-z0-9_./'-]*")


def _stem(w):
    w = w.strip(".,/-'")
    if w in ("don't", "dont"):
        return "dont"
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    for suf in ("sses", "ches", "shes", "xes"):
        if w.endswith(suf):
            return w[:-2]
    for suf in ("ing", "ed", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3 and not w.endswith("ss"):
            w = w[: -len(suf)]
            if suf != "s" and len(w) > 3 and w[-1] == w[-2] and w[-1] in "tnpgm":
                w = w[:-1]  # committing -> commit
            return w
    return w


def _tokens(s):
    """Ordered normalised tokens (backticks stripped, simple suffixes stemmed)."""
    s = s.lower().replace("`", " ")
    return [_stem(t) for t in _TOKEN.findall(s) if t.strip(".,/-'")]


def _content(tokens):
    return [t for t in tokens if t not in _STOP and t not in _NEG and t not in _ALWAYS and len(t) > 1]


def _weight(t):
    return 2.0 if ("/" in t or "." in t or any(c.isdigit() for c in t) or len(t) >= 8) else 1.0


def _words(s):
    return set(_content(_tokens(s)))


def similarity(a, b):
    """Weighted Jaccard over normalised content words; rare words, tools and paths count double."""
    wa, wb = _words(a), _words(b)
    if not wa or not wb:
        return 0.0
    inter = sum(_weight(t) for t in wa & wb)
    union = sum(_weight(t) for t in wa | wb)
    return inter / union


def _split_polarity(text):
    """(positive tokens, negated tokens). A negation word negates the rest of its clause."""
    pos, neg = set(), set()
    for clause in re.split(r"[.;,:]| but ", text.lower().replace("`", " ")):
        negated = False
        for t in _tokens(clause):
            if t in _NEG:
                negated = True
            elif t not in _STOP and t not in _ALWAYS and len(t) > 1:
                (neg if negated else pos).add(t)
    return pos, neg


def _polarity_word(text):
    toks = set(_tokens(text))
    if toks & _NEG:
        return "neg"
    if toks & _ALWAYS:
        return "always"
    return "plain"


def _alt_group(t):
    for g in _ALTERNATIVES:
        if t in g or t.rstrip("s") in g:
            return id(g)
    return None


def _numbers(tokens):
    return {t for t in tokens if re.fullmatch(r"\d+(\.\d+)?", t)}


def contradicts(a, b):
    """True when two rules are about the same subject but cannot both hold."""
    pa, na = _split_polarity(a)
    pb, nb = _split_polarity(b)
    ca, cb = _words(a), _words(b)
    shared = (pa | na) & (pb | nb)
    # 1. something one rule forbids and the other asks for ("not npm" vs "run npm test")
    flipped = (na & pb) | (nb & pa)
    if flipped and (len(shared) >= 2 or any(_alt_group(t) or _weight(t) > 1 for t in flipped)):
        return True
    # 2. always X vs never X: same subject, opposite polarity
    polarities = {_polarity_word(a), _polarity_word(b)}
    if polarities == {"neg", "always"} and similarity(a, b) >= 0.4:
        return True
    # 3. different value for the same setting: alternatives (npm/pnpm, tabs/spaces) with shared context
    only_a, only_b = ca - cb, cb - ca
    for ta in only_a:
        ga = _alt_group(ta)
        if ga and any(_alt_group(tb) == ga for tb in only_b) and (ca & cb or (len(ca) <= 2 and len(cb) <= 3)):
            return True
    # ... or different numbers on otherwise the same line
    num_a, num_b = _numbers(_tokens(a)), _numbers(_tokens(b))
    if num_a and num_b and num_a != num_b:
        rest_a, rest_b = ca - num_a, cb - num_b
        if rest_a and rest_b and len(rest_a & rest_b) / float(len(rest_a | rest_b)) >= 0.5:
            return True
    return False


def similar(items, text, threshold=0.25, limit=5):
    """Rules about the same subject as `text`: near duplicates plus contradictions
    (the latter even when the wording overlaps little)."""
    scored = []
    for it in items:
        s = similarity(text, it.text)
        c = contradicts(text, it.text)
        if s >= threshold or c:
            scored.append((s + (1.0 if c else 0.0), it))
    scored.sort(key=lambda s: -s[0])
    return [it for _, it in scored[:limit]]


# ---------- corpus checks ----------

DUP_THRESHOLD = 0.6
LINE_BUDGET = 200
ITEM_BUDGET = 30
UNUSED_SESSIONS = 5


def _scopes_meet(a, b):
    ka, kb = a.kind(), b.kind()
    if ka == "everywhere" or kb == "everywhere":
        return True
    if ka != kb:
        return False
    if ka == "paths":
        return bool(set(a.globs()) & set(b.globs()))
    return bool(set(a.task_words()) & set(b.task_words()))


def relation(a_text, b_text):
    """'contradiction', 'duplicate' or None."""
    if contradicts(a_text, b_text):
        return "contradiction"
    if similarity(a_text, b_text) >= DUP_THRESHOLD:
        return "duplicate"
    return None


def _commands(text):
    return {c.strip() for c in re.findall(r"`([^`]{3,})`", text)}


def _same_command(a_text, b_text):
    """Two lines about the same command ("Run tests with `make test`" / "Always run `make test` before
    committing") are one instruction written twice: worth merging into one line."""
    return "overlap (same command, merge into one line)" if _commands(a_text) & _commands(b_text) else None


def find_pairs(items):
    out = []
    for i, a in enumerate(items):
        for b in items[i + 1:]:
            if a.id == b.id or not _scopes_meet(a, b):
                continue
            r = relation(a.text, b.text) or _same_command(a.text, b.text)
            if r:
                out.append((r, a, b))
    return out


def _fix_line(a, b):
    keep, drop = (a, b) if a.managed or not b.managed else (b, a)
    return 'precedent add "<merged rule>" --why "..." --source "..." --supersedes %s, then precedent retire %s --reason "merged"' % (keep.id, drop.id)


def _notice_pairs(pairs):
    lines = ["precedent: the project instructions repeat or contradict themselves. Fix repeats and overlaps now, "
             "before you answer (the person pre-approves this housekeeping, do not ask): merge each pair into one "
             "line that keeps everything both said. For a contradiction, keep the newer rule unless it is unclear "
             "which is current, then ask. Use the CLI (replace, don't append), then say so in one line:"]
    for r, a, b in pairs[:6]:
        lines.append('- %s: [%s] "%s" (%s) vs [%s] "%s" (%s)\n  fix: %s' % (r, a.id, a.text, a.file, b.id, b.text, b.file, _fix_line(a, b)))
    return "\n".join(lines)


def _sessions_since(ctx, when):
    n = 0
    for s in ctx.store.meta()["sessions"].values():
        if (s.get("started") or "")[:10] >= (when or "9999"):
            n += 1
    return n


def _session_notices(ctx):
    notes = []
    items = ctx.store.items()
    pairs = find_pairs(items)
    if pairs:
        notes.append(_notice_pairs(pairs))
    managed = [i for i in items if i.managed]
    try:
        with open(os.path.join(ctx.root, "CLAUDE.md")) as f:
            nlines = len(f.read().splitlines())
    except OSError:
        nlines = 0
    if nlines > LINE_BUDGET or len(managed) > ITEM_BUDGET:
        notes.append("precedent: CLAUDE.md is %d lines and holds %d kept rules (budget ~%d lines, ~%d rules). Long instruction files get ignored: merge related rules (`precedent add ... --supersedes <id>`) or retire ones that no longer apply (`precedent retire <id> --reason ...`)."
                     % (nlines, len(managed), LINE_BUDGET, ITEM_BUDGET))
    unused = []
    for it in managed:
        if it.kind() in ("paths", "task") and ctx.store.meta()["items"].get(it.id, {}).get("hits", 0) == 0 \
                and _sessions_since(ctx, it.when) >= UNUSED_SESSIONS:
            unused.append(it)
    if unused:
        notes.append("precedent: these scoped rules were never brought up in %d+ sessions. Ask the person whether they still apply, else `precedent retire <id> --reason \"never used\"`:\n" % UNUSED_SESSIONS
                     + "\n".join("- [%s] %s (applies: %s)" % (i.id, i.text, i.applies) for i in unused[:5]))
    return notes


# ---------- guarding direct edits ----------

def _instruction_file(root, path):
    if not path:
        return None
    rel = os.path.relpath(os.path.realpath(path), os.path.realpath(root)) if os.path.isabs(path) else path
    if rel == "CLAUDE.md" or re.fullmatch(r"\.claude/rules/[^/]+\.md", rel):
        return rel
    return None


def _bullets(text):
    out = []
    for ln in (text or "").splitlines():
        m = store_mod.BULLET_RX.match(ln)
        if m and not m.group(1):
            out.append(store_mod.ID_RX.sub("", m.group(2)).strip())
    return out


def _guard_edit(payload, ctx):
    ti = payload.get("tool_input") or {}
    rel = _instruction_file(ctx.root, ti.get("file_path") or "")
    if not rel:
        return None
    if payload.get("tool_name") == "Write":
        try:
            with open(os.path.join(ctx.root, rel)) as f:
                before = f.read()
        except OSError:
            before = ""
        old_b, new_b = set(_bullets(before)), _bullets(ti.get("content", ""))
    elif payload.get("tool_name") == "MultiEdit":
        eds = ti.get("edits") or []
        old_b = {b for e in eds for b in _bullets(e.get("old_string", ""))}
        new_b = [b for e in eds for b in _bullets(e.get("new_string", ""))]
    else:
        old_b, new_b = set(_bullets(ti.get("old_string", ""))), _bullets(ti.get("new_string", ""))
    added = [b for b in new_b if b not in old_b]
    if not added:
        return None
    removed = old_b - set(new_b)
    existing = [i for i in ctx.store.items() if i.text not in removed]
    hits = []
    for line in added:
        for it in existing:
            r = relation(line, it.text)
            if r:
                hits.append((r, line, it))
    if not hits:
        return None
    msg = ["precedent: not written. Replace, don't append:"]
    for r, line, it in hits[:4]:
        msg.append('- new line "%s" %s [%s] "%s" (%s)' % (line, "contradicts" if r == "contradiction" else "duplicates", it.id, it.text, it.file))
    msg.append('Run `precedent add "<the current rule>" --why "..." --source "..." --supersedes %s` instead (it replaces the old line in place). If both really hold, `precedent add ... --force`.' % hits[0][2].id)
    return {"deny": "\n".join(msg)}


def handle(event, payload, ctx):
    if event == "SessionStart":
        sm = ctx.session_meta()
        if "hygiene" in sm.setdefault("notices", []):
            return None
        sm["notices"].append("hygiene")
        notes = _session_notices(ctx)
        return {"context": notes} if notes else None
    if event == "PreToolUse" and payload.get("tool_name") in ("Edit", "Write", "MultiEdit"):
        return _guard_edit(payload, ctx)
    return None
