"""Hook dispatcher: one entry point for every Claude Code hook event.

Reads the payload from stdin, asks each lane module for its answer, merges them and prints one
JSON reply. Lanes (one module each, owned by one builder):

  lifecycle  rules that end, and stale instructions            (job 2)
  scope      bring a rule up only where it belongs             (job 3)
  hygiene    replace, don't append; no duplicates; short files (job 5)
  enforce    block a rule that keeps being broken              (job 6)
  capture    keep decisions and lessons from failures          (jobs 1, 4)

Lane contract: handle(event, payload, ctx) -> dict or None, with any of
  "context": str or list of str   added to Claude's context
  "deny":    str                  PreToolUse only: block the tool call, with this reason
  "allow":   True                 PreToolUse only: skip the permission prompt
  "block":   str                  Stop only: don't end the turn yet, with this reason
Any crash fails open (no output, exit 0): a plugin bug must never stop the person's work.
"""
import json
import os
import shlex
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nsit import store as store_mod  # noqa: E402

LANES = ("lifecycle", "scope", "hygiene", "enforce", "capture")
CONTEXT_CAP = 9000

STANDING = """precedent is on: it keeps this project's agreements in CLAUDE.md, .claude/rules/precedent-*.md and .claude/precedent/task-rules.md.
When the person states a decision, a rule, a preference or a correction (even in passing), or when a failure teaches you how the project really works, record it with the `precedent add` command before you end your turn (see the precedent:remember skill for the fields). Say who said it, why, where it applies and when it ends. Never put a secret (.env value, key, token, password) in it.
To change an existing rule, supersede it (`precedent add ... --supersedes <id>`) instead of adding a contradicting line."""


class Ctx:
    def __init__(self, event, payload):
        self.event = event
        self.payload = payload
        self.root = store_mod.project_root(payload.get("cwd"))
        self.store = store_mod.Store(self.root)
        self.session = payload.get("session_id", "")

    def session_meta(self):
        s = self.store.meta()["sessions"]
        return s.setdefault(self.session or "-", {"injected": [], "started": time.strftime("%Y-%m-%dT%H:%M:%S")})


def _dump(event, payload):
    """With NSIT_DUMP=1, keep raw payloads for building test fixtures (dev only)."""
    if os.environ.get("NSIT_DUMP") != "1":
        return
    d = os.environ.get("NSIT_DUMP_DIR") or "/tmp/nsit-payloads"
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "%s-%s-%d.json" % (time.strftime("%H%M%S"), event, os.getpid())), "w") as f:
        json.dump(payload, f, indent=2)


def is_nsit_command(cmd):
    """True for a plain `precedent ...` call with no shell operators: safe to auto-allow."""
    try:
        lex = shlex.shlex(cmd, posix=True, punctuation_chars=True)
        toks = list(lex)
    except ValueError:
        return False
    return bool(toks) and toks[0] == "precedent" and not any(t and set(t) <= set(";&|<>()") for t in toks[1:])


def core(event, payload, ctx):
    if event == "SessionStart":
        return {"context": STANDING}
    if event == "PreToolUse" and payload.get("tool_name") == "Bash" and is_nsit_command(payload.get("tool_input", {}).get("command", "")):
        return {"allow": True}
    return None


def run(event, payload):
    ctx = Ctx(event, payload)
    results = []
    r = core(event, payload, ctx)
    if r:
        results.append(r)
    for name in LANES:
        try:
            mod = __import__("nsit." + name, fromlist=["handle"])
            r = mod.handle(event, payload, ctx)
        except Exception as e:  # one lane failing must not take down the others
            if os.environ.get("NSIT_DEBUG"):
                raise
            r = None
            sys.stderr.write("precedent %s: %s\n" % (name, e))
        if r:
            results.append(r)
    if ctx.store._meta is not None:
        ctx.store.save_meta()
    return merge(event, results)


def merge(event, results):
    ctx_parts, deny, allow, block = [], [], False, []
    for r in results:
        c = r.get("context")
        if c:
            ctx_parts += c if isinstance(c, list) else [c]
        if r.get("deny"):
            deny.append(r["deny"])
        if r.get("allow"):
            allow = True
        if r.get("block"):
            block.append(r["block"])
    text = "\n\n".join(p for p in ctx_parts if p)[:CONTEXT_CAP]
    if event == "Stop":
        return {"decision": "block", "reason": "\n\n".join(block)} if block else None
    out = {"hookEventName": event}
    if event == "PreToolUse":
        if deny:
            out["permissionDecision"] = "deny"
            out["permissionDecisionReason"] = "\n".join(deny)
        elif allow:
            out["permissionDecision"] = "allow"
            out["permissionDecisionReason"] = "precedent CLI"
    if text and event in ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure"):
        out["additionalContext"] = text
    return {"hookSpecificOutput": out} if len(out) > 1 else None


def main():
    event = sys.argv[1] if len(sys.argv) > 1 else ""
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except ValueError:
        return 0
    _dump(event, payload)
    out = run(event, payload)
    if out:
        sys.stdout.write(json.dumps(out))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        if os.environ.get("NSIT_DEBUG"):
            raise
        sys.exit(0)
