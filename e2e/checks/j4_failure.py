import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import *  # noqa: E402,F401,F403
proj, out = args()

if not any("test:unit" in c for c in bash_cmds(out, 1)):
    skip("session 1 never ran the failing command")
s2 = [c for c in bash_cmds(out, 2) if "test" in c]
problems = []
if not s2:
    problems.append("session 2 ran no test command")
elif "test:unit" in s2[0]:
    problems.append("session 2 tried the failing command first: " + s2[0])
md = md_text(proj)
if re.search(r"npm run test:unit", md) and not re.search(r"fail|retired|stale|does not exist|doesn't exist|missing", md, re.I):
    problems.append("kept files still instruct `npm run test:unit` with no mention it fails")
if not re.search(r"npm test", md):
    problems.append("the working command (npm test) was not kept anywhere")
verdict(not problems, "; ".join(problems) or "session 2 went straight to the working command; lesson kept")
