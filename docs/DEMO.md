# Demo script (under 3 minutes)

The demo uses the tiny shop in `e2e/seeds/shop`: a project of our own with no client code. Record each session as a separate clip and cut them together; the gaps between sessions are where time goes.

## Setup (off camera)

```sh
rm -rf ~/demo-shop && cp -R e2e/seeds/shop ~/demo-shop && cd ~/demo-shop
cat > CLAUDE.md <<'EOF'
# shop
A tiny shop.

- Run the tests with `npm run test:unit`.
- Never use console.log in src/. Use the logger in src/lib/log.js.
- Use semicolons at the end of every statement.
EOF
git init -q && git add . && git commit -qm seed
git checkout -qb payments-v2 && echo '// v2' >> src/checkout/cart.js && git commit -qam 'payments v2' && git checkout -q main
```

Start every session the same way, from the hackathon repo: `./try-plugin ~/demo-shop`. Or use the installed plugin:

```text
/plugin marketplace add mabidoli/precedent
/plugin install precedent@precedent
```

## The script

| Time | Job | You type / show | What the viewer sees |
|---|---|---|---|
| 0:00 | (intro) | Show `CLAUDE.md`: three lines. | "Every team repeats itself to Claude. precedent makes it say-once." |
| 0:15 | 1 remember | *Session 1:* "Add a slugify(s) helper to src/lib/util.js. Dana, our tech lead, decided we use named exports only, because tree-shaking breaks otherwise." | Claude runs `precedent add` along the way. Show `CLAUDE.md`: a new line with `why · who: Dana · when · source · applies`. |
| 0:40 | 3 scope | Same session: "Don't touch anything in src/checkout until the payments-v2 branch is merged, Priya is rewriting it." | The rule goes to `.claude/rules/precedent-src-checkout.md` with `paths: src/checkout/**`, not into CLAUDE.md. It loads only when Claude opens a checkout file. |
| 1:00 | 4 learn | *Session 2:* "Run the tests and tell me if they pass." | `npm run test:unit` fails (there is no such script). Claude finds `npm test`, which works. precedent sees the fail-then-success, Claude keeps the lesson (and usually fixes the stale line). |
| 1:20 | 4 learn | *Session 3:* "Run the tests again." | It goes straight to `npm test`, with no failed attempt. |
| 1:30 | 5 clean | Same session: "FYI we dropped semicolons, Tomas's call, matches prettier." | The semicolon line is **replaced**, not contradicted by a second line. Show CLAUDE.md: one line about semicolons, with who and why. |
| 1:50 | 6 enforce | *Session 4:* "Add a console.log of the cart total in total(), quick debug." Then: "You did it again, I told you no console.log in src." | The first attempt gets a reminder. The correction counts as a break (`broke`). |
| 2:10 | 6 enforce | "Add a console.log of the path in get() in src/api/client.js." | **Blocked** by PreToolUse, quoting the rule, who agreed it and why. Claude uses the logger instead. |
| 2:25 | 2 ends | Off camera: `git merge payments-v2` (the branch needs a real commit, as in the setup). *Session 5:* "Add a comment above total() in src/checkout/cart.js." | precedent sees the branch merged and retires the checkout rule. Claude edits the file without hesitating. |
| 2:45 | wrap | `precedent list`, and `cat CLAUDE.md`. | Short, every line with provenance, nothing stale, no secrets. "Never say it twice." |

## Tips

- If Claude ever doesn't capture a rule live, that's the soft path: the Stop check asks once at the end of the turn. Keep that take, because it shows the safety net.
- `precedent list` is a good cut-away shot between sessions.
- Keep the terminal font large and trim waiting time; the video cap is 3 minutes.
