#!/usr/bin/env python3
"""Keep one stdio MCP server alive for a blood-grok session and pass requests to it.

call <owner-pid> <cwd> <timeout-secs> -- <server argv...>   (request JSON on stdin)
"""
import hashlib, json, os, select, socket, subprocess, sys, tempfile, time

IDLE_SECS = 1800


def socket_path(owner, cwd, argv):
    base = f"/tmp/blood-grok-mcp-{os.getuid()}"
    os.makedirs(base, mode=0o700, exist_ok=True)
    if os.stat(base).st_uid != os.getuid():
        raise SystemExit("socket folder belongs to someone else")
    os.chmod(base, 0o700)
    key = hashlib.sha256("\0".join([owner, cwd, *argv]).encode()).hexdigest()[:24]
    return f"{base}/{key}.sock"


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


class Server:
    def __init__(self, cwd, argv):
        self.proc = subprocess.Popen(argv, cwd=cwd or None, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL)
        self.buf = b""
        self.next = 1

    def send(self, msg):
        self.proc.stdin.write((json.dumps(msg) + "\n").encode())
        self.proc.stdin.flush()

    def reply(self, want, timeout):
        end = time.time() + timeout
        while True:
            while b"\n" in self.buf:
                line, self.buf = self.buf.split(b"\n", 1)
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue
                if msg.get("id") == want and ("result" in msg or "error" in msg):
                    return msg
                # A request from the server: answer that nothing is supported.
                if "method" in msg and "id" in msg:
                    self.send({"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32601, "message": "not supported"}})
            left = end - time.time()
            if left <= 0:
                raise TimeoutError("server did not answer in time")
            if select.select([self.proc.stdout], [], [], left)[0]:
                chunk = os.read(self.proc.stdout.fileno(), 65536)
                if not chunk:
                    raise EOFError("server closed its output")
                self.buf += chunk

    def request(self, method, params, timeout):
        self.next += 1
        self.send({"jsonrpc": "2.0", "id": self.next, "method": method, "params": params})
        return self.reply(self.next, timeout)

    def start(self, timeout):
        self.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                    "clientInfo": {"name": "blood-grok", "version": "0.2.0"}}, timeout)
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})


def serve(listener, path, owner, cwd, argv, factory):
    server = None
    last = time.time()
    try:
        while alive(owner) and time.time() - last < IDLE_SECS:
            if not select.select([listener], [], [], 1.0)[0]:
                continue
            conn, _ = listener.accept()
            with conn, conn.makefile("rwb") as stream:
                try:
                    head = json.loads(stream.readline())
                    if server is None or server.proc.poll() is not None:
                        server = factory(cwd, argv)
                        server.start(head["timeout"])
                    req = head["request"]
                    out = server.request(req["method"], req.get("params", {}), head["timeout"])
                    out["id"] = req.get("id")
                except Exception as e:  # reported to the caller, then a fresh server next time
                    out = {"keeper_error": str(e)}
                    if server is not None:
                        server.proc.kill()
                        server = None
                stream.write((json.dumps(out) + "\n").encode())
                stream.flush()
            last = time.time()
    finally:
        if server is not None:
            server.proc.kill()
        if os.path.exists(path):
            os.unlink(path)


def connect(path):
    s = socket.socket(socket.AF_UNIX)
    s.connect(path)
    return s


def ask(owner, cwd, argv, request, timeout, factory=Server):
    """Send one request to the kept server, starting its keeper if there is none."""
    path = socket_path(owner, cwd, argv)
    try:
        conn = connect(path)
    except OSError:
        if os.path.exists(path):
            os.unlink(path)
        listener = socket.socket(socket.AF_UNIX)
        listener.bind(path)
        listener.listen(8)
        if os.fork() == 0:
            os.setsid()
            null = os.open(os.devnull, os.O_RDWR)
            for fd in (0, 1, 2):
                os.dup2(null, fd)
            try:
                serve(listener, path, int(owner), cwd, argv, factory)
            finally:
                os._exit(0)
        listener.close()
        conn = connect(path)
    with conn, conn.makefile("rwb") as stream:
        stream.write((json.dumps({"timeout": timeout, "request": request}) + "\n").encode())
        stream.flush()
        return json.loads(stream.readline() or b'{"keeper_error":"the server keeper stopped"}')


def main():
    owner, cwd, timeout = sys.argv[2], sys.argv[3], float(sys.argv[4])
    argv = sys.argv[sys.argv.index("--") + 1:]
    reply = ask(owner, cwd, argv, json.loads(sys.stdin.read()), timeout)
    if "keeper_error" in reply:
        sys.stderr.write(reply["keeper_error"])
        raise SystemExit(1)
    print(json.dumps(reply))


if __name__ == "__main__":
    main()
