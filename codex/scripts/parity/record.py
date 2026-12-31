#!/usr/bin/env python3
"""Print the official server's messages for a few scenarios: the engine's specification."""
import json, sys
from harness import *

def show(server, env, start=0):
    for m in server.log[start:]:
        text = json.dumps(m)
        text = text.replace(str(env.root), "$R")
        if m.get("method", "").startswith(("mcpServer/", "account/rate", "remoteControl")):
            continue
        print(text[:int(sys.argv[2]) if len(sys.argv) > 2 else 900])

SCENARIOS = {
    "basic": [[{"think": "pondering"}, {"say": "Hello there"}]],
    "shell": [[call("exec_command", {"cmd": "echo out; echo err >&2; exit 3"}, 1)], [{"say": "ran"}]],
    "approval": [[call("exec_command", {"cmd": "touch ../x", "sandbox_permissions": "require_escalated", "justification": "why"}, 1)], [{"say": "ok"}]],
    "patch": [[call("exec_command", {"cmd": "apply_patch <<'EOF'\n*** Begin Patch\n*** Add File: new.txt\n+hi\n*** Update File: old.txt\n@@\n-one\n+two\n*** End Patch\nEOF\n"}, 1)], [{"say": "ok"}]],
    "plan": [[call("update_plan", {"explanation": "e", "plan": [{"step": "a", "status": "in_progress"}]}, 1)], [{"say": "ok"}]],
    "fail": [[{"fail": "boom"}]],
}

name = sys.argv[1]
model = Model()
env = Env(model, files={"old.txt": "one\n"})
server = Server("codex", env, {"item/commandExecution/requestApproval": {"decision": "accept"}, "item/fileChange/requestApproval": {"decision": "accept"}})
model.script = list(SCENARIOS[name])
result = server.start(approvalPolicy="on-request", sandbox="workspace-write")
if name == "basic":
    show(server, env)
mark = len(server.log)
server.turn(result["thread"]["id"], name)
show(server, env, mark)
print("--- outputs sent back to model")
for item in model.requests[-1]["input"]:
    if item.get("type") in ("function_call_output", "function_call", "reasoning"):
        print(json.dumps(item)[:700])
server.close()
