#!/usr/bin/env python3
"""End-to-end check of engine/mcp.blood against fake stdio and HTTP MCP servers.

Builds a throwaway runner package in a temporary folder from a copy of mcp.blood,
mcp_proc.c, util.blood, net.blood and the engine's manifest, then drives it.
No network beyond loopback. Uses $BLOOD, else the pinned toolchain.
"""
import json, os, re, shutil, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# ---- fake server logic (shared by both transports) ----

TOOLS = [
    {"name": "echo", "description": "Echo text", "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}}}},
    {"name": "fail", "description": "Always an error", "inputSchema": {"type": "object"}},
    {"name": "weird name.é/" + "x" * 80, "description": "", "title": "Titled"},
    {"name": "weird name.é/" + "x" * 80 + "y", "inputSchema": {"properties": {}}},
    {"name": "a.b", "description": "dot"},
    {"name": "a_b", "description": "underscore"},
]


def answer(message):
    """The JSON-RPC reply for a request, or None for a notification."""
    if "id" not in message or "method" not in message:
        return None
    method, params = message["method"], message.get("params", {})
    result = None
    if method == "initialize":
        result = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}, "resources": {}},
                  "serverInfo": {"name": "fake", "version": "1"}}
    elif method == "tools/list":
        if params.get("cursor") == "p2":
            result = {"tools": TOOLS[2:]}
        else:
            result = {"tools": TOOLS[:2], "nextCursor": "p2"}
    elif method == "resources/list":
        result = {"resources": [{"uri": "mem://one", "name": "one"}]}
    elif method == "resources/read":
        result = {"contents": [{"uri": params["uri"], "text": "resource body"}]}
    elif method == "tools/call":
        name, args = params["name"], params.get("arguments", {})
        if name == "fail":
            result = {"content": [{"type": "text", "text": "it broke"}], "isError": True}
        elif args.get("text") == "env":
            keys = ["MCP_SECRET", "EXTRA", "HOME"]
            result = {"content": [{"type": "text", "text": ",".join("%s=%s" % (k, "yes" if k in os.environ else "no") for k in keys) + " cwd=" + os.getcwd()}]}
        elif args.get("text") == "structured":
            result = {"structuredContent": {"n": 12345678901234567890}}
        else:
            result = {"content": [{"type": "text", "text": "%s:%s" % (name, args.get("text", ""))},
                                  {"type": "image", "mimeType": "image/png", "data": "AAAA"}]}
    else:
        return {"jsonrpc": "2.0", "id": message["id"], "error": {"code": -32601, "message": "Method not found"}}
    return {"jsonrpc": "2.0", "id": message["id"], "result": result}


def stdio_server(mode, pidfile):
    def out(obj):
        sys.stdout.write((obj if isinstance(obj, str) else json.dumps(obj)) + "\n")
        sys.stdout.flush()

    with open(pidfile, "a") as f:
        f.write("%d\n" % os.getpid())
    if mode == "exit":
        sys.stderr.write("boom: missing config\n")
        sys.exit(3)
    if mode == "silent":
        time.sleep(600)
    if mode == "stubborn":
        import signal
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        time.sleep(600)
    if mode == "junk":
        while True:
            out("this is not json {{{")
    if mode == "stderrflood":
        sys.stderr.write("noise\n" * 400000)
    if mode == "noise":
        out("Server starting on stdio...")
        out("[" * 200000)
        out("")
        out({"jsonrpc": "2.0", "method": "notifications/message", "params": {"level": "info"}})
        out({"jsonrpc": "2.0", "id": 999, "result": {}})
        sys.stdout.buffer.write(b"\xff\xfe\x00\n")
    if mode == "endless":
        sys.stdout.write("x" * (1 << 20))
        while True:
            sys.stdout.write("x" * (1 << 20))
    if mode == "child":
        # The leader dies; its child keeps the pipes open and must be killed.
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
        with open(pidfile, "a") as f:
            f.write("%d\n" % child.pid)
        sys.exit(1)
    for line in sys.stdin:
        message = json.loads(line)
        method = message.get("method")
        if mode == "badinit" and method == "initialize":
            out({"jsonrpc": "2.0", "id": message["id"], "result": 5})
            continue
        if mode == "hanglist" and method == "tools/list":
            continue
        if method == "tools/call":
            text = message["params"].get("arguments", {}).get("text")
            if text == "hang":
                continue
            if text == "die":
                sys.stderr.write("crashing now\n")
                sys.exit(1)
            if text == "ping":
                out({"jsonrpc": "2.0", "id": "srv-1", "method": "ping"})
                got = json.loads(sys.stdin.readline())
                out({"jsonrpc": "2.0", "id": message["id"], "result": {"content": [{"type": "text", "text": "pong " + json.dumps(got, sort_keys=True)}]}})
                continue
            if text == "stopreading":
                out(answer(message))
                time.sleep(600)
        reply = answer(message)
        if reply:
            out(reply)


class Fake(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    sessions = set()
    log = []
    expired = False

    def log_message(self, *args):
        pass

    def reply(self, status, body=b"", kind="application/json", headers=()):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)
        self.close_connection = True

    def do_DELETE(self):
        Fake.log.append(("DELETE", self.path, self.headers.get("Mcp-Session-Id")))
        self.reply(200)

    def do_POST(self):
        try:
            self.post()
        except (BrokenPipeError, ConnectionResetError):
            pass

    def post(self):
        mode = self.path.strip("/")
        message = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        method = message.get("method")
        Fake.log.append((method, self.path, self.headers.get("Mcp-Session-Id"), dict((k.lower(), v) for k, v in self.headers.items()), message))
        if mode == "hang":
            time.sleep(30)
            return
        if mode == "trickle":
            self.wfile.write(b"HTTP/1.1 200 OK\r\n")
            for _ in range(100):
                self.wfile.write(b"X-Slow: 1\r\n")
                self.wfile.flush()
                time.sleep(0.3)
            return
        if mode == "junk":
            return self.reply(200, b"<html>not mcp</html>", "text/html")
        if mode == "garbage":
            self.wfile.write(b"\x00\x01garbage\r\n\r\n")
            self.close_connection = True
            return
        if mode == "drop":
            self.close_connection = True
            return
        if mode == "error500":
            return self.reply(500, "é".encode() * 500, "text/plain")
        if mode == "auth" and self.headers.get("Authorization") != "Bearer sekret":
            return self.reply(401, b"no")
        if method == "initialize":
            sid = "s%d" % (len(Fake.sessions) + 1)
            Fake.sessions.add(sid)
        else:
            sid = self.headers.get("Mcp-Session-Id")
            if sid not in Fake.sessions:
                return self.reply(404, b"no session")
        if "method" not in message or "id" not in message:
            return self.reply(202)
        args = message.get("params", {}).get("arguments", {})
        if method == "tools/call" and args.get("text") == "expire" and not Fake.expired:
            Fake.expired = True
            Fake.sessions.discard(sid)
            return self.reply(404, b"expired")
        result = answer(message)
        extra = [("Mcp-Session-Id", sid)] if method == "initialize" else []
        if mode != "sse":
            return self.reply(200, json.dumps(result).encode(), headers=extra)
        # SSE: no length, a notification and a server ping first, multi-line
        # data, and the stream stays open after the reply.
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "close")
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        self.close_connection = True
        if method == "tools/call" and args.get("text") == "hang":
            for _ in range(100):
                self.wfile.write(b": keepalive\n\n")
                self.wfile.flush()
                time.sleep(0.1)
            return
        ping = {"jsonrpc": "2.0", "id": "h1", "method": "ping"}
        note = {"jsonrpc": "2.0", "method": "notifications/progress"}
        self.wfile.write(b": hello\n\nevent: message\ndata: " + json.dumps(note).encode() + b"\n\n")
        self.wfile.write(b"data: not json\n\ndata: " + json.dumps(ping).encode() + b"\r\n\r\n")
        body = json.dumps(result, indent=1).encode()
        self.wfile.write(b"".join(b"data: " + line + b"\n" for line in body.split(b"\n")) + b"\n")
        self.wfile.flush()
        time.sleep(3)


# ---- harness ----

PASS, FAIL = [], []


def check(name, ok, detail=""):
    (PASS if ok else FAIL).append(name)
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, "" if ok else "  " + str(detail)[:600]))


def build(work):
    engine = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    pkg = os.path.join(work, "runner")
    os.makedirs(os.path.join(pkg, "c_src"))
    for name in ["mcp.blood", "util.blood", "net.blood", "exec.blood", "package.lock", "c_src/mcp_proc.c", "c_src/exec.c"]:
        shutil.copy(os.path.join(engine, name), os.path.join(pkg, name))
    manifest = open(os.path.join(engine, "package.blood")).read()
    manifest = manifest.replace('name: "blood_engine"', 'name: "mcp_runner"')
    ffi = ('ffi: Ffi {\n        symbols: ["bm_*", "bx_*"]\n'
           '        common: Link { c_sources: ["c_src/mcp_proc.c", "c_src/exec.c"] }\n    }')
    manifest, n = re.subn(r"ffi: Ffi \{\}", ffi, manifest)
    if n != 1:
        # The engine's manifest already declares FFI; write the runner's own block.
        manifest, n = re.subn(r"ffi: Ffi \{.*?\n    \}", ffi, manifest, flags=re.S)
    assert n == 1, "could not set the runner's ffi block"
    open(os.path.join(pkg, "package.blood"), "w").write(manifest)
    open(os.path.join(pkg, "main.blood"), "w").write(RUNNER)
    blood = os.environ.get("BLOOD") or os.path.expanduser("~/Projects/ruddir-blood/lab/toolchains/blood-0.0.26/blood")
    env = dict(os.environ, BLOOD_TOOLCHAIN="local")
    binary = os.path.join(work, "mcp-runner")
    for args in (["check", "."], ["build", ".", "-o", binary]):
        done = subprocess.run([blood] + args, cwd=pkg, env=env, capture_output=True, text=True)
        if done.returncode != 0:
            sys.exit("blood %s failed:\n%s%s" % (args[0], done.stdout, done.stderr))
    return binary


def run(binary, work, servers, ops=(), env=None, timeout=60):
    scenario = os.path.join(work, "scenario.json")
    open(scenario, "w").write(json.dumps({"servers": servers, "ops": list(ops)}))
    started = time.time()
    try:
        done = subprocess.run([binary, scenario], capture_output=True, text=True, timeout=timeout,
                              env=dict(os.environ, MCP_SECRET="do-not-leak", **(env or {})))
    except subprocess.TimeoutExpired as e:
        return {"code": "hung", "states": [], "ops": [], "out": str(e.stdout), "seconds": timeout}
    lines = [json.loads(x) for x in done.stdout.splitlines() if x.startswith("{")]
    first = lines[0] if lines else {"states": []}
    return {"code": done.returncode, "states": first["states"], "start_ms": first.get("start_ms"),
            "tool_count": first.get("tool_count"), "ops": [x for x in lines if "r" in x],
            "stopped": any("stopped" in x for x in lines), "out": done.stdout[-600:] + done.stderr[-600:],
            "seconds": time.time() - started}


def alive(pid):
    state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    return bool(state) and not state.startswith("Z")


def main():
    work = os.path.realpath(tempfile.mkdtemp(prefix="mcp-test-"))
    pids = os.path.join(work, "pids")
    try:
        binary = build(work)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        httpd.daemon_threads = True
        httpd.handle_error = lambda *a: None
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        base = "http://127.0.0.1:%d/" % httpd.server_port
        tests(binary, work, pids, base)
        time.sleep(0.5)
        left = [int(p) for p in open(pids).read().split() if alive(int(p))]
        check("no server process outlives the runner", not left, left)
        for pid in left:
            os.kill(pid, 9)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print("\n%d passed, %d failed" % (len(PASS), len(FAIL)))
    sys.exit(1 if FAIL else 0)


def tests(binary, work, pids, base):
    me = os.path.abspath(__file__)

    def stdio(name, mode="ok", **extra):
        return dict({"name": name, "command": sys.executable, "args": [me, "--serve", mode, pids],
                     "startup_timeout_ms": 8000, "tool_timeout_ms": 1500}, **extra)

    def web(name, path, **extra):
        return dict({"name": name, "url": base + path, "startup_timeout_ms": 5000, "tool_timeout_ms": 1500}, **extra)

    def call(function, **args):
        return {"function": function, "arguments": json.dumps(args, indent=2)}

    # ---- a healthy stdio server ----
    r = run(binary, work, [stdio("good", env=[["EXTRA", "1"]], cwd=work)], [
        call("mcp__good__echo", text="hi\nthere \"q\" é"),
        call("mcp__good__fail"),
        call("mcp__good__echo", text="env"),
        call("mcp__good__echo", text="structured"),
        call("mcp__good__echo", text="ping"),
        {"op": "read", "server": "good", "uri": "mem://one"},
        call("mcp__good__nothing"),
        {"function": "mcp__good__echo", "arguments": "[1]"},
        {"function": "mcp__good__echo", "arguments": ""},
        {"op": "read", "server": "nope", "uri": "x"},
    ])
    check("stdio: runs and stops cleanly", r["code"] == 0 and r["stopped"], r["out"])
    state = r["states"][0] if r["states"] else {}
    check("stdio: ready with no error", state.get("ready") and not state.get("error"), state)
    tools = state.get("tools", [])
    names = [t["function_name"] for t in tools]
    check("stdio: paginated tool list", len(tools) == len(TOOLS), names)
    check("names: flat, at most 64, unique",
          names and all(re.fullmatch(r"[A-Za-z0-9_-]{1,64}", n) for n in names) and len(set(names)) == len(names), names)
    check("names: plain form and raw name kept", "mcp__good__echo" in names and tools[4]["name"] == "a.b", names)
    check("tools: title as description, schema always has type and properties",
          tools and tools[2]["description"] == "Titled" and all(
              json.loads(t["input_schema"]).get("type") == "object" and "properties" in json.loads(t["input_schema"]) for t in tools), tools)
    check("resources: listed", state.get("resources") == [{"uri": "mem://one", "name": "one"}], state.get("resources"))
    ops = [o["r"] for o in r["ops"]] + [{"ok": None, "text": "", "result_json": ""}] * 10
    check("call: text, escapes, image placeholder", ops[0]["ok"] and ops[0]["text"] == 'echo:hi\nthere "q" é\n[image image/png omitted]', ops[0])
    check("call: raw result kept", '"data":"AAAA"' in ops[0]["result_json"], ops[0])
    check("call: isError", ops[1]["ok"] is False and ops[1]["text"] == "it broke" and ops[1]["result_json"], ops[1])
    check("env: secrets withheld, configured env and cwd applied",
          ops[2]["text"].startswith("MCP_SECRET=no,EXTRA=yes,HOME=yes cwd=" + work), ops[2])
    check("call: structured content, big number exact", ops[3]["text"] == '{"n":12345678901234567890}', ops[3])
    check("call: server ping answered", '"srv-1"' in ops[4]["text"] and '"result"' in ops[4]["text"], ops[4])
    check("resource read", ops[5]["ok"] and ops[5]["text"] == "resource body", ops[5])
    check("call: unknown tool and bad arguments refused", ops[6]["ok"] is False and ops[7]["ok"] is False, ops[6:8])
    check("call: empty arguments", ops[8]["ok"], ops[8])
    check("resource: unknown server", ops[9]["ok"] is False, ops[9])

    # ---- filters, disabled ----
    r = run(binary, work, [stdio("f", enabled_tools=["echo", "fail"], disabled_tools=["fail"]), stdio("off", enabled="no")])
    check("filters: enabled and disabled tools", [t["name"] for t in r["states"][0]["tools"]] == ["echo"], r["out"])
    check("disabled server: not ready, nothing started", r["states"][1]["error"] == "disabled" and r["tool_count"] == 1, r["states"])

    # ---- servers that fail to start; a healthy one beside them still works ----
    bad = {
        "missing": {"name": "missing", "command": "/no/such/program"},
        "badcwd": stdio("badcwd", cwd="/no/such/dir"),
        "nothing": {"name": "nothing"},
    }
    for mode in ["exit", "silent", "stubborn", "junk", "endless", "badinit", "hanglist", "child"]:
        bad[mode] = stdio(mode, mode, startup_timeout_ms=1500)
    for label, config in bad.items():
        r = run(binary, work, [config, stdio("good")], [call("mcp__good__echo", text="still"), call("mcp__%s__echo" % label)])
        s = r["states"][0] if r["states"] else {}
        ok = (r["code"] == 0 and s.get("ready") is False and s.get("error") and not s.get("tools")
              and r["states"][1]["ready"] and r["ops"][0]["r"]["ok"] and not r["ops"][1]["r"]["ok"] and r["seconds"] < 14)
        check("start failure: %s" % label, ok, (r["code"], r["seconds"], s, r["out"]))
        if label == "exit":
            check("start failure: stderr is reported", "boom: missing config" in s.get("error", ""), s)

    r = run(binary, work, [stdio("noise", "noise"), stdio("flood", "stderrflood")])
    check("stray output, deep JSON and bad UTF-8 are skipped", r["code"] == 0 and r["states"][0]["ready"], r["out"])
    check("stderr flood does not block the server", r["code"] == 0 and r["states"][1]["ready"], r["out"])

    # ---- failures during calls ----
    r = run(binary, work, [stdio("s")], [
        call("mcp__s__echo", text="hang"), call("mcp__s__echo", text="after"),
        call("mcp__s__echo", text="die"), call("mcp__s__echo", text="dead"),
    ])
    ops = r["ops"]
    check("call timeout: enforced, server kept", r["code"] == 0 and len(ops) == 4 and "timed out" in ops[0]["r"]["text"]
          and 1400 <= ops[0]["ms"] < 4000 and ops[1]["r"]["ok"], r["out"])
    check("server death: error result with stderr, later calls refused",
          len(ops) == 4 and "crashing now" in ops[2]["r"]["text"] and "not available" in ops[3]["r"]["text"], ops[2:])
    r = run(binary, work, [stdio("w")], [call("mcp__w__echo", text="stopreading"), call("mcp__w__echo", text="x" * 2000000)])
    check("server that stops reading: write times out", r["code"] == 0 and len(r["ops"]) == 2
          and "timed out writing" in r["ops"][1]["r"]["text"] and r["ops"][1]["ms"] < 4000, r["out"])

    # ---- streamable HTTP ----
    for path, label in [("json", "http json"), ("sse", "http sse")]:
        Fake.log.clear()
        Fake.expired = False
        r = run(binary, work, [web("h", path, headers=[["X-Custom", "yes"]])], [
            call("mcp__h__echo", text="yo"), {"op": "read", "server": "h", "uri": "mem://one"},
            call("mcp__h__echo", text="expire"),
        ])
        s = r["states"][0] if r["states"] else {}
        ops = [o["r"] for o in r["ops"]]
        check("%s: ready with tools and resources" % label, s.get("ready") and len(s.get("tools", [])) == len(TOOLS) and s.get("resources"), r["out"])
        check("%s: call and resource" % label, len(ops) == 3 and ops[0]["text"].startswith("echo:yo") and ops[1]["text"] == "resource body", ops)
        check("%s: expired session renewed" % label, len(ops) == 3 and ops[2]["ok"], ops)
        later = [e for e in Fake.log if e[0] == "tools/list"]
        check("%s: session, protocol and custom headers sent" % label, later and later[0][2]
              and later[0][3].get("mcp-protocol-version") == "2025-06-18" and later[0][3].get("x-custom") == "yes", later[:1])
        check("%s: DELETE on stop" % label, any(e[0] == "DELETE" for e in Fake.log), [e[0] for e in Fake.log])
        if path == "sse":
            check("http sse: reply taken without waiting for the stream to close", r["start_ms"] < 2500 and r["ops"][0]["ms"] < 1500, (r["start_ms"], r["ops"]))
            check("http sse: server ping answered", any(e[0] is None and e[4].get("id") == "h1" and "result" in e[4] for e in Fake.log), [e[0] for e in Fake.log])

    r = run(binary, work, [web("s", "sse")], [call("mcp__s__echo", text="hang")])
    check("http: keepalives do not defeat the call timeout", r["code"] == 0 and r["ops"] and not r["ops"][0]["r"]["ok"]
          and r["ops"][0]["ms"] < 4000, r["out"])

    for path in ["hang", "trickle", "junk", "garbage", "drop", "error500", "auth"]:
        r = run(binary, work, [web("b", path, startup_timeout_ms=1500)])
        s = r["states"][0] if r["states"] else {}
        check("http start failure: %s" % path, r["code"] == 0 and s.get("ready") is False and s.get("error") and r["seconds"] < 8,
              (r["code"], r["seconds"], s, r["out"]))
    r = run(binary, work, [{"name": "r", "url": "http://127.0.0.1:1/x"}, {"name": "u", "url": "ftp://x"},
                           web("h", "json", headers=[["bad header", "a\r\nb"]])])
    check("http: refused connection, bad url, bad header", r["code"] == 0 and len(r["states"]) == 3
          and all(s["error"] and not s["ready"] for s in r["states"]), r["out"])
    r = run(binary, work, [web("a", "auth", bearer_token_env_var="MCP_TOKEN")], env={"MCP_TOKEN": "sekret"})
    check("http: bearer token from the environment", r["states"] and r["states"][0]["ready"], r["out"])
    r = run(binary, work, [web("a", "auth", bearer_token_env_var="MCP_UNSET_TOKEN")])
    check("http: missing token variable is an error", r["states"] and "MCP_UNSET_TOKEN" in r["states"][0]["error"], r["out"])


RUNNER = r'''// Test runner: reads a JSON scenario, prints one JSON line per step.

priv fn say(text: str) needs { std.sys.Stdio } {
    let bytes = std.bytes.of_str("$text\n")
    std.sys.Stdio.write_out(bytes.view_of()) catch { _ => {} }
}

priv fn list(doc: std.json.Value, key: str) -> Vec<std.json.Value> {
    let out: Vec<std.json.Value> = []
    if doc.get_view(key) is .Some(items) {
        let i: u64 = 0u64
        while i < items.len() {
            if items.at_view(i) is .Some(item) { out.push(item.to_owned()) }
            i += 1u64
        }
    }
    out
}

priv fn text_of(value: std.json.Value) -> str {
    if value.as_str() is .Some(s) { return s.clone() }
    ""
}

priv fn strings(doc: std.json.Value, key: str) -> Vec<str> {
    let out: Vec<str> = []
    for item in list(doc, key) { out.push(text_of(item)) }
    out
}

priv fn pairs(doc: std.json.Value, key: str) -> Vec<(str, str)> {
    let out: Vec<(str, str)> = []
    for item in list(doc, key) {
        let k = ""
        let v = ""
        if item.at_view(0u64) is .Some(a) { k = text_of(a.to_owned()) }
        if item.at_view(1u64) is .Some(b) { v = text_of(b.to_owned()) }
        out.push((k, v))
    }
    out
}

priv fn tool_json(t: McpTool) -> str {
    "{\"server\":${quote(t.server)},\"name\":${quote(t.name)},\"function_name\":${quote(t.function_name)},\"description\":${quote(t.description)},\"input_schema\":${quote(t.input_schema)}}"
}

pub fn main() -> u8 {
    provide { std.sys.Host, McpProcSys, ExecSys, http.DnsLookup, http.tls.Live } {
        let args = std.os.args()
        let text = std.sys.Fs.read_text(args[0u64]) catch { _ => "" }
        let doc = std.json.Value.parse(text) catch { std.json.Bad { .. } => std.json.Value.Null }
        let configs: Vec<McpServerConfig> = []
        for s in list(doc, "servers") {
            configs.push(McpServerConfig {
                name: json_str(s, "name")
                command: json_str(s, "command")
                args: strings(s, "args")
                env: pairs(s, "env")
                cwd: json_str(s, "cwd")
                url: json_str(s, "url")
                bearer_token_env_var: json_str(s, "bearer_token_env_var")
                headers: pairs(s, "headers")
                enabled: json_str(s, "enabled") != "no"
                startup_timeout_ms: json_u64(s, "startup_timeout_ms")
                tool_timeout_ms: json_u64(s, "tool_timeout_ms")
                enabled_tools: strings(s, "enabled_tools")
                disabled_tools: strings(s, "disabled_tools")
            })
        }
        let t0 = McpProcSys.bm_now_ms()
        let hub = mcp_start(configs.view_of())
        let took = McpProcSys.bm_now_ms() - t0
        let states: Vec<str> = []
        for st in mcp_states(hub) {
            let tools: Vec<str> = []
            for t in st.tools { tools.push(tool_json(t)) }
            states.push("{\"name\":${quote(st.name)},\"ready\":${st.ready},\"error\":${quote(st.error)},\"tools\":[${std.text.join(tools, ",")}],\"resources\":${st.resources_json}}")
        }
        let count = mcp_tools(hub).len()
        say("{\"start_ms\":$took,\"tool_count\":$count,\"states\":[${std.text.join(states, ",")}]}")
        for op in list(doc, "ops") {
            let began = McpProcSys.bm_now_ms()
            let result = if json_str(op, "op") == "read" {
                mcp_read_resource(mut hub, json_str(op, "server"), json_str(op, "uri"))
            } else {
                mcp_call(mut hub, json_str(op, "function"), json_str(op, "arguments"))
            }
            let ms = McpProcSys.bm_now_ms() - began
            say("{\"ms\":$ms,\"r\":{\"ok\":${result.ok},\"text\":${quote(result.text)},\"result_json\":${quote(result.result_json)}}}")
        }
        mcp_stop(move hub)
        say("{\"stopped\":true}")
        0u8
    }
}
'''

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--serve":
        stdio_server(sys.argv[2], sys.argv[3])
    else:
        main()
