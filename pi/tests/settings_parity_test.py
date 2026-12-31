#!/usr/bin/env python3
"""settings.json keys and warnings, matched against pi 1.12.0."""
import json, os
import parity_stub as P


def main():
    stub = P.Stub()
    box = P.Box(stub)

    def settings(data):
        box.write("home/.pi/agent/settings.json", data if isinstance(data, str) else json.dumps(data))

    settings("{not json")
    r = box.run("--no-session", "-p", "hi")
    assert r.returncode == 0 and "Warning: Invalid settings file" in r.stderr and "reply to hi" in r.stdout, r
    settings({"compaction": {"reserveTokens": -1}})
    r = box.run("--no-session", "-p", "hi")
    assert r.returncode == 1 and "Invalid compaction.reserveTokens setting: -1. Expected a non-negative safe integer." in r.stderr, r
    print("PASS invalid settings warn or stop as pi")

    def state(*args):
        rpc = P.Rpc(box, *args)
        data = rpc.ok("get_state")
        data = data.get("data", data)
        rpc.close()
        return data

    settings({"steeringMode": "all", "followUpMode": "all", "modelThinkingLevels": {"openai/gpt-5": "high"},
              "defaultThinkingLevel": "low", "sessionDir": "~/my-sessions"})
    s = state()
    assert (s["steeringMode"], s["followUpMode"], s["thinkingLevel"]) == ("all", "all", "high"), s
    assert state("--thinking", "medium")["thinkingLevel"] == "medium"
    assert box.run("-p", "hi").returncode == 0
    saved = os.listdir(os.path.join(box.root, "home", "my-sessions"))
    assert len(saved) == 1 and saved[0].endswith(".jsonl"), saved
    print("PASS queue modes, per-model thinking and ~ in sessionDir")

    shell = box.write("myshell.sh", "#!/bin/sh\nMARK=custom-shell exec /bin/bash \"$@\"\n")
    os.chmod(shell, 0o755)
    settings({"shellPath": shell, "shellCommandPrefix": "PREFIX=yes"})
    rpc = P.Rpc(box, "--no-session")
    out = rpc.ok("bash", command="echo $MARK $PREFIX")
    out = out.get("data", out)
    assert out["output"] == "custom-shell yes\n", out
    rpc.close()
    box.write("home/.pi/agent/settings.json", json.dumps({"shellCommandPrefix": "printf '%s\\n' \"it's on\" > prefix.txt"}))
    assert box.run("--no-session", "-p", "TOOL").returncode == 0
    assert open(os.path.join(box.proj, "prefix.txt")).read() == "it's on\n"
    print("PASS shellPath and shellCommandPrefix for both bash paths")

    settings({"hideThinkingBlock": True, "retry": {"maxAgentDelayMs": 5}, "externalEditor": "true", "tuiMode": "regular"})
    r = box.run("--no-session", "-p", "/settings")
    assert r.returncode == 0 and "showThinking:  false" in r.stdout, r
    print("PASS hideThinkingBlock")


main()
