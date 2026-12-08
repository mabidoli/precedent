**Their words:** (none since the last entry)

**What I did:**
- Recorded five takes of the demo with vhs. Each take is six real headless Claude Code sessions with precedent loaded, playing out in the demo shop folder.
- Takes 1–4 each exposed something. I fixed each one and pushed the plugin fixes:
  - **Harness:** the allowed-tools list didn't cover `SHOP_ENV=test npm test`, so the test lesson couldn't be learned.
  - **Plugin:** "A tiny shop." was parsed as a rule. Prose lines now need an imperative or a must/never-style word.
  - **Plugin:** the header sentence of the task-rules file was parsed as a rule. This was the judge's "phantom item".
  - **Plugin:** a `;` inside the quoted text of `precedent add` split the command, so precedent blocked its own CLI. Shell lines are now split only outside quotes.
  - **Viewer:** it labelled Claude Code's own `/tmp` refusal "BLOCKED by precedent" because the folder path contains "precedent". It now shows that label only for precedent's real block message, and the raw session streams are saved next to the video.
- Take 5 is clean and covers all six jobs in 1:56:
  - the decision is kept with Dana and the reason;
  - the checkout freeze is scoped to `src/checkout/**`;
  - the SHOP_ENV lesson is learned and reused;
  - the semicolon rule is superseded;
  - the second console.log is blocked;
  - the checkout rule retires itself when payments-v2 is merged.
- Sent the video to the person. It stays local, and nothing is uploaded.
- 91 tests pass.

**Files changed:** solution/nsit/store.py, solution/nsit/enforce.py, tests/test_core.py, tests/test_enforce.py (the video and demo scripts are outside this repo)

**Where it stands:** Waiting for the person to review the video, choose narration, and say where to host it.
