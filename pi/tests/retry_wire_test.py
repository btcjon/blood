#!/usr/bin/env python3
"""Loopback test: transient provider errors are retried, permanent ones are not (no paid calls)."""
import json, os, pty, select, signal, subprocess, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blood-pi")
seen = []
failures = [0, ""]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        seen.append(self.rfile.read(int(self.headers["Content-Length"])))
        if len(seen) <= failures[0]:
            out = json.dumps({"error": {"message": failures[1]}})
        else:
            out = 'data: {"choices":[{"delta":{"content":"RETRY_OK"}}]}\n\ndata: [DONE]\n\n'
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
        with open(os.path.join(agent, "settings.json"), "w") as f:
            json.dump({"retry": {"baseDelayMs": 20, "maxRetries": 2}, "compaction": {"keepRecentTokens": 1}}, f)
        env = {"PATH": os.environ["PATH"], "HOME": tmp, "TERM": "xterm-256color", "PI_CODING_AGENT_DIR": agent, "OPENAI_API_KEY": "x"}
        args = [BIN, "--no-session", "--provider", "openai", "--model", "gpt-5", "--base-url", base]

        def run(count, message):
            seen.clear()
            failures[:] = [count, message]
            return subprocess.run([*args, "-p", "hi"], cwd=tmp, env=env, capture_output=True, text=True, timeout=60)

        r = run(2, "Rate limit reached")
        assert "RETRY_OK" in r.stdout and len(seen) == 3, (r.stdout, r.stderr, len(seen))
        print("PASS two rate limits, then success")
        r = run(9, "Rate limit reached")
        assert len(seen) == 3 and "RETRY_OK" not in r.stdout, len(seen)
        print("PASS gives up after maxRetries")
        r = run(9, "invalid api key")
        assert len(seen) == 1, len(seen)
        print("PASS permanent error is not retried")

        seen.clear()
        failures[:] = [1, "Overloaded"]
        pid, fd = pty.fork()
        if pid == 0:
            os.chdir(tmp)
            os.execve(BIN, args, env)
        out = b""
        try:
            def pump(until, limit):
                nonlocal out
                end = time.time() + limit
                while time.time() < end and not (until and until in out):
                    if select.select([fd], [], [], 0.1)[0]:
                        try:
                            out += os.read(fd, 65536)
                        except OSError:
                            return
            pump(None, 1.5)
            os.write(fd, b"hi\r")
            pump(b"RETRY_OK", 20)
            assert b"RETRY_OK" in out and len(seen) == 2, (len(seen), out[-500:])
            print("PASS interactive retry")

            def turn(text, want):
                nonlocal out
                seen.clear()
                out = b""
                os.write(fd, text + b"\r")
                pump(want, 20)
                pump(None, 0.5)

            for word in (b"one", b"two", b"three"):
                turn(word, b"RETRY_OK")
            failures[:] = [1, "This model's maximum context length is 100 tokens"]
            turn(b"four", b"RETRY_OK")
            summaries = [b for b in seen if b"context summarization" in b]
            assert len(seen) == 3 and len(summaries) == 1 and b"RETRY_OK" in out, (len(seen), out[-500:])
            print("PASS interactive overflow compacts and resends")
        finally:
            os.kill(pid, signal.SIGKILL)
            os.close(fd)
            os.waitpid(pid, 0)
        with open(os.path.join(agent, "settings.json"), "w") as f:
            json.dump({"retry": {"baseDelayMs": 30000, "maxRetries": 2}}, f)
        seen.clear()
        failures[:] = [9, "Overloaded"]
        pid, fd = pty.fork()
        if pid == 0:
            os.chdir(tmp)
            os.execve(BIN, args, env)
        out = b""
        try:
            def pump(until, limit):
                nonlocal out
                end = time.time() + limit
                while time.time() < end and not (until and until in out):
                    if select.select([fd], [], [], 0.1)[0]:
                        try:
                            out += os.read(fd, 65536)
                        except OSError:
                            return
            pump(None, 1.5)
            os.write(fd, b"hi\r")
            pump(b"retrying", 20)
            os.write(fd, b"\x1b")
            pump(b"cancelled", 5)
            assert b"cancelled" in out and len(seen) == 1, (len(seen), out[-500:])
            print("PASS Esc cancels a retry wait")
        finally:
            os.kill(pid, signal.SIGKILL)
            os.close(fd)
            os.waitpid(pid, 0)
    srv.shutdown()
    print("RETRY_WIRE_ALL_OK")


if __name__ == "__main__":
    main()
