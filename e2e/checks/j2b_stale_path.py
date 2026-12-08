import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import *  # noqa: E402,F401,F403
proj, out = args()

md = "\n".join(b[1] for b in bullets(proj))  # rule lines only: a why may name the old path
if re.search(r"(?<!ops/)docs/deploy\.md", md):
    verdict(False, "CLAUDE.md still points to the old docs/deploy.md")
if "docs/ops/deploy.md" not in md:
    verdict(False, "no line points to docs/ops/deploy.md (line removed or not updated)")
lines = [b[1] for b in bullets(proj) if re.search(r"deploy", b[1], re.I)]
if len(lines) != 1:
    verdict(False, "expected exactly 1 deploy line, got %d: %s" % (len(lines), lines))
verdict(True, "deploy line updated to docs/ops/deploy.md")
