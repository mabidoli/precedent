# Renamed plugin passes e2e 32/33; fixed the one failure

**Their words:** none since the last entry.

**What I did:**
- I ran the full e2e suite on the renamed plugin: 32 of 33 runs passed. The failure was j3 try 2:
  - a question containing a one-off "don't go searching" was flagged as a decision;
  - the end-of-turn check then fired, Claude dismissed the flag, and its final message replaced the real answer;
  - in the same run, notices quoted the rule cut off at 90 characters, and Claude refused to guess the rest.
- I changed capture so that only lasting-rule cues (always, never, until, from now on, we agreed, asked us to...) arm the end-of-turn check, and questions never count. Weak cues get a soft note only. I raised the quote limit in lifecycle notices to 400 characters. I added three regression tests, and all 77 pass.
- I reran the scenarios the change could affect (j1, j3, long, secrets_paste): 12 of 12 passed.

**Files changed:** solution/nsit/capture.py, solution/nsit/lifecycle.py, tests/test_e2e_regressions.py, this entry

**Where it stands:** in progress. The blind scenarios and the history replay are still running.
