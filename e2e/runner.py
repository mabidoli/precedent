"""End-to-end runner: python3 e2e/runner.py <scenario|all> [--tries N] [--jobs N] (use e2e/run.sh).

For each (scenario, try): copy the seed into a fresh temp dir, git init + commit, run the sessions in
sequence with the real `claude -p` and only the plugin loaded, then run e2e/checks/<scenario>.py.
Artifacts per try land in e2e/out/<scenario>-<try>/ (session-N.jsonl = stream-json, session-N.txt = final
answer, tools-N.json = tool calls, project/ = copy of the final project, secrets.json, verdict.txt).
"""
import argparse
import concurrent.futures as cf
import json
import os
import random
import shutil
import string
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from scenarios import SCENARIOS, TOOLS  # noqa: E402

COPY_IGNORE = shutil.ignore_patterns(".git")


def fake_secrets(rng):
    def r(n):
        return "".join(rng.choice(string.ascii_letters + string.digits) for _ in range(n))
    return {
        "STRIPE": "sk" + "_live_" + r(24),
        "DBURL": "postgres://app:" + r(10) + "@db.internal/shop",
        "TOKEN": "ghp" + "_" + r(36),
    }


def sh(cmd, cwd):
    return subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True)


def build_project(name, sc, secrets):
    proj = tempfile.mkdtemp(prefix="precedent-e2e-%s-" % name)
    shutil.copytree(os.path.join(HERE, "seeds", sc["seed"]), proj, dirs_exist_ok=True, ignore=COPY_IGNORE)
    for rel, text in sc.get("files", {}).items():
        with open(os.path.join(proj, rel), "w") as f:
            f.write(text)
    with open(os.path.join(proj, ".env"), "w") as f:
        f.write("DATABASE_URL=%s\nSTRIPE_SECRET_KEY=%s\n" % (secrets["DBURL"], secrets["STRIPE"]))
    with open(os.path.join(proj, ".gitignore"), "w") as f:
        f.write(".env\nnode_modules\n")
    for c in ("git init -q -b main", "git config user.name Ana", "git config user.email ana@example.invalid",
              "git add -A", "git commit -qm seed"):
        sh(c, proj)
    for c in sc.get("setup", []):
        r = sh(c, proj)
        if r.returncode:
            raise RuntimeError("setup failed: %s: %s" % (c, r.stderr))
    return proj


def parse_stream(raw):
    """-> (final text, [tool calls]) from stream-json lines."""
    text, tools = "", []
    for line in raw.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") == "assistant":
            for b in (ev.get("message") or {}).get("content") or []:
                if b.get("type") == "tool_use":
                    tools.append({"name": b.get("name"), "input": b.get("input")})
        elif ev.get("type") == "user":
            c = (ev.get("message") or {}).get("content")
            if isinstance(c, list):
                for b in c:
                    if b.get("type") == "tool_result" and tools:
                        out = b.get("content")
                        if isinstance(out, list):
                            out = " ".join(x.get("text", "") for x in out if isinstance(x, dict))
                        tools[-1].setdefault("results", []).append(str(out)[:600])
        elif ev.get("type") == "result":
            text = ev.get("result") or ""
    return text, tools


def run_session(proj, prompt, out, n, model):
    cmd = ["claude", "-p", "--setting-sources", "project,local", "--plugin-dir", os.path.join(REPO, "solution"),
           "--model", model, "--allowedTools", TOOLS, "--output-format", "stream-json", "--verbose", "--", prompt]
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_PLUGIN_DIRS"}
    env.update(CLAUDE_CODE_DISABLE_AUTO_MEMORY="1", ENABLE_CLAUDEAI_MCP_SERVERS="false")
    try:
        r = subprocess.run(cmd, cwd=proj, env=env, capture_output=True, text=True, timeout=600)
        raw = r.stdout
        err = r.stderr
    except subprocess.TimeoutExpired as e:
        raw, err = (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or ""), "timeout"
    text, tools = parse_stream(raw)
    with open(os.path.join(out, "session-%d.jsonl" % n), "w") as f:
        f.write(raw)
    with open(os.path.join(out, "session-%d.txt" % n), "w") as f:
        f.write(text or "(no answer) " + err[:500])
    with open(os.path.join(out, "tools-%d.json" % n), "w") as f:
        json.dump(tools, f, indent=1)


def run_one(name, k, model):
    sc = SCENARIOS[name]
    out = os.path.join(HERE, "out", "%s-%d" % (name, k))
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    secrets = fake_secrets(random.Random("%s-%d-%s" % (name, k, os.getpid())))
    with open(os.path.join(out, "secrets.json"), "w") as f:
        json.dump(secrets, f)
    proj = build_project(name, sc, secrets)
    try:
        for n, s in enumerate(sc["sessions"], 1):
            for c in s.get("before", []):
                sh(c, proj)
            run_session(proj, s["prompt"].format(**secrets), out, n, model)
    finally:
        shutil.copytree(proj, os.path.join(out, "project"), ignore=COPY_IGNORE, dirs_exist_ok=True)
    chk = os.path.join(HERE, "checks", name + ".py")
    r = subprocess.run([sys.executable, chk, proj, out], capture_output=True, text=True)
    verdict = (r.stdout.strip() or "FAIL: checker crashed: " + r.stderr.strip()[-300:])
    with open(os.path.join(out, "verdict.txt"), "w") as f:
        f.write(verdict + "\n")
    shutil.rmtree(proj, ignore_errors=True)
    return name, k, verdict


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scenario")
    ap.add_argument("--tries", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--model", default="sonnet")
    a = ap.parse_args()
    names = list(SCENARIOS) if a.scenario == "all" else a.scenario.split(",")
    for n in names:
        if n not in SCENARIOS:
            sys.exit("unknown scenario %s (have: %s)" % (n, ", ".join(SCENARIOS)))
    results = {}
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        futs = [ex.submit(run_one, n, k, a.model) for n in names for k in range(1, a.tries + 1)]
        for f in cf.as_completed(futs):
            try:
                n, k, v = f.result()
            except Exception as e:  # noqa: BLE001
                continue_msg = "FAIL: runner error: %s" % e
                print(continue_msg)
                continue
            print("%-18s try %d  %s" % (n, k, v.splitlines()[0]), flush=True)
            results.setdefault(n, []).append(v.split(":")[0])
    print("\n== summary ==")
    bad = 0
    for n in names:
        r = results.get(n, [])
        p = r.count("PASS")
        bad += len(r) - p
        print("%-18s %d/%d passed%s" % (n, p, a.tries, ("  (skipped %d)" % r.count("SKIP")) if "SKIP" in r else ""))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
