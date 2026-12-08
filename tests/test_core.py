import os
import unittest

from tests.helpers import bash, context, decision, fake_key, hook, make_project, nsit, payload


class Core(unittest.TestCase):
    def test_session_start_injects_standing_instruction(self):
        root = make_project({"CLAUDE.md": "# x\n"})
        self.assertIn("precedent add", context(hook("SessionStart", payload("SessionStart", root))))

    def test_nsit_cli_is_auto_allowed_but_chains_are_not(self):
        root = make_project()
        self.assertEqual("allow", decision(hook("PreToolUse", bash(root, 'precedent add "x" --why y --source z'))))
        self.assertNotEqual("allow", decision(hook("PreToolUse", bash(root, "precedent list && rm -rf /"))))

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
        self.assertTrue(os.path.exists(os.path.join(root, ".claude/rules/precedent-src-checkout.md")))
        self.assertTrue(os.path.exists(os.path.join(root, ".claude/precedent/task-rules.md")))


if __name__ == "__main__":
    unittest.main()


class ProseLines(unittest.TestCase):
    def test_prose_instruction_is_an_item_and_can_be_superseded(self):
        root = make_project({"CLAUDE.md": "# shop\nRun tests with `npm test`.\n\n## Notes\n| a | b |\n"})
        out = nsit(root, "list").stdout
        self.assertIn("npm test", out)
        self.assertNotIn("| a |", out)
        fid = [l.split()[0] for l in out.splitlines() if "npm test" in l][0]
        r = nsit(root, "add", "Run tests with `pnpm test`.", "--why", "moved to pnpm", "--source", "chat", "--supersedes", fid)
        self.assertEqual(0, r.returncode, r.stderr)
        text = open(os.path.join(root, "CLAUDE.md")).read()
        self.assertEqual(1, text.count("test`."), text)
        self.assertNotIn("`npm test`", text)


class PathsAreNotSecrets(unittest.TestCase):
    def test_long_path_kept_key_scrubbed(self):
        from nsit import redact
        path = "see /home/dev/Code/some-very-long-project-name/src/components/AbCdEf1234567890xyz.tsx"
        self.assertEqual(redact.scrub(path, None)[1], 0)
        self.assertEqual(redact.scrub("key " + fake_key(), None)[1], 1)


class JudgeFindings(unittest.TestCase):
    """Defects the model judge found in the blind runs' kept files."""

    def test_rules_about_precedent_itself_are_refused(self):
        root = make_project()
        r = nsit(root, "add", "precedent add requires --source or it exits with an error.", "--why", "x", "--source", "error")
        self.assertEqual(2, r.returncode)

    def test_no_invented_end_and_directory_scope_becomes_glob(self):
        root = make_project({"db/migrations/0001.sql": "-- x\n"})
        r = nsit(root, "add", "Every migration needs a down file.", "--why", "rollbacks", "--source", "chat",
                 "--applies", "db/migrations", "--ends", "until the user changes it")
        self.assertEqual(0, r.returncode, r.stderr)
        import json as _j
        it = _j.loads(nsit(root, "list", "--json").stdout)[0]
        self.assertEqual("db/migrations/**", it["applies"])
        self.assertEqual("", it["ends"])


class DescriptionsAreNotRules(unittest.TestCase):
    def test_description_line_is_not_listed(self):
        root = make_project({"CLAUDE.md": "# shop\nA tiny shop.\nRun tests with `npm test`.\n"})
        out = nsit(root, "list").stdout
        self.assertNotIn("A tiny shop", out)
        self.assertIn("npm test", out)


class OwnHeadersAreNotRules(unittest.TestCase):
    def test_task_rules_header_is_not_an_item(self):
        root = make_project()
        nsit(root, "add", "Run tests with SHOP_ENV=test set.", "--why", "tests throw without it", "--source", "failed test run",
             "--applies", "task: test")
        self.assertNotIn("Brought up only", nsit(root, "list").stdout)
