#!/usr/bin/env python3
"""Run the same scripted scenarios on official codex and blood-engine and compare.

Compared per scenario: the notifications and server requests the screen receives
(method and item type, with key fields), and what goes back to the model.

    compare.py [scenario ...] [-v]
"""
import json, re, sys, time
from harness import Env, Model, Server, call

HEREDOC = "apply_patch <<'EOF'\n*** Begin Patch\n*** Add File: new.txt\n+hi\n*** Update File: old.txt\n@@\n-one\n+two\n*** End Patch\nEOF\n"
ACCEPT = {"item/commandExecution/requestApproval": {"decision": "accept"}, "item/fileChange/requestApproval": {"decision": "accept"}}
DECLINE = {"item/commandExecution/requestApproval": {"decision": "decline"}, "item/fileChange/requestApproval": {"decision": "decline"}}


def step(name, args, n):
    return [call(name, args, n)]


def shell(cmd, n=1, **extra):
    return [call("exec_command", dict({"cmd": cmd}, **extra), n)]


ESCALATE = dict(sandbox_permissions="require_escalated", justification="why")

# name: (script per turn, thread params, answers, files)
SCENARIOS = {
    "basic": ([[[{"think": "pondering"}, {"say": "Hello there"}]]], {}, ACCEPT, {}),
    "two_turns": ([[[{"say": "one"}]], [[{"say": "two"}]]], {}, ACCEPT, {"AGENTS.md": "Be brief.\n"}),
    "shell": ([[shell("echo out; sleep 0.1; echo err >&2; exit 3"), [{"say": "ran"}]]], {}, ACCEPT, {}),
    "shell_truncated": ([[shell("seq 1 20000", max_output_tokens=50), [{"say": "ran"}]]], {}, ACCEPT, {}),
    "workdir": ([[shell("pwd; cat f", workdir="sub"), [{"say": "ran"}]]], {}, ACCEPT, {"sub/f": "in sub\n"}),
    "sandbox_blocks": ([[shell("echo x > \"$HOME/outside\" 2>/dev/null; s=$?; sleep 0.2; echo $s"), [{"say": "ran"}]]], {"sandbox": "read-only"}, ACCEPT, {}),
    "approve": ([[shell("touch ../x && echo made", **ESCALATE), [{"say": "ok"}]]], {}, ACCEPT, {}),
    "decline": ([[shell("touch ../x", **ESCALATE), [{"say": "ok"}]]], {}, DECLINE, {}),
    "never_escalate": ([[shell("touch ../x", **ESCALATE), [{"say": "ok"}]]], {"approvalPolicy": "never"}, ACCEPT, {}),
    "untrusted_ls": ([[shell("ls"), [{"say": "ok"}]]], {"approvalPolicy": "untrusted"}, ACCEPT, {}),
    "patch": ([[shell(HEREDOC), [{"say": "ok"}]]], {}, ACCEPT, {"old.txt": "one\n"}),
    "patch_bad": ([[shell("apply_patch <<'EOF'\n*** Begin Patch\n*** Update File: missing.txt\n@@\n-a\n+b\n*** End Patch\nEOF\n"), [{"say": "ok"}]]], {}, ACCEPT, {}),
    "patch_readonly": ([[shell(HEREDOC), [{"say": "ok"}]]], {"sandbox": "read-only"}, ACCEPT, {"old.txt": "one\n"}),
    "plan": ([[step("update_plan", {"explanation": "e", "plan": [{"step": "a", "status": "in_progress"}]}, 1), [{"say": "ok"}]]], {}, ACCEPT, {}),
    "background": ([[shell("echo start; sleep 1; echo end", yield_time_ms=250), step("write_stdin", {"session_id": "$SESSION", "chars": ""}, 2), [{"say": "ok"}]]], {}, ACCEPT, {}),
    "stdin_unknown": ([[step("write_stdin", {"session_id": 0, "chars": "x"}, 1), [{"say": "ok"}]]], {}, ACCEPT, {}),
    "bad_args": ([[step("exec_command", {"command": "ls"}, 1), [{"say": "ok"}]]], {}, ACCEPT, {}),
    "unknown_tool": ([[step("nothing_tool", {}, 1), [{"say": "ok"}]]], {}, ACCEPT, {}),
    "fail": ([[[{"fail": "boom"}]]], {}, ACCEPT, {}),
    "parallel_calls": ([[[call("exec_command", {"cmd": "echo a"}, 1), call("exec_command", {"cmd": "echo b"}, 2)], [{"say": "ok"}]]], {}, ACCEPT, {}),
}

# Differences that are on purpose; shown, but not counted as failures.
KNOWN = {
    "plan": "codex offers no update_plan tool for this model name; the engine always does",
    "parallel_calls": "codex runs two commands at once; the engine runs them in order",
}

SKIP = ("mcpServer/", "account/", "remoteControl", "thread/settings/", "deprecationNotice", "configWarning", "warning", "guardianWarning", "model/", "thread/readState")
# codex streams deltas only for commands that outlive its first read, so presence varies.
SKIP_EXACT = ("item/commandExecution/outputDelta",)


def scrub(text, env):
    text = text.replace(str(env.root), "$R")
    text = re.sub(r"Chunk ID: \w+", "Chunk ID: X", text)
    text = re.sub(r"Wall time: [\d.]+ seconds", "Wall time: T seconds", text)
    text = re.sub(r"session ID \d+", "session ID N", text)
    return text


def shape(message):
    """One comparable line per message from the server."""
    method, p = message.get("method"), message.get("params") or {}
    if not method or method.startswith(SKIP) or method in SKIP_EXACT:
        return None
    item = p.get("item")
    if method.endswith("Delta") or method.endswith("delta"):
        return method
    if item:
        kind = item.get("type")
        extra = {k: item.get(k) for k in ("status", "exitCode", "source", "command", "aggregatedOutput") if k in item}
        if kind == "agentMessage":
            extra["text"] = item.get("text")
        if kind == "fileChange":
            extra["changes"] = [(c["path"], c["kind"], c["diff"]) for c in item.get("changes", [])]
        return "%s %s %s" % (method, kind, json.dumps(extra, sort_keys=True))
    if "requestApproval" in method:
        keys = ("command", "reason", "availableDecisions", "proposedExecpolicyAmendment")
        return "%s %s" % (method, json.dumps({k: p.get(k) for k in keys if k in p}, sort_keys=True))
    if method == "turn/completed":
        t = p["turn"]
        return "%s %s %s" % (method, t["status"], json.dumps((t.get("error") or {}).get("message")))
    if method == "thread/status/changed":
        return "%s %s" % (method, json.dumps(p["status"], sort_keys=True))
    if method == "thread/tokenUsage/updated":
        return "%s %s" % (method, json.dumps(p["tokenUsage"]["total"], sort_keys=True))
    if method == "turn/plan/updated":
        return "%s %s" % (method, json.dumps(p["plan"]))
    if method == "turn/diff/updated":
        return "%s %s" % (method, json.dumps(re.sub(r"index \w+\.\.\w+\n", "", p["diff"])))
    if method == "error":
        return "%s %s retry=%s" % (method, p["error"]["message"], p["willRetry"])
    return method


def run(which, name):
    script, params, answers, files = SCENARIOS[name]
    model = Model()
    env = Env(model, files=files)
    server = Server(which, env, answers)
    try:
        base = {"approvalPolicy": "on-request", "sandbox": "workspace-write"}
        base.update(params)
        tid = server.start(**base)["thread"]["id"]
        mark = len(server.log)
        for turn in script:
            model.script = [list(s) for s in turn]
            if name == "background":
                # The session number is chosen by the server; read it from its reply.
                original = model.script[1]

                class Later(list):
                    def __iter__(inner):
                        text = json.dumps(model.requests[-1]["input"])
                        found = re.findall(r"session ID (\d+)", text)
                        return iter([call("write_stdin", {"session_id": int(found[-1]) if found else 0, "chars": ""}, 2)])

                model.script[1] = Later(original)
            server.turn(tid, name)
        time.sleep(0.3)
        lines = [scrub(s, env) for s in (shape(m) for m in server.log[mark:]) if s]
        sent = []
        if model.requests:
            for item in model.requests[-1]["input"]:
                kind = item.get("type", "message")
                if kind == "function_call_output":
                    sent.append("output " + scrub(json.dumps(item["output"]), env))
                elif kind == "message":
                    text = " ".join(c.get("text", "") for c in item.get("content", []))
                    # codex also lists its own bundled skills here, so only the role and rules count
                    marks = [m for m in ("<permissions instructions>", "# AGENTS.md", "<environment_context>", "<command_sessions>") if m in text]
                    sent.append("%s %s" % (item.get("role"), marks))
                else:
                    sent.append(kind)
        first = model.requests[0] if model.requests else {}
        names = {t.get("name", t.get("type", "")) for t in first.get("tools", [])}
        sent.append("core tools %s" % ({"exec_command", "write_stdin", "view_image", "web_search"} <= names))
        outside = (env.root / "x").exists(), (env.home / "outside").exists()
        sent.append("files " + json.dumps([sorted(str(p.relative_to(env.work)) for p in env.work.rglob("*") if p.is_file() and ".git" not in p.parts), outside]))
        return lines, sent
    finally:
        server.close()
        model.server.shutdown()


def diff(a, b):
    import difflib
    return [l for l in difflib.unified_diff(a, b, "codex", "blood-engine", lineterm="", n=1)]


if __name__ == "__main__":
    verbose = "-v" in sys.argv
    names = [a for a in sys.argv[1:] if a != "-v"] or list(SCENARIOS)
    failed = []
    for name in names:
        try:
            official = run("codex", name)
            ours = run("engine", name)
        except Exception as error:
            print("ERROR %s: %r" % (name, error))
            failed.append(name)
            continue
        d = diff(official[0], ours[0]) + diff(official[1], ours[1])
        known = KNOWN.get(name) if d else None
        print("%s %s%s" % ("same " if not d else "known" if known else "DIFF ", name, "  (%s)" % known if known else ""))
        if d:
            if not known:
                failed.append(name)
            if verbose:
                print("\n".join("    " + l[:400] for l in d))
    print("\n%d/%d match" % (len(names) - len(failed), len(names)))
    sys.exit(1 if failed else 0)
