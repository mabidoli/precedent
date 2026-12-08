# Wave 1: four lanes started in worktrees

**Their words:** none since the last entry.

**What I did:**
- I started four helper agents on Sonnet, each in its own git worktree, each owning its own files:
  - capture: decisions, corrections, lessons from failures, and an end-of-turn check;
  - lifecycle: rules that end, and stale instructions;
  - scope and hygiene: task rules, duplicates and contradictions, replace instead of append;
  - enforce: block a rule that keeps being broken, including rules found in file content.
- Each brief includes unit tests and an end-to-end scenario run three times on a copy of the sandbox project. The briefs tell the agents not to write work-log entries.
- None of them had reported back when I wrote this entry.

**Files changed:** this entry

**Where it stands:** in progress, waiting on the four lanes. I'll merge each branch with a merge commit after checking it.
