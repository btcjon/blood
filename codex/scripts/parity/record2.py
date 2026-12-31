#!/usr/bin/env python3
import json, sys, time
from harness import *

def outputs(model):
    return [i["output"] for i in model.requests[-1]["input"] if i.get("type") == "function_call_output"]

def run(title, steps, policy="on-request", sandbox="workspace-write", answers=None, show=()):
    model = Model(); env = Env(model, files={"old.txt": "one\n"}); asked = []
    def yes(m):
        asked.append(m); return {"decision": "accept"}
    server = Server("codex", env, {"item/commandExecution/requestApproval": yes, "item/fileChange/requestApproval": yes})
    model.script = steps
    t = server.start(approvalPolicy=policy, sandbox=sandbox)["thread"]["id"]
    server.turn(t, title)
    print("==", title, "| asked:", [(a["method"].split("/")[1], a["params"].get("reason"), a["params"].get("availableDecisions")) for a in asked])
    for o in outputs(model):
        print("   out:", repr(o.replace(str(env.root), "$R"))[:500])
    for m in server.log:
        if m.get("method") in show:
            print("  ", json.dumps(m["params"]).replace(str(env.root), "$R")[:600])
    server.close()

sh = lambda cmd, n=1, **kw: call("exec_command", dict(cmd=cmd, **kw), n)
done = [{"say": "ok"}]
patch = lambda p: sh("apply_patch <<'EOF'\n*** Begin Patch\n*** Add File: %s\n+x\n*** End Patch\nEOF\n" % p)
run("untrusted safe+unsafe", [[sh("ls")], [sh("touch a", 2)], done], policy="untrusted")
run("untrusted patch", [[patch("in.txt")], done], policy="untrusted")
run("never escalate", [[sh("touch ../x", sandbox_permissions="require_escalated", justification="j")], done], policy="never")
run("never sandbox deny", [[sh("touch $HOME/denied")], done], policy="never")
run("outside patch", [[patch("../out.txt")], done], show=("item/fileChange/requestApproval",))
run("never outside patch", [[patch("../out.txt")], done], policy="never")
run("readonly patch", [[patch("in.txt")], done], sandbox="read-only")
run("bg session", [[sh("echo start; sleep 2; echo end", yield_time_ms=250)], [call("write_stdin", {"session_id": 0, "chars": ""}, 2)], done])
run("tty input", [[sh("read x; echo got $x", tty=True, yield_time_ms=300)], done], show=("item/commandExecution/terminalInteraction",))
run("truncate", [[sh("seq 1 20000", max_output_tokens=50)], done])
run("bad args", [[call("exec_command", {"nope": 1}, 1)], [call("nothing_tool", {}, 2)], done])

# interrupt, steer, listing
model = Model(); env = Env(model); server = Server("codex", env)
t = server.start()["thread"]["id"]
model.script = [[{"say": "first"}, {"sleep": 8}]]
r = server.request("turn/start", {"threadId": t, "input": [{"type": "text", "text": "slow one"}]})
server.wait("item/completed"); time.sleep(0.5)
mark = len(server.log)
print("interrupt ->", server.request("turn/interrupt", {"threadId": t, "turnId": r["turn"]["id"]}))
done_ = server.wait("turn/completed")
print([m.get("method") for m in server.log[mark:]], done_["turn"]["status"], done_["turn"]["error"])
server.turn(t, "after")
print("history after interrupt:", json.dumps([i for i in model.requests[-1]["input"] if i.get("role") != "developer"])[:1200].replace(str(env.root), "$R"))
for method, params in [("thread/list", {}), ("thread/read", {"threadId": t, "includeTurns": True}), ("thread/loaded/list", {}), ("model/list", {}), ("account/read", {}), ("config/read", {}), ("skills/list", {}), ("mcpServerStatus/list", {}), ("experimentalFeature/list", {}), ("collaborationMode/list", {}), ("thread/goal/get", {"threadId": t}), ("account/rateLimits/read", {})]:
    print(method, json.dumps(server.request(method, params, may_fail=True)).replace(str(env.root), "$R")[:700])
mark = len(server.log)
server.request("thread/compact/start", {"threadId": t}); server.wait("turn/completed")
print([(m.get("method"), m["params"].get("item", {}).get("type")) for m in server.log[mark:] if "method" in m])
print("compact request last user:", json.dumps(model.requests[-1]["input"][-1])[:500])
server.turn(t, "post compact")
print("history after compact:", json.dumps([i for i in model.requests[-1]["input"] if i.get("role") != "developer"]).replace(str(env.root), "$R")[:1500])
server.close()
