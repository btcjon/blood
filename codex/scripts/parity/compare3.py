#!/usr/bin/env python3
"""Review, subagents, goals and history edits on both servers, compared.

    compare3.py [-v] [name ...]
"""
import json, re, sys, time
from harness import Env, Model, Server, call
from compare import ACCEPT, scrub, diff
from compare2 import conversation, keys, screen, settle


def ns(space, name, args, n):
    return dict(call(name, args, n), namespace=space)


def normal(lines):
    return [re.sub(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", "ID",
                   re.sub(r'(\\?"(created_at|updated_at|createdAt|updatedAt|time_used_seconds|timeUsedSeconds)\\?": ?)\d+', r"\1N", line)) for line in lines]


def outputs(model):
    out = []
    for r in model.requests:
        for i in r["input"]:
            if i.get("type") == "function_call_output" and i.get("name") != "goal_objective":
                text = json.dumps(i["output"])
                if text not in out:
                    out.append(text)
    return out


def goals(server, model, env, t):
    model.script = [[ns("goals", "get_goal", {}, 1)], [ns("goals", "create_goal", {"objective": "ship it", "token_budget": 100000}, 2)],
                    [ns("goals", "update_goal", {"status": "complete"}, 3)], [{"say": "ok"}]]
    mark = len(server.log)
    server.turn(t, "set a goal")
    settle(server)
    return [s[:300] for s in screen(server, env, mark) if "goal" in s.lower()] + [o[:400] for o in outputs(model)]


def goal_api(server, model, env, t):
    model.script = []
    lines = []
    for method, params in (("thread/goal/set", {"objective": "be good", "status": "paused"}), ("thread/goal/get", {}),
                           ("thread/goal/clear", {}), ("thread/goal/get", {})):
        lines.append(method + " " + json.dumps(keys(server.request(method, dict(params, threadId=t), may_fail=True)), sort_keys=True))
    return lines


def models_tool(server, model, env, t):
    model.script = [[call("list_agent_models", {}, 1)], [{"say": "ok"}]]
    server.turn(t, "which models")
    return [o[:400] for o in outputs(model)]


def subagent(server, model, env, t):
    # The child and parent share one model; the child answers first.
    model.script = [[ns("multi_agent_v1", "spawn_agent", {"message": "say CHILD"}, 1)], [{"say": "CHILD"}], [{"say": "parent"}]]
    mark = len(server.log)
    server.turn(t, "delegate")
    time.sleep(1.5)
    settle(server)
    lines = [s[:200] for s in screen(server, env, mark) if "collab" in s.lower()]
    agent = re.search(r'agent_id\W+([0-9a-f-]{36})', " ".join(outputs(model)))
    if not agent:
        return lines + outputs(model)
    a = agent.group(1)
    model.script = [[ns("multi_agent_v1", "wait_agent", {"targets": [a], "timeout_ms": 10000}, 4)],
                    [ns("multi_agent_v1", "close_agent", {"target": a}, 5)], [{"say": "closed"}]]
    server.turn(t, "collect")
    return lines + [re.sub(r'(nickname\W+)\w+', r'\1NICK', o)[:300] for o in outputs(model)]


def review(server, model, env, t):
    finding = json.dumps({"findings": [{"title": "Bug", "body": "broken", "confidence_score": 0.9, "priority": 1,
                                        "code_location": {"absolute_file_path": str(env.work / "a.txt"), "line_range": {"start": 1, "end": 1}}}],
                          "overall_correctness": "patch is incorrect", "overall_explanation": "one bug", "overall_confidence_score": 0.8})
    (env.work / "a.txt").write_text("x\n")
    lines = []
    for target in ({"type": "uncommittedChanges"}, {"type": "custom", "instructions": "look at a.txt"}):
        model.script = [[{"say": finding}]]
        mark = len(server.log)
        reply = server.request("review/start", {"threadId": t, "target": target})
        server.wait("turn/completed")
        settle(server)
        lines.append("reply " + json.dumps(keys(reply), sort_keys=True))
        for m in server.log[mark:]:
            item = m.get("params", {}).get("item", {})
            if m.get("method") == "item/completed":
                lines.append(item.get("type") + " " + scrub(str(item.get("review") or item.get("text") or ""), env)[:400])
        last = model.requests[-1]
        lines.append("asked: " + scrub(" | ".join(c.get("text", "") for i in last["input"] if i.get("role") == "user" for c in i["content"]), env).split("</environment_context>")[-1])
        lines.append("tools: %s" % sorted(x.get("name", x["type"]) for x in last["tools"] if x.get("name") in ("exec_command", "spawn_agent", "multi_agent_v1", "web_search")))
    server.turn(t, "after review")
    return lines + conversation(model, env)


def history(server, model, env, t):
    for text in ("one", "two", "three"):
        model.script = [[{"say": text.upper()}]]
        server.turn(t, text)
    lines = []
    def step(method, **params):
        got = server.request(method, params, may_fail=True)
        # Unread markers belong to the desktop app; the engine does not keep them.
        got.pop("readState", None)
        got.pop("readStates", None)
        lines.append(method + " " + json.dumps(keys(got, 3), sort_keys=True))
        return got
    step("thread/name/set", threadId=t, name="my name")
    step("thread/rollback", threadId=t, numTurns=1)
    model.script = []
    server.turn(t, "after rollback")
    lines += conversation(model, env)
    read = step("thread/read", threadId=t, includeTurns=True)
    lines.append("turns %d name %s" % (len(read["thread"]["turns"]), read["thread"].get("name")))
    step("thread/backgroundTerminals/list", threadId=t)
    step("thread/delete", threadId=t)
    listed = step("thread/list")
    lines.append("listed %d" % len(listed.get("data", [])))
    return lines


KNOWN = {"models_tool": "codex lists its built-in catalogue; the engine lists the account's models"}

SCENARIOS = {f.__name__: f for f in (goals, goal_api, models_tool, subagent, review, history)}


def run(which, name):
    model = Model()
    env = Env(model)
    server = Server(which, env, ACCEPT)
    try:
        t = server.start(approvalPolicy="never", sandbox="workspace-write")["thread"]["id"]
        return normal(SCENARIOS[name](server, model, env, t))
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
        if a != b and name in KNOWN:
            print("known %s  (%s)" % (name, KNOWN[name]))
        elif a == b:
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
                elif verbose:
                    print("   both  : " + x)
    print("\n%d/%d match" % (len(names) - bad, len(names)))
    sys.exit(1 if bad else 0)
