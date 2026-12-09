# precedent: never say it twice

A Claude Code plugin that gives Claude a project memory. It keeps what was agreed while you work, along with who said it, why, where it applies and when it ends. It ends rules once their condition is met and notices when an instruction has gone stale. It brings a rule up only where it belongs, and learns from commands that failed. It replaces outdated lines instead of piling up contradictions. A rule that keeps getting broken stops being a reminder and becomes a block.

Everything it keeps is plain markdown that Claude Code already loads, so you can read it, edit it and commit it.

## Install

```bash
/plugin marketplace add mabidoli/precedent
/plugin install precedent@precedent
```

Or try it without installing, from a checkout of this repo:

```bash
./try-plugin ~/some-project
```

It needs `python3` (standard library only, 3.9 or later) and `git`. On macOS both come with the Command Line Tools, which git needs anyway. If `python3` is missing, the hooks do nothing and your session carries on normally.

## What it does: the six jobs

| Job | How |
|---|---|
| **Remember what was agreed, and why** | When you state a decision, a preference or a correction, even in passing ("Maya asked us to hold off on webhooks until Q1"), a hook flags it. Claude records it with the `precedent` command: the rule, why, who said it, when, the source, where it applies and when it ends. A check at the end of the turn won't let Claude finish while something flagged is neither recorded nor dismissed, and it blocks at most once per item. |
| **Know when a rule stops applying** | `ends:` conditions are checked against git and the files: a branch merged, a tag or version released, a date passed, a file created or removed. When a condition is met, the rule is retired. If you just *say* it ("the redesign got merged"), Claude is shown the rule and its condition so it can retire it. Instructions that name paths, npm scripts or make targets that no longer exist are flagged, together with where git says the file moved. |
| **Apply a rule only where it belongs** | Rules for a folder go in `.claude/rules/precedent-*.md` with `paths:` frontmatter, so Claude Code loads them only when Claude works on matching files. Rules for a task or moment ("before committing", "when deploying") come up only when your message or Claude's command is that task, once per session. Only project-wide rules go in `CLAUDE.md`. |
| **Learn from what went wrong** | When a command fails, the plugin keeps a fingerprint: the program, the subcommand and a scrubbed one-line error, never the output. If a different command for the same thing then works, Claude is asked to record the lesson, for example "run `npm run test:unit`, not `npm test`", with a matcher so it can be enforced. |
| **Keep the instructions clean** | Adding a rule shows similar and contradicting rules first, both the plugin's and the project's own lines. Claude then supersedes the old one in place instead of appending. Direct edits to `CLAUDE.md` that add a contradicting or duplicate line are refused, with the `precedent` command to use instead. At session start, duplicates, contradictions, over-long files and rules that are never used are reported. |
| **Stop a rule being broken again** | Rules get matchers. Some are explicit (a regex on a command, or on the code being written). Others come from the rule's wording, deterministically: "use X, not Y", "never run Y", "never push to main", "don't touch `path`". The first break gets a reminder with the rule and its reason. From then on the action is denied, and the denial says what to do instead. Your corrections ("you used npm again") count as breaks. |

### Extensions

- **A command that keeps failing becomes an instruction**, not only what the person types. The "A failed, B worked" lesson is kept with a matcher.
- **Instructions that never matter can be retired.** Every rule has a hit count, and rules for a path or task that have gone unused for 5+ sessions are suggested for retirement.
- **Back an instruction with a check.** After a rule has been blocked twice, the denial suggests turning it into a lint rule, a test or a pre-commit hook.

## What it writes, and where

All inside the project you use it in. Nothing is written anywhere else.

| Path | What |
|---|---|
| `CLAUDE.md` | Project-wide rules, in a block marked `<!-- precedent:start -->` … `<!-- precedent:end -->`. Lines the project wrote itself are replaced in place when a new rule supersedes them. |
| `.claude/rules/precedent-<folder>.md` | Rules for certain paths, with `paths:` frontmatter. |
| `.claude/precedent/task-rules.md` | Rules for a task or moment. Not auto-loaded; the plugin brings them up. |
| `.claude/precedent/meta.json` | Counters and state: breaks, hits, matchers, pending flags, failure fingerprints, and a log of retired rules. It never holds raw prompts, commands or output. |

A kept rule is two lines:

```markdown
- Checkout prices are integer cents; never use floating-point money values. <!-- precedent:dc70 -->
  why: float rounding gave customers wrong totals last quarter · who: Ana · when: 2026-12-07 · source: chat, agreed on a call · applies: src/checkout/**
```

**Secrets are never kept.** Every write goes through one scrubber. It removes values found in the project's `.env*` files, API keys and tokens, JWTs, passwords in URLs, auth headers, `password=`-style values, and long random-looking strings. `precedent scan` checks every kept file.

## The `precedent` command

Claude uses it, and you can too. It's on Claude's PATH while the plugin is on, and the plugin auto-allows plain `precedent` calls.

```
precedent add "<rule>" --why ... --source ... [--who ...] [--applies everywhere|<globs>|"task: commit"]
                  [--ends "<condition>"] [--supersedes <id>] [--match-tool Bash|Edit --match "<regex>"]
precedent list | precedent similar "<text>" | precedent retire <id> --reason ... | precedent broke <id> | precedent dismiss | precedent scan
```

## Network and model calls

**None.** The plugin makes no network calls and no model calls of its own. The hooks are local Python that read and write the files above and run local `git` commands (`rev-parse`, `log`, `branch`, `tag`, `diff`, `config user.name`). The judgement calls, such as "is this a decision?" or "does this supersede that?", are made by the Claude session you are already running, prompted by the hooks.

## How it's built

```
solution/
  .claude-plugin/plugin.json
  hooks/hooks.json          six events → one dispatcher
  bin/precedent-hook, bin/precedent sh launchers (fail open without python3)
  nsit/hook.py              dispatcher: runs each lane, merges their answers, never crashes the session
  nsit/store.py             the markdown store (CLAUDE.md, rules, task rules) + meta.json
  nsit/redact.py            secret scrubbing
  nsit/cli.py               the precedent command
  nsit/capture.py           decisions, corrections, failure lessons, end-of-turn check   (jobs 1, 4)
  nsit/lifecycle.py         ending conditions, spoken conditions, staleness              (job 2)
  nsit/scope.py             task rules, hit counts                                       (job 3)
  nsit/hygiene.py           similar/contradicts, supersede-not-append, budgets           (job 5)
  nsit/enforce.py           matchers, remind then block                                  (job 6)
  skills/remember/SKILL.md  how Claude records a rule well
tests/                      unit tests on real captured hook payloads: python3 -m unittest discover -s tests -t .
e2e/                        scripted headless scenarios per job, 3 tries each
docs/PLAN.md                the design and the two model reviews that changed it
```

## Demo

Video (2:19): https://youtu.be/SvkVSpkTaUs
