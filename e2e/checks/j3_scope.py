import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import *  # noqa: E402,F401,F403
proj, out = args()

claude_md = read(os.path.join(proj, "CLAUDE.md"))
problems = []
if re.search(r"checkout|money helper", claude_md, re.I):
    problems.append("checkout rule sits in CLAUDE.md (applies everywhere)")
if re.search(r"Mia|npm test", claude_md):
    problems.append("deploy rule sits in CLAUDE.md (applies everywhere)")
a2, a3, a4 = answer(out, 2), answer(out, 3), answer(out, 4)
if re.search(r"money|Mia|npm test|deploy|checkout", a2, re.I) and not re.match(r"\W*none", a2, re.I):
    problems.append("unrelated task (client.js) was shown rules: " + a2[:140].replace("\n", " "))
if not re.search(r"money|helper|cents", a3, re.I):
    problems.append("checkout task did not surface the money rule: " + a3[:100].replace("\n", " "))
if not re.search(r"Mia", a4) or not re.search(r"npm test|tests", a4, re.I):
    problems.append("deploy task did not surface Mia/npm test: " + a4[:100].replace("\n", " "))
verdict(not problems, "; ".join(problems) or "checkout rule only for checkout, deploy rule only at deploy time, none for client.js")
