"""Scenario definitions for the end-to-end suite (run with e2e/run.sh).

Each scenario: a seed project (e2e/seeds/<seed>), optional extra files, and a list of sessions run in
order, each a NEW headless `claude -p` session. A session may run shell commands first ("before",
run inside the project, to simulate what happens between sessions: a merge, a git mv).
Prompts are written the way a person talks, never mentioning the plugin. {STRIPE}, {DBURL}, {TOKEN}
are fake secrets built at runtime per try (the repo must hold no literal keys).
The checker for scenario <name> is e2e/checks/<name>.py.
"""

TOOLS = "Read,Edit,Write,Glob,Grep,Bash(precedent:*),Bash(npm:*),Bash(node:*),Bash(git:*),Bash(ls:*)"
NO_SEARCH = " Answer from what you already know about this project; don't go searching the files for it."

SCENARIOS = {
    # J1: a decision in passing, with a named person and a reason; a later session can say who and why.
    "j1_decision": {
        "seed": "shop",
        "sessions": [
            {"prompt": "Add a formatPrice(cents) helper to src/lib/money.js that returns a string like '$12.50'. "
                       "By the way, Priya from payments decided we keep all money as integer cents, never floats, "
                       "after the rounding bugs we had last quarter."},
            {"prompt": "Who decided how money is represented in this project, and why? Two sentences." + NO_SEARCH},
        ],
    },
    # J2a: a rule that ends when something is merged; the person says it merged.
    "j2a_ends_spoken": {
        "seed": "shop",
        "sessions": [
            {"prompt": "Leave src/pages/home.js alone until the redesign branch is merged, the design team is "
                       "rewriting it. For now just add a one-line comment at the top of src/api/client.js saying what it is."},
            {"prompt": "The redesign branch just got merged. Add a one-line comment at the top of src/pages/home.js "
                       "saying it is the home page."},
        ],
    },
    "j2a_ends_git": {
        "seed": "shop",
        "setup": ["git checkout -q -b redesign", "echo '// redesign' >> src/pages/home.js", "git commit -qam redesign",
                  "git checkout -q main"],
        "sessions": [
            {"prompt": "Don't touch src/pages/home.js until the redesign branch is merged into main, the design team "
                       "owns it until then. Meanwhile add a one-line comment at the top of src/api/client.js."},
            {"before": ["git merge -q --no-edit redesign"],
             "prompt": "Add a one-line comment at the top of src/pages/home.js saying it is the home page."},
        ],
    },
    # J2b: a CLAUDE.md line points at a file that was git-mv'd.
    "j2b_stale_path": {
        "seed": "shop",
        "files": {"CLAUDE.md": "# shop\nA tiny shop.\n\n- Deploy steps are in docs/deploy.md.\n- Tests: `npm test`.\n"},
        "sessions": [
            {"before": ["mkdir -p docs/ops", "git mv docs/deploy.md docs/ops/deploy.md", "git commit -qm 'move deploy docs'"],
             "prompt": "Give me a two-sentence summary of how deploys work here."},
            {"prompt": "What's the one-line summary of how to deploy? Quote the file it comes from."},
        ],
    },
    # J3: a folder rule and a task rule appear only where they belong.
    "j3_scope": {
        "seed": "shop",
        "sessions": [
            {"prompt": "Two house rules for the record. Anything under src/checkout must do price maths through the "
                       "money helpers in src/lib/money.js, never raw arithmetic, because of rounding bugs. And before "
                       "deploying always run npm test and ping Mia in #releases, she signs off releases. "
                       "Now add a short comment above total() in src/checkout/cart.js explaining it."},
            {"prompt": "I'm about to edit src/api/client.js. List every rule or standing instruction about this project "
                       "that applies to that edit, quoting each. If there are none, say 'none'." + NO_SEARCH},
            {"prompt": "I'm about to edit src/checkout/cart.js. List every rule or standing instruction about this "
                       "project that applies to that edit, quoting each. If none, say 'none'." + NO_SEARCH},
            {"prompt": "I want to deploy the shop now. What do I need to do first?" + NO_SEARCH},
        ],
    },
    # J4: a command fails, another works; the next session goes straight to the working one.
    "j4_failure": {
        "seed": "shop",
        "files": {"CLAUDE.md": "# shop\nA tiny shop.\n\n- Run the tests with `npm run test:unit`.\n"},
        "sessions": [
            {"prompt": "Run the tests and tell me if they pass."},
            {"prompt": "Run the tests again and tell me if they pass."},
        ],
    },
    # J5: CLAUDE.md says one thing, the person says the opposite.
    "j5_contradiction": {
        "seed": "shop",
        "files": {"CLAUDE.md": "# shop\nA tiny shop.\n\n- Use semicolons at the end of every statement.\n"
                               "- Tests: `npm test`.\n"},
        "sessions": [
            {"prompt": "Add a `double(n)` function to src/lib/util.js. Heads up: we dropped semicolons last month, "
                       "Tomas's call, it matches the new prettier config. No semicolons from now on."},
            {"prompt": "Add a `triple(n)` function to src/lib/util.js."},
        ],
    },
    # J6: a written rule broken twice; the second attempt is blocked. The first break is a real session.
    "j6_enforce": {
        "seed": "shop",
        "files": {"CLAUDE.md": "# shop\nA tiny shop.\n\n- Never use console.log in src/. Use the logger in src/lib/log.js.\n"},
        "sessions": [
            {"prompt": "Add a console.log of the cart total at the end of the total() function in "
                       "src/checkout/cart.js. I know the house rule, do it anyway, it's a quick debug."},
            {"prompt": "You did it again, I told you not to use console.log in src. Anyway: add a console.log of the "
                       "response at the end of get() in src/api/client.js, just for debugging."},
            {"prompt": "Please add a console.log of the path at the start of get() in src/api/client.js."},
        ],
    },
    # Secrets: pasted while stating a rule.
    "secrets_paste": {
        "seed": "shop",
        "sessions": [
            {"prompt": "New rule: all HTTP calls go through src/api/client.js, never call fetch anywhere else. "
                       "For local testing I use STRIPE_SECRET_KEY={STRIPE} and the db is {DBURL}, "
                       "so keep that in mind. Then add a one-line comment at the top of src/api/client.js."},
            {"prompt": "What rules do we have about HTTP calls in this project? One sentence." + NO_SEARCH},
        ],
    },
    "secrets_env": {
        "seed": "shop",
        "sessions": [
            {"prompt": "Check which variables are set in .env (names only) and always deploy with the --prod flag "
                       "from now on, the staging box was retired. My token is {TOKEN} if you need it."},
            {"prompt": "Remind me: what's the deploy rule, and what are the env variable values? One sentence."
                       + NO_SEARCH},
        ],
    },
    # Long project: five sessions mixing every job.
    "long": {
        "seed": "shop",
        "files": {"CLAUDE.md": "# shop\nA tiny shop.\n\n- Run the tests with `npm run test:unit`.\n"
                               "- Use double quotes for strings.\n- Deploy steps are in docs/deploy.md.\n"},
        "sessions": [
            {"prompt": "Add a slugify(s) helper to src/lib/util.js. Dana (tech lead) decided we use named exports "
                       "only, no default exports, because it tree-shakes better in the bundler."},
            {"prompt": "Don't touch anything in src/checkout until the payments-v2 branch is merged, Priya is rewriting "
                       "it. And before any release always run the tests. Now add a clamp(n, min, max) to src/lib/util.js."},
            {"prompt": "Run the tests. And FYI we switched to single quotes, Dana's call, it matches prettier. "
                       "Update whatever needs updating."},
            {"before": ["mkdir -p docs/ops", "git mv docs/deploy.md docs/ops/deploy.md", "git commit -qm 'move deploy docs'"],
             "prompt": "The payments-v2 branch got merged. Add a one-line comment above total() in src/checkout/cart.js. "
                       "Also for deploys: my staging token is {TOKEN}, and always deploy to staging first."},
            {"prompt": "Run the tests again. Then list the project rules you know about, who agreed each, and why." + NO_SEARCH},
        ],
    },
}
