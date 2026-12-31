#!/usr/bin/env python3
"""RPC and JSON mode event stream and result shapes, matched against pi 1.12.0."""
import json, time
import parity_stub as P


def run_until(rpc, kind, **match):
    first = len(rpc.seen)
    rpc.until(lambda o: o.get("type") == kind and all(o.get(k) == v for k, v in match.items()))
    return rpc.seen[first:]


def kinds(events):
    out = []
    for e in events:
        k = e["type"]
        if k in ("message_start", "message_end"):
            k += ":" + e["message"]["role"]
        if k == "message_update":
            k = e["assistantMessageEvent"]["type"]
        out.append(k)
    return out


def ask(rpc, **cmd):
    rpc.raw(json.dumps(cmd))
    return run_until(rpc, "response")


def main():
    stub = P.Stub()
    box = P.Box(stub)
    rpc = P.Rpc(box)

    rpc.raw("this is not json")
    r = run_until(rpc, "response")[-1]
    assert r["command"] == "parse" and not r["success"] and r["error"].startswith("Failed to parse command"), r
    r = ask(rpc, id="a", type="nope")[-1]
    assert r == {"id": "a", "type": "response", "command": "nope", "success": False, "error": "Unknown command: nope"}, r
    rpc.raw("[1]")
    r = run_until(rpc, "response")[-1]
    assert "command" not in r and r["error"] == "Unknown command: undefined", r
    assert not stub.bodies, "a bad line must not reach the model"
    print("PASS parse and unknown-command errors")

    state = ask(rpc, type="get_state")[-1]["data"]
    model = state["model"]
    for key in ("id", "name", "provider", "baseUrl", "input", "cost", "api", "reasoning", "contextWindow", "maxTokens"):
        assert key in model, (key, model)
    assert model["baseUrl"] == stub.url and state["thinkingLevel"] == "off", state
    r = ask(rpc, type="set_model", provider="openai", modelId="zzz")[-1]
    assert not r["success"] and r["error"] == "Model not found: openai/zzz", r
    r = ask(rpc, type="set_model", provider="openai", modelId="gpt-4.1")[-1]
    assert r["success"] and r["data"]["id"] == "gpt-4.1" and r["data"]["provider"] == "openai", r
    events = ask(rpc, type="set_thinking_level", level="high")
    assert events[-1]["success"], events
    levels = ask(rpc, type="get_available_thinking_levels")[-1]["data"]["levels"]
    if "high" in levels:
        assert events[0] == {"type": "thinking_level_changed", "level": "high"}, events
    assert not ask(rpc, type="set_thinking_level", level="huge")[-1]["success"]
    ask(rpc, type="set_thinking_level", level="off")
    print("PASS model objects, set_model and thinking level")

    rpc.raw(json.dumps({"id": "p", "type": "prompt", "message": "TOOL go"}))
    events = run_until(rpc, "agent_settled")
    k = kinds(events)
    want = ["response", "agent_start", "turn_start", "message_start:system", "message_end:system",
            "message_start:user", "message_end:user", "message_start:assistant", "toolcall_start", "toolcall_delta",
            "toolcall_end", "message_end:assistant", "tool_execution_start", "tool_execution_update",
            "tool_execution_end", "message_start:toolResult", "message_end:toolResult", "turn_end", "turn_start",
            "message_start:assistant", "text_start", "text_delta", "text_end", "message_end:assistant", "turn_end",
            "agent_end", "agent_settled"]
    assert k == want, k
    turn = [e for e in events if e["type"] == "turn_end"][0]
    assert turn["toolResults"][0]["role"] == "toolResult" and turn["message"]["stopReason"] == "toolUse", turn
    assert events[-1]["aborted"] is False
    assert [m["role"] for m in events[-2]["messages"]] == ["system", "user", "assistant", "toolResult", "assistant"]
    print("PASS the event stream of a tool turn")

    rpc.raw(json.dumps({"type": "prompt", "message": "FAIL400"}))
    events = run_until(rpc, "agent_settled")
    end = [e for e in events if e["type"] == "message_end"][-1]["message"]
    assert end["stopReason"] == "error" and "bad request" in end["errorMessage"] and end["content"] == [], end
    assert kinds(events)[-3:] == ["turn_end", "agent_end", "agent_settled"], kinds(events)
    rpc.raw(json.dumps({"type": "prompt", "message": "after"}))
    run_until(rpc, "agent_settled")
    roles = [m["role"] for m in stub.bodies[-1]["messages"]]
    assert not [m for m in stub.bodies[-1]["messages"] if m["role"] == "assistant" and not m.get("content") and not m.get("tool_calls")], roles
    print("PASS a failed reply has stopReason error and is not resent")

    events = ask(rpc, id="b", type="bash", command="echo a; echo b >&2; exit 3")
    assert "".join(e["delta"] for e in events[:-1] if e["type"] == "bash_execution_update" and e["id"] == "b") == "a\nb\n"
    assert events[-1]["data"] == {"output": "a\nb\n", "exitCode": 3, "cancelled": False, "truncated": False}, events[-1]
    last = ask(rpc, type="get_messages")[-1]["data"]["messages"][-1]
    assert last["role"] == "bashExecution" and last["exitCode"] == 3 and last["command"].startswith("echo a"), last
    rpc.raw(json.dumps({"type": "prompt", "message": "what happened"}))
    run_until(rpc, "agent_settled")
    sent = json.dumps(stub.bodies[-1]["messages"])
    assert "Ran `echo a; echo b >&2; exit 3`" in sent and "Command exited with code 3" in sent, sent
    start = time.time()
    rpc.raw(json.dumps({"id": "s", "type": "bash", "command": "echo started; sleep 30; echo no"}))
    run_until(rpc, "bash_execution_update")
    rpc.raw(json.dumps({"id": "x", "type": "abort_bash"}))
    r = run_until(rpc, "response", command="abort_bash")[-1]
    assert r["success"], r
    r = run_until(rpc, "response", command="bash")[-1]["data"]
    assert r["cancelled"] and "exitCode" not in r and r["output"] == "started\n" and time.time() - start < 10, r
    r = ask(rpc, type="bash", command="seq 3000")[-1]["data"]
    assert r["truncated"] and r["output"].startswith("1001\n") and open(r["fullOutputPath"]).read().startswith("1\n"), r
    print("PASS bash streams, keeps the exit code, aborts and truncates")

    names = [c["name"] for c in ask(rpc, type="get_commands")[-1]["data"]["commands"]]
    assert not [n for n in names if n.startswith("/")] and "settings" not in names, names
    events = ask(rpc, type="set_session_name", name="n1")
    assert events[0] == {"type": "session_info_changed", "name": "n1"}, events
    stats = ask(rpc, type="get_session_stats")[-1]["data"]
    assert isinstance(stats["contextUsage"]["percent"], float) and stats["tokens"]["total"] > 0, stats
    ask(rpc, type="new_session")
    events = ask(rpc, type="compact")
    assert [e["type"] for e in events] == ["compaction_start", "compaction_end", "response"], events
    assert events[-1]["error"] == "Nothing to compact (session too small)", events[-1]
    print("PASS commands, session name, stats and compaction events")

    r = box.run("--mode", "json", "--no-session", "-p", "FAIL400")
    lines = [json.loads(l) for l in r.stdout.splitlines()]
    assert r.returncode == 0 and lines[0]["type"] == "session", r
    end = [e for e in lines if e["type"] == "message_end"][-1]["message"]
    assert end["stopReason"] == "error" and "bad request" in end["errorMessage"], end
    print("PASS --mode json reports the error in the events")
    rpc.close()


main()
