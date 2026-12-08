"""The store: what the plugin keeps, as plain markdown the project already loads.

Markdown is the single source of truth. Every hook run parses it fresh. Three places:

  CLAUDE.md                    items that apply everywhere (and every bullet the project wrote itself)
  .claude/rules/precedent-*.md      items for certain paths, with `paths:` frontmatter, so Claude Code
                               loads them only when working on matching files
  .claude/precedent/task-rules.md   items for a task or moment ("when committing"); not auto-loaded,
                               the plugin brings them up when the task comes up

One item is two lines:

  - Use pnpm, not npm. <!-- precedent:3f2a -->
    why: lockfile is pnpm-lock.yaml · who: Ana · when: 2026-12-07 · source: chat, "we moved to pnpm" · applies: everywhere

Bullets the project wrote itself (no nsit id) are items too ("foreign"), so they can be replaced
in place and enforced. The only other state is .claude/precedent/meta.json: counters, matchers,
pending candidates and the retired log. Nothing raw (commands, output, prompts) is stored there.
"""
import datetime
import fnmatch
import glob
import hashlib
import json
import os
import re
import subprocess
from dataclasses import dataclass, field

from . import redact

META_KEYS = ("why", "who", "when", "source", "applies", "ends")
SEP = " · "
BLOCK_START = "<!-- precedent:start -->"
BLOCK_END = "<!-- precedent:end -->"
BLOCK_TITLE = "## Agreed in this project (kept by precedent)"
ID_RX = re.compile(r"\s*<!-- precedent:([0-9a-f]{4,8}) -->\s*$")
BULLET_RX = re.compile(r"^(\s*)[-*] (.+)$")


@dataclass
class Item:
    text: str
    why: str = ""
    who: str = ""
    when: str = ""
    source: str = ""
    applies: str = "everywhere"
    ends: str = ""
    id: str = ""
    managed: bool = True
    file: str = ""  # path relative to the project root
    start: int = -1  # line range in file, [start, end)
    end: int = -1
    paths: list = field(default_factory=list)  # paths: frontmatter of the file it sits in

    # where the item applies
    def kind(self):
        a = (self.applies or "").strip().lower()
        if a.startswith("task:"):
            return "task"
        if a in ("", "everywhere", "all", "project", "global", "always", "any", "any task"):
            return "everywhere"
        if " " in a and not any(c in a for c in "/*.,") or a in ("*", "**"):
            return "everywhere"  # prose like "whole project" is not a path glob
        return "paths"

    def globs(self):
        if self.kind() != "paths":
            return list(self.paths)
        return [g.strip() for g in self.applies.split(",") if g.strip()]

    def task_words(self):
        if self.kind() != "task":
            return []
        return [w.strip().lower() for w in re.split(r"[,/]| or ", self.applies.split(":", 1)[1]) if w.strip()]

    def matches_path(self, rel):
        gl = self.globs()
        return any(fnmatch.fnmatch(rel, g) or fnmatch.fnmatch(rel, g.rstrip("/*") + "/*") or rel.startswith(g.rstrip("*").rstrip("/") + "/") for g in gl)

    def render(self):
        meta = []
        for k in META_KEYS:
            v = getattr(self, k)
            if v:
                meta.append("%s: %s" % (k, v))
        return ["- %s <!-- precedent:%s -->" % (self.text, self.id), "  " + SEP.join(meta)]

    def short(self):
        """One line for injected context."""
        bits = [self.text]
        if self.why:
            bits.append("why: " + self.why)
        if self.who or self.when:
            bits.append("agreed: %s %s" % (self.who, self.when))
        if self.ends:
            bits.append("ends: " + self.ends)
        return "[%s] %s" % (self.id, " · ".join(b.strip() for b in bits))


def today():
    return datetime.date.today().isoformat()


def new_id(text):
    return hashlib.sha1((text + datetime.datetime.now().isoformat()).encode()).hexdigest()[:4]


def foreign_id(text):
    return "f" + hashlib.sha1(text.strip().lower().encode()).hexdigest()[:4]


def project_root(cwd=None):
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    if env and os.path.isdir(env):
        return env
    cwd = cwd or os.getcwd()
    try:
        out = subprocess.run(["git", "-C", cwd, "rev-parse", "--show-toplevel"], capture_output=True, text=True, timeout=5)
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return cwd


def git_user(root):
    try:
        out = subprocess.run(["git", "-C", root, "config", "user.name"], capture_output=True, text=True, timeout=5)
        return out.stdout.strip() or "user"
    except (OSError, subprocess.SubprocessError):
        return "user"


def _slug(s):
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return (s[:40] or "rules").strip("-")


def _parse_meta(line):
    out = {}
    for part in line.strip().split(SEP.strip()):
        if ":" in part:
            k, v = part.split(":", 1)
            k = k.strip().lower()
            if k in META_KEYS:
                out[k] = v.strip()
    return out


def _frontmatter_paths(lines):
    if not lines or lines[0].strip() != "---":
        return [], 0
    paths, i = [], 1
    in_paths = False
    while i < len(lines) and lines[i].strip() != "---":
        ln = lines[i]
        if re.match(r"^paths\s*:", ln):
            in_paths = True
            rest = ln.split(":", 1)[1].strip()
            if rest.startswith("["):
                paths += [p.strip().strip("\"'") for p in rest.strip("[]").split(",") if p.strip()]
        elif in_paths and re.match(r"^\s*-\s*", ln):
            paths.append(re.sub(r"^\s*-\s*", "", ln).strip().strip("\"'"))
        else:
            in_paths = False
        i += 1
    return paths, i + 1


_INSTRUCTION = re.compile(
    r"^(?:please\s+)?(?:use|run|keep|put|add|write|call|prefer|avoid|never|always|don'?t|do|make|start|stop|"
    r"check|ask|test|format|name|import|export|commit|push|deploy|install|build|update|remove|leave|follow|read)\b|"
    r"\b(?:must|should|shall|never|always|don'?t|do not|only|instead|required?|need to|has to|have to)\b", re.I)


def _is_prose_rule(ln):
    """A plain text line that can carry an instruction: not a heading, table, quote, marker or code fence."""
    t = ln.strip()
    if not t or t[0] in "#|>`<" or t.startswith("---") or ln.startswith((" ", "\t")):
        return False
    # A description ("A tiny shop.") is not an instruction: it needs an imperative or a must/never-style word.
    return len(t.split()) >= 3 and bool(_INSTRUCTION.search(t))


def parse_file(root, rel):
    path = os.path.join(root, rel)
    try:
        with open(path) as f:
            lines = f.read().splitlines()
    except OSError:
        return []
    paths, body_start = _frontmatter_paths(lines)
    items, i, in_code = [], body_start, False
    # precedent's own files hold only its bullets; their header sentences are not rules
    ours = rel.replace("\\", "/").startswith((".claude/precedent/", ".claude/rules/precedent-"))
    while i < len(lines):
        ln = lines[i]
        if ln.strip().startswith("```"):
            in_code = not in_code
        m = BULLET_RX.match(ln) if not in_code else None
        if not m or len(m.group(1)) > 0:
            if not in_code and not ours and _is_prose_rule(ln):
                # a plain sentence the project wrote ("Run tests with `npm test`.") is an item too
                it = Item(text=ln.strip(), file=rel, start=i, end=i + 1, paths=paths, managed=False)
                it.id = foreign_id(it.text)
                it.applies = ",".join(paths) if paths else "everywhere"
                items.append(it)
            i += 1
            continue
        text = m.group(2)
        idm = ID_RX.search(text)
        it = Item(text=ID_RX.sub("", text).strip(), file=rel, start=i, paths=paths)
        j = i + 1
        if idm:
            it.id, it.managed = idm.group(1), True
            if j < len(lines) and lines[j].startswith("  ") and "why:" in lines[j]:
                for k, v in _parse_meta(lines[j]).items():
                    setattr(it, k, v)
                j += 1
        else:
            it.id, it.managed = foreign_id(it.text), False
            it.applies = ",".join(paths) if paths else "everywhere"
        if paths and it.kind() == "everywhere":
            it.applies = ",".join(paths)
        it.end = j
        items.append(it)
        i = j
    return items


class Store:
    def __init__(self, root=None):
        self.root = root or project_root()
        self.meta_path = os.path.join(self.root, ".claude", "precedent", "meta.json")
        self._meta = None

    # ---------- reading ----------
    def files(self):
        out = []
        if os.path.exists(os.path.join(self.root, "CLAUDE.md")):
            out.append("CLAUDE.md")
        for p in sorted(glob.glob(os.path.join(self.root, ".claude", "rules", "*.md"))):
            out.append(os.path.relpath(p, self.root))
        tr = os.path.join(".claude", "precedent", "task-rules.md")
        if os.path.exists(os.path.join(self.root, tr)):
            out.append(tr)
        return out

    def items(self, managed_only=False):
        out = []
        for rel in self.files():
            out += parse_file(self.root, rel)
        return [i for i in out if i.managed] if managed_only else out

    def get(self, item_id):
        for it in self.items():
            if it.id == item_id:
                return it
        return None

    # ---------- meta.json ----------
    def meta(self):
        if self._meta is None:
            try:
                with open(self.meta_path) as f:
                    self._meta = json.load(f)
            except (OSError, ValueError):
                self._meta = {}
            for k, d in (("items", {}), ("pending", []), ("retired", []), ("failures", []), ("sessions", {})):
                self._meta.setdefault(k, d)
        return self._meta

    def item_meta(self, item_id):
        return self.meta()["items"].setdefault(item_id, {"breaks": 0, "hits": 0})

    def save_meta(self):
        m = self.meta()
        text = json.dumps(m, indent=2, sort_keys=True)
        text, _ = redact.scrub(text, self.root)
        os.makedirs(os.path.dirname(self.meta_path), exist_ok=True)
        tmp = self.meta_path + ".tmp"
        with open(tmp, "w") as f:
            f.write(text + "\n")
        os.replace(tmp, self.meta_path)

    # ---------- writing ----------
    def _read_lines(self, rel):
        try:
            with open(os.path.join(self.root, rel)) as f:
                return f.read().splitlines()
        except OSError:
            return []

    def _write_lines(self, rel, lines):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        text = "\n".join(lines).rstrip() + "\n"
        text, _ = redact.scrub(text, self.root)
        with open(path, "w") as f:
            f.write(text)

    def _target_file(self, it):
        k = it.kind()
        if k == "task":
            return os.path.join(".claude", "precedent", "task-rules.md")
        if k == "paths":
            return os.path.join(".claude", "rules", "precedent-%s.md" % _slug(it.globs()[0]))
        return "CLAUDE.md"

    def _insert(self, it):
        rel = self._target_file(it)
        lines = self._read_lines(rel)
        k = it.kind()
        if k == "paths" and not lines:
            lines = ["---", "paths:"] + ['  - "%s"' % g for g in it.globs()] + ["---", "# Rules for %s (kept by precedent)" % ", ".join(it.globs()), ""]
        elif k == "task" and not lines:
            lines = ["# Task rules (kept by precedent)", "", "Brought up only when the task named in `applies: task:` comes up.", ""]
        if rel == "CLAUDE.md":
            if BLOCK_START not in lines:
                if lines and lines[-1].strip():
                    lines.append("")
                lines += [BLOCK_START, BLOCK_TITLE, "", BLOCK_END]
            end = lines.index(BLOCK_END)
            lines[end:end] = it.render()
        else:
            lines += it.render()
        it.file = rel
        self._write_lines(rel, lines)

    def _delete(self, it):
        lines = self._read_lines(it.file)
        if 0 <= it.start < it.end <= len(lines):
            del lines[it.start:it.end]
            self._write_lines(it.file, lines)
            if it.file.startswith(os.path.join(".claude", "rules", "precedent-")) and not parse_file(self.root, it.file):
                os.remove(os.path.join(self.root, it.file))

    def add(self, it, supersedes=None):
        """Add an item. If supersedes names an existing item (ours or the project's), it is
        replaced: same place when the scope allows, never kept next to its contradiction.
        Returns (item, removed_secret_count)."""
        removed = 0
        for k in ("text",) + META_KEYS:
            clean, n = redact.scrub(getattr(it, k), self.root)
            setattr(it, k, clean.replace("\n", " ").strip())
            removed += n
        it.when = it.when or today()
        if not it.who:  # nobody was named: say where the name comes from instead of passing it off as the speaker
            gu = git_user(self.root)
            it.who = "%s (git user)" % gu if gu and gu != "user" else "user"
        it.id = it.id or new_id(it.text)
        it.managed = True
        old = self.get(supersedes) if supersedes else None
        if old is not None:
            same_place = self._target_file(it) == old.file or (old.file == "CLAUDE.md" and it.kind() == "everywhere")
            if same_place:
                lines = self._read_lines(old.file)
                lines[old.start:old.end] = it.render()
                it.file = old.file
                self._write_lines(old.file, lines)
            else:
                self._delete(old)
                self._insert(it)
            self.retire_log(old, "superseded by %s" % it.id)
        else:
            self._insert(it)
        self.item_meta(it.id)
        self.save_meta()
        return it, removed

    def remove(self, item_id, reason):
        it = self.get(item_id)
        if it is None:
            return None
        self._delete(it)
        self.retire_log(it, reason)
        self.save_meta()
        return it

    def retire_log(self, it, reason):
        # Only a short, clearly marked trace: the full wording of a dead rule must not read as a live one.
        was = it.text if len(it.text) <= 80 else it.text[:79] + "…"
        self.meta()["retired"].append({"id": it.id, "was": "RETIRED, no longer applies: " + was,
                                       "reason": reason, "date": today(), "file": it.file})
        self.meta()["items"].pop(it.id, None)
