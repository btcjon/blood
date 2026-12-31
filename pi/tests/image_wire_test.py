#!/usr/bin/env python3
"""Loopback test: @image files reach each provider format (no paid calls)."""
import base64, json, os, subprocess, tempfile, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blood-pi")
PNG = bytes(range(256)) * 40
B64 = base64.b64encode(PNG).decode()
seen = []


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        seen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        out = 'data: {"choices":[{"delta":{"content":"IMG_OK"}}]}\n\ndata: [DONE]\n\n'
        if "messages" in seen[-1] and "system" in seen[-1]:
            out = json.dumps({"content": [{"type": "text", "text": "IMG_OK"}]})
        if "contents" in seen[-1]:
            out = json.dumps({"candidates": [{"content": {"parts": [{"text": "IMG_OK"}]}}]})
        self.send_response(200)
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out.encode())


def main():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    with tempfile.TemporaryDirectory() as tmp:
        with open(os.path.join(tmp, "shot one.png"), "wb") as f:
            f.write(PNG)
        with open(os.path.join(tmp, "n.txt"), "w") as f:
            f.write("NOTE_TEXT")
        env = {"PATH": os.environ["PATH"], "HOME": tmp, "PI_CODING_AGENT_DIR": os.path.join(tmp, "agent"),
               "OPENAI_API_KEY": "x", "ANTHROPIC_API_KEY": "x", "GEMINI_API_KEY": "x"}

        def run(provider, *args):
            seen.clear()
            r = subprocess.run([BIN, "--provider", provider, "--base-url", base, "--no-session", "-p", *args], cwd=tmp, env=env, capture_output=True, text=True, timeout=60)
            assert r.returncode == 0 and "IMG_OK" in r.stdout, (provider, r.stdout, r.stderr)
            return seen[-1]

        body = run("openai", "what is this", "@shot one.png", "@n.txt")
        content = body["messages"][-1]["content"]
        assert content[1]["image_url"]["url"] == "data:image/png;base64," + B64 and "NOTE_TEXT" in content[0]["text"]
        print("PASS openai image plus text file, bytes intact")
        content = run("anthropic", "what is this", "@shot one.png")["messages"][-1]["content"]
        assert content[0]["source"] == {"type": "base64", "media_type": "image/png", "data": B64}
        print("PASS anthropic image block")
        parts = run("google", "what is this", "@shot one.png")["contents"][-1]["parts"]
        assert parts[1]["inlineData"] == {"mimeType": "image/png", "data": B64}
        print("PASS gemini inline data")
        content = run("openai", 'look at @"shot one.png"')["messages"][-1]["content"]
        assert content[1]["image_url"]["url"].endswith(B64)
        print("PASS quoted reference typed in the prompt")
    srv.shutdown()
    print("IMAGE_WIRE_ALL_OK")


if __name__ == "__main__":
    main()
