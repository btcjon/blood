#!/usr/bin/env python3
"""PTY test: Enter steers after a tool call, Alt+Enter follows up, Esc restores the queue."""
import json, os, pty, re, select, signal, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blood-pi")
ANSI = re.compile(rb"\x1b\[[0-9;?]*[a-zA-Z]")
bodies = []
gate = threading.Event()


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        bodies.append(body)
        n = len(bodies)
        if n in (1, 4):
            gate.wait(20)
        msg = {"role": "assistant", "content": "reply-%d" % n}
        finish = "stop"
        if n == 1:
            msg["tool_calls"] = [{"index": 0, "id": "c1", "type": "function",
                                  "function": {"name": "bash", "arguments": json.dumps({"command": "true"})}}]
            finish = "tool_calls"
        self.send_response(200)
        if body.get("stream"):
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            chunk = {"choices": [{"index": 0, "delta": msg, "finish_reason": finish}]}
            out = "data: %s\n\ndata: [DONE]\n\n" % json.dumps(chunk)
        else:
            self.end_headers()
            out = json.dumps({"choices": [{"message": msg, "finish_reason": finish}]})
        try:
            self.wfile.write(out.encode())
        except OSError:
            pass


def users(body):
    return [m["content"] for m in body["messages"] if m["role"] == "user"]


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as tmp:
        env = {"PATH": os.environ["PATH"], "HOME": tmp, "TERM": "xterm-256color",
               "PI_CODING_AGENT_DIR": os.path.join(tmp, "agent"), "OPENAI_API_KEY": "x"}
        pid, fd = pty.fork()
        if pid == 0:
            os.chdir(tmp)
            os.execve(BIN, [BIN, "--no-session", "--provider", "openai", "--model", "gpt-4o", "--approval", "allow",
                            "--base-url", "http://127.0.0.1:%d/v1" % server.server_port], env)
        seen = bytearray()

        def pump(until, limit=30):
            end = time.time() + limit
            while time.time() < end:
                if until():
                    return
                if select.select([fd], [], [], 0.1)[0]:
                    seen.extend(os.read(fd, 65536))
            raise AssertionError((len(bodies), ANSI.sub(b"", bytes(seen))[-900:]))

        def typed(data):
            os.write(fd, data)
            end = time.time() + 0.6
            pump(lambda: time.time() > end)

        try:
            typed(b"")
            os.write(fd, b"start\r")
            pump(lambda: len(bodies) == 1)
            typed(b"STEERNOW")
            typed(b"\r")
            typed(b"LATER")
            typed(b"\x1b\r")
            gate.set()
            pump(lambda: len(bodies) == 3)
            assert users(bodies[1])[-1] == "STEERNOW", users(bodies[1])
            assert "LATER" not in users(bodies[1])
            assert users(bodies[2])[-1] == "LATER", users(bodies[2])
            print("PASS steering goes after the tool call, follow-up after the reply")
            pump(lambda: b"reply-3" in ANSI.sub(b"", bytes(seen)))
            gate.clear()
            typed(b"again\r")
            pump(lambda: len(bodies) == 4)
            typed(b"KEEPME")
            typed(b"\r")
            del seen[:]
            typed(b"\x1b")
            pump(lambda: b"cancelled" in ANSI.sub(b"", bytes(seen)) and b"KEEPME" in ANSI.sub(b"", bytes(seen)))
            gate.set()
            end = time.time() + 2
            pump(lambda: time.time() > end)
            assert len(bodies) == 4, users(bodies[-1])
            print("PASS Esc cancels and returns the queued text to the editor")
        finally:
            os.kill(pid, signal.SIGKILL)
            os.close(fd)
            os.waitpid(pid, 0)
            server.shutdown()
    print("STEER_PTY_ALL_OK")


if __name__ == "__main__":
    main()
