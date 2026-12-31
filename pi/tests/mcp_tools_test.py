#!/usr/bin/env python3
"""A model calls tools on a stdio MCP server and an HTTP MCP server configured in mcp.json."""
import json, os, subprocess, sys, tempfile, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blood-pi")
bodies, http_seen = [], []

STDIO = r'''
import json, os, sys
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m:
        continue
    r = {}
    if m["method"] == "tools/list":
        r = {"tools": [{"name": "add-up", "description": "Add numbers", "inputSchema": {"type": "object", "properties": {"nums": {"type": "array", "items": {"type": "number"}}}}}]}
    if m["method"] == "tools/call":
        r = {"content": [{"type": "text", "text": "sum=%s tag=%s" % (sum(m["params"]["arguments"]["nums"]), os.environ.get("TAG"))}]}
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}), flush=True)
'''


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, text, kind="application/json", extra=()):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(text.encode())

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/mcp":
            http_seen.append((body.get("method"), self.headers.get("Authorization"), self.headers.get("Mcp-Session-Id")))
            r = {}
            if body.get("method") == "tools/list":
                r = {"tools": [{"name": "lookup", "description": "Look up", "inputSchema": {"type": "object"}}]}
            if body.get("method") == "tools/call":
                r = {"content": [{"type": "text", "text": "found " + body["params"]["arguments"]["word"]}]}
            out = json.dumps({"jsonrpc": "2.0", "id": body.get("id"), "result": r})
            return self.reply("event: message\ndata: %s\n\n" % out, "text/event-stream", [("Mcp-Session-Id", "sess-9")])
        bodies.append(body)
        msg, finish = {"role": "assistant", "content": "done"}, "stop"
        if not any(m["role"] == "tool" for m in body["messages"]):
            msg["tool_calls"] = [
                {"index": 0, "id": "a", "type": "function", "function": {"name": "mcp__calc__add_up", "arguments": '{"nums":[2,3,4]}'}},
                {"index": 1, "id": "b", "type": "function", "function": {"name": "mcp__docs__lookup", "arguments": '{"word":"otter"}'}}]
            finish = "tool_calls"
        self.reply(json.dumps({"choices": [{"message": msg, "finish_reason": finish}]}))


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % server.server_port
    with tempfile.TemporaryDirectory() as tmp:
        tmp = os.path.realpath(tmp)
        agent = os.path.join(tmp, "agent")
        os.makedirs(agent)
        with open(os.path.join(tmp, "calc.py"), "w") as f:
            f.write(STDIO)
        with open(os.path.join(agent, "mcp.json"), "w") as f:
            json.dump({"mcpServers": {
                "calc": {"command": sys.executable, "args": ["calc.py"], "env": {"TAG": "${MY_TAG}"}, "exposure": "direct"},
                "docs": {"url": base + "/mcp", "headers": {"Authorization": "Bearer ${DOCS_TOKEN}"}, "exposure": "direct"},
                "off": {"command": "/nope", "enabled": False}}}, f)
        env = {"PATH": os.environ["PATH"], "HOME": tmp, "PI_CODING_AGENT_DIR": agent, "OPENAI_API_KEY": "x",
               "MY_TAG": "blue", "DOCS_TOKEN": "t0ken"}
        args = [BIN, "--provider", "openai", "--model", "gpt-4o", "--base-url", base + "/v1"]

        def run(*extra):
            r = subprocess.run(args + list(extra), cwd=tmp, env=env, capture_output=True, text=True, timeout=60)
            assert r.returncode == 0, (r.stdout, r.stderr)

        run("--approval", "allow", "-p", "go")
        names = [t["function"]["name"] for t in bodies[0]["tools"]]
        assert "mcp__calc__add_up" in names and "mcp__docs__lookup" in names and "read" in names, names
        results = [m["content"] for m in bodies[-1]["messages"] if m["role"] == "tool"]
        assert results == ["sum=9 tag=blue", "found otter"], results
        sent = [m for m in bodies[-1]["messages"] if m.get("tool_calls")][0]["tool_calls"]
        assert json.loads(sent[0]["function"]["arguments"]) == {"nums": [2, 3, 4]}, sent
        assert ("tools/call", "Bearer t0ken", "sess-9") in http_seen, http_seen
        print("PASS stdio and HTTP MCP tools are listed, called and returned")

        run("--continue", "--approval", "allow", "-p", "again")
        sent = [m for m in bodies[-1]["messages"] if m.get("tool_calls")][0]["tool_calls"]
        assert json.loads(sent[0]["function"]["arguments"]) == {"nums": [2, 3, 4]}, sent
        print("PASS MCP arguments survive the saved session")

        bodies.clear()
        run("--no-session", "--approval", "deny", "-p", "go")
        results = [m["content"] for m in bodies[-1]["messages"] if m["role"] == "tool"]
        assert all("denied" in r for r in results), results
        bodies.clear()
        run("--no-session", "--no-mcp", "-p", "go")
        assert not any(t["function"]["name"].startswith("mcp__") for t in bodies[0]["tools"])
        print("PASS MCP calls need approval and --no-mcp turns them off")
    server.shutdown()
    print("MCP_TOOLS_ALL_OK")


if __name__ == "__main__":
    main()
