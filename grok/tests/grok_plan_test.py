#!/usr/bin/env python3
"""The Grok plan login reaches a local stand-in with honest client headers."""
import json, os, subprocess, tempfile, threading
from http.server import BaseHTTPRequestHandler, HTTPServer

BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "blood_grok")
seen = []

class Stub(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        seen.append((self.path, {k.lower(): v for k, v in self.headers.items()}, body))
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        chunk = {"choices": [{"index": 0, "delta": {"content": "STUB_GROK_OK"}, "finish_reason": None}]}
        end = {"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]}
        self.wfile.write(f"data: {json.dumps(chunk)}\n\ndata: {json.dumps(end)}\n\ndata: [DONE]\n\n".encode())

server = HTTPServer(("127.0.0.1", 0), Stub)
threading.Thread(target=server.serve_forever, daemon=True).start()
with tempfile.TemporaryDirectory() as home:
    os.mkdir(os.path.join(home, ".grok"))
    with open(os.path.join(home, ".grok/auth.json"), "w") as f:
        json.dump({"https://auth.x.ai::test": {"key": "fake-plan-token"}}, f)
    env = {"HOME": home, "PATH": "/usr/bin:/bin", "TERM": "dumb"}
    run = subprocess.run([BIN, "--provider", "grok", "--base-url", f"http://127.0.0.1:{server.server_port}/v1", "-p", "hi"],
                         env=env, cwd=home, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
assert "STUB_GROK_OK" in run.stdout, (run.returncode, run.stdout[-800:], run.stderr[-800:])
path, headers, body = seen[0]
assert path == "/v1/chat/completions", path
assert headers["authorization"] == "Bearer fake-plan-token"
assert headers["x-grok-client-identifier"] == "blood-grok"
assert headers["x-xai-token-auth"] == "xai-grok-cli"
assert body["model"] == "grok-4.7"
print("PASS plan login, headers and model reach the stand-in")
