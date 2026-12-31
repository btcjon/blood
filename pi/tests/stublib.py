"""Shared by the track B tests: a local OpenAI-compatible stub model and runners
for blood-pi and, when installed, real pi (same fixtures, same stub)."""
import json, os, subprocess, tempfile, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(ROOT, "..", "blood-pi")
PI = os.path.expanduser("~/.local/bin/pi")


class Stub:
    """`turn(body)` returns a string (final answer) or a list of (tool, args) calls."""

    def __init__(self):
        self.bodies = []
        self.turn = lambda body: "done"
        stub = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                stub.other(self)

            def do_DELETE(self):
                stub.other(self)

            def do_POST(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                if not self.path.endswith("/chat/completions"):
                    return stub.other(self, raw)
                body = json.loads(raw)
                stub.bodies.append(body)
                out = stub.turn(body)
                msg, finish = {"role": "assistant", "content": out if isinstance(out, str) else ""}, "stop"
                if not isinstance(out, str):
                    n = len(stub.bodies)
                    msg["tool_calls"] = [{"index": i, "id": "c%d_%d" % (n, i), "type": "function",
                                          "function": {"name": name, "arguments": json.dumps(args)}}
                                         for i, (name, args) in enumerate(out)]
                    finish = "tool_calls"
                if body.get("stream"):
                    chunks = [{"choices": [{"index": 0, "delta": msg, "finish_reason": None}]},
                              {"choices": [{"index": 0, "delta": {}, "finish_reason": finish}]}]
                    data = "".join("data: %s\n\n" % json.dumps(dict(c, id="x", object="chat.completion.chunk", model="stub-1"))
                                   for c in chunks) + "data: [DONE]\n\n"
                    stub.send(self, data, "text/event-stream")
                else:
                    stub.send(self, json.dumps({"choices": [{"message": msg, "finish_reason": finish}]}))

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = "http://127.0.0.1:%d" % self.server.server_port
        self.other_handler = None

    def send(self, h, text, kind="application/json", status=200, headers=()):
        data = text.encode()
        h.send_response(status)
        h.send_header("Content-Type", kind)
        h.send_header("Content-Length", str(len(data)))
        for k, v in headers:
            h.send_header(k, v)
        h.end_headers()
        h.wfile.write(data)

    def other(self, h, raw=b""):
        if self.other_handler:
            return self.other_handler(h, raw)
        self.send(h, "{}", status=404)

    # Tool names offered and tool results seen in the latest request.
    def offered(self):
        return [t["function"]["name"] for t in self.bodies[-1].get("tools", [])]

    def results(self):
        return [text_of(m["content"]) for m in self.bodies[-1]["messages"] if m["role"] == "tool"]

    def system(self):
        return "".join(text_of(m["content"]) for m in self.bodies[-1]["messages"] if m["role"] in ("system", "developer"))

    def users(self):
        return [text_of(m["content"]) for m in self.bodies[-1]["messages"] if m["role"] == "user"]


def text_of(content):
    if isinstance(content, str):
        return content
    return "".join(c.get("text", "") for c in content or [])


def calls_then_done(*turns):
    """One list of tool calls per model turn, then "done"."""
    def turn(body):
        done = sum(1 for m in body["messages"] if m["role"] == "assistant" and m.get("tool_calls"))
        return turns[done] if done < len(turns) else "done"
    return turn


def write(path, text, mode="w"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, mode) as f:
        f.write(text)


class Env:
    """A temporary HOME, agent folder and project folder."""

    def __init__(self, stub):
        self.stub = stub
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="bp-b-"))
        self.agent = self.tmp + "/agent"
        self.work = self.tmp + "/work"
        os.makedirs(self.agent)
        os.makedirs(self.work)
        write(self.agent + "/models.json", json.dumps({"providers": {"stub": {
            "baseUrl": stub.base + "/v1", "api": "openai-completions", "apiKey": "x",
            "models": [{"id": "stub-1", "input": ["text", "image"]}]}}}))
        self.env = {"PATH": os.environ["PATH"], "HOME": self.tmp, "PI_CODING_AGENT_DIR": self.agent,
                    "OPENAI_API_KEY": "x", "PI_OFFLINE": "", "PI_SKIP_VERSION_CHECK": "1", "PI_TELEMETRY": "0",
                    "BLOOD_PI_HOST_BIN": ""}

    def run(self, *args, ok=True, cwd=None, env=None, pi=False, stdin="", model=True):
        e = dict(self.env, **(env or {}))
        if pi:
            e["PI_OFFLINE"] = "1"
            argv = [PI] + (["--provider", "stub", "--model", "stub-1"] if model else [])
        else:
            argv = [BIN] + (["--provider", "openai", "--model", "gpt-4o", "--base-url", self.stub.base + "/v1"]
                            if model else [])
        r = subprocess.run(argv + list(args), cwd=cwd or self.work, env=e, capture_output=True, text=True,
                           timeout=120, input=stdin)
        if ok:
            assert r.returncode == 0, (args, r.returncode, r.stdout[-3000:], r.stderr[-3000:])
        return r

    def commands(self, *args, pi=False, cwd=None):
        r = self.run("--mode", "rpc", "--no-session", *args, pi=pi, cwd=cwd,
                     stdin=json.dumps({"type": "get_commands", "id": "1"}) + "\n", model=False)
        for line in r.stdout.splitlines():
            m = json.loads(line)
            if m.get("command") == "get_commands":
                return [c["name"] for c in m["data"]["commands"]]
        raise AssertionError((r.stdout, r.stderr))


def have_pi():
    return os.path.exists(PI)
