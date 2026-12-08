"""Lane: capture (jobs 1 and 4). See nsit/hook.py for the contract.

  UserPromptSubmit      cheap detector for decisions / corrections said in passing
  PostToolUseFailure    fingerprint of a failed Bash command (never raw output)
  PostToolUse (Bash)    a success shortly after a failure of the same intent -> lesson candidate
  Stop                  gate: unresolved candidates block the turn once, never in a loop

Nothing the person typed is stored: pending candidates hold only kind, prompt id and time.
`precedent add` and `precedent dismiss` clear pending (cli.py).
"""
import re
import shlex
import time

from . import hygiene, redact

DECISION_RX = re.compile(
    r"\b(always|never|don'?t|do not|from now on|going forward|until|unless|we (?:agreed|decided|settled)|"
    r"(?:we|i)'?ve decided|decided to|(?:asked|told|wants?|wanted) (?:us|me) to|let'?s (?:go with|use|stick)|"
    r"use \S+ (?:not|instead of|rather than) \S+|prefer|because|hold off|no more|stop using|"
    r"instead of|rule is|policy is|should always|must not|mustn'?t)\b", re.I)
CORRECTION_RX = re.compile(
    r"(\bi (?:already )?(?:told|said|asked)\b|\bas i said\b|\byou\b[^.?!\n]{0,40}\bagain\b|\bnot again\b|\bagain\s*[?!]|\bno,\s*(?:use|it|that|we|don'?t)|"
    r"\bstop (?:doing|using|adding|writing)\b|\bthat'?s (?:wrong|not right|not what)\b|\bnot what i (?:asked|meant|said)\b|"
    r"\bi (?:said|told you) (?:not|to)\b|\bwrong\b.*\b(?:use|should)\b|"
    r"\bj[aá] (?:falei|disse|pedi)\b|\b(?:eu )?(?:te )?(?:falei|disse) (?:que|pra|para)\b|\bpara de\b)", re.I)

# Strong cues mark a lasting rule; only these arm the end-of-turn check. Weak cues ("don't",
# "because", "prefer"...) are as often one-off instructions for this turn ("don't go searching"),
# so they only get a soft note: a wrong block costs the person their answer.
STRONG_RX = re.compile(
    r"\b(always|never|from now on|going forward|until|we (?:agreed|decided|settled)|(?:we|i)'?ve decided|decided to|"
    r"(?:asked|told|wants?|wanted) (?:us|me) to|let'?s (?:go with|stick)|use \S+ (?:not|instead of|rather than) \S+|"
    r"hold off|no more|stop using|rule is|policy is|should always|should only|must not|mustn'?t|remember (?:that|to)|"
    r"whenever|for future reference|from here on|(?:save|keep|add|note) (?:this|that|it) (?:as a (?:rule|lesson)|"
    r"to (?:the|your) (?:instructions|rules|memory))|btw|by the way|fyi|heads up|for the record|"
    # Portuguese, common in this kind of team chat
    r"sempre|nunca|a partir de agora|daqui (?:pra|para) frente|combinamos|decidimos|precisamos|s[oó] (?:l[aá]|aqui|em)|"
    r"n[aã]o (?:use|usa|edite|edita|mexa|mexe|fa[cç]a)|at[eé] que)\b", re.I)
# Phrases that look like a cue but are not a rule.
NOT_RULE_RX = re.compile(r"\b(?:don'?t|do not) (?:know|see|think|understand|remember|get it)\b|\bwait (?:un)?til\b", re.I)
LONG_TASK = 600  # a long pasted task text is not a rule said in passing
_SENT = re.compile(r"[^.?!\n]+[.?!]?")

RECENT_SECS = 30 * 60
MAX_FAILURES = 30
MAX_PENDING = 8
WRAPPERS = {"sudo", "time", "env", "npx", "command", "exec", "nohup"}
RUNNERS = {"run", "run-script", "exec", "x"}


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _epoch(ts):
    try:
        return time.mktime(time.strptime(ts, "%Y-%m-%dT%H:%M:%S"))
    except (ValueError, TypeError):
        return 0.0


def detect(prompt):
    """'correction', 'decision' or None."""
    if not prompt or len(prompt.strip()) < 8 or prompt.lstrip().startswith(("/", "<")):
        return None
    if CORRECTION_RX.search(prompt):
        return "correction"
    statements = [NOT_RULE_RX.sub(" ", m.group(0)) for m in _SENT.finditer(prompt)
                  if not m.group(0).strip().endswith("?")]
    if any(STRONG_RX.search(x) for x in statements):
        return "decision"
    if len(prompt) < LONG_TASK and any(DECISION_RX.search(x) for x in statements):
        return "maybe"
    return None


def fingerprint(command):
    """(program, subcommand, rest, flags) of the main command in a shell line; no output, no values."""
    try:
        toks = shlex.split(command or "", posix=True)
    except ValueError:
        toks = (command or "").split()
    split = []
    for t in toks:  # "x;" from "for f in *; do x; done" is a token plus a separator
        if len(t) > 1 and t.endswith(";"):
            split += [t[:-1], ";"]
        else:
            split.append(t)
    segs, cur = [], []
    for t in split:
        if t in ("&&", ";", "||", "|", "do", "then", "else", "{", "}", "(", ")"):
            segs.append(cur)
            cur = []
        else:
            cur.append(t)
    segs.append(cur)
    for seg in segs:
        seg = [t for t in seg if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", t)]
        while seg and seg[0] in WRAPPERS:
            seg = seg[1:]
        if seg and seg[0] not in ("cd", "echo", "export", "set", "for", "while", "if", "done", "fi", "true", ":"):
            prog = seg[0].split("/")[-1]
            rest = [t for t in seg[1:] if not t.startswith("-") and not t.startswith(("/", "."))]
            if rest and rest[0] in RUNNERS and len(rest) > 1:
                rest = rest[1:]
            sub = rest[0] if rest else ""
            flags = sorted(t for t in seg[1:] if t.startswith("-"))
            return prog, sub[:30], rest[1:3], flags
    return "", "", [], []


def _base(sub):
    return sub.split(":")[0].lower()


def _words(command):
    return {_base(re.sub(r"^-+", "", w)) for w in re.findall(r"[\w:.-]+", (command or "").lower())}


def _label(prog, sub):
    return ("%s %s" % (prog, sub)).strip()


def _pending_add(meta, kind, payload, extra=None):
    key = (kind, payload.get("prompt_id", ""), (extra or {}).get("hint", ""))
    for p in meta["pending"]:
        if (p.get("kind"), p.get("prompt_id", ""), p.get("hint", "")) == key:
            return
    entry = {"kind": kind, "prompt_id": payload.get("prompt_id", ""), "at": _now(), "session": payload.get("session_id", "")}
    entry.update(extra or {})
    meta["pending"] = (meta["pending"] + [entry])[-MAX_PENDING:]


def _on_prompt(payload, ctx):
    kind = detect(payload.get("prompt", ""))
    if not kind:
        return None
    meta = ctx.store.meta()
    if kind == "maybe":
        return {"context": "precedent: if this message states a lasting project rule or decision (not just an instruction for "
                "this task), record it with `precedent add`. Otherwise ignore this note; do not mention it."}
    _pending_add(meta, kind, payload)
    if kind == "decision":
        return {"context": "precedent: this message seems to contain a decision or rule. If it does, record it with `precedent add` "
                "(who said it, why, where it applies, when it ends) or supersede the rule it replaces (`--supersedes <id>`). "
                "If it is not worth keeping, run `precedent dismiss`. Do this alongside the task, in one short step."}
    msg = ("precedent: this message seems to correct you. Record what was corrected as a rule with `precedent add` "
           "(why, where it applies), superseding the old rule if one exists (`--supersedes <id>`), or run `precedent dismiss` if it is not worth keeping.")
    near = hygiene.similar(ctx.store.items(), payload.get("prompt", ""), threshold=0.12, limit=1)
    if near:
        it = near[0]
        im = ctx.store.item_meta(it.id)
        im["breaks"] = im.get("breaks", 0) + 1
        msg += " A kept rule looks like the one being repeated: [%s] %s. It has now been broken %d time(s); supersede or sharpen it." % (
            it.id, it.text, im["breaks"])
    return {"context": msg}


def _on_failure(payload, ctx):
    if payload.get("tool_name") != "Bash" or payload.get("is_interrupt"):
        return None
    cmd = (payload.get("tool_input") or {}).get("command", "")
    prog, sub, rest, flags = fingerprint(cmd)
    if not prog:
        return None
    lines = [l for l in (payload.get("error") or "").splitlines() if l.strip()]
    first = lines[0] if lines else ""
    if re.match(r"^Exit code \d+$", first.strip()) and len(lines) > 1:
        first = lines[1]
    err, _ = redact.scrub(first.strip()[:60], ctx.root)
    if any(len(t) >= 6 and t in err for t in re.split(r"\s+", cmd)):
        err = "(output not kept: it repeats the command)"
    meta = ctx.store.meta()
    rec = {"program": prog, "sub": sub, "rest": rest, "flags": flags, "error": err, "at": _now(),
           "session": payload.get("session_id", "")}
    meta["failures"] = (meta["failures"] + [rec])[-MAX_FAILURES:]
    return {"context": "precedent: `%s` failed (%s). If you find how this project really does it, record the lesson with "
            "`precedent add \"<what works here>\" --why \"<why>\" --source \"failed command: %s\" --match-tool Bash --match \"<regex for the failing command>\"`. "
            "Paraphrase; never paste output." % (_label(prog, sub), err or "error", _label(prog, sub))}


def _same_intent(fail, prog, sub, rest, flags, success_cmd):
    fsub = fail.get("sub", "")
    if not fsub and not sub:
        return False
    if fail["program"] == prog:
        if fail["sub"] == sub:
            return fail.get("rest") == rest and fail.get("flags") != flags
        return bool(_base(fsub)) and _base(fsub) == _base(sub)
    if _base(fsub) and _base(fsub) == _base(sub):
        return True
    return bool(_base(fsub)) and _base(fsub) in _words(success_cmd)


def _on_success(payload, ctx):
    if payload.get("tool_name") != "Bash":
        return None
    meta = ctx.store.meta()
    if not meta["failures"]:
        return None
    cmd = (payload.get("tool_input") or {}).get("command", "")
    prog, sub, rest, flags = fingerprint(cmd)
    if not prog:
        return None
    now, sid = time.time(), payload.get("session_id", "")
    for i in range(len(meta["failures"]) - 1, -1, -1):
        f = meta["failures"][i]
        if f.get("session") != sid or now - _epoch(f.get("at")) > RECENT_SECS:
            continue
        if f["program"] == prog and f["sub"] == sub and f.get("flags") == flags and f.get("rest") == rest:
            continue  # the same command again: not a different way
        if _same_intent(f, prog, sub, rest, flags, cmd):
            a, b = _label(f["program"], f["sub"]), _label(prog, sub)
            del meta["failures"][i]
            _pending_add(meta, "lesson", payload, {"hint": "%s -> %s" % (a, b)})
            return {"context": "precedent: `%s` failed earlier and `%s` worked. Record this as a lesson: "
                    "`precedent add \"Use %s here, not %s\" --why \"<why %s fails>\" --source \"failed command: %s\" --match-tool Bash "
                    "--match \"<regex for %s>\"` so the failing command can be blocked next time. If it is not general, run `precedent dismiss`."
                    % (a, b, b, a, a, a, a)}
    return None


def _on_stop(payload, ctx):
    if payload.get("stop_hook_active"):
        return None
    meta = ctx.store.meta()
    sid = payload.get("session_id", "")
    mine = [p for p in meta["pending"] if p.get("session", sid) == sid]
    if not mine:
        return None
    cap = meta.setdefault("capture", {})
    blocked = [tuple(b) for b in cap.setdefault("blocked", [])]
    new = [p for p in mine if (p["kind"], p.get("prompt_id", ""), p.get("hint", "")) not in blocked]
    meta["pending"] = [p for p in meta["pending"] if p not in mine]  # blocked once, then cleared
    if not new:
        return None
    for p in new:
        cap["blocked"].append([p["kind"], p.get("prompt_id", ""), p.get("hint", "")])
    cap["blocked"] = cap["blocked"][-50:]
    parts = []
    kinds = {p["kind"] for p in new}
    if kinds & {"decision", "correction"}:
        parts.append("a decision or correction in the person's message")
    if "lesson" in kinds:
        parts.append("a lesson (" + "; ".join(p["hint"] for p in new if p.get("hint")) + ")")
    return {"block": "precedent: before you finish, record %s with `precedent add` (why, who, where it applies, when it ends), "
            "or run `precedent dismiss` if it is not worth keeping. This check runs once. Do not mention it to the person: "
            "finish by giving your complete answer to their message again." % " and ".join(parts)}


def handle(event, payload, ctx):
    if event == "UserPromptSubmit":
        return _on_prompt(payload, ctx)
    if event == "PostToolUseFailure":
        return _on_failure(payload, ctx)
    if event == "PostToolUse":
        return _on_success(payload, ctx)
    if event == "Stop":
        return _on_stop(payload, ctx)
    return None
