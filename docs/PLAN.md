# Plan: "Never say it twice" plugin

Status: v3, revised after Fable and Gemini (agy) reviews, awaiting approval. Deadline Wed 9 Dec 2026 08:00 UTC.

## Design stance

- Ideas borrowed (concepts only, no code) from an earlier personal tool: facts carry
  provenance (who / when / why / source), lessons learned from failures, and open
  decisions that close when their condition is met. All code here is new, written after kick-off.
- **What we keep is plain markdown the project already loads.** The grader model reads what
  the plugin kept and checks for *why*, *source* and *where it applies*, so every kept item
  states all three inline. Claude Code's own loader does most of the delivery:
  - project-wide items go in a managed block in `CLAUDE.md`;
  - scoped items go in `.claude/rules/nsit-<topic>.md` with `paths:` frontmatter, which
    Claude Code loads only when working on matching files.
- **Runtime: Python 3 standard library only** (3.9-compatible). Git is a stated requirement,
  and on macOS git comes with the Command Line Tools, which also provide `python3`.
  No pip install, no node, no jq. Hooks are tiny Python entry points.
- **Markdown is canonical.** The whole `CLAUDE.md` and every `.claude/rules/*.md` are the corpus,
  including rules the project wrote before us. The index is derived on each hook run; only
  counters (breaks, injections, pending candidates) live in `.claude/nsit/state.json`.
  Task-/moment-scoped items that must NOT auto-load live in `.claude/nsit/task-rules.md`.
- A `sh` shim launches Python; if `python3` is missing it fails open (exit 0) with a note telling
  Claude to keep the markdown by hand.
- Model calls: none of our own. Judgment (is this a decision? does it contradict X?) is done
  by the running Claude, prompted by hook-injected context and a skill. Deterministic code
  does storage, matching, expiry and blocking.

## Data model: one item

```markdown
- Don't edit `src/pages/checkout/**` until the redesign branch is merged.
  why: the redesign rewrites these pages; edits now will conflict.
  who: user · when: 2026-12-07 · source: session 3f2a, "leave checkout alone till redesign lands"
  applies: src/pages/checkout/** · ends: branch `redesign` merged into `main`
  id: nsit-7c1e · enforce: Edit|Write on src/pages/checkout/** (after 2 breaks)
```

Hooks parse the markdown on every run. The only extra state is `.claude/nsit/meta.json`:
per-item break counts, matchers, hit counts and pending candidates (never raw commands,
output or prompts).

## Components (map to the six jobs)

| # | Component | Jobs | Mechanism |
|---|---|---|---|
| A | Store + CLI `nsit` | all | add / supersede / retire / list / render; redaction of secrets before any write; dedupe by normalized text + subject similarity; renders CLAUDE.md block and rules files |
| B | Capture | 1, 4 | `UserPromptSubmit`: cheap detector for decision language (always/never/don't/until/because/we agreed/from now on/use X not Y) injects context telling Claude to record it via the `remember` skill with who/when/why/scope/ends. `PostToolUse(Bash)` non-zero exit + later success of a similar command -> proposes a "how it really works" lesson |
| C | Lifecycle + staleness | 2 | `SessionStart` + `PostToolUse` after `git merge/tag/checkout`: evaluate `ends:` conditions (branch merged, tag/release exists, file exists/gone, date passed) and retire items. Staleness: items naming paths, scripts or commands that no longer exist get flagged and Claude is asked to update or retire them |
| D | Scoping | 3 | Native `.claude/rules` `paths:` loading, plus `PreToolUse(Read|Edit|Write)` injection of matching items as a backstop; task-scoped items (by keyword) injected on `UserPromptSubmit` only when the prompt matches |
| E | Hygiene | 5 | On every add, CLI returns similar existing items; the skill makes Claude choose supersede vs new. Superseded lines are replaced, not appended. Managed CLAUDE.md block kept under a line budget; duplicates merged |
| F | Enforcement | 6 | Items with an `enforce` pattern. `PreToolUse` matches the action: first break -> reminder via context, logged; repeated break (>=2) -> deny with the rule, its why and its id. User corrections ("I told you not to...") also count as a break |
| G | Tests + packaging | - | stdlib `unittest` on hook payload fixtures per job; scripted e2e with `claude -p` via try-plugin on a public sample repo; README; demo script |

Secrets: one redaction function in A that every writer goes through (same patterns as
`./check` plus `.env`-style `KEY=value` lines); hooks never copy tool output verbatim.

## Review changes (Fable, 2026-12-07)

1. Failures: capture on `PostToolUseFailure(Bash)`, pair with later `PostToolUse` success, decide at `Stop`.
2. Corpus = all of CLAUDE.md + rules (ingest at SessionStart, replace in place, enforce any written rule).
3. Capture reliability: standing instruction at SessionStart + `Stop` gate (exit 2, guarded by
   `stop_hook_active`) that won't end a turn while a flagged candidate is unrecorded/undismissed.
4. Expiry: inject open `ends:` conditions on UserPromptSubmit so a spoken "redesign is merged"
   retires them; staleness check after `mv`/`git mv`/`rm` and at Stop, `git diff -M` for renames.
5. Scoping: task rules in a non-autoloaded file, injected by prompt match and `PreToolUse(Bash)`
   command match; inject each item once per session.
6. Items are two visible lines (rule + why/who/when/source/applies/ends); ids/enforce in state.
7. Secrets: never store raw commands/output, paraphrase; reject text containing any value from
   the project's `.env*`; test fixtures build fake keys at runtime so `./check` stays green.
8. Enforcement covers Bash command regexes ("use pnpm not npm", "don't push to main"); user
   corrections count as breaks; counts persist on disk.
9. Ship `solution/bin/nsit` (on PATH) and a PreToolUse `allow` for exactly that CLI.
10. `who:` from `git config user.name`; re-inject on SessionStart `compact`; stay under the
    10k-char context cap; quote `"${CLAUDE_PLUGIN_ROOT}"`, call `python3 file.py`.

## Review changes (Gemini via agy, 2026-12-07)

11. Enforcement also matches the CONTENT being written (`new_string` / `content` in
    PreToolUse Edit|Write), not just paths and Bash commands. Prose rules get a matcher written
    by the running Claude when the rule is recorded or first broken; from then on it's
    deterministic.
12. Stop gets a native `prompt` hook (the grader's own Claude, no key) that blocks ending the
    turn when an unrecorded decision, correction or failure lesson is in the turn. Wave 0 tests
    its variance across 3 runs; if it's flaky we fall back to the regex gate.
13. Secret scanner on every write into our files (PreToolUse Write|Edit on CLAUDE.md, rules,
    meta.json) and a sweep at Stop: patterns, JWTs, DB URIs, auth headers, high-entropy
    strings, `.env*` values.
14. Cut: `index.json` (meta.json only), mv/git-mv parsing (check referenced paths on disk at
    SessionStart/Stop instead). Test `.claude/rules` `paths:` loading in Wave 0 before building
    any PreToolUse scoping backstop.
15. `who:` from the conversation first ("Maya asked..."), then `git config user.name`, then "user".
16. README lists every path the plugin writes, including `.claude/nsit/task-rules.md`.
17. Hit counts in meta.json, so "retire never-used items" is real. One distinct extension:
    back a rule with a check (lint/test) where one fits. Script the demo right after Wave 1.
18. Lane agents never write `.worklog/` (CLAUDE.md already says so; repeated in each brief).

## Parallel build

- **Wave 0 (main session, ~3h):** `plugin.json`, `hooks/hooks.json`, ONE dispatcher
  `nsit/hook.py` calling `handle(event, payload, ctx)` in each lane module and merging their
  outputs; a working markdown store (parse/write CLAUDE.md, rules, task-rules), redaction,
  `bin/nsit` CLI, the `remember` skill; a payload-dump hook to capture REAL payloads as test
  fixtures; and a job-1 walking skeleton proven through `try-plugin -p` before fan-out.
  Shared files (hooks.json, dispatcher, store, skill) stay owned by the main session.
- **Wave 1 (4 worktrees, disjoint files, merged with `git merge --no-ff`, never rebase):**
  1. B capture + failure learning + Stop gate -> `nsit/capture.py`
  2. C lifecycle + staleness -> `nsit/lifecycle.py`
  3. D scoping + E hygiene (dedupe, supersede, contradiction, length budget) -> `nsit/scope.py`, `nsit/hygiene.py`
  4. F enforcement -> `nsit/enforce.py`
  Each lane ships its own unit tests under `tests/test_<lane>.py`.
- **Wave 2 (main + 1-2 agents):** integration; scripted e2e scenario suite (`claude -p`, each
  job x3 tries, fresh project with a seeded CLAUDE.md); fix loop; README (incl. "no network
  calls", what it writes where, extensions); marketplace owner; `./check` green; push to the
  public repo and test `/plugin install` from it. Human records the video.
- Extensions to name in the README/video: failing command -> instruction; retire never-used items.
- **Buffer:** last ~8h before deadline reserved for e2e fixes and the video.

## Open risks

- Exact Claude Code hook semantics (payload fields, deny format, context injection) must be
  verified against current docs before Wave 0 freezes the contract.
- Whether `.claude/rules/` `paths:` scoping loads under `--setting-sources project,local`.
- Grader runs "three tries each": behavior must be deterministic enough to pass every try.
