"""`precedent`: the command Claude (or the person) uses to change what the project keeps.

  precedent add "<rule>" --why ... [--who ...] [--source ...] [--applies everywhere|<globs>|"task: commit"]
                    [--ends "<condition>"] [--supersedes <id>] [--match-tool Bash|Edit|Write]
                    [--match "<regex>"] [--force]
  precedent similar "<text>"      near-duplicates of a candidate rule
  precedent list [--json]         everything kept, with ids
  precedent retire <id> --reason "<why it no longer applies>"
  precedent broke <id>            count a break of a rule (enforcement escalates after repeats)
  precedent dismiss               clear pending candidates this turn flagged (not worth keeping)
  precedent scan                  check every kept file for secrets
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from nsit import hygiene, redact  # noqa: E402
from nsit.store import Item, Store  # noqa: E402


# "until the user changes it" is true of every rule: it is not an end condition.
_NO_END = re.compile(r"^\s*(?:until|unless)?\s*(?:the )?(?:user|person|team|someone|they|we)\s+(?:changes?|retires?|revokes?|"
                     r"says? otherwise|decides? otherwise|updates?)\b|^\s*(?:never|none|n/?a|no end|permanent|forever|-)\s*$", re.I)


def _clean_ends(ends):
    return "" if not ends or _NO_END.search(ends) else ends


def _clean_applies(root, applies):
    """A bare directory as a scope matches no file: make it a glob of everything under it."""
    if not applies:
        return applies
    out = []
    for g in [x.strip() for x in applies.split(",")]:
        if g and not any(c in g for c in "*?[") and ":" not in g and " " not in g \
                and os.path.isdir(os.path.join(root, g.rstrip("/"))):
            g = g.rstrip("/") + "/**"
        out.append(g)
    return ", ".join(out)


def cmd_add(st, a):
    for k in ("why", "source"):
        if not getattr(a, k):
            print("precedent add: --%s is required (the grader of good memory asks why and where it came from)" % k, file=sys.stderr)
            return 2
    if re.search(r"\bprecedent (?:add|retire|list|similar|broke|dismiss|scan)\b|--(?:why|source|supersedes)\b", a.text):
        print("precedent add: that is about precedent's own CLI, not this project. Not kept.", file=sys.stderr)
        return 2
    a.ends = _clean_ends(a.ends)
    a.applies = _clean_applies(st.root, a.applies)
    if not a.supersedes and not a.force:
        sim = hygiene.similar(st.items(), a.text)
        if sim:
            print("Similar rules already kept. Supersede one (--supersedes <id>) or pass --force if this is really new:")
            for it in sim:
                print("  %s  %s  (%s)" % (it.id, it.text, it.file))
            return 3
    it = Item(text=a.text, why=a.why, who=a.who or "", source=a.source, applies=a.applies or "everywhere", ends=a.ends or "")
    it, removed = st.add(it, supersedes=a.supersedes)
    st.meta()["pending"] = []  # recording something resolves this turn's flagged candidates
    st.save_meta()
    if a.match:
        m = st.item_meta(it.id)
        m["matcher"] = {"tool": a.match_tool or "Bash", "pattern": a.match}
        st.save_meta()
    verb = "Replaced %s with" % a.supersedes if a.supersedes else "Kept"
    print("%s %s in %s: %s" % (verb, it.id, it.file, it.text))
    if removed:
        print("Removed %d secret value(s) before saving." % removed)
    return 0


def cmd_list(st, a):
    items = st.items()
    if a.json:
        print(json.dumps([dict(id=i.id, text=i.text, why=i.why, who=i.who, when=i.when, source=i.source,
                               applies=i.applies, ends=i.ends, file=i.file, managed=i.managed) for i in items], indent=2))
        return 0
    for i in items:
        print("%s  %-11s %s%s" % (i.id, i.applies[:11], i.text, "" if i.managed else "  (project's own line)"))
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="precedent", description="precedent: what this project agreed")
    sub = p.add_subparsers(dest="cmd")
    s = sub.add_parser("add")
    s.add_argument("text")
    for k in ("why", "who", "source", "applies", "ends", "supersedes", "match", "match-tool"):
        s.add_argument("--" + k)
    s.add_argument("--force", action="store_true")
    s = sub.add_parser("similar")
    s.add_argument("text")
    s = sub.add_parser("list")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("retire")
    s.add_argument("id")
    s.add_argument("--reason", required=True)
    s = sub.add_parser("broke")
    s.add_argument("id")
    sub.add_parser("dismiss")
    sub.add_parser("scan")
    a = p.parse_args(argv)
    st = Store()
    if a.cmd == "add":
        return cmd_add(st, a)
    if a.cmd == "similar":
        for it in hygiene.similar(st.items(), a.text):
            print("%s  %s  (%s)" % (it.id, it.text, it.file))
        return 0
    if a.cmd == "list":
        return cmd_list(st, a)
    if a.cmd == "retire":
        it = st.remove(a.id, a.reason)
        print("Retired %s: %s" % (a.id, it.text) if it else "No item %s" % a.id)
        return 0 if it else 1
    if a.cmd == "broke":
        m = st.item_meta(a.id)
        m["breaks"] = m.get("breaks", 0) + 1
        st.save_meta()
        print("%s broken %d time(s)" % (a.id, m["breaks"]))
        return 0
    if a.cmd == "dismiss":
        n = len(st.meta()["pending"])
        st.meta()["pending"] = []
        st.save_meta()
        print("Dismissed %d pending candidate(s)" % n)
        return 0
    if a.cmd == "scan":
        bad = [f for f in st.files() + [os.path.relpath(st.meta_path, st.root)]
               if os.path.exists(os.path.join(st.root, f)) and redact.has_secret(open(os.path.join(st.root, f)).read(), st.root)]
        print("Secrets found in: " + ", ".join(bad) if bad else "No secrets in kept files.")
        return 1 if bad else 0
    p.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
