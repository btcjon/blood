#!/usr/bin/env python3
"""llama.cpp router: model list, chat request with template thinking, and /llama."""
import json
import os
import pty
import re
import select
import signal
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from wire_stub import BIN, PI, completions

status = {"qwen": "loaded", "plain": "unloaded"}
posts = []
chats = []


def catalog():
    return {"data": [
        {"id": "qwen", "status": {"value": status["qwen"]}, "meta": {"n_ctx": 32768},
         "architecture": {"input_modalities": ["text", "image"], "output_modalities": ["text"]}},
        {"id": "plain", "status": {"value": status["plain"], "args": ["llama-server", "--ctx-size", "8192"]}},
    ]}


class Router(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, text, kind="application/json"):
        data = text.encode()
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.startswith("/models/sse"):
            self.send_response(404)
            self.end_headers()
        elif self.path.startswith("/models"):
            self.send(json.dumps(catalog()))
        elif self.path.startswith("/props"):
            self.send(json.dumps({"chat_template": "x", "chat_template_caps": {"reasoning_effort_levels": ["none", "low", "medium", "high"]}}))
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/v1/chat/completions":
            chats.append(body)
            self.send(completions("LLAMA_OK"), "text/event-stream")
            return
        posts.append((self.path, body))
        if self.path == "/models/load":
            status[body["model"]] = "loaded"
        if self.path == "/models/unload":
            status[body["model"]] = "unloaded"
        self.send('{"success":true}')


def run(binary, env, args):
    return subprocess.run([binary, *args], cwd=env["HOME"], env=env, capture_output=True, text=True, timeout=60,
                          stdin=subprocess.DEVNULL)


def request_shape():
    body = chats[-1]
    return {k: body.get(k) for k in ("model", "max_tokens", "chat_template_kwargs", "store", "reasoning_effort")}


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Router)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as tmp:
        env = {"PATH": os.environ["PATH"], "HOME": tmp, "PI_CODING_AGENT_DIR": os.path.join(tmp, "agent"),
               "LLAMA_BASE_URL": "http://127.0.0.1:%d/v1/" % server.server_address[1], "TERM": "xterm-256color"}
        listed = run(BIN, env, ["--list-models"]).stdout.splitlines()
        assert [line.split() for line in listed[1:]] == [["llama.cpp", "qwen", "32.8K", "32.8K", "yes", "yes"]], listed
        print("PASS loaded router models appear in --list-models")

        args = ["--model", "llama.cpp/qwen", "--thinking", "high", "--no-session", "-p", "hi"]
        done = run(BIN, env, args)
        assert "LLAMA_OK" in done.stdout, (done.stdout, done.stderr)
        ours = request_shape()
        assert ours["chat_template_kwargs"] == {"enable_thinking": True, "reasoning_effort": "high"}, ours
        assert ours["model"] == "qwen" and ours["store"] is None and ours["reasoning_effort"] is None, ours
        if PI:
            done = run(PI, env, args)
            if "LLAMA_OK" in done.stdout:
                theirs = request_shape()
                assert ours == theirs, ("differs from pi", ours, theirs)
                print("PASS chat request matches pi")
            else:
                print("NOTE pi did not reach the stub:", done.stderr.strip()[:200])
        print("PASS chat template thinking", ours["chat_template_kwargs"])

        done = run(BIN, env, ["--no-session", "-p", "/llama"])
        assert "interactive mode" in done.stdout + done.stderr, done.stdout
        print("PASS /llama refuses print mode")

        pid, fd = pty.fork()
        if pid == 0:
            os.chdir(tmp)
            os.execve(BIN, [BIN, "--no-session", "--model", "llama.cpp/qwen"], env)

        def send(data, expect, limit=20):
            out = b""
            os.write(fd, data)
            end = time.time() + limit
            while time.time() < end:
                if select.select([fd], [], [], 0.2)[0]:
                    out += os.read(fd, 65536)
                if expect.encode() in re.sub(rb"\x1b\[[0-9;?]*[a-zA-Z]", b"", out):
                    return
            raise AssertionError((data, expect, out[-800:]))

        try:
            time.sleep(1.5)
            send(b"/llama\r", "unloaded  plain")
            send(b"/llama load plain\r", "Loaded plain")
            send(b"/llama unload qwen\r", "Unloaded qwen")
            send(b"/llama download org/repo:Q4_K_M\r", "Download started for org/repo:Q4_K_M")
        finally:
            os.kill(pid, signal.SIGKILL)
            os.close(fd)
            os.waitpid(pid, 0)
        assert posts == [("/models/load", {"model": "plain"}), ("/models/unload", {"model": "qwen"}),
                         ("/models", {"model": "org/repo:Q4_K_M"})], posts
        print("PASS /llama list, load, unload, download")
    server.shutdown()


if __name__ == "__main__":
    main()
