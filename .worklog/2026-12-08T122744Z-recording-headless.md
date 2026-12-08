**Their words:** Can you do the recording on another folder for now

**What I did:**
- Checked which folders Claude Code already trusts. Only the person's real projects are trusted, and any new folder would raise the same trust prompt. So instead of the interactive interface, I record real headless sessions (`claude -p`), which have no folder-trust prompt.
- Wrote a small viewer that prints each session live as it streams: the prompt, tool calls, `precedent` commands, blocks and the answer. A runner script plays all six sessions with a title card for each job and shows CLAUDE.md and `precedent list` between them.
- Session 1 ran for real as a test, and the plugin kept a rule. At session start it also fixed a stale test command, which left the failure-learning segment nothing to fail on. I changed the demo project so its tests need SHOP_ENV=test.
- Started recording take 1 with vhs.
- All the demo files live outside this repo, in their own folder.

**Files changed:** none in this repo

**Where it stands:** Not finished. Take 1 is recording.
