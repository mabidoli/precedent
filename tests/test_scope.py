import json
import os
import unittest

from tests.helpers import bash, context, hook, make_project, nsit, payload


def project():
    root = make_project({"src/checkout/pay.ts": "x\n"})
    nsit(root, "add", "Run the linter before committing.", "--why", "CI fails on lint", "--source", "chat", "--applies", "task: commit")
    nsit(root, "add", "Back up the DB before running migrations.", "--why", "w", "--source", "s", "--applies", "task: migrate")
    nsit(root, "add", "Cents only.", "--why", "w", "--source", "s", "--applies", "src/checkout/**")
    return root


def prompt(root, text, session="s1"):
    return hook("UserPromptSubmit", payload("UserPromptSubmit", root, session=session, prompt=text))


class TaskRules(unittest.TestCase):
    def test_injected_on_prompt_word_forms(self):
        root = project()
        for text in ("let's commit this", "I am committing now", "please commit"):
            self.assertIn("linter", context(prompt(root, text, session=text)), text)

    def test_not_injected_on_unrelated_prompt(self):
        root = project()
        out = context(prompt(root, "explain how the cart works"))
        self.assertNotIn("linter", out)
        self.assertNotIn("migrations", out)

    def test_only_matching_task(self):
        root = project()
        out = context(prompt(root, "write the db migration"))
        self.assertIn("migrations", out)
        self.assertNotIn("linter", out)

    def test_injected_on_git_commit_command(self):
        root = project()
        self.assertIn("linter", context(hook("PreToolUse", bash(root, 'git commit -m "x"'))))
        self.assertNotIn("linter", context(hook("PreToolUse", bash(root, "git status", session="other"))))

    def test_once_per_session(self):
        root = project()
        self.assertIn("linter", context(prompt(root, "commit it")))
        self.assertNotIn("linter", context(prompt(root, "commit it again")))
        self.assertNotIn("linter", context(hook("PreToolUse", bash(root, "git commit -m y"))))
        self.assertIn("linter", context(prompt(root, "commit it", session="s2")))

    def test_hits_counted(self):
        root = project()
        prompt(root, "commit it")
        m = json.load(open(os.path.join(root, ".claude/precedent/meta.json")))
        lint_id = [i for i in m["items"] if m["items"][i]["hits"] == 1]
        self.assertEqual(1, len(lint_id))

    def test_path_hits_counted_on_post_tool_use(self):
        root = project()
        p = payload("PostToolUse", root, tool_name="Read", tool_input={"file_path": os.path.join(root, "src/checkout/pay.ts")})
        self.assertIsNone(hook("PostToolUse", p))
        m = json.load(open(os.path.join(root, ".claude/precedent/meta.json")))
        self.assertEqual([1], [v["hits"] for v in m["items"].values() if v["hits"]])


if __name__ == "__main__":
    unittest.main()
