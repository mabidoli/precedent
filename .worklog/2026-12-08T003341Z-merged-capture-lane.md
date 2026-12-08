# Merged the capture lane, fixed a CLI bug it found

**Their words:** none since the last entry.

**What I did:**
- The capture helper agent reported:
  - it built decision and correction detection, failure fingerprints, lessons where one command failed and another worked, and a Stop gate that blocks at most once per candidate;
  - 3 of 3 end-to-end runs passed for a decision made in passing and 3 of 3 for a failure lesson;
  - it tried a native prompt hook at Stop and left it out, because it added no catches and costs a model call each turn;
  - it found a bug in my CLI: `nsit add` cleared pending candidates without saving that unless --match was given.
- I checked that the branch changed only its own two files and merged it with a merge commit. I fixed the CLI bug with one line that saves the cleared list. All 34 tests pass.

**Files changed:** solution/nsit/capture.py, tests/test_capture.py (merged), solution/nsit/cli.py, this entry

**Where it stands:** in progress. Two lanes are still running: scope and hygiene, enforce.
