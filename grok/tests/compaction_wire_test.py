#!/usr/bin/env python3
"""Loopback test: /compact and automatic compaction ask the model for a summary (no paid calls)."""
import json
import os
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blood-pi")
seen = []
fail_summary = [False]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        seen.append(body)
        summary = "context summarization assistant" in body["messages"][0]["content"]
        if summary and fail_summary[0]:
            out = json.dumps({"error": {"message": "boom"}})
        else:
            text = "STUB_SUMMARY" if summary else "STUB_REPLY"
            out = "data: " + json.dumps({"choices": [{"delta": {"content": text}}]}) + "\n\ndata: [DONE]\n\n"
        self.send_response(200)
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out.encode())


def main():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"

    with tempfile.TemporaryDirectory() as tmp:
        agent = os.path.join(tmp, "agent")
        os.makedirs(agent)
        env = {"PATH": os.environ["PATH"], "HOME": tmp, "PI_CODING_AGENT_DIR": agent, "OPENAI_API_KEY": "x"}

        def settings(value):
            with open(os.path.join(agent, "settings.json"), "w") as f:
                json.dump(value, f)

        def run(prompt, *extra):
            seen.clear()
            cmd = [BIN, "--provider", "openai", "--model", "gpt-5", "--base-url", base, *extra, "-p", prompt]
            r = subprocess.run(cmd, cwd=tmp, env=env, capture_output=True, text=True, timeout=60)
            assert r.returncode == 0, (r.returncode, r.stdout, r.stderr)
            return r.stdout

        settings({})
        run("ALPHA_QUESTION")
        for prompt in ("BETA", "GAMMA"):
            run(prompt, "-c")
        assert len(seen) == 1 and "ALPHA_QUESTION" in json.dumps(seen[0]), "nothing should compact under the threshold"

        fail_summary[0] = True
        out = run("/compact", "-c")
        assert "history unchanged" in out, out
        fail_summary[0] = False
        run("DELTA", "-c")
        assert "ALPHA_QUESTION" in json.dumps(seen[-1])
        print("PASS failed summary keeps history")

        out = run("/compact", "-c")
        assert "Compacted" in out and len(seen) == 1 and "ALPHA_QUESTION" in json.dumps(seen[0]), (out, seen)
        run("EPSILON", "-c")
        sent = json.dumps(seen[-1])
        assert "STUB_SUMMARY" in sent and "ALPHA_QUESTION" not in sent and "DELTA" in sent, sent
        print("PASS /compact sends the model summary and recent messages")

        settings({"compaction": {"reserveTokens": 271999, "keepRecentTokens": 1}})
        run("ZETA", "-c")
        assert len(seen) == 2, len(seen)
        sent = json.dumps(seen[1])
        assert "STUB_SUMMARY" in sent and "ZETA" in sent and "EPSILON" not in sent, sent
        print("PASS automatic compaction runs before the request")

        settings({"compaction": {"enabled": False, "reserveTokens": 271999, "keepRecentTokens": 1}})
        run("ETA", "-c")
        assert len(seen) == 1 and "ZETA" in json.dumps(seen[0])
        print("PASS compaction.enabled=false turns it off")

        files = [os.path.join(d, n) for d, _, names in os.walk(tmp) for n in names if n.endswith(".jsonl")]
        assert any("ALPHA_QUESTION" in open(f).read() for f in files), files
        print("PASS original messages stay in the session file")
    srv.shutdown()
    print("COMPACTION_WIRE_ALL_OK")


if __name__ == "__main__":
    main()
