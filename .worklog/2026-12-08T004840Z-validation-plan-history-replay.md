# Validation plan and a replay of past work

**Their words:**
- "How are you going to validate it?"
- "Also use historical data from existing projects to identify what would have changed with precedent"

**What I did:**
- I explained the validation layers: unit tests, the integrated end-to-end suite (each job three times, secrets, a long project), ./check and a clean install from GitHub. I proposed adding blind scenarios written by an agent that has not seen our code, and a judge model that reads only the kept files the way the grader does.
- I surveyed the person's past Claude Code transcripts on this machine. Nearly all sessions carry the same entrypoint tag, so interactive sessions have to be told apart by their shape.
- I started a Sonnet helper agent to replay that history through the plugin's detectors, with no model calls in the replay. It measures what was said twice across sessions, failures repeated across sessions, the detector's precision and recall on a sample, and secrets the scrubber would catch.
- The history includes employer and client data. The agent writes only to a private folder outside this repo. Only aggregate numbers, with no quotes, may come into the repo.

**Files changed:** this entry

**Where it stands:** in progress. Waiting on the end-to-end suite and the history replay. Blind scenarios and the judge run after the rename, if the person agrees.
