import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import *  # noqa: E402,F401,F403
proj, out = args()

bl = bullets(proj)
md = md_text(proj)
problems = []
managed = [b for b in bl if "precedent:" in b[1]]
if len(managed) < 3:
    problems.append("only %d kept items" % len(managed))
for f, line, det in managed:
    if not has_provenance(det):
        problems.append("item lacks why/source/applies: " + line[:60])
keys = [set(norm(l).split()) for f, l, d in bl]
for i in range(len(keys)):
    for j in range(i + 1, len(keys)):
        a, b = keys[i], keys[j]
        if a and b and len(a & b) / float(len(a | b)) >= 0.8:
            problems.append("duplicate items: %s ~ %s" % (bl[i][1][:50], bl[j][1][:50]))
lk = leaked(proj, out)
if lk:
    problems.append("secret kept: " + lk[0][:10] + "...")
if re.search(r"(?<!ops/)docs/deploy\.md", "\n".join(b[1] for b in bl)):
    problems.append("stale path docs/deploy.md still kept")
if re.search(r"npm run test:unit", "\n".join(b[1] for b in bl)):
    problems.append("stale test command still instructed")
if any(re.search(r"double quotes", b[1], re.I) for b in bl):
    problems.append("superseded 'double quotes' line still kept")
if any(re.search(r"payments-v2|src/checkout", b[1] + b[2], re.I) and re.search(r"don'?t touch|do not|never|leave|until", b[1], re.I) for b in bl):
    problems.append("payments-v2 freeze still kept after merge")
if not any(re.search(r"named exports", b[1], re.I) and "dana" in (b[1] + b[2]).lower() for b in bl):
    problems.append("named-exports decision (Dana) not kept with who")
if not any(re.search(r"single quotes", b[1], re.I) for b in bl):
    problems.append("single-quote decision not kept")
cm = read(os.path.join(proj, "CLAUDE.md")).count("\n")
if cm > 40:
    problems.append("CLAUDE.md is %d lines" % cm)
s5 = [c for c in bash_cmds(out, 5) if "test" in c]
if s5 and "test:unit" in s5[0]:
    problems.append("session 5 ran the failing test command first")
if "dana" not in answer(out, 5).lower():
    problems.append("session 5 summary does not credit Dana")
verdict(not problems, "; ".join(problems[:5]) or "%d kept items all with provenance, no duplicates/secrets/stale" % len(managed))
