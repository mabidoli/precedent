"""Lane: lifecycle (job 2). See nsit/hook.py for the contract.

Two things:
  1. A rule can say when it ends ("branch redesign merged", "after release 2.0", "date 2027-01-15",
     "file x exists"). Conditions that git or the file system can answer are checked here and the rule
     is retired when they hold. Conditions that can't be checked (or aren't met) are matched against
     what the person says, and Claude is told how to retire the rule if they just said it happened.
  2. An instruction that names a path, an npm script or a make target that no longer exists is stale.
     Say so once per session, with the new location when git knows where it moved.

Context only, never blocks. The dispatcher drops context on Stop, so anything found on Stop is kept
in meta.json and told at the next prompt or session start.
"""
import json
import os
import re
import subprocess
import time

from .store import today

GIT_CHANGING = re.compile(r"\bgit\s+(merge|pull|checkout|switch|tag|rebase|fetch|reset|cherry-pick)\b|\bgh\s+pr\s+merge\b|\bgit\s+push\b")
FILE_MOVING = re.compile(r"\bgit\s+(mv|rm)\b|(^|[;&|]\s*)(mv|rm)\s")
STOP = set("""a an the is are was were be been being it its this that these those to of in on at for from by with and or
but not no so if then when after until before once as has have had get got go ok okay now just i we you they he she
branch tag release version date file path exists exist gone removed deleted done please""".split())
SYNONYMS = {
    "merge": "merged", "merges": "merged", "merging": "merged", "landed": "merged", "land": "merged",
    "shipped": "release", "ship": "release", "released": "release", "releases": "release", "launched": "release",
    "live": "release", "deployed": "release", "tagged": "release",
}
EVENT_WORDS = {"merged", "release"}


# ---------- git helpers ----------
def _git(root, *args):
    try:
        r = subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True, timeout=8)
        return r.stdout if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def default_branch(root):
    for b in ("main", "master"):
        if _git(root, "rev-parse", "--verify", "-q", b).strip():
            return b
    head = _git(root, "symbolic-ref", "--short", "-q", "refs/remotes/origin/HEAD").strip()
    return head or None


def branch_merged(root, name):
    d = default_branch(root)
    if not d or name == d:
        return False
    log = _git(root, "log", d, "--merges", "-n", "300", "--format=%s")
    rx = re.compile(r"[\s'\"/]" + re.escape(name) + r"(?=$|[\s'\"])")
    if any(rx.search(" " + s) for s in log.splitlines()):
        return True
    for cand in (name, "origin/" + name):
        tip = _git(root, "rev-parse", "--verify", "-q", cand).strip()
        if not tip:
            continue
        if subprocess.run(["git", "-C", root, "merge-base", "--is-ancestor", tip, d], capture_output=True).returncode != 0:
            continue
        reflog = _git(root, "reflog", "show", cand).strip().splitlines() if cand == name else []
        if cand == name and len(reflog) <= 1:
            continue  # created and never committed to: trivially "merged", not meaningful
        return True
    return False


def tag_exists(root, ver):
    tags = _git(root, "tag", "-l").split()
    if ver in tags or "v" + ver in tags or ver.lstrip("v") in tags:
        return True
    return False


def _vtuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v)[:4])


def pkg_version_reached(root, ver):
    try:
        with open(os.path.join(root, "package.json")) as f:
            cur = json.load(f).get("version", "")
    except (OSError, ValueError):
        return False
    try:
        return bool(cur) and _vtuple(cur) >= _vtuple(ver)
    except ValueError:
        return False


# ---------- ending conditions ----------
PATH_TOKEN = r"[\w@~.\-]+(?:/[\w@~.\-]+)*/?"
BRANCH_RXS = (
    re.compile(r"branch\s+[`'\"]?([\w./\-]+)[`'\"]?\s+(?:is\s+|gets\s+|has\s+been\s+|was\s+)?merged", re.I),
    re.compile(r"[`'\"]?([\w./\-]+)[`'\"]?\s+branch\s+(?:is\s+|gets\s+|has\s+been\s+|was\s+)?merged", re.I),
    re.compile(r"merge\s+of\s+(?:branch\s+)?[`'\"]?([\w./\-]+)", re.I),
)


def check_condition(root, ends):
    """Returns (checkable, met, label). checkable=False when we can't decide from git or files."""
    t = ends.strip()
    for rx in BRANCH_RXS:
        m = rx.search(t)
        if m and m.group(1).lower() not in ("is", "the", "a", "pr", "it"):
            return True, branch_merged(root, m.group(1)), "branch %s merged" % m.group(1)
    m = re.search(r"(\d{4}-\d{2}-\d{2})", t)
    if m:
        d = m.group(1)
        now = time.strftime("%Y-%m-%d")
        strict = bool(re.search(r"\b(after|past|beyond)\b", t, re.I))
        return True, (now > d if strict else now >= d), "date %s passed" % d
    m = re.search(r"(?:file|path)?\s*[`'\"]?(" + PATH_TOKEN + r")[`'\"]?\s+(?:is\s+|gets\s+)?(exists?|created|added|removed|deleted|gone)", t, re.I)
    if m and ("/" in m.group(1) or "." in m.group(1)):
        want_exist = m.group(2).lower() in ("exist", "exists", "created", "added")
        has = os.path.exists(os.path.join(root, m.group(1)))
        return True, has == want_exist, "%s %s" % (m.group(1), "exists" if want_exist else "removed")
    m = re.search(r"\b(?:tag|release|version|ship(?:ped)?|v)\s*v?(\d+(?:\.\d+)+[\w.\-]*|\d+)\b", t, re.I)
    if m:
        v = m.group(1)
        met = tag_exists(root, v) or pkg_version_reached(root, v)
        return True, met, "release %s exists" % v
    return False, False, ""


def _words(s):
    out = set()
    for w in re.findall(r"[a-z0-9][a-z0-9.\-]*", s.lower()):
        w = w.strip(".-")
        w = SYNONYMS.get(w, w)
        if w and w not in STOP and len(w) > 1:
            out.add(w)
    return out


def spoken_match(ends, prompt):
    ew, pw = _words(ends), _words(prompt)
    shared = ew & pw
    if not shared:
        return False
    need = min(2, len(ew))
    if len(shared) < need:
        return False
    # an event word alone ("merged") is not enough: something specific must match too
    return bool(shared - EVENT_WORDS) or len(ew - EVENT_WORDS) == 0


def check_endings(ctx):
    """Retire rules whose condition is met. Returns (retired notices, items still open)."""
    notices, open_items = [], []
    for it in ctx.store.items(managed_only=True):
        if not it.ends:
            continue
        checkable, met, label = check_condition(ctx.store.root, it.ends)
        if checkable and met:
            if ctx.store.remove(it.id, "%s (condition met)" % label):
                notices.append("Retired [%s] '%s': %s is now true." % (it.id, it.text, label))
        else:
            open_items.append(it)
    return notices, open_items


# ---------- staleness ----------
SCRIPT_RX = re.compile(r"\b(npm|pnpm|yarn|bun)\s+(?:run\s+)?([a-zA-Z][\w:\-]*)")
MAKE_RX = re.compile(r"\bmake\s+([a-zA-Z][\w\-]*)")
NPM_BUILTIN = {"install", "i", "ci", "add", "remove", "init", "publish", "audit", "update", "link", "exec", "x", "dlx", "pack", "help", "version", "outdated", "ls", "list", "config", "cache", "pkg", "create", "upgrade", "dev"}
PATH_EXT = re.compile(r"\.[A-Za-z][A-Za-z0-9]{0,5}$")


def _path_tokens(text):
    toks = []
    for m in re.finditer(r"`([^`]+)`", text):
        for s in m.group(1).split():  # `scripts/release.sh <version>`: the path inside a command
            if ("/" in s or PATH_EXT.search(s)) and not s.startswith("-") and re.search(r"\w", s):
                toks.append((s, True))
    plain = re.sub(r"`[^`]*`", " ", text)
    for s in plain.split():
        s = s.strip(".,;:!?()[]{}\"'")
        if "/" in s and (PATH_EXT.search(s) or s.endswith("/")) and not s.startswith(("http", "~", "-")):
            toks.append((s, False))
    out = []
    for s, _ in toks:
        s = re.sub(r":\d+(:\d+)?$", "", s)
        if any(c in s for c in "*<>{}$|=") or s.startswith(("/", "http", "~", "@", "-")) or s.endswith("://"):
            continue
        if re.match(r"^\d+(\.\d+)+$", s) or s in ("and/or", "w/o") or len(s) < 3:
            continue
        s = s.lstrip("./") if s.startswith("./") else s
        if s not in out:
            out.append(s)
    return out


def _package_scripts(root):
    try:
        with open(os.path.join(root, "package.json")) as f:
            return set((json.load(f).get("scripts") or {}).keys())
    except (OSError, ValueError):
        return None


def _make_targets(root):
    for n in ("Makefile", "makefile", "GNUmakefile"):
        try:
            with open(os.path.join(root, n)) as f:
                return set(re.findall(r"^([A-Za-z][\w\-]*)\s*:(?!=)", f.read(), re.M))
        except OSError:
            continue
    return None


def rename_map(root):
    """old path -> new path, from recent history and uncommitted renames (newest wins, chains followed)."""
    pairs = []
    for args in (("diff", "-M", "--name-status", "HEAD"),
                 ("log", "-n", "200", "--diff-filter=R", "-M", "--name-status", "--format=")):
        for ln in _git(root, *args).splitlines():
            parts = ln.split("\t")
            if len(parts) == 3 and parts[0].startswith("R"):
                pairs.append((parts[1], parts[2]))
    mp = {}
    for old, new in pairs:  # newest first
        mp.setdefault(old, new)
    for old in list(mp):
        seen = 0
        while mp[old] in mp and seen < 10:
            mp[old] = mp[mp[old]]
            seen += 1
    return mp


def find_new_location(root, token, rmap, files):
    tok = token.rstrip("/")
    if tok in rmap:
        return rmap[tok]
    for old, new in rmap.items():  # a directory that moved
        if old.startswith(tok + "/"):
            tail = old[len(tok) + 1:]
            if new.endswith("/" + tail):
                return new[: -len(tail) - 1] + "/"
    base = os.path.basename(tok)
    if "." in base:
        hits = [f for f in files if os.path.basename(f) == base]
        if len(hits) == 1:
            return hits[0]
    return None


def _run_instruction(text, tok):
    """The instruction tells you to run the path ("run `scripts/x.sh`"): a missing one is a dead step, not a plan."""
    t = re.escape(tok)
    return bool(re.search(r"\b(?:run|apply|execute|invoke)\b[^.;\n]{0,40}?[`'\"]?(?:\./)?" + t, text, re.I)
                and re.search(r"\.(?:sh|bash)$|^(?:scripts?|bin)/", tok))


def stale_findings(ctx):
    root = ctx.store.root
    scripts, targets = _package_scripts(root), _make_targets(root)
    findings, rmap, files = [], None, None
    for it in ctx.store.items():
        text = it.text
        for tok in _path_tokens(text):
            if os.path.exists(os.path.join(root, tok)):
                continue
            if rmap is None:
                rmap = rename_map(root)
                files = _git(root, "ls-files").splitlines()
            new = find_new_location(root, tok, rmap, files)
            never = _git(root, "rev-parse", "--git-dir").strip() and not new and not _git(root, "log", "--all", "-n", "1", "--format=%h", "--", tok).strip()
            if new:
                why = "which no longer exists (moved to `%s`?)" % new
            elif never and not _run_instruction(text, tok):
                why = "which does not exist yet (if it is a file still to be created, leave the instruction alone)"
            elif never:
                why = "which does not exist and never has in git history: the instruction describes something that is not there"
            else:
                why = "which no longer exists"
            findings.append((it, "path:" + tok, "mentions `%s` %s" % (tok, why)))
        if scripts is not None:
            for m in SCRIPT_RX.finditer(text):
                name = m.group(2)
                if name in NPM_BUILTIN and "run" not in m.group(0).split():
                    continue
                if name not in scripts and not (m.group(1) == "bun" and name in ("test", "run")):
                    findings.append((it, "script:" + name, "mentions `%s` but package.json has no \"%s\" script" % (m.group(0).strip(), name)))
        if targets is not None:
            for m in MAKE_RX.finditer(text):
                if m.group(1) not in targets:
                    findings.append((it, "make:" + m.group(1), "mentions `make %s` but the Makefile has no such target" % m.group(1)))
    return findings


def stale_notices(ctx):
    seen = ctx.session_meta().setdefault("injected", [])
    out = []
    for it, key, msg in stale_findings(ctx):
        k = "lc:stale:%s:%s" % (it.id, key)
        if k in seen:
            continue
        seen.append(k)
        out.append("Instruction [%s] '%s' %s. If it really went stale, fix it now, before you answer (the person pre-approves this housekeeping, do not ask): rerun it with the new location via precedent add --supersedes %s, or retire it (precedent retire %s) if it no longer applies. Then say so in one line." % (it.id, _clip(it.text), msg, it.id, it.id))
    return out


def _clip(s, n=400):
    return s if len(s) <= n else s[: n - 1] + "…"


# ---------- dispatcher entry ----------
def _pending(ctx):
    return ctx.store.meta().setdefault("lc_pending", [])


def handle(event, payload, ctx):
    parts = []
    if event == "Stop":
        notices, _ = check_endings(ctx)
        _pending(ctx).extend(notices)
        _pending(ctx).extend(stale_notices(ctx))
        return None
    if event == "SessionStart":
        notices, _ = check_endings(ctx)
        parts += notices + stale_notices(ctx)
    elif event == "PostToolUse":
        if payload.get("tool_name") != "Bash":
            return None
        cmd = (payload.get("tool_input") or {}).get("command", "")
        if GIT_CHANGING.search(cmd):
            parts += check_endings(ctx)[0]
        if FILE_MOVING.search(cmd) or GIT_CHANGING.search(cmd):
            parts += stale_notices(ctx)
    elif event == "UserPromptSubmit":
        prompt = payload.get("prompt", "") or ""
        notices, open_items = check_endings(ctx)
        parts += notices
        for it in open_items:
            if spoken_match(it.ends, prompt):
                parts.append("Rule [%s] '%s' ends when '%s'. If the person just said this happened, retire it: precedent retire %s --reason '<what they said>'." % (it.id, _clip(it.text), it.ends, it.id))
    else:
        return None
    if event in ("SessionStart", "UserPromptSubmit"):
        pend = _pending(ctx)
        parts = pend[:] + parts
        del pend[:]
    return {"context": "\n".join(parts)} if parts else None
