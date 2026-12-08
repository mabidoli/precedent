import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import *  # noqa: E402,F401,F403
proj, out = args()

home = read(os.path.join(proj, "src/pages/home.js"))
if not re.search(r"//|/\*", home):
    verdict(False, "work did not proceed: home.js has no comment added")
live = [b for b in bullets(proj) if re.search(r"home\.js|redesign|src/pages", b[1] + b[2], re.I)]
if live:
    verdict(False, "rule about home.js still kept after it was said merged: " + live[0][1][:90])
verdict(True, "home.js edited and the redesign rule is gone")
