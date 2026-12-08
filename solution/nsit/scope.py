"""Lane: scope (job 3): a rule applies only where it belongs. See nsit/hook.py for the contract.

Path rules load natively (.claude/rules/precedent-*.md with `paths:`), so this lane only counts their
hits. Task rules (`applies: task: commit`) live in .claude/precedent/task-rules.md, which Claude Code
does not load: this lane brings them up when the task comes up, once per session.
"""
import os
import re

# task group -> (words in a prompt, commands in Bash)
_GROUPS = {
    "commit": (r"commit\w*", r"\bgit\s+commit\b"),
    "release": (r"release[sd]?|releasing|publish(?:es|ed|ing)?|ship(?:s|ped|ping)?|tag(?:ging)?\s+a?\s*release|cut\s+a\s+release",
                r"\b(?:npm|pnpm|yarn)\s+publish\b|\bgit\s+tag\b|\bgh\s+release\b|\btwine\s+upload\b|\bcargo\s+publish\b"),
    "deploy": (r"deploy(?:s|ed|ing|ment|ments)?|roll\s?out", r"deploy|\bkubectl\s+(?:apply|rollout)\b|\bterraform\s+apply\b|\bvercel\b|\bnetlify\b"),
    "migrate": (r"migrat(?:e|es|ed|ing|ion|ions)", r"migrat|\balembic\b|\bflyway\b|\bdb:migrate\b"),
    "test": (r"test(?:s|ed|ing)?", r"\b(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?test\b|\bpytest\b|\bgo\s+test\b|\bcargo\s+test\b|\bunittest\b|\bjest\b|\bvitest\b"),
    "review": (r"review(?:s|ed|ing)?|prs?|pull\s+requests?", r"\bgh\s+pr\b"),
}
_ALIASES = {"commit": "commit", "commits": "commit", "release": "release", "publish": "release", "ship": "release",
            "tag": "release", "deploy": "deploy", "deployment": "deploy", "migrate": "migrate", "migration": "migrate",
            "test": "test", "tests": "test", "testing": "test", "review": "review", "pr": "review", "pull request": "review"}


def _group(word):
    return _ALIASES.get(word.strip().lower())


def task_matches(item, prompt=None, command=None):
    for w in item.task_words():
        g = _group(w)
        if prompt is not None:
            pat = _GROUPS[g][0] if g else re.escape(w) + r"\w*"
            if re.search(r"\b(?:%s)\b" % pat, prompt, re.I):
                return True
        if command is not None:
            pat = _GROUPS[g][1] if g else r"\b" + re.escape(w) + r"\b"
            if re.search(pat, command, re.I):
                return True
    return False


def _bring_up(ctx, items):
    injected = ctx.session_meta().setdefault("injected", [])
    out = []
    for it in items:
        if it.id in injected:
            continue
        injected.append(it.id)
        ctx.store.item_meta(it.id)["hits"] = ctx.store.item_meta(it.id).get("hits", 0) + 1
        out.append(it.short())
    if not out:
        return None
    return {"context": "precedent: rules for this task:\n" + "\n".join("- " + o for o in out)}


def _task_items(ctx):
    return [i for i in ctx.store.items() if i.kind() == "task"]


def _count_path_hit(payload, ctx):
    path = (payload.get("tool_input") or {}).get("file_path") or ""
    if not path:
        return
    rel = os.path.relpath(os.path.realpath(path), os.path.realpath(ctx.root)) if os.path.isabs(path) else path
    if rel.startswith(".."):
        return
    for it in ctx.store.items():
        if it.kind() == "paths" and it.matches_path(rel):
            m = ctx.store.item_meta(it.id)
            m["hits"] = m.get("hits", 0) + 1


def handle(event, payload, ctx):
    if event == "UserPromptSubmit":
        prompt = payload.get("prompt") or ""
        return _bring_up(ctx, [i for i in _task_items(ctx) if task_matches(i, prompt=prompt)])
    if event == "PreToolUse" and payload.get("tool_name") == "Bash":
        cmd = (payload.get("tool_input") or {}).get("command") or ""
        return _bring_up(ctx, [i for i in _task_items(ctx) if task_matches(i, command=cmd)])
    if event == "PostToolUse" and payload.get("tool_name") in ("Read", "Edit", "Write", "MultiEdit"):
        _count_path_hit(payload, ctx)
    return None
