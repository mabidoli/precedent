# Plan v2 after the validation review

**Their words:** none since the last entry (this reply was triggered by the helper agent finishing).

**What I did:**
- The helper agent (Fable model) reviewed docs/PLAN.md against the Claude Code docs and the spec. It reported two blockers: failed commands arrive on PostToolUseFailure, not PostToolUse; and the plan managed only its own rules, not the project's existing CLAUDE.md. It also reported nine major and two minor findings.
- I accepted most of them and rewrote docs/PLAN.md as v2. Markdown is now the single source of truth. Wave 0 is larger: one hook dispatcher, a working store, and an end-to-end test of job 1 before any parallel work. The parallel lanes are capture, lifecycle, scoping plus hygiene, and enforcement.
- I kept Python but added a shell fallback that does nothing when Python is missing, rather than switching language.

**Files changed:** docs/PLAN.md, this entry

**Where it stands:** waiting for the person to approve plan v2 and answer two questions: who owns the public repo, and which model the build agents use.
