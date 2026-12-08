# Renamed to precedent; e2e rerun and blind scenarios started

**Their words:** none since the last entry.

**What I did:**
- I renamed everything users see to precedent:
  - the plugin and marketplace names and descriptions;
  - the CLI (bin/precedent) and the hook launcher;
  - the skill (precedent:remember);
  - the kept-file markers, `<!-- precedent:<id> -->`;
  - the paths, .claude/rules/precedent-*.md and .claude/precedent/;
  - the README, with the install line for mabidoli/precedent.
  The internal Python package stays nsit.
- I ran the renamed plugin through rg --hidden --no-ignore, including join()-style path pieces. The unit tests caught one form the sweep missed: enforce compared the CLI name as a bare string, so it began denying its own CLI. I fixed it, and all 74 tests pass. Plugin validation passes.
- I started the full end-to-end suite on the renamed plugin in the background (11 scenarios, three tries each).
- I started a Sonnet helper agent as a blind grader. It reads only the original challenge spec from git history and must not read our code, tests or scenarios. It writes 12 scenarios with its own seed projects and pass criteria set before running, and runs each three times, in a folder outside the repo. Its results had not come back when I wrote this entry.

**Files changed:** solution/** (rename), .claude-plugin/marketplace.json, README.md, e2e/checks/long.py, e2e/scenarios.py, e2e/checks/_lib.py, e2e/runner.py, tests/*, this entry

**Where it stands:** in progress. Waiting on the e2e rerun, the blind scenarios and the history replay.
