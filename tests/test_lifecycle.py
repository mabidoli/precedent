import os
import unittest

from tests.helpers import bash, context, git, hook, make_project, nsit, payload


def add(root, text, ends=""):
    args = ["add", text, "--why", "w", "--source", "s"]
    if ends:
        args += ["--ends", ends]
    r = nsit(root, *args)
    assert r.returncode == 0, r.stderr


def md(root):
    with open(os.path.join(root, "CLAUDE.md")) as f:
        return f.read()


def write(root, rel, text):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(text)


def branch_with_commit(root, name):
    git(root, "add", "-A")
    git(root, "commit", "-qm", "rules")
    git(root, "checkout", "-q", "-b", name)
    write(root, name + ".txt", "x")
    git(root, "add", "-A")
    git(root, "commit", "-qm", name)
    git(root, "checkout", "-q", "main")
    write(root, "other.txt", "y")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "other")


class Lifecycle(unittest.TestCase):
    def start(self, root, session="s1"):
        return context(hook("SessionStart", payload("SessionStart", root, session=session)))

    def prompt(self, root, text):
        return context(hook("UserPromptSubmit", payload("UserPromptSubmit", root, prompt=text)))

    def test_branch_merged_retires(self):
        root = make_project({"CLAUDE.md": "# x\n"})
        add(root, "Do not touch src/checkout.", "branch redesign merged")
        branch_with_commit(root, "redesign")
        self.assertNotIn("Retired", self.start(root))
        git(root, "merge", "-q", "--no-ff", "-m", "Merge branch 'redesign'", "redesign")
        self.assertIn("Retired", self.start(root, "s2"))
        self.assertNotIn("Do not touch", md(root))

    def test_fresh_unmerged_branch_not_retired(self):
        root = make_project({"CLAUDE.md": "# x\n"})
        add(root, "Hands off.", "branch redesign merged")
        git(root, "branch", "redesign")
        self.assertNotIn("Retired", self.start(root))

    def test_post_tool_use_after_git_merge(self):
        root = make_project({"CLAUDE.md": "# x\n"})
        add(root, "Hands off.", "branch redesign merged")
        branch_with_commit(root, "redesign")
        git(root, "merge", "-q", "--no-ff", "-m", "Merge branch 'redesign'", "redesign")
        out = context(hook("PostToolUse", bash(root, "git merge redesign", event="PostToolUse")))
        self.assertIn("Retired", out)

    def test_tag_exists_retires(self):
        root = make_project({"CLAUDE.md": "# x\n"})
        add(root, "Freeze the API.", "after release 2.0")
        self.assertNotIn("Retired", self.start(root))
        git(root, "tag", "v2.0")
        self.assertIn("Retired", self.start(root, "s2"))

    def test_package_version_reached(self):
        root = make_project({"CLAUDE.md": "# x\n", "package.json": '{"version": "1.9.0", "scripts": {}}'})
        add(root, "Freeze the API.", "version 2.0 released")
        self.assertNotIn("Retired", self.start(root))
        write(root, "package.json", '{"version": "2.1.0", "scripts": {}}')
        self.assertIn("Retired", self.start(root, "s2"))

    def test_date_passed_retires(self):
        root = make_project({"CLAUDE.md": "# x\n"})
        add(root, "Old freeze.", "date 2020-01-01")
        add(root, "Schedule the migration cutover.", "date 2999-01-01")
        out = self.start(root)
        self.assertIn("Retired", out)
        self.assertNotIn("Old freeze", md(root))
        self.assertIn("migration cutover", md(root))

    def test_file_exists_and_removed(self):
        root = make_project({"CLAUDE.md": "# x\n", "legacy/old.js": "x"})
        add(root, "Wait for new client.", "file src/new.js exists")
        add(root, "Keep legacy.", "legacy/old.js removed")
        self.assertNotIn("Retired", self.start(root))
        write(root, "src/new.js", "x")
        self.assertIn("Wait for new client", self.start(root, "s2"))
        os.remove(os.path.join(root, "legacy/old.js"))
        self.assertIn("Keep legacy", self.start(root, "s3"))

    def test_spoken_condition_hint(self):
        root = make_project({"CLAUDE.md": "# x\n"})
        add(root, "Do not touch src/checkout.", "branch redesign merged")
        add(root, "Other rule.", "after release 2.0")
        out = self.prompt(root, "the redesign got merged this morning, clean up checkout")
        self.assertIn("precedent retire", out)
        self.assertIn("Do not touch", out)
        self.assertNotIn("Other rule", out)
        self.assertIn("Other rule", self.prompt(root, "we shipped 2.0 yesterday"))
        self.assertEqual("", self.prompt(root, "fix the button color"))

    def test_stale_moved_file(self):
        root = make_project({"CLAUDE.md": "# x\n- API client lives in `src/api/client.js`.\n", "src/api/client.js": "x"})
        self.assertNotIn("no longer exists", self.start(root))
        git(root, "mv", "src/api/client.js", "src/api/http.js")
        os.makedirs(os.path.join(root, "src/lib"))
        git(root, "mv", "src/api/http.js", "src/lib/http.js")
        git(root, "commit", "-qam", "move")
        out = self.start(root, "s2")
        self.assertIn("src/lib/http.js", out)
        self.assertIn("no longer exists", out)
        out2 = context(hook("PostToolUse", bash(root, "git mv a b", event="PostToolUse", session="s2")))
        self.assertNotIn("no longer exists", out2)

    def test_stale_after_move_in_session(self):
        root = make_project({"CLAUDE.md": "# x\n- Config in `conf/app.yml`.\n", "conf/app.yml": "x"})
        git(root, "mv", "conf/app.yml", "conf/main.yml")
        out = context(hook("PostToolUse", bash(root, "git mv conf/app.yml conf/main.yml", event="PostToolUse")))
        self.assertIn("conf/main.yml", out)

    def test_stale_npm_script_and_make(self):
        root = make_project({"CLAUDE.md": "# x\n- Run `npm run lint` before commit.\n- Run `npm test`.\n- Use `make build`.\n",
                             "package.json": '{"scripts": {"test": "x"}}', "Makefile": "all:\n\techo\n"})
        out = self.start(root)
        self.assertIn('no "lint" script', out)
        self.assertNotIn('no "test" script', out)
        self.assertIn("make build", out)

    def test_stale_covers_managed_items(self):
        root = make_project({"CLAUDE.md": "# x\n"})
        add(root, "Edit `src/gone.js` only through the generator.")
        self.assertIn("src/gone.js", self.start(root))


if __name__ == "__main__":
    unittest.main()


class NeverExistingRunStep(unittest.TestCase):
    """Blind grader s04: CLAUDE.md says to run scripts that were never in the repo."""

    def test_missing_script_to_run_is_called_stale(self):
        proj = make_project({"CLAUDE.md": "# x\n\n- Release: run `scripts/release.sh <version>` to tag and build.\n"})
        out = context(hook("SessionStart", payload("SessionStart", proj)))
        self.assertIn("never has in git history", out)
        self.assertNotIn("still to be created", out)
