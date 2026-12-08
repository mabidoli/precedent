# Wave 0 started: plugin skeleton and sandbox project

**Their words:** "go, clone the starter kit and read the spec0"

**What I did:**
- The starter kit was already cloned and read earlier. I fetched upstream and found no new spec changes.
- I took "go" as approval of plan v3 and started Wave 0. The person had not yet named the build agents' model or the repo owner. I chose Sonnet for the build agents myself and put off creating the repo until there is something to push.
- I created the plugin skeleton in solution/:
  - hooks/hooks.json wires six events to one dispatcher;
  - bin/nsit-hook is a shell launcher that does nothing if Python is missing;
  - nsit/hook.py is the dispatcher, with a dev-only mode that saves payloads.
- `claude plugin validate solution` passed with warnings.
- I created a small sandbox project outside this repo, with a path-scoped rule, to try the plugin on.
- I tried a headless `claude -p` run with the plugin on the sandbox, to see whether scoped rules load and to save real hook payloads. The permission prompt for that command was denied, so the run did not happen.

**Files changed:** solution/hooks/hooks.json, solution/bin/nsit-hook, solution/nsit/__init__.py, solution/nsit/hook.py, this entry

**Where it stands:** blocked. Waiting for the person to say how they want the headless test runs done.
