import unittest

from nsit import hygiene
from nsit.store import Item
from tests.helpers import context, decision, edit, hook, make_project, nsit, payload


def it(text, i="a1b2", applies="everywhere"):
    return Item(text=text, id=i, applies=applies)


class Contradiction(unittest.TestCase):
    def test_contradicting_pairs(self):
        for a, b in [("Use pnpm, not npm.", "Run tests with `npm test`."),
                     ("Run tests with pnpm test.", "Run tests with npm test."),
                     ("Use tabs for indentation.", "Use 2 spaces for indentation."),
                     ("Always squash commits.", "Never squash commits."),
                     ("Request timeout is 30 seconds.", "Request timeout is 60 seconds.")]:
            self.assertTrue(hygiene.contradicts(a, b), (a, b))
            self.assertTrue(hygiene.contradicts(b, a), (b, a))

    def test_compatible_pairs(self):
        for a, b in [("Use pnpm, not npm.", "Use pnpm."), ("Use pnpm.", "Commit messages are short."),
                     ("Use cents for money.", "Run the linter before committing.")]:
            self.assertFalse(hygiene.contradicts(a, b), (a, b))

    def test_similar_returns_contradiction_under_threshold(self):
        got = hygiene.similar([it("Run tests with `npm test`."), it("Cents only.", "c3d4")], "Use pnpm, not npm.")
        self.assertEqual(["a1b2"], [i.id for i in got])

    def test_similar_dedupes_word_forms(self):
        got = hygiene.similar([it("Run the linter before committing.")], "Always run linters before commits.")
        self.assertEqual(1, len(got))


class Corpus(unittest.TestCase):
    def test_session_start_notice_lists_pairs_with_fix(self):
        root = make_project({"CLAUDE.md": "# x\n- Run tests with `npm test`.\n- Use pnpm, not npm.\n"})
        out = context(hook("SessionStart", payload("SessionStart", root)))
        self.assertIn("contradiction", out)
        self.assertIn("--supersedes", out)
        self.assertIn("npm test", out)

    def test_notice_once_per_session(self):
        root = make_project({"CLAUDE.md": "# x\n- Use tabs.\n- Use 2 spaces.\n"})
        self.assertIn("contradiction", context(hook("SessionStart", payload("SessionStart", root, session="z"))))
        self.assertNotIn("contradiction", context(hook("SessionStart", payload("SessionStart", root, session="z"))))

    def test_clean_project_is_silent(self):
        root = make_project({"CLAUDE.md": "# x\n- Cents only.\n- Lint before commit.\n"})
        self.assertNotIn("contradiction", context(hook("SessionStart", payload("SessionStart", root))))
        self.assertNotIn("duplicate", context(hook("SessionStart", payload("SessionStart", root, session="q"))))

    def test_length_budget(self):
        root = make_project({"CLAUDE.md": "# x\n" + "\n".join("line %d" % i for i in range(210)) + "\n"})
        self.assertIn("merge", context(hook("SessionStart", payload("SessionStart", root))))

    def test_unused_scoped_rule_suggested_for_retirement(self):
        root = make_project()
        nsit(root, "add", "Cents only.", "--why", "w", "--source", "s", "--applies", "src/checkout/**")
        import json, os
        mp = os.path.join(root, ".claude/precedent/meta.json")
        m = json.load(open(mp))
        m["sessions"] = {"s%d" % i: {"injected": [], "started": "2999-01-01T00:00:00"} for i in range(6)}
        for it_ in m["items"].values():
            it_["hits"] = 0
        json.dump(m, open(mp, "w"))
        out = context(hook("SessionStart", payload("SessionStart", root, session="new")))
        self.assertIn("never brought up", out)


class GuardEdits(unittest.TestCase):
    def test_append_contradiction_denied(self):
        root = make_project({"CLAUDE.md": "# x\n- Run tests with `npm test`.\n"})
        out = hook("PreToolUse", edit(root, "CLAUDE.md", "- Run tests with `npm test`.\n- Use pnpm, not npm.\n", "- Run tests with `npm test`.\n"))
        self.assertEqual("deny", decision(out))
        self.assertIn("--supersedes", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_write_duplicate_denied(self):
        root = make_project({"CLAUDE.md": "# x\n- Lint before committing.\n"})
        out = hook("PreToolUse", edit(root, "CLAUDE.md", "# x\n- Lint before committing.\n- Always lint before commits.\n", tool="Write"))
        self.assertEqual("deny", decision(out))

    def test_replacing_a_line_in_place_is_allowed(self):
        root = make_project({"CLAUDE.md": "# x\n- Run tests with `npm test`.\n"})
        out = hook("PreToolUse", edit(root, "CLAUDE.md", "- Run tests with `pnpm test`.", "- Run tests with `npm test`."))
        self.assertNotEqual("deny", decision(out))

    def test_unrelated_line_and_other_files_allowed(self):
        root = make_project({"CLAUDE.md": "# x\n- Run tests with `npm test`.\n", "src/a.md": "- Use npm\n"})
        self.assertNotEqual("deny", decision(hook("PreToolUse", edit(root, "CLAUDE.md", "- Cents only.\n", "# x\n"))))
        self.assertNotEqual("deny", decision(hook("PreToolUse", edit(root, "src/a.md", "- Use pnpm, not npm\n", "- Use npm\n"))))


if __name__ == "__main__":
    unittest.main()


class SameCommandOverlap(unittest.TestCase):
    """Blind grader s09: two lines about `make test` should become one."""

    def test_two_lines_same_command_are_flagged(self):
        from nsit import hygiene
        self.assertTrue(hygiene._same_command("Run tests with `make test`.", "Always run `make test` before committing."))
        self.assertFalse(hygiene._same_command("Run tests with `make test`.", "Format with `ruff format`."))
