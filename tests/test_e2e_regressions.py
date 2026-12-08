"""Regressions found by the end-to-end suite (e2e/run.sh)."""
import unittest

from tests.helpers import context, git, hook, make_project, nsit, payload


class E2ERegressions(unittest.TestCase):
    def test_stale_notice_tells_claude_to_fix_now(self):
        """j2b: headless Claude only offered to update a stale CLAUDE.md line; the notice must say to do it."""
        root = make_project({"CLAUDE.md": "# x\n- Deploy steps are in docs/deploy.md.\n", "docs/deploy.md": "d"})
        git(root, "mv", "docs/deploy.md", "docs/ops-deploy.md")
        git(root, "commit", "-qam", "move")
        out = context(hook("SessionStart", payload("SessionStart", root)))
        self.assertIn("no longer exists", out)
        self.assertIn("fix it now", out)
        self.assertIn("do not ask", out)

    def test_stop_gate_asks_for_the_answer_again(self):
        """j1/j3: after the gate, Claude's last message was 'Dismissed.' and the real answer was lost."""
        root = make_project({"CLAUDE.md": "# x\n"})
        hook("UserPromptSubmit", payload("UserPromptSubmit", root, prompt="We always use pnpm here, never npm."))
        out = hook("Stop", payload("Stop", root))
        self.assertEqual("block", out["decision"])
        self.assertIn("complete answer", out["reason"])

    def test_prose_scope_means_everywhere(self):
        """j2b: `--applies "whole project"` became a paths glob, so the rule never loaded."""
        root = make_project({"CLAUDE.md": "# x\n"})
        r = nsit(root, "add", "Deploy steps are in docs/ops/deploy.md.", "--why", "moved", "--source", "git log",
                 "--applies", "whole project")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertIn("docs/ops/deploy.md", open(root + "/CLAUDE.md").read())

    def test_never_existing_path_is_not_called_gone(self):
        """j3: a rule naming a helper file still to be written was retired as stale."""
        root = make_project({"CLAUDE.md": "# x\n- Use the helpers in `src/lib/money.js`.\n", "a.js": "x"})
        out = context(hook("SessionStart", payload("SessionStart", root)))
        self.assertIn("still to be created", out)


if __name__ == "__main__":
    unittest.main()
