"""Shared local model stub and runner for the parity tests (no network, temp HOME)."""
import json, os, queue, subprocess, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blood-pi")


class Stub:
    def __init__(self):
        self.bodies = []
        stub = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                stub.bodies.append(body)
                msgs = body["messages"]
                last = [m for m in msgs if m["role"] == "user"][-1]["content"]
                if isinstance(last, list):
                    last = " ".join(p.get("text", "") for p in last)
                if "FAIL400" in last:
                    self.send_response(400)
                    self.end_headers()
                    self.wfile.write(b'{"error":{"message":"bad request here"}}')
                    return
                msg, finish = {"role": "assistant", "content": "reply to " + last[:40]}, "stop"
                if "TOOL" in last and msgs[-1]["role"] != "tool":
                    msg = {"role": "assistant", "content": "", "tool_calls": [{"index": 0, "id": "call_1", "type": "function",
                           "function": {"name": "bash", "arguments": json.dumps({"command": "echo hi > made.txt; echo hi"})}}]}
                    finish = "tool_calls"
                self.send_response(200)
                self.end_headers()
                usage = {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}
                if body.get("stream"):
                    out = "data: %s\n\ndata: [DONE]\n\n" % json.dumps(
                        {"choices": [{"index": 0, "delta": msg, "finish_reason": finish}], "usage": usage})
                else:
                    out = json.dumps({"choices": [{"message": msg, "finish_reason": finish}], "usage": usage})
                self.wfile.write(out.encode())

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = "http://127.0.0.1:%d/v1" % self.server.server_port

    def users(self, i=-1):
        out = []
        for m in self.bodies[i]["messages"]:
            if m["role"] == "user":
                c = m["content"]
                out.append(c if isinstance(c, str) else " ".join(p.get("text", "") for p in c))
        return out

    def system(self, i=-1):
        c = self.bodies[i]["messages"][0]["content"]
        return c if isinstance(c, str) else "".join(p.get("text", "") for p in c)


class Box:
    """A throwaway HOME with a project directory."""

    def __init__(self, stub):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)
        self.home = os.path.join(self.root, "home")
        self.agent = os.path.join(self.home, ".pi/agent")
        self.proj = os.path.join(self.root, "proj")
        os.makedirs(self.agent)
        os.makedirs(self.proj)
        self.env = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "HOME": self.home,
                    "PI_CODING_AGENT_DIR": self.agent, "OPENAI_API_KEY": "x"}
        self.args = ["--provider", "openai", "--model", "gpt-5", "--base-url", stub.url]

    def run(self, *args, stdin="", cwd=None, base=True, env=None):
        cmd = [BIN] + (self.args if base else []) + list(args)
        return subprocess.run(cmd, cwd=cwd or self.proj, env={**self.env, **(env or {})}, input=stdin,
                              capture_output=True, text=True, timeout=60)

    def write(self, path, text):
        full = os.path.join(self.root, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as f:
            f.write(text)
        return full

    def sessions(self):
        out = []
        for d, _, names in os.walk(os.path.join(self.agent, "sessions")):
            out += [os.path.join(d, n) for n in names if n.endswith(".jsonl")]
        return sorted(out, key=os.path.getmtime)

    def entries(self, path=None):
        with open(path or self.sessions()[-1]) as f:
            return [json.loads(line) for line in f if line.strip()]


class Rpc:
    def __init__(self, box, *args):
        self.p = subprocess.Popen([BIN] + box.args + ["--mode", "rpc"] + list(args), cwd=box.proj, env=box.env,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)
        self.q = queue.Queue()
        self.seen = []
        self.n = 0
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.p.stdout:
            self.q.put(json.loads(line))

    def until(self, pred, limit=30):
        end = time.time() + limit
        while time.time() < end:
            try:
                o = self.q.get(timeout=0.1)
            except queue.Empty:
                continue
            self.seen.append(o)
            if pred(o):
                return o
        raise AssertionError(("timeout", self.seen[-6:]))

    def raw(self, line):
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()

    def send(self, type_, **kw):
        self.n += 1
        rid = "r%d" % self.n
        self.raw(json.dumps({"id": rid, "type": type_, **kw}))
        return rid

    def call(self, type_, **kw):
        rid = self.send(type_, **kw)
        return self.until(lambda o: o.get("type") == "response" and o.get("id") == rid)

    def ok(self, type_, **kw):
        r = self.call(type_, **kw)
        assert r["success"], r
        return r.get("data")

    def prompt(self, text):
        start = len(self.seen)
        self.ok("prompt", message=text)
        self.until(lambda o: o["type"] == "agent_settled")
        return self.seen[start:]

    def close(self):
        self.p.stdin.close()
        try:
            return self.p.wait(30)
        finally:
            if self.p.poll() is None:
                self.p.kill()
