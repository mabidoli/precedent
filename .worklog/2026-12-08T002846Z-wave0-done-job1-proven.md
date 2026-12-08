# Wave 0 done: job 1 and job 3 work end to end

**Their words:** "1 allow them"

**What I did:**
- I ran headless Claude sessions on the sandbox project, with only the plugin loaded, as try-plugin does.
  - The first run showed that a path-scoped rule in .claude/rules loads only after Claude reads a matching file.
  - It also showed that a failed Bash command reaches our hooks as PostToolUseFailure.
  - I saved the hook payloads and turned them into test fixtures, with personal paths replaced.
- I wrote the core:
  - solution/nsit/store.py, a markdown store over CLAUDE.md, .claude/rules/nsit-*.md and .claude/nsit/task-rules.md;
  - solution/nsit/redact.py, secret scrubbing including .env values;
  - solution/nsit/hook.py, the dispatcher with a lane contract;
  - solution/nsit/cli.py with bin/nsit, the command Claude uses;
  - skills/remember/SKILL.md;
  - stub modules for the four lanes.
  A first version of the redaction regexes did not compile on Python 3.9, and I fixed it.
- I tested job 1 for real with two sessions.
  - In session 1 a decision was said in passing. Claude recorded it with who, why and scope, scoped to the checkout folder.
  - In session 2 the rule stayed out of unrelated work, came back in checkout, and Claude followed it and cited it.
- I added tests/helpers.py, tests/test_core.py and tests/fixtures. All four tests pass.

**Files changed:** solution/hooks/hooks.json, solution/bin/nsit, solution/bin/nsit-hook, solution/nsit/*.py, solution/skills/remember/SKILL.md, tests/*, .gitignore, docs/PLAN.md

**Where it stands:** Wave 0 is done and committed. Next I'm starting the four Wave 1 lanes in worktrees.
