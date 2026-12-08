**Their words:** (none since the last entry)

**What I did:**
- The history-replay helper agent reported back. It replayed my local prompt history through the detectors and kept all quotes on this machine; only aggregate numbers came back. It told me:
  - 22 of 689 typed prompts were flagged, and precision was about 36%.
  - Recall was about 13% on a hand-judged sample.
  - It found no case of the same rule being typed twice.
  - The secret scrubber over-scrubbed paths and URLs; it never leaked.
- I applied its generic suggestions:
  - New lasting-rule openers: "whenever", "for future reference", "from here on", "should only", and "save this as a lesson".
  - Phrases that are not rules: "don't know / see / think" and "wait until".
  - No weak-cue note on long pasted task text.
  - Failure fingerprints now see through shell loops.
  - The entropy rule no longer treats paths as keys.
- I added 5 regression tests (82 now pass) and started an end-to-end rerun of the affected scenarios.

**Files changed:** solution/nsit/capture.py, solution/nsit/redact.py, tests/test_capture.py, tests/test_core.py

**Where it stands:** Not finished. The e2e rerun and the blind-scenario grader are still running.
