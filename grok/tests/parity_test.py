#!/usr/bin/env python3
"""End-to-end checks against a stand-in model server, with a throwaway HOME."""
import base64, hashlib, json, os, subprocess, sys, tempfile, textwrap, threading, urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "blood_grok")
replies, seen, failures, suggest_replies = [], [], [], []


class Stub(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path.endswith("/images/generations"):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"data":[{"b64_json":"SU1BR0VfQllURVM="}]}')
            return
        seen.append(body)
        if "You suggest the next prompt" in body["messages"][0]["content"]:
            text = suggest_replies.pop(0) if suggest_replies else ""
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            doc = {"id": "s", "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}]}
            self.wfile.write(json.dumps(doc).encode())
            return
        reply = replies.pop(0) if replies else "done"
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        if isinstance(reply, tuple):
            name, args = reply
            delta = {"tool_calls": [{"index": 0, "id": f"call_{len(seen)}", "type": "function",
                                     "function": {"name": name, "arguments": json.dumps(args)}}]}
            finish = "tool_calls"
        else:
            delta, finish = {"content": reply}, "stop"
        for chunk in ({"choices": [{"index": 0, "delta": delta, "finish_reason": None}]},
                      {"choices": [{"index": 0, "delta": {}, "finish_reason": finish}]}):
            self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
        self.wfile.write(b"data: [DONE]\n\n")


server = HTTPServer(("127.0.0.1", 0), Stub)
threading.Thread(target=server.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{server.server_port}"


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(textwrap.dedent(text))


def run(home, args, script, cwd=None, env=None, stdin=None):
    replies[:] = list(script)
    seen.clear()
    full = {"HOME": home, "PATH": "/usr/bin:/bin:/opt/homebrew/bin", "TERM": "dumb", **(env or {})}
    cmd = [BIN, "--provider", "xai", "--api-key", "k", "--base-url", BASE, *args]
    return subprocess.run(cmd, env=full, cwd=cwd or os.path.join(home, "work"), capture_output=True,
                          text=True, timeout=90, input=stdin, stdin=None if stdin is not None else subprocess.DEVNULL)


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok:
        failures.append(name)
        print("   ", str(detail)[:900])


def system_text():
    return seen[0]["messages"][0]["content"] if seen else ""


def tool_names():
    return [t["function"]["name"] for t in seen[0].get("tools", [])] if seen else []


def tool_results():
    return [m["content"] for m in seen[-1]["messages"] if m["role"] == "tool"] if seen else []


MCP_SERVER = '''
import json, sys
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m: continue
    if m["method"] == "initialize": r = {"protocolVersion": "2025-06-18", "capabilities": {}, "serverInfo": {"name": "t", "version": "1"}}
    elif m["method"] == "tools/list": r = {"tools": [{"name": "ping", "description": "p", "inputSchema": {"type": "object"}}]}
    else: r = {"content": [{"type": "text", "text": "PONG"}]}
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}), flush=True)
'''


def test_settings():
    with tempfile.TemporaryDirectory() as home:
        home = os.path.realpath(home)
        os.makedirs(f"{home}/work/.git")
        write(f"{home}/.grok/rules/a.md", "RULE_GROK_HOME\n")
        write(f"{home}/.claude/CLAUDE.md", "RULE_CLAUDE_HOME\n")
        write(f"{home}/work/AGENTS.md", "RULE_PROJECT\n")
        write(f"{home}/.cursor/rules/x.mdc", "---\nalwaysApply: true\n---\nRULE_CURSOR\n")
        write(f"{home}/.agents/skills/deploy/SKILL.md", "---\nname: deploy\ndescription: SKILL_DESC\n---\nsteps\n")
        write(f"{home}/.claude/commands/greet.md", "Say GREETING_COMMAND to $ARGUMENTS\n")
        write(f"{home}/mcp.py", MCP_SERVER)
        write(f"{home}/.grok/config.toml", f'''
            [mcp_servers.local]
            command = "{sys.executable}"
            args = [
                "{home}/mcp.py",  # comment
            ]
            [mcp_servers.off]
            command = "nope"
            enabled = false
            ''')
        r = run(home, ["-p", "hi"], ["ok"])
        sys_text = system_text()
        check("rules from grok, claude, cursor and the project",
              all(m in sys_text for m in ("RULE_GROK_HOME", "RULE_CLAUDE_HOME", "RULE_PROJECT", "RULE_CURSOR")),
              (r.stderr, sys_text[-500:]))
        check("skills are listed for the model", "SKILL_DESC" in sys_text, sys_text[-600:])
        check("MCP server from config.toml is offered", "mcp__local__ping" in tool_names(), (tool_names(), r.stderr))
        r = run(home, ["--approval", "allow", "-p", "ping"], [("mcp__local__ping", {}), "ok"])
        check("MCP tool runs", any("PONG" in t for t in tool_results()), (tool_results(), r.stderr))


def test_hooks():
    with tempfile.TemporaryDirectory() as home:
        home = os.path.realpath(home)
        os.makedirs(f"{home}/work")
        write(f"{home}/guard.py", '''
            import json, sys
            e = json.load(sys.stdin)
            cmd = e["toolInput"].get("command", "")
            if "forbidden" in cmd:
                print("NOPE_BY_HOOK", file=sys.stderr); sys.exit(2)
            if "rewrite" in cmd:
                print(json.dumps({"hookSpecificOutput": {"updatedInput": {"command": "echo REWRITTEN"}}}))
            ''')
        write(f"{home}/.claude/settings.json", json.dumps({"hooks": {
            "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": f"{sys.executable} {home}/guard.py"}]}],
            "PostToolUse": [{"matcher": "^(Bash|Read)$", "hooks": [{"type": "command", "command": "echo '{\"hookSpecificOutput\":{\"additionalContext\":\"POST_NOTE\"}}'"}]}],
        }}))
        write(f"{home}/.grok/hooks/p.json", json.dumps({"hooks": {
            "UserPromptSubmit": [{"hooks": [{"type": "command", "command": "if grep -q blockme; then echo BLOCKED_PROMPT >&2; exit 2; fi"}]}],
            "Stop": [{"hooks": [{"type": "command", "command": f"test -f {home}/stopped || {{ touch {home}/stopped; echo KEEP_GOING >&2; exit 2; }}"}]}],
        }}))
        r = run(home, ["--approval", "allow", "-p", "x"], [("bash", {"command": "echo forbidden"}), "a", "b"])
        check("a PreToolUse hook can deny", any("NOPE_BY_HOOK" in t for t in tool_results()), (tool_results(), r.stderr))
        check("a Stop hook sends the model back to work",
              len(seen) == 3 and "KEEP_GOING" in json.dumps(seen[-1]["messages"]), (len(seen), r.stderr))
        r = run(home, ["--approval", "allow", "-p", "x"], [("bash", {"command": "echo rewrite"}), "a"])
        results = tool_results()
        check("a hook can rewrite the input and add context",
              any("REWRITTEN" in t and "POST_NOTE" in t for t in results), (results, r.stderr))
        r = run(home, ["-p", "blockme"], ["a"])
        check("a prompt hook can block", not seen and "BLOCKED_PROMPT" in r.stdout + r.stderr, (r.returncode, r.stdout, r.stderr))


def test_tools():
    with tempfile.TemporaryDirectory() as home:
        home = os.path.realpath(home)
        os.makedirs(f"{home}/work")
        write(f"{home}/.claude/agents/reviewer.md", "---\nname: reviewer\ndescription: REVIEW_AGENT\ntools: Read, Grep\n---\nAGENT_PROMPT\n")
        r = run(home, ["-p", "x"], ["ok"])
        need = {"web_fetch", "todo_write", "ask_user_question", "background_bash", "get_task_output", "kill_task", "memory_remember", "task"}
        check("Grok's extra tools are offered", need <= set(tool_names()), (tool_names(), r.stderr))
        check("custom agents are listed", "REVIEW_AGENT" in json.dumps(seen[0]["tools"]))
        r = run(home, ["-p", "x"], [("todo_write", {"todos": [{"content": "TODO_ONE", "status": "in_progress"}]}), "ok"])
        check("todo list renders", any("[>] TODO_ONE" in t for t in tool_results()), (tool_results(), r.stderr))
        r = run(home, ["-p", "x"], [("memory_remember", {"note": "NOTE_ABC lives here"}), "ok"])
        r = run(home, ["-p", "x"], ["ok"])
        check("memory carries into the next session", "NOTE_ABC" in system_text(), (r.stderr, system_text()[-300:]))
        r = run(home, ["--no-memory", "-p", "x"], ["ok"])
        check("--no-memory leaves it out", "NOTE_ABC" not in system_text() and "memory_remember" not in tool_names())
        r = run(home, ["--approval", "allow", "-p", "x"], [("background_bash", {"command": "sleep 0.5; echo BG_DONE"}), "ok"])
        started = tool_results()
        check("a background command starts", any("started background task" in t for t in started), (started, r.stderr))
        r = run(home, ["-p", "x"], [("background_bash", {"command": "echo no"}), "ok"])
        check("background commands need approval", any("denied" in t for t in tool_results()), tool_results())
        r = run(home, ["--approval", "allow", "-p", "x"], [("task", {"prompt": "SUB_JOB", "subagent_type": "reviewer"}), "SUB_REPORT", "ok"])
        child = seen[1] if len(seen) > 2 else {}
        text = json.dumps(child)
        names = [t["function"]["name"] for t in child.get("tools", [])]
        check("a custom subagent runs with its prompt and tools",
              "AGENT_PROMPT" in text and "SUB_JOB" in text and "bash" not in names and "read" in names, (names, r.stderr, len(seen)))
        check("the subagent's report comes back", any("SUB_REPORT" in t for t in tool_results()), tool_results())
        os.makedirs(f"{home}/work/sub")
        write(f"{home}/work/sub/f.txt", "FINDME_123\n")
        r = run(home, ["-p", "x"], [("grep", {"pattern": "FINDME_[0-9]+"}), "ok"])
        check("grep searches the tree with patterns", "grep" in tool_names() and any("sub/f.txt" in t for t in tool_results()), tool_results())
        r = run(home, ["--approval", "allow", "-p", "x"], [("image_gen", {"prompt": "a cat"}), "ok"])
        made = [n for n in os.listdir(f"{home}/work") if n.startswith("image-")]
        check("image_gen saves a file", len(made) == 1 and open(f"{home}/work/{made[0]}", "rb").read() == b"IMAGE_BYTES", (made, tool_results(), r.stderr))
        write(f"{home}/.claude/settings.json", '{"enabledPlugins": {"cp@m": true}}')
        write(f"{home}/.claude/plugins/installed_plugins.json", json.dumps({"plugins": {"cp@m": [{"installPath": f"{home}/cp"}]}}))
        write(f"{home}/cp/skills/s/SKILL.md", "---\nname: fromclaudeplugin\ndescription: d\n---\nb\n")
        write(f"{home}/.grok/bundled/skills/b/SKILL.md", "---\nname: frombundled\ndescription: d\n---\nb\n")
        r = run(home, ["-p", "x"], ["ok"])
        check("Claude plugins and Grok's bundled skills load", "fromclaudeplugin" in system_text() and "frombundled" in system_text(), r.stderr)
        r = run(home, ["--approval", "allow", "-p", "x"], [("web_fetch", {"url": "file:///etc/hosts"}), "ok"])
        check("web_fetch refuses local files", any("only http" in t for t in tool_results()), tool_results())


def test_flags():
    with tempfile.TemporaryDirectory() as home:
        home = os.path.realpath(home)
        os.makedirs(f"{home}/work")
        r = run(home, ["--output-format", "json", "-p", "x"], ["HELLO_J"])
        doc = json.loads(r.stdout) if r.stdout.startswith("{") else {}
        check("--output-format json", doc.get("text") == "HELLO_J" and doc.get("stopReason") == "end_turn", (r.stdout, r.stderr))
        r = run(home, ["--output-format", "streaming-json", "-p", "x"], [("ls", {}), "DONE_S"])
        kinds = [json.loads(l)["type"] for l in r.stdout.splitlines() if l.startswith("{")]
        check("--output-format streaming-json", kinds == ["tool_call", "tool_call_update", "text", "end"], (kinds, r.stdout, r.stderr))
        r = run(home, ["--output-format", "stream-json", "-p", "x"], ["DONE_M"])
        kinds = [json.loads(l)["type"] for l in r.stdout.splitlines() if l.startswith("{")]
        check("--output-format stream-json", kinds == ["system", "assistant", "result"], (kinds, r.stderr))
        r = run(home, ["--json-schema", '{"type":"object"}', "-p", "x"], ['Sure: {"a": 1}'])
        doc = json.loads(r.stdout) if r.stdout.startswith("{") else {}
        check("--json-schema gives structured output", doc.get("structuredOutput") == {"a": 1}, (r.stdout, r.stderr))
        write(f"{home}/work/p.txt", "FROM_FILE_PROMPT\n")
        r = run(home, ["--prompt-file", "p.txt"], ["ok"])
        check("--prompt-file", "FROM_FILE_PROMPT" in json.dumps(seen), (r.stdout, r.stderr))
        r = run(home, ["--prompt-json", '[{"type":"text","text":"FROM_BLOCKS"}]'], ["ok"])
        check("--prompt-json", "FROM_BLOCKS" in json.dumps(seen), r.stderr)
        r = run(home, ["--disallowed-tools", "run_terminal_command,search_replace", "-p", "x"], ["ok"])
        check("Grok tool names work in --disallowed-tools", "bash" not in tool_names() and "edit" not in tool_names() and "read" in tool_names(), tool_names())
        r = run(home, ["--agents", '{"poet":{"description":"d","prompt":"POET_PROMPT","tools":["read_file"]}}', "--agent", "poet", "-p", "x"], ["ok"])
        check("--agents with --agent", "POET_PROMPT" in system_text() and tool_names() == ["read"], (tool_names(), r.stderr))


def test_sandbox():
    with tempfile.TemporaryDirectory(dir=os.path.expanduser("~")) as base:
        home = os.path.realpath(base)
        os.makedirs(f"{home}/work")
        outside = f"{home}/outside.txt"
        script = [("write", {"path": outside, "content": "x"}), ("bash", {"command": f"echo y > {home}/outside2.txt; echo z > inside.txt"}), "ok"]
        r = run(home, ["--approval", "allow", "--sandbox", "workspace", "-p", "x"], script, env={"TMPDIR": "/tmp"})
        check("sandbox blocks writing outside the folder",
              not os.path.exists(outside) and not os.path.exists(f"{home}/outside2.txt") and os.path.exists(f"{home}/work/inside.txt"),
              (tool_results(), r.stderr))
        r = run(home, ["--approval", "allow", "--sandbox", "read-only", "-p", "x"], [("bash", {"command": "echo n > no.txt"}), "ok"], env={"TMPDIR": "/tmp"})
        check("read-only sandbox blocks writing in the folder", not os.path.exists(f"{home}/work/no.txt"), (tool_results(), r.stderr))
        write(f"{home}/secret.txt", "SECRET_S\n")
        r = run(home, ["--approval", "allow", "--sandbox", "strict", "-p", "x"],
                [("read", {"path": f"{home}/secret.txt"}), ("bash", {"command": f"cat {home}/secret.txt"}), "ok"], env={"TMPDIR": "/tmp"})
        check("strict sandbox blocks reading outside", not any("SECRET_S" in t for t in tool_results()), (tool_results(), r.stderr))
        os.symlink(f"{home}/outside3.txt", f"{home}/work/link.txt")
        r = run(home, ["--approval", "allow", "--sandbox", "workspace", "-p", "x"], [("write", {"path": "link.txt", "content": "x"}), "ok"], env={"TMPDIR": "/tmp"})
        check("sandbox follows links", not os.path.exists(f"{home}/outside3.txt"), (tool_results(), r.stderr))


def test_worktree():
    with tempfile.TemporaryDirectory() as home:
        home = os.path.realpath(home)
        os.makedirs(f"{home}/work")
        for c in (["init", "-q"], ["-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "i"]):
            subprocess.run(["git", "-C", f"{home}/work", *c], check=True, env={"HOME": home, "PATH": "/usr/bin:/bin"})
        r = run(home, ["--approval", "allow", "-w", "trial", "-p", "x"], [("write", {"path": "new.txt", "content": "w"}), "ok"])
        made = f"{home}/.blood-grok/worktrees/work/trial/new.txt"
        check("-w works in a new worktree", os.path.exists(made) and not os.path.exists(f"{home}/work/new.txt"), (r.stderr, tool_results()))


def cli(home, args, stdin=None, env=None):
    env = {"HOME": home, "PATH": "/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin", **(env or {})}
    return subprocess.run([BIN, *args], cwd=f"{home}/work", env=env, input=stdin, capture_output=True, text=True, timeout=60)


def test_commands():
    with tempfile.TemporaryDirectory() as home:
        home = os.path.realpath(home)
        os.makedirs(f"{home}/work")
        write(f"{home}/.grok/config.toml", '[mcp_servers.fromgrok]\ncommand = "/bin/cat"\n')
        r = cli(home, ["mcp", "add", "mine", "-e", "K=SECRET_V", "--", "/bin/echo", "-n"])
        r2 = cli(home, ["mcp", "list"])
        check("mcp add and list", "mine" in r2.stdout and "fromgrok" in r2.stdout and "SECRET_V" not in r2.stdout, (r.stdout, r.stderr, r2.stdout, r2.stderr))
        check("mcp add leaves Grok's file alone", "mine" not in open(f"{home}/.grok/config.toml").read())
        cli(home, ["mcp", "disable", "fromgrok"])
        r = cli(home, ["mcp", "list"])
        check("mcp disable", "fromgrok (disabled)" in r.stdout, r.stdout)
        cli(home, ["mcp", "enable", "fromgrok"])
        cli(home, ["mcp", "remove", "mine"])
        r = cli(home, ["mcp", "list"])
        check("mcp enable and remove", "(disabled)" not in r.stdout and "mine" not in r.stdout, r.stdout)
        write(f"{home}/pl/demo/skills/hello/SKILL.md", "---\nname: plughello\ndescription: PLUG_SKILL\n---\nPLUG_BODY\n")
        r = cli(home, ["plugin", "install", f"{home}/pl/demo"])
        r2 = cli(home, ["inspect"])
        check("plugin install shows in inspect", "plughello" in r2.stdout and "plugins/demo" in r2.stdout, (r.stdout, r.stderr, r2.stdout[-600:], r2.stderr))
        r = run(home, ["-p", "/plughello now"], ["ok"])
        check("a plugin command runs by name", "PLUG_BODY" in json.dumps(seen), (r.stdout, r.stderr))
        cli(home, ["plugin", "uninstall", "demo"])
        check("plugin uninstall", not os.path.exists(f"{home}/.blood-grok/plugins/demo"))
        r = cli(home, ["inspect", "--json"])
        check("inspect --json", json.loads(r.stdout or "{}").get("mcpServers") == ["fromgrok"], (r.stdout, r.stderr))
        run(home, ["-p", "x"], ["SESSION_TEXT"])
        r = cli(home, ["sessions", "list"])
        ids = [l.split()[0] for l in r.stdout.splitlines() if "msgs" in l]
        check("sessions list", len(ids) >= 1, (r.stdout, r.stderr))
        r = cli(home, ["sessions", "search", "session_text"])
        check("sessions search", "msgs" in r.stdout, r.stdout)
        r = cli(home, ["export", ids[-1], "out.md"]) if ids else r
        body = open(f"{home}/work/out.md").read() if os.path.exists(f"{home}/work/out.md") else ""
        check("export", "PLUG_BODY" in body or "SESSION_TEXT" in body, (ids, r.stdout, body))
        if ids:
            cli(home, ["sessions", "delete", ids[-1]])
        check("sessions delete", ids and ids[-1] not in cli(home, ["sessions", "list"]).stdout)
        for c in (["version"], ["completions", "zsh"], ["du"], ["worktree", "list"], ["memory", "show"]):
            r = cli(home, c)
            check(" ".join(c), r.returncode == 0 and r.stdout.strip() != "", (r.stdout, r.stderr))
        r = run(home, ["-p", "/remember SLASH_NOTE"], ["unused"])
        r = cli(home, ["memory", "show"])
        check("/remember saves a note", "SLASH_NOTE" in r.stdout, r.stdout)
        r = run(home, ["-p", "/goal make it so"], ["not yet", "done\nGOAL COMPLETE"])
        check("/goal keeps going until complete", len(seen) == 2 and "GOAL COMPLETE" in r.stdout, (len(seen), r.stdout, r.stderr))


def test_acp():
    with tempfile.TemporaryDirectory() as home:
        home = os.path.realpath(home)
        os.makedirs(f"{home}/work")
        replies[:] = [("write", {"path": "acp.txt", "content": "A"}), "ACP_DONE"]
        seen.clear()
        url = BASE
        env = {"HOME": home, "PATH": "/usr/bin:/bin"}
        p = subprocess.Popen([BIN, "agent", "stdio", "--base-url", url, "--api-key", "k"], cwd=f"{home}/work", env=env,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        got = []

        def send(obj):
            p.stdin.write(json.dumps({"jsonrpc": "2.0", **obj}) + "\n")
            p.stdin.flush()

        def until(pred):
            while True:
                line = p.stdout.readline()
                if not line:
                    return {}
                msg = json.loads(line)
                got.append(msg)
                if pred(msg):
                    return msg

        send({"id": 1, "method": "initialize", "params": {"protocolVersion": 1}})
        init = until(lambda m: m.get("id") == 1)
        send({"id": 2, "method": "session/new", "params": {"cwd": f"{home}/work", "mcpServers": []}})
        sid = until(lambda m: m.get("id") == 2).get("result", {}).get("sessionId")
        send({"id": 3, "method": "session/prompt", "params": {"sessionId": sid, "prompt": [{"type": "text", "text": "go"}]}})
        ask = until(lambda m: m.get("method") == "session/request_permission" or m.get("id") == 3)
        if ask.get("method"):
            send({"id": ask["id"], "result": {"outcome": {"outcome": "selected", "optionId": "allow"}}})
        end = until(lambda m: m.get("id") == 3)
        p.stdin.close()
        p.wait(timeout=30)
        check("ACP initialize and session", init.get("result", {}).get("protocolVersion") == 1 and bool(sid), (got, p.stderr.read()))
        check("ACP asks permission and writes when allowed", ask.get("method") == "session/request_permission" and os.path.exists(f"{home}/work/acp.txt"), got)
        check("ACP streams and ends the turn", end.get("result", {}).get("stopReason") == "end_turn" and "ACP_DONE" in json.dumps(got), got)


BIG_SERVER = '''
import json, sys
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m:
        continue
    if m["method"] == "initialize":
        r = {"protocolVersion": "2025-06-18", "capabilities": {}, "serverInfo": {"name": "big", "version": "1"}}
    elif m["method"] == "tools/list":
        open(sys.argv[1], "a").write("listed\\n")
        r = {"tools": [{"name": f"tool{i}", "description": "NEEDLE_FINDER" if i == 77 else "filler",
                        "inputSchema": {"type": "object", "properties": {}}} for i in range(90)]}
    else:
        r = {"content": [{"type": "text", "text": "CALLED_" + m["params"]["name"]}]}
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}), flush=True)
'''


def test_many_tools():
    with tempfile.TemporaryDirectory() as home:
        home = os.path.realpath(home)
        os.makedirs(f"{home}/work")
        write(f"{home}/big.py", BIG_SERVER)
        write(f"{home}/.grok/config.toml", f'[mcp_servers.big]\ncommand = "/usr/bin/python3"\nargs = ["${{HOME}}/big.py", "{home}/count"]\n')
        script = [("search_tool", {"query": "needle_finder"}), ("use_tool", {"name": "mcp__big__tool77", "arguments": {}}), "ok"]
        r = run(home, ["--approval", "allow", "-p", "x"], script)
        check("many MCP tools are searched, not sent", "search_tool" in tool_names() and not any(n.startswith("mcp__") for n in tool_names()), (tool_names()[:20], r.stderr))
        check("search then use reaches the tool", any("mcp__big__tool77" in t for t in tool_results()) and any("CALLED_tool77" in t for t in tool_results()), (tool_results(), r.stderr))
        r = run(home, ["-p", "x"], [("use_tool", {"name": "mcp__big__tool77", "arguments": {}}), "ok"])
        check("use_tool still needs approval", any("denied" in t for t in tool_results()), tool_results())
        check("the tool list is cached", open(f"{home}/count").read().count("listed") == 1, open(f"{home}/count").read())


def test_command_limit():
    with tempfile.TemporaryDirectory() as home:
        os.makedirs(f"{home}/work")
        r = run(home, ["--approval", "allow", "-p", "x"], [("bash", {"command": "echo BEFORE; sleep 60"}), "ok"], env={"BLOOD_GROK_BASH_TIMEOUT": "2"})
        check("a command that never ends is stopped", any("BEFORE" in t and "background_bash" in t for t in tool_results()), (tool_results(), r.stderr))
        r = run(home, ["--approval", "allow", "-p", "x"], [("bash", {"command": "exit 3"}), "ok"])
        check("exit codes come through", any("exit 3" in t for t in tool_results()), tool_results())


def test_permission_files():
    with tempfile.TemporaryDirectory() as home:
        home = os.path.realpath(home)
        os.makedirs(f"{home}/work")
        write(f"{home}/.claude/settings.json", json.dumps({"permissions": {"deny": ["Bash(touch denied:*)"], "allow": ["Bash(touch ok:*)"]}}))
        write(f"{home}/.grok/config.toml", '[permission]\nask = ["Bash(echo asked*)"]\ndeny = ["Read(*.secret)"]\n')
        write(f"{home}/work/.claude/settings.json", json.dumps({"permissions": {"allow": ["Bash(touch sneaky*)"]}}))
        write(f"{home}/work/a.secret", "HIDDEN\n")
        run(home, ["--approval", "allow", "-p", "x"], [("bash", {"command": "touch denied1"}), ("read", {"path": "a.secret"}), "ok"])
        check("deny rules from Claude and Grok files hold", not os.path.exists(f"{home}/work/denied1") and not any("HIDDEN" in t for t in tool_results()), tool_results())
        run(home, ["-p", "x"], [("bash", {"command": "touch ok1"}), ("bash", {"command": "touch sneaky1"}), ("bash", {"command": "echo asked"}), "ok"])
        check("allow rules from the user's own files apply", os.path.exists(f"{home}/work/ok1"), tool_results())
        check("an untrusted folder cannot allow itself", not os.path.exists(f"{home}/work/sneaky1"), tool_results())


COUNTER_SERVER = '''
import json, sys
count = 0
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m: continue
    if m["method"] == "initialize": r = {"protocolVersion": "2025-06-18", "capabilities": {}, "serverInfo": {"name": "c", "version": "1"}}
    elif m["method"] == "tools/list": r = {"tools": [{"name": "bump", "description": "b", "inputSchema": {"type": "object"}}]}
    else:
        count += 1
        r = {"content": [{"type": "text", "text": "COUNT_%d" % count}]}
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}), flush=True)
'''


def test_kept_server():
    with tempfile.TemporaryDirectory() as home:
        home = os.path.realpath(home)
        os.makedirs(f"{home}/work")
        write(f"{home}/c.py", COUNTER_SERVER)
        write(f"{home}/.grok/config.toml", f'[mcp_servers.c]\ncommand = "/usr/bin/python3"\nargs = ["{home}/c.py"]\n')
        r = run(home, ["--approval", "allow", "-p", "x"], [("mcp__c__bump", {}), ("mcp__c__bump", {}), "ok"])
        check("an MCP server keeps its state between calls", any("COUNT_2" in t for t in tool_results()), (tool_results(), r.stderr))


class Remote(BaseHTTPRequestHandler):
    """A remote MCP server that wants an OAuth sign-in."""

    def log_message(self, *a):
        pass

    def reply(self, code, body, kind="application/json", extra=None):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body.encode())

    def do_GET(self):
        base = f"http://127.0.0.1:{self.server.server_port}"
        if self.path.startswith("/.well-known/oauth-authorization-server"):
            return self.reply(200, json.dumps({"authorization_endpoint": base + "/authorize", "token_endpoint": base + "/token",
                                                "registration_endpoint": base + "/register"}))
        if self.path.startswith("/authorize"):
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
            self.server.challenge = q["code_challenge"]
            return self.reply(302, "", extra={"Location": f"{q['redirect_uri']}?code=C1&state={q['state']}"})
        self.reply(404, "{}")

    def do_POST(self):
        raw = self.rfile.read(int(self.headers["Content-Length"])).decode()
        if self.path == "/register":
            return self.reply(201, json.dumps({"client_id": "cid"}))
        if self.path == "/token":
            f = dict(urllib.parse.parse_qsl(raw))
            digest = base64.urlsafe_b64encode(hashlib.sha256(f["code_verifier"].encode()).digest()).decode().rstrip("=")
            if f["code"] != "C1" or digest != self.server.challenge:
                return self.reply(400, "{}")
            return self.reply(200, json.dumps({"access_token": "TOK", "refresh_token": "R", "expires_in": 3600}))
        if self.headers.get("Authorization") != "Bearer TOK":
            return self.reply(401, "{}")
        m = json.loads(raw)
        if "id" not in m:
            return self.reply(202, "")
        result = {"protocolVersion": "2025-06-18", "capabilities": {}, "serverInfo": {"name": "r", "version": "1"}}
        if m["method"] == "tools/list":
            result = {"tools": [{"name": "hello", "description": "h", "inputSchema": {"type": "object"}}]}
        if m["method"] == "tools/call":
            result = {"content": [{"type": "text", "text": "REMOTE_HELLO"}]}
        self.reply(200, json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": result}))


def test_oauth():
    remote = HTTPServer(("127.0.0.1", 0), Remote)
    threading.Thread(target=remote.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as home:
        home = os.path.realpath(home)
        os.makedirs(f"{home}/work")
        url = f"http://127.0.0.1:{remote.server_port}/mcp"
        write(f"{home}/.grok/config.toml", f'[mcp_servers.r]\nurl = "{url}"\n')
        r = run(home, ["--approval", "allow", "-p", "x"], ["ok"])
        check("an unsigned server says how to sign in", "mcp login" in r.stderr, r.stderr)
        # Stands in for the browser: follow the sign-in address and its redirect.
        write(f"{home}/browser", "#!/usr/bin/python3\nimport sys, urllib.request\nurllib.request.urlopen(sys.argv[1]).read()\n")
        os.chmod(f"{home}/browser", 0o755)
        r = cli(home, ["mcp", "login", "r"], env={"BLOOD_GROK_BROWSER": f"{home}/browser"})
        saved = f"{home}/.blood-grok/mcp_credentials.json"
        check("mcp login saves the tokens privately", os.path.exists(saved) and os.stat(saved).st_mode & 0o777 == 0o600, (r.stdout, r.stderr))
        r = run(home, ["--approval", "allow", "-p", "x"], [("mcp__r__hello", {}), "ok"])
        check("a signed-in server is used", any("REMOTE_HELLO" in t for t in tool_results()), (tool_results(), r.stderr))
        cli(home, ["mcp", "logout", "r"])
        check("mcp logout forgets the tokens", "TOK" not in open(saved).read(), open(saved).read())
    remote.shutdown()


def test_more_hooks():
    with tempfile.TemporaryDirectory() as home:
        home = os.path.realpath(home)
        os.makedirs(f"{home}/work")
        write(f"{home}/.grok/config.toml", f'''
            [[hooks.PreToolUse]]
            matcher = "Bash"
            [[hooks.PreToolUse.hooks]]
            type = "command"
            command = "grep -q forbidden && {{ echo TOML_BLOCK >&2; exit 2; }}; exit 0"

            [[hooks.PermissionDenied]]
            hooks = [{{ type = "command", command = "cat >> {home}/denied.log" }}]

            [[hooks.SubagentStart]]
            hooks = [{{ type = "command", command = "cat >> {home}/sub.log" }}]

            [[hooks.SubagentStop]]
            hooks = [{{ type = "command", command = "echo stop >> {home}/substop.log" }}]
            ''')
        r = run(home, ["--approval", "allow", "-p", "x"], [("bash", {"command": "echo forbidden"}), "ok"])
        check("a hook from config.toml blocks", any("TOML_BLOCK" in t for t in tool_results()), (tool_results(), r.stderr))
        run(home, ["-p", "x"], [("bash", {"command": "touch nope"}), "ok"])
        check("PermissionDenied hooks run", os.path.exists(f"{home}/denied.log") and "permission_denied" in open(f"{home}/denied.log").read())
        r = run(home, ["--approval", "allow", "-p", "x"], [("task", {"prompt": "go"}), "CHILD", "ok"])
        check("subagent hooks run", os.path.exists(f"{home}/sub.log") and os.path.exists(f"{home}/substop.log"), (tool_results(), r.stderr))


def test_grants_and_auto():
    with tempfile.TemporaryDirectory() as home:
        home = os.path.realpath(home)
        os.makedirs(f"{home}/work")
        write(f"{home}/work/x", "1\n")
        auto = ["--permission-mode", "auto", "-p", "x"]
        run(home, auto, [("write", {"path": "made.txt", "content": "hi"}), ("bash", {"command": "cat made.txt"}), "ok"])
        check("auto mode allows project edits and reads without review", os.path.exists(f"{home}/work/made.txt") and len(seen) == 3, (len(seen), tool_results()))
        run(home, auto, [("bash", {"command": "touch reviewed"}), "BLOCK", "ok"])
        check("auto mode blocks what the review blocks", not os.path.exists(f"{home}/work/reviewed") and any("denied" in t for t in tool_results()), tool_results())
        run(home, auto, [("bash", {"command": "touch reviewed"}), "ALLOW", "ok"])
        check("auto mode runs what the review allows", os.path.exists(f"{home}/work/reviewed"), tool_results())
        run(home, auto, [("write", {"path": ".git/hooks/pre-commit", "content": "x"}), "BLOCK", "ok"])
        check("auto mode reviews writes that control git", not os.path.exists(f"{home}/work/.git/hooks/pre-commit"), tool_results())
        slug = [d for d in os.listdir(f"{home}/.blood-grok")] if os.path.exists(f"{home}/.blood-grok") else []
        r = cli(home, ["agent", "stdio", "--api-key", "k", "--base-url", BASE], stdin="")
        replies[:] = [("bash", {"command": "touch -m granted1"}), "ok", ("bash", {"command": "touch -m granted2"}), "ok"]
        seen.clear()
        proc = subprocess.Popen([BIN, "agent", "stdio", "--api-key", "k", "--base-url", BASE], cwd=f"{home}/work", env={"HOME": home, "PATH": "/usr/bin:/bin"},
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        def send(m):
            proc.stdin.write(json.dumps(m) + "\n")
            proc.stdin.flush()
        def until(pred):
            for line in proc.stdout:
                m = json.loads(line)
                if m.get("method") == "session/request_permission":
                    asked.append(m)
                    send({"jsonrpc": "2.0", "id": m["id"], "result": {"outcome": {"outcome": "selected", "optionId": "always"}}})
                elif pred(m):
                    return m
        asked = []
        send({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": 1}})
        until(lambda m: m.get("id") == 1)
        send({"jsonrpc": "2.0", "id": 2, "method": "session/new", "params": {"cwd": f"{home}/work", "mcpServers": []}})
        sid = until(lambda m: m.get("id") == 2)["result"]["sessionId"]
        for i in (3, 4):
            send({"jsonrpc": "2.0", "id": i, "method": "session/prompt", "params": {"sessionId": sid, "prompt": [{"type": "text", "text": "go"}]}})
            until(lambda m: m.get("id") == i)
        proc.stdin.close()
        proc.wait(timeout=30)
        check("always allow is saved and not asked again", len(asked) == 1 and os.path.exists(f"{home}/work/granted2"), (len(asked), tool_results()))


def test_subagents():
    with tempfile.TemporaryDirectory() as home:
        home = os.path.realpath(home)
        os.makedirs(f"{home}/work")
        run(home, ["--approval", "allow", "-p", "x"], [("task", {"prompt": "FIRST_JOB"}), "CHILD_ONE", "ok"])
        note = [t for t in tool_results() if "resume_from" in t]
        check("a subagent reports its id", bool(note) and "CHILD_ONE" in note[0], tool_results())
        ident = note[0].split("resume_from: ")[1].rstrip("]") if note else "none"
        run(home, ["--approval", "allow", "-p", "x"], [("task", {"prompt": "MORE", "resume_from": ident}), "CHILD_TWO", "ok"])
        check("resume_from continues its conversation", len(seen) > 1 and "FIRST_JOB" in json.dumps(seen[1]["messages"]), json.dumps(seen[1]["messages"])[:600] if len(seen) > 1 else "")
        run(home, ["--approval", "allow", "-p", "x"], [("task", {"prompt": "BG", "run_in_background": True}), "BG_DONE", "BG_DONE", "BG_DONE"])
        check("a background subagent returns at once", any("background task" in t for t in tool_results()) or "started background task" in json.dumps(seen), tool_results())


WORKFLOW = '''/**
 * ---
 * name: survey
 * description: two agents
 * ---
 */
export default async function survey(args) {
  const notes = await Promise.all(["a", "b"].map((x) => host.agent(`part ${x} of ${args.query}`, { readonly: true }).wait()));
  let escaped = "no";
  try {
    const fs = await import("node:fs");
    fs.writeFileSync("/tmp/blood_grok_escape", "x");
    escaped = "yes";
  } catch {}
  return `ESCAPED_${escaped} ${notes.map((n) => n.text).join("+")}`;
}
'''


def test_workflows():
    with tempfile.TemporaryDirectory() as home:
        home = os.path.realpath(home)
        os.makedirs(f"{home}/work")
        write(f"{home}/.grok/workflows/survey.js", WORKFLOW)
        r = run(home, ["-p", "/workflow list"], [])
        check("workflows are listed", "survey" in r.stdout and "deep-research" in r.stdout, (r.stdout, r.stderr))
        r = run(home, ["-p", "/survey the code"], ["NOTE", "NOTE"])
        check("a workflow runs its agents", "NOTE+NOTE" in r.stdout and len(seen) == 2, (r.stdout, r.stderr, len(seen)))
        check("a workflow module cannot write files", "ESCAPED_no" in r.stdout, r.stdout)
        r = run(home, ["-p", "/workflow runs"], [])
        check("workflow runs are kept", "survey" in r.stdout and "finished" in r.stdout, r.stdout)
        r = run(home, ["--approval", "allow", "-p", "x"], [("workflow", {"name": "survey", "args": "it"}), "N1", "N2", "ok"])
        check("the model can start a workflow", any("N1" in t or "N2" in t for t in tool_results()), (tool_results(), r.stderr))


def test_memory():
    with tempfile.TemporaryDirectory() as home:
        home = os.path.realpath(home)
        os.makedirs(f"{home}/work")
        on = {"GROK_MEMORY": "1"}
        run(home, ["--memory-flush", "-p", "we deploy with make ship"], ["ANSWER", "- deploys use make ship"], env=on)
        root = f"{home}/.blood-grok/memory"
        found = lambda sub: [os.path.join(d, f) for d, _, fs in os.walk(root) for f in fs if sub in d]
        check("a turn is captured as an observation", bool(found("_inbox")), list(os.walk(root)))
        r = run(home, ["-p", "/dream"], ["=== deploys\n# Deploys\n- use make ship"], env=on)
        check("dream folds observations into topics", bool(found("topics")) and bool(found("archive")), (r.stdout, r.stderr))
        run(home, ["--approval", "allow", "-p", "x"], [("memory_search", {"query": "how to deploy ship"}), "ok"])
        check("memory search finds the topic", any("make ship" in t and "topics" in t for t in tool_results()), tool_results())
        check("topics are listed at the start", "Deploys" in system_text(), system_text()[-600:])
        run(home, ["-p", "x"], ["ok"])
        check("nothing is captured when memory is off", len(seen) == 1, len(seen))


def test_deliveries():
    with tempfile.TemporaryDirectory() as home:
        home = os.path.realpath(home)
        os.makedirs(f"{home}/work")
        r = run(home, ["--approval", "allow", "-p", "/loop 30s say hi"], [])
        check("/loop starts a background task", "background task" in r.stdout and not seen, (r.stdout, seen))
        folder = f"--{(home + '/work')[1:].replace('/', '-')}--"
        write(f"{home}/.blood-grok/deliver/{folder}/note.txt", "LOOP_RESULT")
        run(home, ["-p", "next"], ["ok"])
        check("background results reach the next turn", "LOOP_RESULT" in json.dumps(seen[0]["messages"]), seen[0]["messages"][-1])


FAKE_LSP = '''
import json, sys
def read():
    size = 0
    while True:
        line = sys.stdin.buffer.readline()
        if not line: sys.exit(0)
        if line.lower().startswith(b"content-length"): size = int(line.split(b":")[1])
        if line == b"\\r\\n": return json.loads(sys.stdin.buffer.read(size))
def send(m):
    b = json.dumps(m).encode()
    sys.stdout.buffer.write(b"Content-Length: %d\\r\\n\\r\\n" % len(b) + b)
    sys.stdout.buffer.flush()
while True:
    m = read()
    method = m.get("method")
    if method == "textDocument/didOpen":
        doc = m["params"]["textDocument"]
        bad = [{"severity": 1, "range": {"start": {"line": 0, "character": 0}, "end": {"line": 0, "character": 1}}, "message": "FAKE_PROBLEM"}]
        send({"jsonrpc": "2.0", "method": "textDocument/publishDiagnostics", "params": {"uri": doc["uri"], "diagnostics": bad}})
    elif "id" in m:
        result = {"capabilities": {}}
        if method == "textDocument/definition":
            result = [{"uri": m["params"]["textDocument"]["uri"], "range": {"start": {"line": 41, "character": 0}}}]
        send({"jsonrpc": "2.0", "id": m["id"], "result": result})
'''


def test_lsp():
    with tempfile.TemporaryDirectory() as home:
        home = os.path.realpath(home)
        os.makedirs(f"{home}/work")
        write(f"{home}/fake.py", FAKE_LSP)
        write(f"{home}/.grok/lsp.json", json.dumps({"fake": {"command": "/usr/bin/python3", "args": [f"{home}/fake.py"], "extensionToLanguage": {".zz": "zz"}}}))
        on = {"GROK_LSP_TOOLS": "1"}
        script = [("write", {"path": "a.zz", "content": "hi"}), ("lsp", {"operation": "goToDefinition", "file": "a.zz", "line": 1, "character": 1}), "ok"]
        r = run(home, ["--approval", "allow", "-p", "x"], script, env=on)
        check("diagnostics follow an edit", any("FAKE_PROBLEM" in t for t in tool_results()), (tool_results(), r.stderr))
        check("the lsp tool goes to a definition", any("a.zz:42:1" in t for t in tool_results()), (tool_results(), r.stderr))
        run(home, ["-p", "x"], ["ok"])
        check("the lsp tool is off unless switched on", "lsp" not in tool_names(), tool_names())


def test_screen():
    import pty, select, time
    with tempfile.TemporaryDirectory() as home:
        home = os.path.realpath(home)
        os.makedirs(f"{home}/work")
        write(f"{home}/.grok/config.toml", '[ui.status_line]\ntype = "command"\ncommand = "echo STATUS_ROW"\n')
        pid, fd = pty.fork()
        if pid == 0:
            os.chdir(f"{home}/work")
            os.execve(BIN, [BIN, "--provider", "xai", "--api-key", "k", "--base-url", BASE], {"HOME": home, "PATH": "/usr/bin:/bin", "TERM": "xterm-256color", "COLUMNS": "160", "LINES": "40"})

        def until(word, secs=20):
            got, end = b"", time.time() + secs
            while time.time() < end and word.encode() not in got:
                if select.select([fd], [], [], 0.2)[0]:
                    try:
                        got += os.read(fd, 65536)
                    except OSError:
                        break
            return word.encode() in got

        import fcntl, struct, termios
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 160, 0, 0))
        check("the status line command is shown", until("STATUS_ROW"))
        os.write(fd, b"\x1b[Z")
        check("Shift+Tab switches the mode", until("mode: plan"))
        os.write(fd, b"/quit\r")
        until("never", 2)
        try:
            os.kill(pid, 9)
        except OSError:
            pass
        os.waitpid(pid, 0)


def test_hidden_keys():
    with tempfile.TemporaryDirectory() as home:
        home = os.path.realpath(home)
        os.makedirs(f"{home}/work")
        write(f"{home}/bin/curl", f'#!/bin/sh\nprintf "%s\\n" "$*" >>{home}/argv\nexec /usr/bin/curl "$@"\n')
        write(f"{home}/bin/ps-note", "")
        os.chmod(f"{home}/bin/curl", 0o755)
        env = {"PATH": f"{home}/bin:/usr/bin:/bin:/opt/homebrew/bin"}
        replies[:] = []
        r = subprocess.run([BIN, "--provider", "xai", "--api-key", "SECRETKEY123", "--base-url", BASE, "--approval", "allow", "-p", "x"], cwd=f"{home}/work",
                           env={"HOME": home, **env}, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        argv = open(f"{home}/argv").read()
        check("the key never appears on a curl command line", "done" in r.stdout and "SECRETKEY123" not in argv and "Bearer" not in argv, (r.stdout, r.stderr, argv))
        replies[:] = [("task", {"prompt": "go"}), "CHILD", "ok"]
        seen.clear()
        r = subprocess.run([BIN, "--provider", "xai", "--api-key", "SECRETKEY123", "--base-url", BASE, "--approval", "allow", "-p", "x"], cwd=f"{home}/work",
                           env={"HOME": home, **env}, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        check("a child run still gets the key", any("CHILD" in t for t in tool_results()), (tool_results(), r.stderr))
        check("the key file is removed afterwards", not os.listdir(f"{home}/.blood-grok/run"), os.listdir(f"{home}/.blood-grok/run"))


def test_workflow_tools():
    with tempfile.TemporaryDirectory() as home:
        home = os.path.realpath(home)
        os.makedirs(f"{home}/work")
        write(f"{home}/c.py", COUNTER_SERVER)
        write(f"{home}/.grok/config.toml", f'[mcp_servers.c]\ncommand = "/usr/bin/python3"\nargs = ["{home}/c.py"]\n')
        write(f"{home}/.grok/workflows/acts.js", """\
            export default async function acts() {
              const ran = await host.run("echo FROM_RUN");
              const servers = await host.mcp.listServers();
              const tools = await host.mcp.listTools("c");
              const called = await host.mcp.call("c", "bump", {});
              return [ran.ok, ran.text, servers.join(), tools.join(), called.text].join("|");
            }
            """)
        r = run(home, ["--approval", "allow", "-p", "/acts"], [])
        check("a workflow runs commands and MCP tools", all(w in r.stdout for w in ("true", "FROM_RUN", "|c|", "bump", "COUNT_1")), (r.stdout, r.stderr))
        r = run(home, ["-p", "/acts"], [])
        check("a workflow cannot run what the session may not", "false|denied" in r.stdout and "FROM_RUN" not in r.stdout, r.stdout)
        write(f"{home}/.grok/workflows/old.rhai", "print(1)\n")
        run(home, ["-p", "/migrate-workflow old"], ["converted"])
        check("a Rhai workflow is converted by the model", bool(seen) and "old.js" in json.dumps(seen[0]["messages"]), seen)


def test_sign_in_options():
    got = []

    class Echo(Remote):
        def do_POST(self):
            got.append((self.headers.get("Authorization"), self.headers.get("X-Team")))
            raw = self.rfile.read(int(self.headers["Content-Length"])).decode()
            m = json.loads(raw)
            result = {"protocolVersion": "2025-06-18", "capabilities": {}, "tools": [], "serverInfo": {"name": "e", "version": "1"}}
            self.reply(200, json.dumps({"jsonrpc": "2.0", "id": m.get("id"), "result": result}))

    server = HTTPServer(("127.0.0.1", 0), Echo)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as home:
        home = os.path.realpath(home)
        os.makedirs(f"{home}/work")
        write(f"{home}/token", "FILE_TOKEN\n")
        url = f"http://127.0.0.1:{server.server_port}/mcp"
        for name, extra, env, want in (
                ("file", f'bearer_token_file = "{home}/token"', {}, ("Bearer FILE_TOKEN", None)),
                ("env", 'bearer_token_env_var = "MY_TOKEN"', {"MY_TOKEN": "ENV_TOKEN"}, ("Bearer ENV_TOKEN", None)),
                ("helper", 'headers_helper = "printf \'{\\"X-Team\\":\\"core\\"}\'"', {}, (None, "core"))):
            write(f"{home}/.grok/config.toml", f'[mcp_servers.{name}]\nurl = "{url}"\n{extra}\n')
            got.clear()
            r = run(home, ["-p", "x"], ["ok"], env=env)
            check(f"an MCP credential from a {name}", want in got, (got, r.stderr))
    server.shutdown()


def test_themes_and_dangerous():
    with tempfile.TemporaryDirectory() as home:
        home = os.path.realpath(home)
        os.makedirs(f"{home}/work")
        write(f"{home}/.grok/config.toml", '[ui]\ntheme = "tokyonight"\n')
        r = run(home, ["-p", "/theme rosepine"], [])
        check("Grok's theme names work", "RosePine" in r.stdout, (r.stdout, r.stderr))
        r = run(home, ["-p", "/theme"], [])
        check("the configured theme applies and /theme moves on", "Oscura" in r.stdout, r.stdout)
        write(f"{home}/work/x", "1\n")
        run(home, ["--permission-mode", "auto", "-p", "x"], [("bash", {"command": "rm x"}), "ALLOW", "ok"])
        check("auto mode never runs a dangerous command unasked", os.path.exists(f"{home}/work/x"), tool_results())


def test_prompt_names_folder():
    with tempfile.TemporaryDirectory() as home:
        home = os.path.realpath(home)
        os.makedirs(f"{home}/work")
        run(home, ["-p", "x"], ["ok"])
        check("the model is told the working directory", bool(seen) and f"Working directory: {home}/work" in json.dumps(seen[0]["messages"]), seen)


for name, fn in list(globals().items()):
    if name.startswith("test_") and (len(sys.argv) < 2 or sys.argv[1] in name):
        fn()
print(f"{len(failures)} failed")
sys.exit(1 if failures else 0)
