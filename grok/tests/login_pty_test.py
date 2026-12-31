#!/usr/bin/env python3
"""/login runs official pi on the terminal, and its bearer token is used for requests."""
import json, os, pty, re, select, signal, subprocess, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blood-pi")
ANSI = re.compile(rb"\x1b\[[0-9;?]*[a-zA-Z]")
auths = []

FAKE_PI = r'''#!/bin/sh
echo "$@" >> "$HOME/pi-calls"
case "$2" in
  login) printf 'Open the sign-in page and type the code: ' ; read code; echo "$code" > "$HOME/code"
         printf '{"xai":{"type":"oauth"}}' > "$HOME/.pi/agent/auth.json" ;;
  print-bearer-token) echo tok-from-pi ;;
  logout) echo '{}' > "$HOME/.pi/agent/auth.json" ;;
esac
'''


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        auths.append(self.headers.get("Authorization"))
        self.send_response(200)
        self.end_headers()
        msg = {"choices": [{"index": 0, "delta": {"content": "hi there"}, "message": {"role": "assistant", "content": "hi there"}, "finish_reason": "stop"}]}
        self.wfile.write(("data: %s\n\ndata: [DONE]\n\n" % json.dumps(msg) if body.get("stream") else json.dumps(msg)).encode())


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(os.path.join(tmp, ".pi/agent"))
        fake = os.path.join(tmp, "fake-pi")
        with open(fake, "w") as f:
            f.write(FAKE_PI)
        os.chmod(fake, 0o755)
        env = {"PATH": os.environ["PATH"], "HOME": tmp, "TERM": "xterm-256color", "BLOOD_PI_HOST_BIN": fake}
        args = [BIN, "--no-session", "--provider", "xai", "--model", "grok-4",
                "--base-url", "http://127.0.0.1:%d/v1" % server.server_port]
        pid, fd = pty.fork()
        if pid == 0:
            os.chdir(tmp)
            os.execve(BIN, args, env)
        seen = bytearray()

        def pump(text, limit=20):
            end = time.time() + limit
            while time.time() < end:
                if text in ANSI.sub(b"", bytes(seen)).decode(errors="replace"):
                    return
                if select.select([fd], [], [], 0.1)[0]:
                    seen.extend(os.read(fd, 65536))
            raise AssertionError((text, ANSI.sub(b"", bytes(seen))[-700:]))

        try:
            pump("Ready.")
            os.write(fd, b"/login xai\r")
            pump("type the code:")
            time.sleep(0.3)
            os.write(fd, b"4242\n")
            pump("Signed in to xai")
            assert open(os.path.join(tmp, "code")).read().strip() == "4242"
            os.write(fd, b"hello\r")
            pump("hi there")
            assert auths[-1] == "Bearer tok-from-pi", auths
            print("PASS /login runs pi on the terminal and the token is used")
            os.write(fd, b"/logout xai\r")
            pump("Signed out of xai")
            print("PASS /logout signs out through pi")
        finally:
            os.kill(pid, signal.SIGKILL)
            os.close(fd)
            os.waitpid(pid, 0)
        with open(os.path.join(tmp, ".pi/agent/auth.json"), "w") as f:
            json.dump({"xai": {"type": "oauth"}}, f)
        r = subprocess.run(args + ["-p", "yo"], cwd=tmp, env=env, capture_output=True, text=True, timeout=60)
        assert r.returncode == 0 and "hi there" in r.stdout and auths[-1] == "Bearer tok-from-pi", (r.stdout, r.stderr, auths)
        print("PASS a saved sign-in works in print mode")
    server.shutdown()
    print("LOGIN_PTY_ALL_OK")


if __name__ == "__main__":
    main()
