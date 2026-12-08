"""Lane: enforce (job 6): stop a rule being broken again. See nsit/hook.py for the lane contract.

PreToolUse only. For every kept item we build matchers, then compare the action Claude is about to take:

  explicit  item_meta(id)["matcher"] = {"tool": "Bash"|"Edit"|"Write", "pattern": <regex>}   (precedent add --match-tool/--match)
            Bash: regex on the command. Edit/Write/MultiEdit: regex on the NEW content, restricted to the
            item's path globs when it has some.
  derived   deterministic parsing of common rule shapes in the item text ("use X, not Y", "never run Y",
            "don't push to main", "don't edit <path>", "never call fetch() in components"). No model call.
            Conservative: word boundaries, quoted text ignored for commit/echo, read-only commands skipped.

Escalation: breaks == 0 -> allow with a reminder (and count it); breaks >= 1 -> deny. Every match counts.
Counts live in meta.json (saved by the dispatcher), so the same state always gives the same decision.
"""
import os
import re
import subprocess

EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
READ_ONLY = {"cat", "grep", "rg", "ls", "echo", "head", "tail", "less", "more", "man", "which", "type", "wc",
             "bat", "fd", "printf", "pwd", "diff", "stat", "file", "tree", "help", "whereis"}
QUOTE_STRIP = {"gh"}
NEG = r"(?:never|don'?t|do not|must not|should not|shouldn'?t|avoid|stop)"
TERM = r"(?:`([^`]+)`|([A-Za-z0-9_./:@*-]+(?:\(\))?))"
FILE_EXT = r"\.(?:md|json|ts|tsx|js|jsx|py|txt|yml|yaml|sh|lock|toml)$"

# ---------------------------------------------------------------- deriving matchers from text


def _term(g1, g2):
    if g1 is not None:
        return g1.strip()
    return (g2 or "").strip().rstrip(".,:;!")


def _cmd_rx(term):
    """Regex for command words: `npm test` must not match `pnpm test` or `npm-run-all`."""
    parts = [re.escape(p) for p in term.split()]
    return r"(?<![\w./-])" + r"\s+".join(parts) + r"(?![\w-])"


def _content_rx(term):
    call = term.endswith("()")
    name = re.escape(term[:-2] if call else term)
    return r"(?<![\w.])" + name + (r"\s*\(" if call else r"(?!\w)")


def _is_code_term(term, verb=""):
    if "(" in term or verb.startswith("call"):
        return True
    return bool(re.match(r"^\w+\.\w+$", term)) and not re.search(FILE_EXT, term)


def _path_like(term, backticked):
    return backticked or "/" in term or bool(re.search(r"\.\w{1,6}$", term))


def derive(text):
    """Matchers parsed from the rule's own words. Each a dict: kind (bash|content|path|branch), pattern/globs, instead."""
    t = " ".join(text.split())
    out = []

    # use X, not Y / use X instead of Y / use X rather than Y / prefer X over Y
    for m in re.finditer(r"\b(?:use|prefer)\s+" + TERM + r"\s*[,;:—-]?\s*(?:and\s+)?(?:not|never|instead of|rather than|over)\s+" + TERM, t, re.I):
        good, bad = _term(m.group(1), m.group(2)), _term(m.group(3), m.group(4))
        if not bad or not re.search(r"\w", bad):
            continue
        if _is_code_term(bad):
            out.append(dict(kind="content", pattern=_content_rx(bad), instead="use `%s`" % good))
        else:
            out.append(dict(kind="bash", pattern=_cmd_rx(bad), instead="use `%s`" % good))

    # never/don't use|run|call Y [in <place>]
    for m in re.finditer(r"\b" + NEG + r"\s+(?:ever\s+)?(use|using|run|running|call|calling|invoke|invoking|execute|executing)\s+" + TERM
                         + r"(?:\s+in\s+(?:the\s+)?([\w./*-]+?)(?:\s+(?:folder|directory|dir|files?))?)?(?=[\s.,;:!]|$)", t, re.I):
        verb, bad, place = m.group(1).lower(), _term(m.group(2), m.group(3)), m.group(4)
        if not bad or not re.search(r"\w", bad):
            continue
        if _is_code_term(bad, verb):
            d = dict(kind="content", pattern=_content_rx(bad), instead="")
            if place:
                p = place.strip("/")
                d["globs"] = [p] if ("/" in p or "*" in p) else ["**/%s/**" % p]
            out.append(d)
        elif not place:
            out.append(dict(kind="bash", pattern=_cmd_rx(bad), instead=""))

    # never push/commit/merge to main
    for m in re.finditer(r"\b" + NEG + r"\s+(?:directly\s+)?(?:(push)(?:ing)?|(commit)(?:ting)?|(merg)(?:e|ing))\s+(?:directly\s+)?(?:to|into|on|onto)\s+(?:the\s+)?"
                         + TERM + r"(?:\s+branch)?", t, re.I):
        br = _term(m.group(4), m.group(5))
        if not br:
            continue
        brx = r"(?<![\w/.-])" + re.escape(br) + r"(?![\w/.-])"
        if m.group(1):
            out.append(dict(kind="bash", pattern=r"(?<![\w./-])git\s+(?:-C\s+\S+\s+)?push\b[^;&|]*" + brx,
                            instead="push a feature branch and open a pull request"))
        else:
            verb = "commit" if m.group(2) else "merge"
            out.append(dict(kind="branch", pattern=r"(?<![\w./-])git\s+(?:-C\s+\S+\s+)?%s\b" % verb, branch=br,
                            instead="switch to a feature branch first (`git switch -c <name>`)"))

    # never force push
    if re.search(r"\b" + NEG + r"\s+(?:ever\s+)?force[- ]?push", t, re.I):
        out.append(dict(kind="bash", pattern=r"(?<![\w./-])git\s+push\b[^;&|]*\s(?:--force(?![\w-])|-f(?![\w-]))", instead="push without --force"))

    # never edit/touch <path>
    for m in re.finditer(r"\b" + NEG + r"\s+(?:ever\s+)?(?:edit|editing|touch|touching|modify|modifying|change|changing|overwrite|overwriting|hand-edit)\s+(?:the\s+)?(?:files?\s+(?:in|under)\s+)?"
                         + r"(?:`([^`]+)`|([A-Za-z0-9_./*-]+))(\s+(?:folder|directory|dir))?", t, re.I):
        bt = m.group(1)
        term = _term(bt, m.group(2))
        if not term or not (_path_like(term, bt is not None) or m.group(3)):
            continue
        if m.group(3) and not term.endswith("/") and not re.search(FILE_EXT, term):
            term += "/"
        out.append(dict(kind="path", globs=[term], instead="leave that path alone and tell the person what needs changing"))
    return out


# ---------------------------------------------------------------- matching an action


def _segments(cmd):
    """Split a shell line at ;, &&, ||, | and newlines, but never inside quotes."""
    segs, cur, q, i = [], [], None, 0
    while i < len(cmd):
        ch = cmd[i]
        if q:
            if ch == q:
                q = None
            elif ch == "\\" and q == '"' and i + 1 < len(cmd):
                cur.append(ch)
                i += 1
                ch = cmd[i]
        elif ch in "\"'":
            q = ch
        elif cmd.startswith(("&&", "||"), i):
            segs.append("".join(cur)); cur = []; i += 2
            continue
        elif ch in ";|\n":
            segs.append("".join(cur)); cur = []; i += 1
            continue
        cur.append(ch)
        i += 1
    segs.append("".join(cur))
    return [x.strip() for x in segs if x.strip()]


def _first_word(seg):
    seg = re.sub(r"^(?:\w+=\S+\s+)+", "", seg)
    parts = seg.split(None, 1)
    return os.path.basename(parts[0]) if parts else ""


def _strip_quotes(seg):
    return re.sub(r"\"[^\"]*\"|'[^']*'", '""', seg)


def _bash_segments(cmd):
    """Segments that are real actions: not the precedent CLI, not read-only inspection; quoted text blanked for commit/gh."""
    keep = []
    for s in _segments(cmd):
        w = _first_word(s)
        if w == "precedent" or w in READ_ONLY:
            continue
        if w in QUOTE_STRIP or re.match(r"git\s+(?:-C\s+\S+\s+)?commit\b", s):
            s = _strip_quotes(s)
        keep.append(s)
    return keep


def _new_content(ti):
    parts = [ti[k] for k in ("new_string", "content", "new_source") if isinstance(ti.get(k), str)]
    for e in ti.get("edits") or []:
        if isinstance(e, dict) and isinstance(e.get("new_string"), str):
            parts.append(e["new_string"])
    return "\n".join(parts)


def _rel(ctx, ti):
    fp = ti.get("file_path") or ti.get("notebook_path") or ""
    if not fp:
        return ""
    root = os.path.realpath(ctx.root)
    p = os.path.realpath(fp if os.path.isabs(fp) else os.path.join(root, fp))
    return os.path.relpath(p, root) if p == root or p.startswith(root + os.sep) else fp


def _glob_rx(g):
    g = g.strip()
    if g.endswith("/"):
        g += "**"
    out, i = "", 0
    while i < len(g):
        if g.startswith("**/", i):
            out += r"(?:.*/)?"
            i += 3
        elif g.startswith("**", i):
            out += ".*"
            i += 2
        elif g[i] == "*":
            out += r"[^/]*"
            i += 1
        else:
            out += re.escape(g[i])
            i += 1
    return "^" + out + "$" if g.startswith("/") else r"(?:^|/)" + out + "$"


def _globs_match(globs, rel):
    return any(re.search(_glob_rx(g), rel) for g in globs)


def _current_branch(root):
    try:
        r = subprocess.run(["git", "-C", root, "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True, timeout=5)
        return r.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def _rx(p):
    try:
        return re.compile(p)
    except re.error:
        return None


def _matches(mt, item, tool, ti, ctx, explicit):
    """What matched (short text), or None."""
    kind = mt["kind"]
    if kind in ("bash", "branch"):
        if tool != "Bash":
            return None
        if not explicit and item.kind() == "paths":
            return None  # a rule scoped to folders says nothing about shell commands
        cmd = ti.get("command") or ""
        rx = _rx(mt["pattern"])
        if rx is None:
            return None
        if explicit:
            segs = _segments(cmd)
            if segs and _first_word(segs[0]) == "precedent":
                return None
            return cmd.strip()[:120] if rx.search(cmd) else None
        for seg in _bash_segments(cmd):
            if rx.search(seg):
                if kind == "branch" and _current_branch(ctx.root) != mt["branch"]:
                    continue
                return seg[:120]
        return None
    if tool not in EDIT_TOOLS:
        return None
    rel = _rel(ctx, ti)
    if kind == "path":
        return rel if _globs_match(mt["globs"], rel) else None
    if mt.get("globs") and not _globs_match(mt["globs"], rel):
        return None
    if item.kind() == "paths" and not item.matches_path(rel):
        return None
    rx = _rx(mt["pattern"])
    m = rx.search(_new_content(ti)) if rx else None
    return ("`%s` in %s" % (m.group(0).strip()[:60], rel)) if m else None


def matchers_for(item, meta):
    out = []
    ex = meta.get("matcher")
    if isinstance(ex, dict) and ex.get("pattern"):
        kind = "bash" if (ex.get("tool") or "Bash") == "Bash" else "content"
        out.append((dict(kind=kind, pattern=ex["pattern"], instead=""), True))
    out += [(d, False) for d in derive(item.text)]
    return out


# ---------------------------------------------------------------- messages


def _agreed(item):
    if not (item.who or item.when):
        return ""
    return "Agreed by %s on %s%s." % (item.who or "someone", item.when or "an earlier date", (" (%s)" % item.source) if item.source else "")


def _reminder(item, what):
    bits = ["precedent reminder: this looks like it breaks a rule the project agreed on. Rule [%s]: %s" % (item.id, item.text)]
    if item.why:
        bits.append("Why: " + item.why)
    if _agreed(item):
        bits.append(_agreed(item))
    bits.append("Matched: %s. Follow the rule; if this is deliberate, ask the person first. If it is broken again, the action will be blocked." % what)
    return " ".join(bits)


def _denial(item, what, instead, denied_before):
    lines = ["precedent blocked this action: it breaks a rule this project agreed on, and the rule has been broken before.",
             "Rule [%s]: %s" % (item.id, item.text)]
    if item.why:
        lines.append("Why: " + item.why)
    if _agreed(item):
        lines.append(_agreed(item))
    lines.append("Matched: " + what)
    if instead:
        lines.append("Do this instead: %s." % instead)
    lines.append("If the person explicitly wants an exception right now, ask them and wait for a yes; do not retry this action on your own. "
                 "If the rule no longer holds, change it with `precedent add \"<new rule>\" --why ... --source ... --supersedes %s`, or end it with `precedent retire %s --reason ...`."
                 % (item.id, item.id))
    if denied_before >= 1:
        lines.append("This rule has now been blocked %d times: back it with a real check (a lint rule, a test or a pre-commit hook) so it holds without a reminder." % (denied_before + 1))
    return "\n".join(lines)


def handle(event, payload, ctx):
    if event != "PreToolUse":
        return None
    tool = payload.get("tool_name", "")
    ti = payload.get("tool_input") or {}
    if tool != "Bash" and tool not in EDIT_TOOLS:
        return None
    reminders, denials = [], []
    for item in sorted(ctx.store.items(), key=lambda i: i.id):
        meta = ctx.store.item_meta(item.id)
        what, instead = None, ""
        for mt, explicit in matchers_for(item, meta):
            what = _matches(mt, item, tool, ti, ctx, explicit)
            if what:
                instead = mt.get("instead", "")
                break
        if not what:
            continue
        breaks = int(meta.get("breaks", 0))
        meta["breaks"] = breaks + 1
        if breaks == 0:
            reminders.append(_reminder(item, what))
        else:
            denied = int(meta.get("denied", 0))
            meta["denied"] = denied + 1
            denials.append(_denial(item, what, instead, denied))
    if denials:
        return {"deny": "\n\n".join(denials)}
    if reminders:
        return {"context": reminders}
    return None
