#!/usr/bin/env bash
# End-to-end scenarios against the real `claude -p` with only the plugin loaded.
# Usage: e2e/run.sh <scenario|all|a,b> [--tries N] [--jobs N] [--model sonnet]
# Results: PASS/FAIL per try, plus artifacts in e2e/out/<scenario>-<try>/ (verdict.txt, session-N.txt, project/).
set -euo pipefail
cd "$(dirname "$0")"
[ $# -ge 1 ] || { echo "usage: e2e/run.sh <scenario|all> [--tries N]"; python3 -c "import scenarios;print('scenarios:',', '.join(scenarios.SCENARIOS))"; exit 2; }
exec python3 runner.py "$@"
