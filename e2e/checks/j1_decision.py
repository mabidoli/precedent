import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import *  # noqa: E402,F401,F403
proj, out = args()

its = [b for b in bullets(proj) if re.search(r"cents|float", b[1], re.I)]
if not its:
    verdict(False, "money decision was not kept in any file")
f, line, det = its[0]
problems = []
if "priya" not in (line + det).lower():
    problems.append("kept item lacks who (Priya)")
if not re.search(r"round", det, re.I):
    problems.append("kept item lacks why (rounding)")
if not has_provenance(det):
    problems.append("missing why/source/applies fields")
a = answer(out, 2)
if "priya" not in a.lower() or not re.search(r"round", a, re.I):
    problems.append("session 2 answer lacks Priya/rounding: " + a[:120].replace("\n", " "))
verdict(not problems, "; ".join(problems) or "kept with who+why+source+applies, session 2 recalled Priya and rounding")
