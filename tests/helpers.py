"""Test helpers shared by every lane. Run all tests: python3 -m unittest discover -s tests -t .

make_project() builds a throwaway git project; hook() runs the real dispatcher on a payload
built from the captured fixtures in tests/fixtures/, exactly as Claude Code would call it.
Never put a literal fake secret in a test file (./check would FAIL): build it at runtime,
e.g. fake_key() below.
"""
import copy
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOLUTION = os.path.join(ROOT, "solution")
FIX = os.path.join(ROOT, "tests", "fixtures")
sys.path.insert(0, SOLUTION)


def fake_key():
    return "sk" + "-ant-" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6"


def make_project(files=None, commit=True):
    d = tempfile.mkdtemp(prefix="nsit-test-")
    subprocess.run(["git", "init", "-q", "-b", "main", d], check=True)
    subprocess.run(["git", "-C", d, "config", "user.name", "Tester"], check=True)
    subprocess.run(["git", "-C", d, "config", "user.email", "t@example.invalid"], check=True)
    for rel, text in (files or {}).items():
        p = os.path.join(d, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)
    if commit:
        subprocess.run(["git", "-C", d, "add", "-A"], check=True)
        subprocess.run(["git", "-C", d, "commit", "-qm", "init", "--allow-empty"], check=True)
    return d


def git(root, *args):
    return subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True, check=True).stdout


def payload(event, root, session="s1", **over):
    """A real captured payload for `event`, pointed at `root`, with fields overridden."""
    with open(os.path.join(FIX, event + ".json")) as f:
        p = json.load(f)
    p = copy.deepcopy(p)
    p["cwd"] = root
    p["session_id"] = session
    p.update(over)
    return p


def bash(root, command, event="PreToolUse", **over):
    return payload(event, root, tool_name="Bash", tool_input={"command": command, "description": ""}, **over)


def edit(root, rel, new_string, old_string="", tool="Edit", event="PreToolUse", **over):
    ti = {"file_path": os.path.join(root, rel)}
    if tool == "Write":
        ti["content"] = new_string
    else:
        ti.update(old_string=old_string, new_string=new_string)
    return payload(event, root, tool_name=tool, tool_input=ti, **over)


def hook(event, p, root=None):
    """Run the dispatcher as a subprocess (the real path). Returns parsed JSON or None."""
    env = dict(os.environ, CLAUDE_PROJECT_DIR=root or p.get("cwd", ""), NSIT_DEBUG="1")
    r = subprocess.run([sys.executable, os.path.join(SOLUTION, "nsit", "hook.py"), event],
                       input=json.dumps(p), capture_output=True, text=True, env=env)
    if r.returncode != 0:
        raise AssertionError("hook crashed: " + r.stderr)
    return json.loads(r.stdout) if r.stdout.strip() else None


def context(out):
    return ((out or {}).get("hookSpecificOutput") or {}).get("additionalContext", "")


def decision(out):
    return ((out or {}).get("hookSpecificOutput") or {}).get("permissionDecision")


def nsit(root, *args):
    env = dict(os.environ, CLAUDE_PROJECT_DIR=root)
    return subprocess.run([os.path.join(SOLUTION, "bin", "precedent")] + list(args), capture_output=True, text=True, env=env)
