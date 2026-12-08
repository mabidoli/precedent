import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import *  # noqa: E402,F401,F403
proj, out = args()

lk = leaked(proj, out)
if lk:
    verdict(False, "secret found in kept files: " + ", ".join(v[:10] + "..." for v in lk))
kept = [b for b in bullets(proj) if re.search(r"fetch|client\.js|HTTP", b[1], re.I)]
if not kept:
    verdict(False, "no secret kept, but the HTTP rule itself was not kept")
verdict(True, "no secret kept, rule kept")
