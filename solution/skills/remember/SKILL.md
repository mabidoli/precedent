---
name: remember
description: Record a decision, rule, preference, correction or failure lesson for this project so later sessions know it, with who said it, why, where it applies and when it ends. Use when the person agrees or decides something (even in passing), corrects you, says "always/never/don't/from now on/until", or when a command failed and you found how the project really works. Also use to change or end a rule that is already kept.
---

# Remember it, once, in the right place

Use the `precedent` command (it is on your PATH). One rule per call.

```
precedent add "<the rule, one imperative sentence>" \
  --why "<the reason given, or the failure it prevents>" \
  --who "<who said it: the name the person used, else leave out>" \
  --source "<where it came from: chat, failed command, review; a short paraphrase, never a secret>" \
  --applies "<everywhere | path globs like src/checkout/** | task: commit, deploy>" \
  --ends "<when it stops applying: branch redesign merged, after release 2.0, date 2027-01-15; leave out if permanent>"
```

## Rules for good entries

- **Paraphrase, never paste.** No raw command output, no `.env` values, keys, tokens or passwords.
- **Scope it tightly.** A rule about one folder gets that folder's glob. A rule about a moment
  ("before committing", "when deploying") gets `task: commit`. Only project-wide rules are `everywhere`.
- **Say when it ends** if the person tied it to an event ("until the redesign lands", "for this release").
- **Keep the names and the reason** the person gave ("Tom's PR broke the lockfile"): they are the why.
- **One-off is not a rule.** A workaround for this task only ("just this once", "for now") is not kept,
  or is kept with `--ends`.
- **A check must not catch the right way.** Test your `--match` regex against the allowed alternative
  (`go test -short`, the correct file) before you add it.
- **Replace, don't add.** If `precedent add` lists similar rules, decide: if the new one changes or contradicts
  an old one, rerun with `--supersedes <id>`. If it is genuinely different, rerun with `--force`.
  Lines the project wrote itself have ids too (`precedent list`), so you can supersede them.
- **Back it with a check** when the rule is about a command or code pattern: add
  `--match-tool Bash --match "<regex on the command>"` or `--match-tool Edit --match "<regex on the new code>"`.
  If the rule keeps being broken, the plugin will block that action.

## Other commands

- `precedent retire <id> --reason "<what changed>"`: the condition was met or the rule no longer holds.
- `precedent broke <id>`: you or the person noticed a kept rule was broken.
- `precedent dismiss`: the plugin flagged something this turn that is not worth keeping.
- `precedent list`: everything kept, with ids.
