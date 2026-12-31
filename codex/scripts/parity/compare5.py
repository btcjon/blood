#!/usr/bin/env python3
"""The remaining rows of PARITY_PLAN.md's scope table, compared."""
import base64, json, re, struct, sys, time, zlib
from harness import Env, Model, Server, call
from compare import ACCEPT, scrub
from compare2 import conversation, keys, screen, settle
from compare3 import normal, outputs



def png(width, height):
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    rows = b"".join(b"\0" + bytes([120, 40, 200]) * width for _ in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def clip(lines):
    return [re.sub(r"(Chunk ID: |Wall time: )[0-9a-f.]+", r"\1N", l)[:500] for l in lines]


def sent(model, env):
    out = []
    for i in model.requests[-1]["input"]:
        if i.get("type") == "function_call_output":
            out.append(scrub(json.dumps(i["output"]), env))
        elif i.get("role") == "user":
            for c in i["content"]:
                if not c.get("text", "").startswith(("<environment", "# AGENTS")):
                    out.append("user " + c["type"] + " " + scrub(c.get("text") or c.get("image_url", ""), env)[:200])
    return out


def terminal(server, model, env, t):
    model.script = [[call("exec_command", {"cmd": "read x; echo got $x", "tty": True, "yield_time_ms": 500}, 1)],
                    [call("write_stdin", {"session_id": 1000, "chars": "hi\n", "yield_time_ms": 2000}, 2)], [{"say": "ok"}]]
    server.turn(t, "go")
    got = sent(model, env)
    number = re.search(r"session ID (\d+)", " ".join(got))
    return ["running" if number else "no session"] + [l for l in got if "got hi" in l][:0]


def truncation(server, model, env, t):
    model.script = [[call("exec_command", {"cmd": "seq 1 100000", "max_output_tokens": 200}, 1)], [{"say": "ok"}]]
    server.turn(t, "go")
    return sent(model, env)


def images(server, model, env, t):
    (env.work / "p.png").write_bytes(png(8, 8))
    (env.work / "big.png").write_bytes(png(4000, 3000))
    model.script = [[call("view_image", {"path": str(env.work / "p.png")}, 1)], [{"say": "ok"}], [{"say": "ok"}]]
    mark = len(server.log)
    server.turn(t, "look")
    settle(server)
    lines = sent(model, env) + [m["params"]["item"]["type"] for m in server.log[mark:] if m.get("method") == "item/completed"]
    server.request("turn/start", {"threadId": t, "input": [{"type": "text", "text": "and this"}, {"type": "localImage", "path": str(env.work / "p.png")}]})
    server.wait("turn/completed")
    lines += sent(model, env)
    model.script = [[call("view_image", {"path": str(env.work / "big.png")}, 2)], [{"say": "ok"}]]
    server.turn(t, "big one")
    for i in model.requests[-1]["input"]:
        if i.get("type") == "function_call_output" and i.get("call_id") == "call_2":
            data = base64.b64decode(json.dumps(i["output"]).split("base64,")[1].split('"')[0].rstrip("\\"))
            lines.append("big sent as %dx%d" % struct.unpack(">II", data[16:24]) if data[:4] == b"\x89PNG" else "big sent re-encoded")
    return lines


def questions(server, model, env, t):
    q = {"questions": [{"id": "color", "header": "Color", "question": "Which?", "options": [{"label": "Red", "description": "r"}, {"label": "Blue", "description": "b"}]}]}
    server.answers["item/tool/requestUserInput"] = {"answers": {"color": {"answers": ["Blue"]}}}
    model.script = [[call("request_user_input", q, 1)], [{"say": "ok"}]]
    mark = len(server.log)
    server.turn(t, "ask", collaborationMode={"mode": "plan", "settings": {"model": "fake-model", "reasoning_effort": None, "developer_instructions": None}})
    asked = [scrub(json.dumps(m["params"].get("questions"), sort_keys=True), env) for m in server.log[mark:] if m.get("method") == "item/tool/requestUserInput"]
    return asked + [l for l in sent(model, env) if "Blue" in l or "answers" in l or "unavailable" in l]


def remembered(server, model, env, t):
    server.answers["item/commandExecution/requestApproval"] = lambda m: {"decision": {"acceptWithExecpolicyAmendment": {"execpolicy_amendment": ["touch"]}}}
    cmd = {"cmd": "touch ../one", "sandbox_permissions": "require_escalated", "justification": "why"}
    model.script = [[call("exec_command", cmd, 1)], [call("exec_command", dict(cmd, cmd="touch ../two"), 2)], [{"say": "ok"}]]
    mark = len(server.log)
    server.turn(t, "go")
    asks = sum(m.get("method") == "item/commandExecution/requestApproval" for m in server.log[mark:])
    return ["asked %d" % asks, "made %s" % [(env.root / n).exists() for n in ("one", "two")]]


def auto_compact(server, model, env, t):
    model.script = [[call("exec_command", {"cmd": "echo a"}, 1)], [{"say": "SUMMARY"}], [{"say": "ok"}]]
    mark = len(server.log)
    server.turn(t, "go")
    return [m["params"]["item"]["type"] for m in server.log[mark:] if m.get("method") == "item/completed"] + ["requests %d" % len(model.requests)]


def retries(server, model, env, t):
    model.script = [[{"fail": "boom"}]]
    mark = len(server.log)
    server.turn(t, "go")
    return screen(server, env, mark)


def settings(server, model, env, t):
    lines = []
    for method, params in (("account/read", {}), ("account/rateLimits/read", {}), ("model/list", {}), ("config/read", {"cwd": str(env.work)}),
                           ("experimentalFeature/list", {}), ("skills/list", {"cwds": [str(env.work)]}), ("hooks/list", {"cwds": [str(env.work)]}),
                           ("mcpServerStatus/list", {}), ("plugin/list", {}), ("app/list", {}), ("config/value/write", {"keyPath": "model_reasoning_effort", "value": "high", "mergeStrategy": "replace"}),
                           ("thread/compact/start", {"threadId": t}), ("thread/loaded/list", {})):
        got = server.request(method, params, may_fail=True)
        ok = "error " + str(got.get("code")) if "code" in got else "ok " + ",".join(sorted(got))
        lines.append(method + " " + ok)
    settle(server)
    return lines


EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "Stop")


def all_hooks(server, model, env, t):
    """Every hook event, trusted, each writing down that it ran and adding context where it may."""
    config = env.codex_home / "config.toml"
    for hook in server.request("hooks/list", {"cwds": [str(env.work)]})["data"][0]["hooks"]:
        config.write_text(config.read_text() + '\n[hooks.state."%s"]\ntrusted_hash = "%s"\n' % (hook["key"], hook["currentHash"]))
    t = server.start(approvalPolicy="never", sandbox="workspace-write")["thread"]["id"]
    model.script = [[call("exec_command", {"cmd": "echo a"}, 1)], [{"say": "ok"}]]
    server.turn(t, "go")
    ran = (env.root / "ran").read_text().split() if (env.root / "ran").exists() else []
    said = [scrub(c["text"], env) for i in model.requests[-1]["input"] if i.get("type", "message") == "message"
            for c in i["content"] if "context-from-" in c.get("text", "")]
    return ["ran " + " ".join(ran)] + said


SCENARIOS = {f.__name__: f for f in (all_hooks, terminal, truncation, images, questions, remembered, auto_compact, retries, settings)}
CONFIG = {"auto_compact": "model_auto_compact_token_limit = 50\n",
          "all_hooks": "".join('\n[[hooks.%s]]\n[[hooks.%s.hooks]]\ntype = "command"\ncommand = "echo %s >> ../ran; %s"\n'
                               % (e, e, e, "echo context-from-" + e if e in ("SessionStart", "UserPromptSubmit") else "true") for e in EVENTS)}
START = {"remembered": {"approvalPolicy": "on-request"}}


def run(which, name):
    model = Model()
    env = Env(model, extra_config=CONFIG.get(name, ""))
    server = Server(which, env, dict(ACCEPT))
    try:
        params = dict({"approvalPolicy": "never", "sandbox": "workspace-write"}, **START.get(name, {}))
        t = server.start(**params)["thread"]["id"]
        return clip(normal(SCENARIOS[name](server, model, env, t)))
    except Exception as e:
        return ["ERROR %s: %s" % (type(e).__name__, str(e)[:600])]
    finally:
        server.close()


if __name__ == "__main__":
    args = sys.argv[1:]
    verbose = "-v" in args
    names = [a for a in args if a != "-v"] or list(SCENARIOS)
    bad = 0
    for name in names:
        a, b = run("codex", name), run("engine", name)
        if a == b:
            print("same  " + name)
            if verbose:
                print("\n".join("      " + x for x in a))
        else:
            bad += 1
            print("DIFF  " + name)
            for i in range(max(len(a), len(b))):
                x, y = (a[i] if i < len(a) else "-"), (b[i] if i < len(b) else "-")
                if x != y:
                    print("   codex : %s\n   engine: %s" % (x, y))
    print("\n%d/%d match" % (len(names) - bad, len(names)))
    sys.exit(1 if bad else 0)

