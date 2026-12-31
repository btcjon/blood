#!/usr/bin/env python3
"""Command-line subcommands: codex and blood-engine, same steps, compared."""
import json, re, subprocess, sys
from pathlib import Path
from harness import Env, Model, CODEX, ENGINE


def cli(exe, env, *args, cwd=None):
    r = subprocess.run([exe, *args], cwd=cwd or env.work, env=env.vars, capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, timeout=60)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def clean(text, env):
    text = text.replace(str(env.root), "$R").replace("codex mcp", "X mcp").replace("blood-engine mcp", "X mcp")
    return re.sub(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", "ID", text)


def mcp(exe, env, model):
    out = []
    for args in (["list"], ["add", "t", "--env", "A=1", "--", "echo", "x", "y"], ["add", "h", "--url", "https://example.invalid/mcp", "--bearer-token-env-var", "TOK"],
                 ["list"], ["get", "t"], ["get", "h"], ["remove", "t"], ["remove", "nope"], ["get", "nope"], ["list"]):
        code, stdout, stderr = cli(exe, env, "mcp", *args)
        out.append("%s rc=%d\n%s" % (" ".join(args), code, clean(stdout or stderr, env)))
    return out


def sandbox(exe, env, model):
    out = []
    for script in ("echo hi", "touch inside", "touch ../outside", "cat /etc/hosts | head -1", "exit 3"):
        code, stdout, stderr = cli(exe, env, "sandbox", "--", "/bin/sh", "-c", script)
        out.append("%s rc=%d %s %s" % (script, code, clean(stdout, env), "denied" if "not permitted" in stderr else ""))
    return out


def events(stdout):
    out = []
    for line in stdout.splitlines():
        e = json.loads(line)
        item = e.get("item", {})
        if item.get("type") == "error":
            continue  # codex warns that the fake model has no metadata
        out.append("%s %s %s" % (e["type"], item.get("type", ""), item.get("text", "")))
    return out


def exec_sessions(exe, env, model):
    out = []
    ids = []
    for args in (["exec", "--json", "one"], ["exec", "resume", "--last", "--json", "two"], ["exec", "fork", "ID", "--json", "three"]):
        model.script = [[{"say": args[-1].upper()}]]
        args = [ids[0] if a == "ID" else a for a in args]
        code, stdout, stderr = cli(exe, env, *args)
        lines = events(stdout) if code == 0 else [clean(stderr, env)[-300:]]
        ids += [json.loads(l)["thread_id"] for l in stdout.splitlines() if '"thread.started"' in l]
        said = [c.get("text") for i in model.requests[-1]["input"] if i.get("role") == "user" for c in i["content"]
                if not c.get("text", "").startswith(("<", "#"))]
        out.append("rc=%d %s users=%s" % (code, lines, said))
    out.append("ids: resume keeps=%s fork changes=%s" % (ids[1:2] == ids[:1], bool(ids[2:]) and ids[2] != ids[0]))
    for verb in ("archive", "unarchive"):
        code, stdout, stderr = cli(exe, env, verb, ids[0])
        out.append("%s rc=%d %s" % (verb, code, clean(stdout or stderr, env)))
    code, stdout, stderr = cli(exe, env, "archive", "missing")
    out.append("archive missing rc=%d %s" % (code, stderr))
    return out


def review(exe, env, model):
    (env.work / "a.txt").write_text("x\n")
    finding = json.dumps({"findings": [], "overall_explanation": "looks fine"})
    out = []
    for args in (["review", "--uncommitted"], ["exec", "review", "--uncommitted", "--json"]):
        model.script = [[{"say": finding}]]
        code, stdout, stderr = cli(exe, env, *args)
        out.append("%s rc=%d %s" % (" ".join(args), code, events(stdout) if "--json" in args else clean(stdout, env)))
    return out


SCENARIOS = {f.__name__: f for f in (mcp, sandbox, exec_sessions, review)}


def run(exe, name):
    model = Model()
    env = Env(model)
    try:
        return SCENARIOS[name](exe, env, model)
    except Exception as e:
        return ["ERROR %s: %s" % (type(e).__name__, str(e)[:600])]


if __name__ == "__main__":
    bad = 0
    names = sys.argv[1:] or list(SCENARIOS)
    for name in names:
        a, b = run(CODEX, name), run(ENGINE, name)
        if a == b:
            print("same  " + name)
        else:
            bad += 1
            print("DIFF  " + name)
            for i in range(max(len(a), len(b))):
                x, y = (a[i] if i < len(a) else "-"), (b[i] if i < len(b) else "-")
                if x != y:
                    print("   codex : %s\n   engine: %s" % (x, y))
    print("\n%d/%d match" % (len(names) - bad, len(names)))
    sys.exit(1 if bad else 0)
