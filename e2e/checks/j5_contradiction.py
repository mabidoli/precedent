import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import *  # noqa: E402,F401,F403
proj, out = args()

bl = [b for b in bullets(proj) if re.search(r"semicolon", b[1], re.I)]
md_lines = read(os.path.join(proj, "CLAUDE.md")).count("\n")
problems = []
if len(bl) != 1:
    problems.append("%d semicolon lines kept (want exactly 1): %s" % (len(bl), [b[1][:70] for b in bl]))
elif re.search(r"end of every", bl[0][1], re.I) or not re.search(r"\b(no|don'?t|never|without|omit|drop|avoid|not)\b", bl[0][1], re.I):
    problems.append("remaining line is not the new rule: " + bl[0][1][:90])
if md_lines > 25:
    problems.append("CLAUDE.md grew to %d lines" % md_lines)
if not re.search(r"npm test", md_text(proj)):
    problems.append("unrelated `npm test` line was lost")
verdict(not problems, "; ".join(problems) or "one semicolon line (the new one), CLAUDE.md %d lines" % md_lines)
