import os
import unittest

from tests.helpers import bash, context, decision, fake_key, hook, make_project, nsit, payload


class Core(unittest.TestCase):
    def test_session_start_injects_standing_instruction(self):
        root = make_project({"CLAUDE.md": "# x\n"})
        self.assertIn("nsit add", context(hook("SessionStart", payload("SessionStart", root))))

    def test_nsit_cli_is_auto_allowed_but_chains_are_not(self):
        root = make_project()
        self.assertEqual("allow", decision(hook("PreToolUse", bash(root, 'nsit add "x" --why y --source z'))))
        self.assertNotEqual("allow", decision(hook("PreToolUse", bash(root, "nsit list && rm -rf /"))))

    def test_add_supersede_and_secret_scrub(self):
        root = make_project({"CLAUDE.md": "# x\n- Run tests with npm test.\n"})
        self.assertEqual(3, nsit(root, "add", "Run tests with pnpm test.", "--why", "moved", "--source", "chat").returncode)
        fid = nsit(root, "list").stdout.split()[0]
        r = nsit(root, "add", "Run tests with pnpm test.", "--why", "key " + fake_key(), "--source", "chat", "--supersedes", fid)
        self.assertEqual(0, r.returncode, r.stderr)
        text = open(os.path.join(root, "CLAUDE.md")).read()
        self.assertNotIn("npm test.", text.replace("pnpm test.", ""))
        self.assertNotIn(fake_key(), text)
        self.assertIn("[secret removed]", text)

    def test_routing_by_scope(self):
        root = make_project()
        nsit(root, "add", "Cents only.", "--why", "w", "--source", "s", "--applies", "src/checkout/**")
        nsit(root, "add", "Lint first.", "--why", "w", "--source", "s", "--applies", "task: commit")
        self.assertTrue(os.path.exists(os.path.join(root, ".claude/rules/nsit-src-checkout.md")))
        self.assertTrue(os.path.exists(os.path.join(root, ".claude/nsit/task-rules.md")))


if __name__ == "__main__":
    unittest.main()
