import json
import os
import unittest

from tests.helpers import bash, context, fake_key, hook, make_project, nsit, payload
from nsit import capture


def meta(root):
    with open(os.path.join(root, ".claude", "precedent", "meta.json")) as f:
        return json.load(f)


def prompt(root, text, **kw):
    return hook("UserPromptSubmit", payload("UserPromptSubmit", root, prompt=text, **kw))


def fail(root, cmd, error="Exit code 1\nboom", **kw):
    return hook("PostToolUseFailure", bash(root, cmd, event="PostToolUseFailure", error=error, **kw))


def ok(root, cmd, **kw):
    return hook("PostToolUse", bash(root, cmd, event="PostToolUse", tool_response={"stdout": "ok"}, **kw))


def stop(root, **kw):
    return hook("Stop", payload("Stop", root, **kw))


class Detect(unittest.TestCase):
    def test_decisions(self):
        for t in ("Maya asked us to hold off on webhooks until Q1", "always use pnpm here", "let's go with Postgres because it is boring"):
            self.assertEqual(capture.detect(t), "decision", t)

    def test_corrections(self):
        for t in ("I told you to use pnpm", "no, use the cart helper", "that's wrong, stop doing that"):
            self.assertEqual(capture.detect(t), "correction", t)

    def test_neutral(self):
        for t in ("rename total to cartTotal", "ok", "/clear"):
            self.assertIsNone(capture.detect(t), t)

    def test_fingerprint(self):
        self.assertEqual(capture.fingerprint("cd x && npm test -- --watch")[:2], ("npm", "test"))
        self.assertEqual(capture.fingerprint("pnpm run test:unit")[:2], ("pnpm", "test:unit"))
        self.assertEqual(capture.fingerprint("FOO=1 make build")[:2], ("make", "build"))


class Prompt(unittest.TestCase):
    def test_decision_pending_without_prompt_text(self):
        root = make_project({"CLAUDE.md": "# x\n"})
        text = "Maya asked us to hold off on webhooks until Q1 SECRETPHRASE"
        out = prompt(root, text)
        self.assertIn("precedent add", context(out))
        m = meta(root)
        self.assertEqual(m["pending"][0]["kind"], "decision")
        self.assertNotIn("SECRETPHRASE", json.dumps(m))

    def test_neutral_prompt_silent(self):
        root = make_project()
        self.assertIsNone(prompt(root, "rename total() to cartTotal()"))

    def test_correction_counts_break(self):
        root = make_project({"CLAUDE.md": "# x\n"})
        self.assertEqual(nsit(root, "add", "Use pnpm, not npm for installs", "--why", "lockfile", "--source", "chat").returncode, 0)
        rid = list(meta(root)["items"])[0]
        out = prompt(root, "I told you already: use pnpm not npm for installs")
        self.assertIn(rid, context(out))
        self.assertEqual(meta(root)["items"][rid]["breaks"], 1)
        self.assertEqual(meta(root)["pending"][0]["kind"], "correction")


class Failures(unittest.TestCase):
    def test_fingerprint_only(self):
        root = make_project()
        out = fail(root, "npm test", error="Exit code 1\nnpm ERR! use test:unit " + fake_key())
        self.assertIn("precedent add", context(out))
        raw = open(os.path.join(root, ".claude", "precedent", "meta.json")).read()
        self.assertNotIn(fake_key(), raw)
        f = meta(root)["failures"][0]
        self.assertEqual((f["program"], f["sub"]), ("npm", "test"))
        self.assertLessEqual(len(f["error"]), 60)

    def test_non_bash_ignored(self):
        root = make_project()
        p = payload("PostToolUseFailure", root, tool_name="Edit", tool_input={"file_path": "x"}, error="bad")
        self.assertIsNone(hook("PostToolUseFailure", p))

    def test_success_after_failure_makes_lesson(self):
        root = make_project()
        fail(root, "npm test")
        out = ok(root, "pnpm test")
        c = context(out)
        self.assertIn("npm test", c)
        self.assertIn("pnpm test", c)
        self.assertIn("--match-tool Bash", c)
        self.assertEqual(meta(root)["pending"][-1]["kind"], "lesson")

    def test_runner_variant_and_flags(self):
        root = make_project()
        fail(root, "npm test")
        self.assertIn("test:unit", context(ok(root, "npm run test:unit")))
        root = make_project()
        fail(root, "make build")
        self.assertIn("make build", context(ok(root, "make build -j1")))

    def test_unrelated_success_silent(self):
        root = make_project()
        fail(root, "npm test")
        self.assertIsNone(ok(root, "ls -la"))
        self.assertIsNone(ok(root, "npm test"))  # same command again is not a lesson


class StopGate(unittest.TestCase):
    def test_no_pending_no_block(self):
        self.assertIsNone(stop(make_project()))

    def test_blocks_once_then_never(self):
        root = make_project()
        prompt(root, "from now on use pnpm", prompt_id="p1")
        out = stop(root)
        self.assertEqual(out["decision"], "block")
        self.assertIn("precedent", out["reason"])
        self.assertIsNone(stop(root))
        prompt(root, "from now on use pnpm", prompt_id="p1")  # same candidate again
        self.assertIsNone(stop(root))

    def test_stop_hook_active_never_blocks(self):
        root = make_project()
        prompt(root, "never use npm")
        self.assertIsNone(stop(root, stop_hook_active=True))
        self.assertEqual(stop(root)["decision"], "block")

    def test_recording_resolves(self):
        root = make_project({"CLAUDE.md": "# x\n"})
        prompt(root, "never use npm")
        self.assertEqual(nsit(root, "add", "Use pnpm", "--why", "lockfile", "--source", "chat",
                                      "--match-tool", "Bash", "--match", "npm").returncode, 0)  # --match: cli.py only saves the cleared pending then
        self.assertIsNone(stop(root))

    def test_dismiss_resolves(self):
        root = make_project()
        prompt(root, "never use npm")
        nsit(root, "dismiss")
        self.assertIsNone(stop(root))

    def test_lesson_blocks(self):
        root = make_project()
        fail(root, "npm test")
        ok(root, "pnpm test")
        out = stop(root)
        self.assertIn("lesson", out["reason"])


if __name__ == "__main__":
    unittest.main()


class AgainIsNotAlwaysACorrection(unittest.TestCase):
    def test_plain_again_is_not_a_correction(self):
        from nsit import capture
        self.assertNotEqual("correction", capture.detect("commit it again"))
        self.assertNotEqual("correction", capture.detect("run the tests again please"))

    def test_you_did_it_again_is(self):
        from nsit import capture
        self.assertEqual("correction", capture.detect("you used npm again"))
        self.assertEqual("correction", capture.detect("npm again?!"))


class ReplayFindings(unittest.TestCase):
    """Phrasings found by replaying real prompt history (aggregate only, no quotes kept)."""

    def test_standing_scope_openers_are_rules(self):
        for t in ["whenever you touch the api, run the contract tests",
                  "for future reference the staging db is read only",
                  "Save this as a lesson: npm ci, not npm install",
                  "from here on the changelog lives in docs/",
                  "tests should only hit the local stack"]:
            self.assertEqual(capture.detect(t), "decision", t)

    def test_not_rules(self):
        for t in ["I don't know why this fails, can you check",
                  "wait until it finishes then tell me",
                  "I don't think that's the file"]:
            self.assertIsNone(capture.detect(t), t)

    def test_long_task_text_is_not_a_weak_rule(self):
        self.assertIsNone(capture.detect("Please do the migration because the old one broke. " * 15))

    def test_loop_fingerprint_finds_the_real_command(self):
        prog, sub, rest, flags = capture.fingerprint("for f in *.py; do python3 -m pytest $f; done")
        self.assertEqual((prog, sub), ("python3", "pytest"))
        self.assertNotIn("done", rest)


class JudgeLostRules(unittest.TestCase):
    def test_btw_and_portuguese_conventions_are_caught(self):
        self.assertEqual("decision", capture.detect("add a clear command. new commands get listed in the README btw"))
        self.assertEqual("decision", capture.detect("Em tests/integration precisamos do '# slow' na primeira linha, só lá."))
        self.assertEqual("correction", capture.detect("para de editar generated/ na mão, já falei duas vezes."))
        self.assertIsNone(capture.detect("vai até a pasta src e roda o build"))
