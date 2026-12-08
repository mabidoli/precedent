import json
import os
import unittest

from tests.helpers import bash, context, decision, edit, hook, make_project, nsit  # noqa: I001 (adds solution/ to sys.path)
from nsit import enforce  # noqa: E402


def pre(root, p):
    return hook("PreToolUse", p)


def meta(root):
    with open(os.path.join(root, ".claude/precedent/meta.json")) as f:
        return json.load(f)


def item_id(root, needle):
    for line in nsit(root, "list").stdout.splitlines():
        if needle in line:
            return line.split()[0]
    raise AssertionError("no item " + needle)


class Derive(unittest.TestCase):
    def test_npm_vs_pnpm_boundaries(self):
        rx = enforce._cmd_rx("npm")
        import re
        self.assertTrue(re.search(rx, "npm install lodash"))
        self.assertTrue(re.search(rx, "cd x && npm test"))
        self.assertFalse(re.search(rx, "pnpm install"))
        self.assertFalse(re.search(rx, "npm-run-all build"))
        self.assertFalse(re.search(enforce._cmd_rx("npm test"), "pnpm test"))

    def test_shapes(self):
        kinds = lambda s: [(d["kind"]) for d in enforce.derive(s)]
        self.assertEqual(["bash"], kinds("Use `pnpm`, not `npm`."))
        self.assertEqual(["bash"], kinds("Use pnpm instead of npm."))
        self.assertEqual(["bash"], kinds("Never push to main."))
        self.assertEqual(["branch"], kinds("Never commit to main."))
        self.assertEqual(["content"], kinds("Never call `fetch()` in components."))
        self.assertEqual(["path"], kinds("Don't edit `migrations/`."))
        self.assertEqual(["bash"], kinds("Don't run `rm -rf`."))
        self.assertEqual([], kinds("Prices are stored in cents."))


class Enforce(unittest.TestCase):
    def test_pnpm_rule_reminds_then_denies(self):
        root = make_project({"CLAUDE.md": "# x\n- Use `pnpm`, not `npm`.\n", "package.json": "{}"})
        first = pre(root, bash(root, "npm install lodash"))
        self.assertNotEqual("deny", decision(first))
        self.assertIn("Use `pnpm`, not `npm`.", context(first))
        second = pre(root, bash(root, "npm install lodash"))
        self.assertEqual("deny", decision(second))
        reason = second["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("precedent add", reason)
        self.assertIn("precedent retire", reason)
        self.assertIn("pnpm", reason)
        self.assertIn("ask", reason)
        self.assertNotIn("lint rule", reason)  # first denial: no check suggestion yet
        third = pre(root, bash(root, "npm install lodash"))
        self.assertEqual("deny", decision(third))
        self.assertIn("lint rule", third["hookSpecificOutput"]["permissionDecisionReason"])

    def test_pnpm_never_matches(self):
        root = make_project({"CLAUDE.md": "# x\n- Use `pnpm`, not `npm`.\n"})
        for _ in range(3):
            self.assertIsNone(pre(root, bash(root, "pnpm install")))
        self.assertIsNone(pre(root, bash(root, "git commit -m 'switch from npm to pnpm'")))
        self.assertIsNone(pre(root, bash(root, "grep npm README.md")))

    def test_deterministic_with_seeded_breaks(self):
        root = make_project({"CLAUDE.md": "# x\n- Use `pnpm`, not `npm`.\n"})
        nsit(root, "broke", item_id(root, "pnpm"))
        outs = [decision(pre(root, bash(root, "npm i"))) for _ in range(3)]
        self.assertEqual(["deny"] * 3, outs)

    def test_never_push_to_main(self):
        root = make_project({"CLAUDE.md": "# x\n- Never push to main.\n"})
        self.assertNotEqual("deny", decision(pre(root, bash(root, "git push origin main"))))
        self.assertEqual("deny", decision(pre(root, bash(root, "git push origin main"))))
        self.assertIsNone(pre(root, bash(root, "git push origin feature/main-menu")))

    def test_never_commit_to_main_checks_branch(self):
        root = make_project({"CLAUDE.md": "# x\n- Never commit to main.\n"})
        nsit(root, "broke", item_id(root, "commit to main"))
        self.assertEqual("deny", decision(pre(root, bash(root, "git commit -am x"))))
        import subprocess
        subprocess.run(["git", "-C", root, "switch", "-qc", "feat"], check=True)
        self.assertIsNone(pre(root, bash(root, "git commit -am x")))

    def test_content_rule_with_explicit_matcher_only_in_folder(self):
        root = make_project({"CLAUDE.md": "# x\n"})
        r = nsit(root, "add", "No fetch in components.", "--why", "use the api client", "--source", "chat",
                 "--applies", "src/components/**", "--match-tool", "Edit", "--match", r"fetch\(")
        self.assertEqual(0, r.returncode, r.stderr)
        iid = item_id(root, "No fetch")
        nsit(root, "broke", iid)
        inside = edit(root, "src/components/Cart.tsx", "const r = await fetch('/api')")
        outside = edit(root, "src/lib/api.ts", "const r = await fetch('/api')")
        clean = edit(root, "src/components/Cart.tsx", "const r = await client.get('/api')")
        self.assertEqual("deny", decision(pre(root, inside)))
        self.assertIsNone(pre(root, outside))
        self.assertIsNone(pre(root, clean))
        multi = edit(root, "src/components/Cart.tsx", "", tool="MultiEdit")
        multi["tool_input"] = {"file_path": os.path.join(root, "src/components/Cart.tsx"),
                               "edits": [{"old_string": "a", "new_string": "fetch(x)"}]}
        self.assertEqual("deny", decision(pre(root, multi)))
        write = edit(root, "src/components/New.tsx", "fetch(1)", tool="Write")
        self.assertEqual("deny", decision(pre(root, write)))

    def test_derived_content_rule_scoped_by_place(self):
        root = make_project({"CLAUDE.md": "# x\n- Never call `fetch()` in components.\n"})
        nsit(root, "broke", item_id(root, "fetch"))
        self.assertEqual("deny", decision(pre(root, edit(root, "src/components/A.tsx", "fetch('/x')"))))
        self.assertIsNone(pre(root, edit(root, "src/lib/a.ts", "fetch('/x')")))
        self.assertIsNone(pre(root, edit(root, "src/components/A.tsx", "prefetch(1)")))

    def test_path_rule(self):
        root = make_project({"CLAUDE.md": "# x\n- Don't edit `migrations/`.\n"})
        nsit(root, "broke", item_id(root, "migrations"))
        self.assertEqual("deny", decision(pre(root, edit(root, "db/migrations/001.sql", "x"))))
        self.assertIsNone(pre(root, edit(root, "src/a.ts", "x")))

    def test_nsit_cli_never_denied(self):
        root = make_project({"CLAUDE.md": "# x\n- Use `pnpm`, not `npm`.\n- Never push to main.\n"})
        iid = item_id(root, "pnpm")
        nsit(root, "broke", iid)
        out = pre(root, bash(root, 'precedent add "Do not use npm ever" --why w --source s --force'))
        self.assertEqual("allow", decision(out))
        self.assertEqual("allow", decision(pre(root, bash(root, "precedent retire %s --reason npm" % iid))))
        self.assertNotEqual("deny", decision(pre(root, bash(root, "precedent list && git status"))))

    def test_breaks_persist_across_processes(self):
        root = make_project({"CLAUDE.md": "# x\n- Use `pnpm`, not `npm`.\n"})
        pre(root, bash(root, "npm i"))
        iid = item_id(root, "pnpm")
        self.assertEqual(1, meta(root)["items"][iid]["breaks"])
        pre(root, bash(root, "npm i"))
        self.assertEqual(2, meta(root)["items"][iid]["breaks"])
        self.assertEqual(1, meta(root)["items"][iid]["denied"])

    def test_retired_rule_stops_enforcing(self):
        root = make_project({"CLAUDE.md": "# x\n- Use `pnpm`, not `npm`.\n"})
        iid = item_id(root, "pnpm")
        nsit(root, "broke", iid)
        self.assertEqual("deny", decision(pre(root, bash(root, "npm i"))))
        nsit(root, "retire", iid, "--reason", "moved back")
        self.assertIsNone(pre(root, bash(root, "npm i")))


if __name__ == "__main__":
    unittest.main()


class QuotedSeparators(unittest.TestCase):
    """Demo take 3: a `;` inside the rule text of `precedent add` split the command and got it blocked."""

    def test_semicolon_inside_quotes_does_not_split(self):
        from nsit.enforce import _segments
        segs = _segments('precedent add "Do not use x; follow y." --why "a|b" && npm test')
        self.assertEqual(['precedent add "Do not use x; follow y." --why "a|b"', "npm test"], segs)
