#!/usr/bin/env python3
"""Sessions, control and daily-use requests on both servers, compared.

    compare2.py [-v]
"""
import json, os, re, sys, time
from pathlib import Path
from harness import Env, Model, Server, call, ROOT
from compare import ACCEPT, KNOWN, scrub, shape, diff

MCP_FAKE = str(ROOT / "scripts" / "parity" / "mcp_echo.py")


def conversation(model, env):
    """What the model was last sent, without instructions that differ by design."""
    out = []
    for item in model.requests[-1]["input"]:
        kind = item.get("type", "message")
        if kind == "message":
            text = " | ".join(c.get("text", "") for c in item.get("content", []))
            if item.get("role") == "developer" or text.startswith(("# AGENTS.md", "<environment_context>")):
                continue
            out.append("%s: %s" % (item.get("role"), scrub(text, env)[:300]))
        elif kind == "function_call_output":
            out.append("output: " + scrub(json.dumps(item["output"]), env)[:200])
        elif kind != "reasoning":
            out.append(kind)
    return out


def keys(value, depth=2):
    """The shape of a reply: key names and value kinds, not values."""
    if isinstance(value, dict):
        if depth == 0:
            return "{}"
        return {k: keys(v, depth - 1) for k, v in sorted(value.items())}
    if isinstance(value, list):
        return [keys(value[0], depth - 1)] if value else []
    return type(value).__name__


def screen(server, env, mark):
    return [scrub(s, env) for s in (shape(m) for m in server.log[mark:]) if s]


def settle(server):
    try:
        while True:
            server._next(0.4)
    except Exception:
        pass


def interrupt(server, model, env, t):
    model.script = [[{"say": "first"}, {"sleep": 4}]]
    started = server.request("turn/start", {"threadId": t, "input": [{"type": "text", "text": "slow one"}]})
    server.wait("item/agentMessage/delta")
    time.sleep(0.4)
    mark = len(server.log)
    reply = server.request("turn/interrupt", {"threadId": t, "turnId": started["turn"]["id"]})
    done = server.wait("turn/completed")
    lines = screen(server, env, mark) + [json.dumps(reply), done["turn"]["status"]]
    model.script = []
    server.turn(t, "after")
    return lines + conversation(model, env)


def interrupt_command(server, model, env, t):
    model.script = [[call("exec_command", {"cmd": "sleep 20", "yield_time_ms": 30000}, 1)]]
    started = server.request("turn/start", {"threadId": t, "input": [{"type": "text", "text": "run"}]})
    server.wait("item/started")
    time.sleep(1.2)
    server.request("turn/interrupt", {"threadId": t, "turnId": started["turn"]["id"]})
    done = server.wait("turn/completed", 15)
    model.script = []
    server.turn(t, "after")
    return [done["turn"]["status"]] + [l for l in conversation(model, env) if not l.startswith("output")]


def steer(server, model, env, t):
    model.script = [[{"say": "working"}, {"sleep": 1.5}], [{"say": "steered"}]]
    started = server.request("turn/start", {"threadId": t, "input": [{"type": "text", "text": "start"}]})
    server.wait("item/agentMessage/delta")
    reply = server.request("turn/steer", {"threadId": t, "expectedTurnId": started["turn"]["id"],
                                          "input": [{"type": "text", "text": "also this"}]})
    server.wait("turn/completed")
    return [str(sorted(reply))] + conversation(model, env)


def compact(server, model, env, t):
    model.script = [[{"say": "answer one"}]]
    server.turn(t, "question one")
    model.script = [[{"say": "SUMMARY OF WORK"}]]
    mark = len(server.log)
    server.request("thread/compact/start", {"threadId": t})
    server.wait("turn/completed")
    settle(server)
    # codex repeats its token counter here; the number of repeats is not behaviour
    lines = [l for l in screen(server, env, mark) if "agentMessage" not in l and "tokenUsage" not in l]
    model.script = []
    server.turn(t, "question two")
    return lines + conversation(model, env)


def listing(server, model, env, t):
    server.turn(t, "remember me")
    out = []
    for method, params in [
        ("thread/list", {}), ("thread/read", {"threadId": t, "includeTurns": True}), ("thread/loaded/list", {}),
        ("account/read", {}), ("skills/list", {}), ("mcpServerStatus/list", {}), ("collaborationMode/list", {}),
        ("thread/goal/get", {"threadId": t}), ("thread/name/set", {"threadId": t, "name": "My name"}),
        ("thread/goal/set", {"threadId": t, "objective": "obj", "status": "paused"}), ("thread/goal/clear", {"threadId": t}),
        ("thread/archive", {"threadId": t}), ("thread/unarchive", {"threadId": t}),
    ]:
        result = server.request(method, params, may_fail=True)
        if method == "thread/list":
            data = result.get("data", [])
            out.append("list %s" % [(d["preview"], d["name"]) for d in data])
        elif method == "thread/read":
            turns = result["thread"]["turns"]
            out.append("read %s" % [(u["status"], [i["type"] for i in u["items"]]) for u in turns])
        elif method == "thread/loaded/list":
            out.append("loaded %d" % len(result["data"]))
        elif method in ("account/read", "skills/list"):
            out.append("%s %s" % (method, sorted(result)))
        else:
            out.append("%s %s" % (method, json.dumps(keys(result), sort_keys=True)))
    return out


def resume(server, model, env, t, restart):
    model.script = [[{"say": "stored"}]]
    server.turn(t, "first life")
    server.close()
    again = restart()
    result = again.request("thread/resume", {"threadId": t})
    lines = ["turns %s" % [u["status"] for u in result["thread"]["turns"]]]
    model.script = []
    again.turn(t, "second life")
    lines += conversation(model, env)
    fork = again.request("thread/fork", {"threadId": t})["thread"]
    lines.append("fork from original %s" % (fork["forkedFromId"] == t))
    again.turn(fork["id"], "in the fork")
    lines += conversation(model, env)
    again.close()
    return lines


def user_shell(server, model, env, t):
    mark = len(server.log)
    server.request("thread/shellCommand", {"threadId": t, "command": "echo typed by user"})
    server.wait("turn/completed")
    lines = [l for l in screen(server, env, mark) if "Delta" not in l]
    model.script = []
    server.turn(t, "next")
    return lines + [re.sub(r"Duration: [\d.]+ seconds", "Duration: T", l) for l in conversation(model, env)]


def mcp(server, model, env, t):
    model.script = [[{"type": "function_call", "name": "say", "namespace": "mcp__echo", "call_id": "call_1", "arguments": '{"text": "ping"}'}], [{"say": "ok"}]]
    mark = len(server.log)
    server.turn(t, "use the tool")
    lines = [l for l in screen(server, env, mark) if "mcpToolCall" in l or "completed" in l]
    lines += [re.sub(r"Wall time: [\d.]+", "Wall time: T", l) for l in conversation(model, env) if l.startswith(("output", "function"))]
    status = server.request("mcpServerStatus/list", {})["data"]
    lines.append("servers %s" % [(s["name"], sorted(s["tools"])) for s in status])
    return lines


def trusted_hooks(server, model, env, t):
    hook = server.request("hooks/list", {"cwds": [str(env.work)]})["data"][0]["hooks"][0]
    path = env.codex_home / "config.toml"
    path.write_text(path.read_text() + '\n[hooks.state."%s"]\ntrusted_hash = "%s"\n' % (hook["key"], hook["currentHash"]))
    listed = server.request("hooks/list", {"cwds": [str(env.work)]})["data"][0]["hooks"][0]
    fresh = server.request("thread/start", {"cwd": str(env.work)})["thread"]["id"]
    model.script = [[call("exec_command", {"cmd": "echo blocked-word"}, 1)], [{"say": "ok"}]]
    server.turn(fresh, "try it")
    out = [l for l in conversation(model, env) if l.startswith("output")]
    return [listed["trustStatus"], hook["currentHash"]] + ["blocked %s" % any("no thanks" in l for l in out)]


def mcp_never(server, model, env, t):
    model.script = [[{"type": "function_call", "name": "say", "namespace": "mcp__echo", "call_id": "c1", "arguments": '{"text":"ping"}'}], [{"say": "ok"}]]
    server.turn(t, "use it", approvalPolicy="never")
    return [re.sub(r"Wall time: [\d.]+", "Wall time: T", l) for l in conversation(model, env)]


def hooks(server, model, env, t):
    model.script = [[call("exec_command", {"cmd": "echo blocked-word"}, 1)], [{"say": "ok"}]]
    server.turn(t, "try it")
    return [l for l in conversation(model, env) if l.startswith("output")]


HOOK_CONFIG = """
[[hooks.PreToolUse]]
matcher = "Bash"
[[hooks.PreToolUse.hooks]]
type = "command"
command = "echo 'no thanks' >&2; exit 2"
"""

SCENARIOS = {
    "interrupt": (interrupt, ""),
    "interrupt_command": (interrupt_command, ""),
    "steer": (steer, ""),
    "compact": (compact, ""),
    "listing": (listing, ""),
    "resume_fork": (resume, ""),
    "user_shell": (user_shell, ""),
    "mcp": (mcp, '\n[mcp_servers.echo]\ncommand = "python3"\nargs = ["-I", "%s"]\n' % MCP_FAKE),
    "hooks": (hooks, HOOK_CONFIG),
    "trusted_hooks": (trusted_hooks, HOOK_CONFIG),
    "mcp_never": (mcp_never, '\n[mcp_servers.echo]\ncommand = "python3"\nargs = ["-I", "%s"]\n' % MCP_FAKE),
}


def run(which, name):
    body, config = SCENARIOS[name]
    model = Model()
    env = Env(model)
    if config:
        # Keys before the first table header belong to the root, so tables go last.
        path = env.codex_home / "config.toml"
        path.write_text(path.read_text() + config)
    server = Server(which, env, ACCEPT)
    servers = [server]

    def restart():
        servers.append(Server(which, env, ACCEPT))
        return servers[-1]

    try:
        t = server.start(approvalPolicy="on-request", sandbox="workspace-write")["thread"]["id"]
        if name == "resume_fork":
            return body(server, model, env, t, restart)
        return body(server, model, env, t)
    finally:
        for s in servers:
            s.close()
        model.server.shutdown()


if __name__ == "__main__":
    verbose = "-v" in sys.argv
    names = [a for a in sys.argv[1:] if a != "-v"] or list(SCENARIOS)
    failed = []
    for name in names:
        results = {}
        for which in ("codex", "engine"):
            try:
                results[which] = run(which, name)
            except Exception as error:
                results[which] = ["ERROR %r" % (error,)]
        d = diff(results["codex"], results["engine"])
        print("%s %s" % ("same " if not d else "DIFF ", name))
        if d:
            failed.append(name)
            if verbose:
                print("\n".join("    " + l[:500] for l in d))
    print("\n%d/%d match" % (len(names) - len(failed), len(names)))
    sys.exit(1 if failed else 0)
