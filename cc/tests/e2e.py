#!/usr/bin/env python3
"""End-to-end test suite for claude_code_blood using:
1. A stub official `claude` CLI emitting representative stream-json events.
2. A loopback Anthropic Messages API SSE fixture with synthetic credentials.
3. Temporary isolated workspaces for every test.
"""
import json
import os
import select
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.join(ROOT, "claude_code_blood")


def write_stub_claude(directory: str) -> str:
    path = os.path.join(directory, "stub_claude")
    lines = [
        "#!/usr/bin/env python3",
        "import json, os, sys, time",
        "args = sys.argv[1:]",
        "if '--permission-prompt-tool' in args:",
        "    k = args.index('--input-format'); del args[k:k + 4]",
        "    args.insert(args.index('-p') + 1, json.loads(sys.stdin.readline())['message']['content'])",
        "log_path = os.environ.get('STUB_LOG', '')",
        "if log_path:",
        "    with open(log_path, 'a', encoding='utf-8') as f:",
        "        f.write(json.dumps({'args': args, 'cwd': os.getcwd()}) + '\\n')",
        "if args[:2] == ['auth', 'status']:",
        "    sys.stdout.write('Logged in: synthetic-user@example.test (plan: synthetic-max, unmodified-cli)\\n')",
        "    sys.stdout.flush()",
        "    sys.exit(0)",
        "if args[:2] == ['auth', 'login']:",
        "    sys.stdout.write('STUB_AUTH_LOGIN_OK ' + ' '.join(args[2:]) + '\\n')",
        "    sys.stdout.flush()",
        "    sys.exit(0)",
        "if args[:2] == ['auth', 'logout']:",
        "    sys.stdout.write('STUB_AUTH_LOGOUT_OK\\n')",
        "    sys.stdout.flush()",
        "    sys.exit(0)",
        "if args[:2] == ['mcp', 'list']:",
        "    sys.stdout.write('synthetic-mcp: connected (stdio)\\n')",
        "    sys.stdout.flush()",
        "    sys.exit(0)",
        "if args[:2] == ['plugin', 'list']:",
        "    sys.stdout.write('synthetic-plugin@local (enabled)\\n')",
        "    sys.stdout.flush()",
        "    sys.exit(0)",
        "if args[:1] == ['agents']:",
        '    sys.stdout.write(json.dumps([{"id": "bg_1", "status": "running"}]) + "\\n")',
        "    sys.stdout.flush()",
        "    sys.exit(0)",
        "if args[:1] == ['doctor']:",
        "    sys.stdout.write('doctor: all synthetic checks passed\\n')",
        "    sys.stdout.flush()",
        "    sys.exit(0)",
        "if args[:1] in (['logs'], ['stop'], ['rm']):",
        "    sys.stdout.write('stub_' + args[0] + '_ok ' + (args[1] if len(args) > 1 else '') + '\\n')",
        "    sys.stdout.flush()",
        "    sys.exit(0)",
        "if '-p' not in args and '--print' not in args and '--output-format' not in args:",
        "    sys.stdout.write('STUB_HANDOFF_OK ' + ' '.join(args) + '\\n')",
        "    sys.stdout.flush()",
        "    sys.exit(0)",
        "mode = os.environ.get('STUB_MODE', 'normal')",
        "plain = ('-p' in args or '--print' in args) and '--output-format' not in args",
        "def emit(obj):",
        "    if plain:",
        "        d = obj.get('event', {}).get('delta', {})",
        "        sys.stdout.write(d.get('text', '') if d.get('type') == 'text_delta' else '')",
        "    else:",
        "        sys.stdout.write(json.dumps(obj) + '\\n')",
        "    sys.stdout.flush()",
        "if mode == 'exit_error':",
        "    sys.stderr.write('stub stderr: simulated CLI crash\\n')",
        "    sys.stderr.flush()",
        "    sys.exit(42)",
        "if mode == 'result_error':",
        "    emit({'type': 'system', 'subtype': 'init', 'session_id': 'sess_err_1', 'model': 'claude-sonnet-5-6'})",
        "    emit({'type': 'result', 'subtype': 'error', 'is_error': True, 'result': 'rate limit exceeded', 'session_id': 'sess_err_1'})",
        "    sys.exit(0)",
        "if mode == 'slow_hang':",
        "    pid_file = os.environ.get('STUB_PID_FILE', '')",
        "    if pid_file:",
        "        with open(pid_file, 'w', encoding='utf-8') as f: f.write(str(os.getpid()))",
        "    emit({'type': 'system', 'subtype': 'init', 'session_id': 'sess_slow', 'model': 'claude-sonnet-5-6'})",
        "    emit({'type': 'stream_event', 'event': {'type': 'content_block_delta', 'index': 0, 'delta': {'type': 'text_delta', 'text': 'WORKING...'}}})",
        "    time.sleep(30)",
        "    sys.exit(0)",
        "sid = os.environ.get('STUB_SESSION_ID', 'sess_e2e_1')",
        "delay = float(os.environ.get('STUB_CHUNK_DELAY', '0'))",
        "emit({'type': 'system', 'subtype': 'init', 'session_id': sid, 'model': 'claude-sonnet-5-6'})",
        "emit({'type': 'stream_event', 'event': {'type': 'content_block_delta', 'index': 0, 'delta': {'type': 'text_delta', 'text': 'Hello '}}})",
        "if delay > 0: time.sleep(delay)",
        "emit({'type': 'stream_event', 'event': {'type': 'content_block_start', 'index': 1, 'content_block': {'type': 'tool_use', 'id': 'tu_stub_1', 'name': 'Read'}}})",
        "emit({'type': 'stream_event', 'event': {'type': 'content_block_delta', 'index': 1, 'delta': {'type': 'input_json_delta', 'partial_json': '{\"path\":\"README.md\"}' } }})",
        "emit({'type': 'stream_event', 'event': {'type': 'content_block_stop', 'index': 1}})",
        "emit({'type': 'user', 'message': {'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': 'tu_stub_1', 'content': 'file ok', 'is_error': False}]}})",
        "emit({'type': 'stream_event', 'event': {'type': 'content_block_delta', 'index': 2, 'delta': {'type': 'text_delta', 'text': 'world!'}}})",
        "emit({'type': 'result', 'subtype': 'success', 'is_error': False, 'session_id': sid, 'total_cost_usd': 0.0042, 'usage': {'input_tokens': 50, 'output_tokens': 12}})",
    ]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
    return path


def sse(event_type: str, payload: dict) -> bytes:
    return f"event: {event_type}\ndata: {json.dumps(payload)}\n\n".encode("utf-8")


class LoopbackAnthropicServer:
    def __init__(self, handler_fn):
        self.handler_fn = handler_fn
        self.requests = []
        server_ref = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b""
                body = json.loads(raw.decode("utf-8")) if raw else {}
                server_ref.requests.append({
                    "path": self.path,
                    "headers": dict(self.headers),
                    "body": body,
                })
                server_ref.handler_fn(self, len(server_ref.requests), body)

            def log_message(self, fmt, *args):
                pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.httpd.shutdown()
        self.httpd.server_close()


def read_streaming_chunks(proc: subprocess.Popen, timeout: float = 5.0):
    chunks = []
    start = time.monotonic()
    fd = proc.stdout.fileno()
    while time.monotonic() - start < timeout:
        r, _, _ = select.select([fd], [], [], 0.05)
        if r:
            data = os.read(fd, 4096)
            if not data:
                break
            chunks.append((time.monotonic() - start, data.decode("utf-8", errors="replace")))
        elif proc.poll() is not None:
            break
    return chunks


def base_env(cwd: str, stub_path: str, extra: dict | None = None) -> dict:
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": cwd,
        "PWD": cwd,
        "TERM": "xterm-256color",
        "CLAUDE_BIN": stub_path,
        "CLAUDE_CODE_BLOOD_BACKEND": "cli",
    }
    if extra:
        env.update(extra)
    return env


def tui_turn_args(tmp, env, flags, prompt, log):
    import fcntl
    import pty
    import struct
    import termios

    """Start the TUI with flags, send one prompt, return the argv claude got for it."""
    before = len(open(log, encoding="utf-8").readlines()) if os.path.exists(log) else 0
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 32, 110, 0, 0))
    proc = subprocess.Popen([BIN] + flags, cwd=tmp, env=env, stdin=slave, stdout=slave, stderr=slave, close_fds=True)
    os.close(slave)
    try:
        def pump(seconds, until=lambda: False):
            end = time.monotonic() + seconds
            while time.monotonic() < end and not until():
                if select.select([master], [], [], 0.05)[0]:
                    try:
                        os.read(master, 65536)
                    except OSError:
                        return
        def calls():
            return open(log, encoding="utf-8").readlines()[before:] if os.path.exists(log) else []
        pump(0.5)
        os.write(master, prompt.encode() + b"\r")
        pump(5.0, lambda: bool(calls()) and calls()[-1].endswith("\n"))
        assert len(calls()) == 1, (flags, calls())
        return json.loads(calls()[0])["args"]
    finally:
        cleanup_proc(proc)
        os.close(master)


def test_cli_flags_and_errors(tmp, stub):
    r = subprocess.run([BIN, "--version"], cwd=tmp, env=base_env(tmp, stub), capture_output=True, text=True)
    assert r.returncode == 0 and "0.2.0" in r.stdout, r
    r = subprocess.run([BIN, "--help"], cwd=tmp, env=base_env(tmp, stub), capture_output=True, text=True)
    assert r.returncode == 0 and "USAGE:" in r.stdout and "/compact" in r.stdout, r
    for bad in [["--bogus"], ["--resume"], ["--max-turns", "0"], ["--backend", "nope"]]:
        r = subprocess.run([BIN] + bad, cwd=tmp, env=base_env(tmp, stub), capture_output=True, text=True)
        assert r.returncode != 0 and r.stderr.strip(), (bad, r)


def test_stub_print_mode_partial_streaming(tmp, stub):
    log = os.path.join(tmp, "stub.log")
    env = base_env(tmp, stub, {"STUB_LOG": log, "STUB_CHUNK_DELAY": "0.35"})
    proc = subprocess.Popen(
        [BIN, "-p", "say hello"],
        cwd=tmp,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    chunks = read_streaming_chunks(proc, timeout=6.0)
    proc.wait(timeout=5)
    stderr = proc.stderr.read().decode("utf-8", errors="replace")
    assert proc.returncode == 0, (proc.returncode, stderr, chunks)
    full = "".join(c for _, c in chunks)
    assert "Hello world!" in full, repr(full)
    t_first = next((t for t, c in chunks if "Hello" in c), None)
    t_last = next((t for t, c in chunks if "world!" in c), None)
    assert t_first is not None and t_last is not None, chunks
    assert (t_last - t_first) >= 0.20, f"expected streamed partial chunks, got delta={t_last - t_first:.3f}s chunks={chunks}"


def test_cli_print_and_subcommands_pass_through_exactly(tmp, stub):
    echo = os.path.join(tmp, "echo_claude")
    with open(echo, "w", encoding="utf-8") as f:
        f.write("#!/usr/bin/env python3\n"
                "import json, os, sys\n"
                "data = sys.stdin.buffer.read()\n"
                "sys.stdout.buffer.write(json.dumps(sys.argv[1:]).encode() + b'\\0' + data)\n"
                "sys.stderr.write('to-stderr')\n"
                "sys.exit(int(os.environ.get('ECHO_RC', '0')))\n")
    os.chmod(echo, 0o755)
    env = base_env(tmp, echo, {"ECHO_RC": "7", "ANTHROPIC_API_KEY": "sk-test-synthetic"})
    piped = b"line one\nline two\x00\xff no newline"
    for given, expected in [
        (["-p", "--model=haiku", "--tools", "Read", "--max-turns", "1", "--", "--not-a-flag"], None),
        (["--print", "a b", "", "--nonsense"], None),
        (["-p", "--backend", "cli", "x"], ["-p", "x"]),
        (["--backend=cli", "-p", "x"], ["-p", "x"]),
        (["mcp", "list"], None),
        (["auth", "status", "--json"], None),
        (["plugin", "list"], None),
    ]:
        r = subprocess.run([BIN] + given, cwd=tmp, env=env, input=piped, capture_output=True, timeout=10)
        argv, _, data = r.stdout.partition(b"\0")
        assert json.loads(argv) == (given if expected is None else expected), (given, argv)
        assert data == piped and r.stderr == b"to-stderr" and r.returncode == 7, (given, r)


def test_stub_subprocess_errors(tmp, stub):
    r2 = subprocess.run([BIN, "-p", "hi"], cwd=tmp, env=base_env(tmp, stub, {"STUB_MODE": "exit_error"}), capture_output=True, text=True)
    assert r2.returncode == 42 and "simulated CLI crash" in r2.stderr, r2

    r3 = subprocess.run([BIN, "-p", "hi"], cwd=tmp, env=base_env(tmp, "/nonexistent/claude_missing"), capture_output=True, text=True)
    assert r3.returncode == 127 and "Failed to start" in r3.stderr, r3


def test_stub_cancellation_sigint(tmp, stub):
    pid_file = os.path.join(tmp, "stub.pid")
    env = base_env(tmp, stub, {"STUB_MODE": "slow_hang", "STUB_PID_FILE": pid_file})
    proc = subprocess.Popen([BIN, "-p", "hang"], cwd=tmp, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    chunks = []
    start = time.monotonic()
    fd = proc.stdout.fileno()
    while time.monotonic() - start < 3.0:
        r, _, _ = select.select([fd], [], [], 0.05)
        if r:
            data = os.read(fd, 4096)
            if data:
                chunks.append(data.decode("utf-8", errors="replace"))
                if "WORKING" in "".join(chunks):
                    break
    assert "WORKING" in "".join(chunks), f"never saw partial output before cancel: {chunks}"
    t_sig = time.monotonic()
    proc.send_signal(signal.SIGINT)
    try:
        proc.wait(timeout=3.0)
    except subprocess.TimeoutExpired:
        proc.kill()
        raise AssertionError("binary did not exit promptly on SIGINT")
    elapsed = time.monotonic() - t_sig
    assert elapsed < 3.0, f"cancellation took too long: {elapsed:.2f}s"
    child = int(open(pid_file).read())
    for _ in range(40):
        try:
            os.kill(child, 0)
        except ProcessLookupError:
            break
        time.sleep(0.05)
    else:
        os.kill(child, signal.SIGKILL)
        raise AssertionError("claude kept running after blood-cc was signalled")


def test_http_sse_partial_streaming_and_auth_error(tmp, stub):
    def stream_handler(h, req_num, body):
        h.send_response(200)
        h.send_header("Content-Type", "text/event-stream")
        h.end_headers()
        h.wfile.write(sse("message_start", {"type": "message_start", "message": {"id": "msg_1", "model": "claude-sonnet-5-6"}}))
        h.wfile.write(sse("content_block_delta", {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Alpha "}}))
        h.wfile.flush()
        time.sleep(0.35)
        h.wfile.write(sse("content_block_delta", {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Beta"}}))
        h.wfile.write(sse("message_delta", {"type": "message_delta", "usage": {"input_tokens": 11, "output_tokens": 7}}))
        h.wfile.write(sse("message_stop", {"type": "message_stop"}))
        h.wfile.flush()

    with LoopbackAnthropicServer(stream_handler) as srv:
        env = base_env(tmp, stub, {
            "CLAUDE_CODE_BLOOD_BACKEND": "http",
            "ANTHROPIC_API_KEY": "sk-test-synthetic",
            "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{srv.port}",
        })
        proc = subprocess.Popen([BIN, "-p", "--backend", "http", "hi"], cwd=tmp, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        chunks = read_streaming_chunks(proc, timeout=5.0)
        proc.wait(timeout=5)
        stderr = proc.stderr.read().decode("utf-8", errors="replace")
        assert proc.returncode == 0, (proc.returncode, stderr, chunks)
        full = "".join(c for _, c in chunks)
        assert "Alpha Beta" in full, repr(full)
        t_first = next((t for t, c in chunks if "Alpha" in c), None)
        t_last = next((t for t, c in chunks if "Beta" in c), None)
        assert t_first is not None and t_last is not None and (t_last - t_first) >= 0.20, chunks
        assert srv.requests[0]["headers"].get("x-api-key") == "sk-test-synthetic"

    def err_handler(h, req_num, body):
        h.send_response(401)
        h.send_header("Content-Type", "application/json")
        h.end_headers()
        h.wfile.write(json.dumps({"type": "error", "error": {"message": "invalid x-api-key"}}).encode("utf-8"))

    with LoopbackAnthropicServer(err_handler) as srv:
        env = base_env(tmp, stub, {
            "CLAUDE_CODE_BLOOD_BACKEND": "http",
            "ANTHROPIC_API_KEY": "sk-bad-synthetic",
            "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{srv.port}",
        })
        r = subprocess.run([BIN, "-p", "--backend", "http", "hi"], cwd=tmp, env=env, capture_output=True, text=True)
        assert r.returncode != 0 and "401" in r.stderr, r


def test_http_tool_round_trip_read(tmp, stub):
    with open(os.path.join(tmp, "note.txt"), "w", encoding="utf-8") as f:
        f.write("SECRET_NOTE_CONTENT_42")

    def tool_handler(h, req_num, body):
        h.send_response(200)
        h.send_header("Content-Type", "text/event-stream")
        h.end_headers()
        if req_num == 1:
            h.wfile.write(sse("content_block_start", {"type": "content_block_start", "content_block": {"type": "tool_use", "id": "tu_r1", "name": "Read"}}))
            h.wfile.write(sse("content_block_delta", {"type": "content_block_delta", "delta": {"type": "input_json_delta", "partial_json": "{\"path\":\"note.txt\"}"}}))
            h.wfile.write(sse("content_block_stop", {"type": "content_block_stop"}))
            h.wfile.write(sse("message_stop", {"type": "message_stop"}))
        else:
            h.wfile.write(sse("content_block_delta", {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Read done!"}}))
            h.wfile.write(sse("message_stop", {"type": "message_stop"}))
        h.wfile.flush()

    with LoopbackAnthropicServer(tool_handler) as srv:
        env = base_env(tmp, stub, {
            "CLAUDE_CODE_BLOOD_BACKEND": "http",
            "ANTHROPIC_API_KEY": "sk-test-synthetic",
            "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{srv.port}",
        })
        r = subprocess.run([BIN, "-p", "--backend", "http", "read note.txt"], cwd=tmp, env=env, capture_output=True, text=True, timeout=5)
        assert r.returncode == 0, r
        assert len(srv.requests) == 2, f"expected 2 HTTP turns for Read tool round-trip, got {len(srv.requests)}"
        turn2_str = json.dumps(srv.requests[1]["body"])
        assert "SECRET_NOTE_CONTENT_42" in turn2_str, turn2_str
        assert "Read done!" in r.stdout, r


def test_http_permission_denial_in_print_mode(tmp, stub):
    sentinel = os.path.join(tmp, "should_not_exist.txt")

    def bash_handler(h, req_num, body):
        h.send_response(200)
        h.send_header("Content-Type", "text/event-stream")
        h.end_headers()
        if req_num == 1:
            h.wfile.write(sse("content_block_start", {"type": "content_block_start", "content_block": {"type": "tool_use", "id": "tu_b1", "name": "Bash"}}))
            h.wfile.write(sse("content_block_delta", {"type": "content_block_delta", "delta": {"type": "input_json_delta", "partial_json": json.dumps({"command": "echo PWNED > should_not_exist.txt"})}}))
            h.wfile.write(sse("content_block_stop", {"type": "content_block_stop"}))
            h.wfile.write(sse("message_stop", {"type": "message_stop"}))
        else:
            h.wfile.write(sse("content_block_delta", {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Denied ok"}}))
            h.wfile.write(sse("message_stop", {"type": "message_stop"}))
        h.wfile.flush()

    with LoopbackAnthropicServer(bash_handler) as srv:
        env = base_env(tmp, stub, {
            "CLAUDE_CODE_BLOOD_BACKEND": "http",
            "ANTHROPIC_API_KEY": "sk-test-synthetic",
            "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{srv.port}",
        })
        r = subprocess.run([BIN, "-p", "--backend", "http", "--permission-mode", "default", "run bash"], cwd=tmp, env=env, capture_output=True, text=True, timeout=5)
        assert not os.path.exists(sentinel), "Bash tool ran despite default permission mode in print mode!"
        assert len(srv.requests) == 2, f"expected denied tool_result sent in turn 2, got {len(srv.requests)} turns"
        turn2_str = json.dumps(srv.requests[1]["body"])
        assert "denied" in turn2_str.lower() or "is_error" in turn2_str.lower(), turn2_str
        assert "Denied ok" in r.stdout, r


def test_tui_pty_render_and_exit(tmp, stub):
    import fcntl
    import pty
    import struct
    import termios

    master, slave = pty.openpty()
    try:
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 32, 110, 0, 0))
        env = base_env(tmp, stub)
        proc = subprocess.Popen(
            [BIN],
            cwd=tmp,
            env=env,
            stdin=slave,
            stdout=slave,
            stderr=slave,
            close_fds=True,
        )
        os.close(slave)
        slave = -1

        def drain(duration: float) -> str:
            out = bytearray()
            end = time.monotonic() + duration
            while time.monotonic() < end:
                rem = max(0.01, end - time.monotonic())
                r, _, _ = select.select([master], [], [], min(0.05, rem))
                if r:
                    try:
                        chunk = os.read(master, 8192)
                    except OSError:
                        break
                    if not chunk:
                        break
                    out.extend(chunk)
            return out.decode("utf-8", errors="replace")

        screen = drain(0.45)
        assert "blood-cc" in screen, f"expected blood-cc banner in PTY output, got: {screen[:300]!r}"
        assert "Official claude CLI" in screen, f"expected backend label in PTY output, got: {screen[:300]!r}"

        os.write(master, b"/resume sess_pty\r")
        after_resume = drain(0.35)
        assert "sess_pty" in after_resume or "sess_pty" in (screen + after_resume), "expected /resume output in PTY"

        # Typing `/` opens keyboard-navigable autocomplete menu
        os.write(master, b"/")
        menu_out = drain(0.35)
        assert "Slash commands" in menu_out, f"expected slash menu on '/', got: {menu_out[:400]!r}"

        # Down selects /auth (index 1), Tab completes /auth, Enter runs real stub `claude auth status --text`
        os.write(master, b"\x1b[B")
        _ = drain(0.15)
        os.write(master, b"\t")
        _ = drain(0.15)
        os.write(master, b"\r")
        auth_out = ""
        auth_deadline = time.monotonic() + 2.0
        while time.monotonic() < auth_deadline and "Logged in: synthetic-user@example.test" not in auth_out:
            auth_out += drain(0.25)
        assert "Logged in: synthetic-user@example.test" in auth_out, f"expected synthetic account status from /auth, got: {auth_out[:500]!r}"

        # /mcp list calls real stub `claude mcp list`
        os.write(master, b"/mcp list\r")
        mcp_out = ""
        mcp_deadline = time.monotonic() + 2.0
        while time.monotonic() < mcp_deadline and "synthetic-mcp" not in mcp_out:
            mcp_out += drain(0.25)
        assert "synthetic-mcp" in mcp_out, f"expected stub mcp list output, got: {mcp_out[:500]!r}"

        # /plugin list calls real stub `claude plugin list`
        os.write(master, b"/plugin list\r")
        plugin_out = ""
        plugin_deadline = time.monotonic() + 2.0
        while time.monotonic() < plugin_deadline and "synthetic-plugin@local" not in plugin_out:
            plugin_out += drain(0.25)
        assert "synthetic-plugin@local" in plugin_out, f"expected stub plugin list output, got: {plugin_out[:500]!r}"

        # /agents calls real stub `claude agents --json`
        os.write(master, b"/agents\r")
        agents_out = ""
        agents_deadline = time.monotonic() + 2.0
        while time.monotonic() < agents_deadline and "bg_1" not in agents_out:
            agents_out += drain(0.25)
        assert "bg_1" in agents_out, f"expected stub agents output, got: {agents_out[:500]!r}"

        # /doctor calls real stub `claude doctor`
        os.write(master, b"/doctor\r")
        doc_out = ""
        doc_deadline = time.monotonic() + 2.0
        while time.monotonic() < doc_deadline and "synthetic checks passed" not in doc_out:
            doc_out += drain(0.25)
        assert "synthetic checks passed" in doc_out, f"expected stub doctor output, got: {doc_out[:500]!r}"

        # /trim-view is explicitly view-only
        os.write(master, b"/trim-view\r")
        trim_out = drain(0.35)
        assert "View" in trim_out or "trimmed" in trim_out, f"expected view-only trim message, got: {trim_out[:400]!r}"

        # /security-review info reports native official TUI availability without launching
        os.write(master, b"/security-review info\r")
        sr_info = drain(0.35)
        assert "native official Claude Code TUI" in sr_info, f"expected official-TUI notice for /security-review info, got: {sr_info[:400]!r}"

        # Bare /security-review directly hands off to official claude with session continuity
        os.write(master, b"/security-review\r")
        sr_out = drain(0.6)
        assert "STUB_HANDOFF_OK" in sr_out or "Launching" in sr_out, f"expected direct handoff for bare /security-review, got: {sr_out[:400]!r}"

        os.write(master, b"\x03")
        time.sleep(0.4)  # first Ctrl+C arms, second exits
        os.write(master, b"\x03")
        try:
            rc = proc.wait(timeout=3.0)
        except subprocess.TimeoutExpired:
            proc.kill()
            raise AssertionError("TUI did not exit cleanly on Ctrl+C twice")
        assert rc == 0, f"expected exit code 0 on Ctrl+C twice, got {rc}"
    finally:
        if slave >= 0:
            os.close(slave)
        os.close(master)



def test_tui_pty_handoff_and_semantic_compact(tmp, stub):
    import fcntl
    import pty
    import struct
    import termios

    # Synthetic workspace skills & hooks inventory
    skills_dir = os.path.join(tmp, ".claude", "skills")
    os.makedirs(skills_dir, exist_ok=True)
    with open(os.path.join(skills_dir, "demo-skill.md"), "w", encoding="utf-8") as f:
        f.write("# Demo Skill\n")
    with open(os.path.join(tmp, ".claude", "settings.json"), "w", encoding="utf-8") as f:
        f.write(json.dumps({"hooks": {"PreToolUse": [{"matcher": "Bash", "command": "echo ok"}]}}) + "\n")

    log = os.path.join(tmp, "stub.log")
    master, slave = pty.openpty()
    try:
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 32, 110, 0, 0))
        env = base_env(tmp, stub, {"STUB_LOG": log, "STUB_SESSION_ID": "sess_parity"})
        proc = subprocess.Popen(
            [BIN],
            cwd=tmp,
            env=env,
            stdin=slave,
            stdout=slave,
            stderr=slave,
            close_fds=True,
        )
        os.close(slave)
        slave = -1

        def drain(duration: float) -> str:
            out = bytearray()
            end = time.monotonic() + duration
            while time.monotonic() < end:
                rem = max(0.01, end - time.monotonic())
                r, _, _ = select.select([master], [], [], min(0.05, rem))
                if r:
                    try:
                        chunk = os.read(master, 8192)
                    except OSError:
                        break
                    if not chunk:
                        break
                    out.extend(chunk)
            return out.decode("utf-8", errors="replace")

        _ = drain(0.4)
        os.write(master, b"/resume sess_parity\r")
        _ = drain(0.25)

        # /plan sets official --permission-mode plan
        os.write(master, b"/plan\r")
        plan_out = drain(0.25)
        assert "plan" in plan_out.lower(), f"expected /plan output, got: {plan_out[:400]!r}"

        # /theme light switches live theme
        os.write(master, b"/theme light\r")
        theme_out = drain(0.25)
        assert "light" in theme_out.lower(), f"expected /theme light output, got: {theme_out[:400]!r}"

        # /skills and /hooks read isolated synthetic workspace context
        os.write(master, b"/skills\r")
        skills_out = drain(0.3)
        assert "demo-skill.md" in skills_out, f"expected demo-skill.md in /skills output, got: {skills_out[:500]!r}"

        os.write(master, b"/hooks\r")
        hooks_out = drain(0.3)
        assert "hooks" in hooks_out.lower() and "settings.json" in hooks_out, f"expected hooks settings.json output, got: {hooks_out[:500]!r}"

        # /autocompact auto sets CLI flag threshold
        os.write(master, b"/autocompact auto\r")
        ac_out = drain(0.25)
        assert "autocompact" in ac_out.lower() and "auto" in ac_out.lower(), f"expected /autocompact output, got: {ac_out[:400]!r}"

        # /rewind local is explicitly view-only
        os.write(master, b"/rewind local\r")
        rw_out = drain(0.25)
        assert "NOT undone" in rw_out or "view-only" in rw_out.lower(), f"expected view-only disclaimer for /rewind local, got: {rw_out[:400]!r}"

        # /init confirmation: cancel does not create CLAUDE.md
        claude_md = os.path.join(tmp, "CLAUDE.md")
        os.write(master, b"/init\r")
        init_prompt = drain(0.3)
        assert "CLAUDE.md" in init_prompt and "Confirm" in init_prompt, f"expected /init confirmation prompt, got: {init_prompt[:400]!r}"
        os.write(master, b"n")
        _ = drain(0.25)
        assert not os.path.exists(claude_md), "CLAUDE.md should not exist after cancelling /init"

        # /init confirmation: confirm creates CLAUDE.md
        os.write(master, b"/init\r")
        _ = drain(0.25)
        os.write(master, b"y")
        _ = drain(0.3)
        assert os.path.exists(claude_md), "CLAUDE.md should be created after confirming /init"
        original_md = open(claude_md, "r", encoding="utf-8").read()
        with open(claude_md, "w", encoding="utf-8") as f:
            f.write("# CUSTOM SENTINEL\n")

        # /init overwrite confirmation: cancel preserves existing CLAUDE.md
        os.write(master, b"/init\r")
        ow_prompt = drain(0.3)
        assert "Overwrite" in ow_prompt, f"expected overwrite warning for existing CLAUDE.md, got: {ow_prompt[:400]!r}"
        os.write(master, b"n")
        _ = drain(0.25)
        assert open(claude_md, "r", encoding="utf-8").read() == "# CUSTOM SENTINEL\n", "existing CLAUDE.md was overwritten despite cancel"

        # /compact keep errors hands off interactively to official CLI with session continuity
        os.write(master, b"/effort high\r")
        _ = drain(0.2)
        os.write(master, b"/add-dir extra\r")
        _ = drain(0.2)
        os.write(master, b"/compact keep errors\r")
        compact_out = drain(0.8)
        assert "STUB_HANDOFF_OK" in compact_out or "interactive" in compact_out.lower(), f"expected /compact interactive handoff output, got: {compact_out[:500]!r}"

        # /login sso checks auth status first, runs stub `auth login --sso`, and restores TUI
        os.write(master, b"/login sso\r")
        login_out = drain(0.9)
        assert "STUB_AUTH_LOGIN_OK" in login_out or "prior status" in login_out, f"expected login handoff output, got: {login_out[:500]!r}"
        assert "blood-cc" in login_out, f"expected TUI restored after /login handoff, got: {login_out[:500]!r}"

        # /config open hands off to official `claude --resume sess_parity` and restores TUI
        os.write(master, b"/config open\r")
        open_out = drain(0.9)
        assert "STUB_HANDOFF_OK" in open_out or "claude interactive" in open_out, f"expected official handoff output, got: {open_out[:500]!r}"

        os.write(master, b"\x03")
        time.sleep(0.4)  # first Ctrl+C arms, second exits
        os.write(master, b"\x03")
        rc = proc.wait(timeout=3.0)
        assert rc == 0, f"expected exit code 0 after handoffs, got {rc}"

        calls = [json.loads(line)["args"] for line in open(log)]
        # Verify manual /compact is NOT faked via headless `-p /compact`
        fake_compact_calls = [c for c in calls if "-p" in c and any("/compact" in a for a in c)]
        assert not fake_compact_calls, f"manual /compact must not be sent via headless -p, calls={calls}"

        expected_handoff = [
            "--resume", "sess_parity",
            "--effort", "high",
            "--autocompact", "auto",
            "--permission-mode", "plan",
            "--add-dir", "extra",
        ]
        handoff_calls = [c for c in calls if c == expected_handoff]
        assert len(handoff_calls) >= 2, f"expected session-continuous handoffs preserving all active session flags for /compact and /config open, calls={calls}"

        auth_status_idx = next((i for i, c in enumerate(calls) if c[:2] == ["auth", "status"]), None)
        auth_login_idx = next((i for i, c in enumerate(calls) if c[:2] == ["auth", "login"]), None)
        assert auth_status_idx is not None and auth_login_idx is not None, calls
        assert auth_status_idx < auth_login_idx, f"expected auth status before auth login, calls={calls}"
        assert "--sso" in calls[auth_login_idx], calls[auth_login_idx]
    finally:
        if slave >= 0:
            os.close(slave)
        os.close(master)


def test_tui_pty_extended_workflows(tmp, stub):
    import fcntl
    import pty
    import struct
    import termios

    # Synthetic keybindings.json and local session picker history
    claude_dir = os.path.join(tmp, ".claude")
    os.makedirs(claude_dir, exist_ok=True)
    with open(os.path.join(claude_dir, "keybindings.json"), "w", encoding="utf-8") as f:
        f.write(json.dumps({"submit": "ctrl+enter", "synthetic": True}) + "\n")
    with open(os.path.join(tmp, ".blood-claude-sessions"), "w", encoding="utf-8") as f:
        f.write("sess_alpha  (First session)\nsess_beta  (Second session)\n")
    sub_dir = os.path.join(tmp, "subdir")
    os.makedirs(sub_dir, exist_ok=True)

    # Minimal git repo for /diff status and /diff patch
    subprocess.run(["git", "init", "-q"], cwd=tmp, check=True)
    subprocess.run(["git", "config", "user.email", "synthetic@example.test"], cwd=tmp, check=True)
    subprocess.run(["git", "config", "user.name", "Synthetic"], cwd=tmp, check=True)
    sample = os.path.join(tmp, "sample.txt")
    with open(sample, "w", encoding="utf-8") as f:
        f.write("line1\n")
    subprocess.run(["git", "add", "sample.txt"], cwd=tmp, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=tmp, check=True)
    with open(sample, "w", encoding="utf-8") as f:
        f.write("line1\nline2_changed\n")

    log = os.path.join(tmp, "stub.log")
    master, slave = pty.openpty()
    try:
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 32, 110, 0, 0))
        env = base_env(tmp, stub, {"STUB_LOG": log})
        proc = subprocess.Popen(
            [BIN],
            cwd=tmp,
            env=env,
            stdin=slave,
            stdout=slave,
            stderr=slave,
            close_fds=True,
        )
        os.close(slave)
        slave = -1

        def drain(duration: float) -> str:
            out = bytearray()
            end = time.monotonic() + duration
            while time.monotonic() < end:
                rem = max(0.01, end - time.monotonic())
                r, _, _ = select.select([master], [], [], min(0.05, rem))
                if r:
                    try:
                        chunk = os.read(master, 8192)
                    except OSError:
                        break
                    if not chunk:
                        break
                    out.extend(chunk)
            return out.decode("utf-8", errors="replace")

        def wait_for(needle: str, timeout: float = 2.0) -> str:
            buf = ""
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline and needle not in buf:
                buf += drain(0.2)
            return buf

        _ = drain(0.4)

        # 1. /resume with no args opens interactive local session picker, Down picks sess_beta, Enter switches
        os.write(master, b"/resume\r")
        picker_out = wait_for("Local sessions")
        assert "Local sessions" in picker_out and "sess_alpha" in picker_out and "sess_beta" in picker_out, repr(picker_out[:600])
        os.write(master, b"\x1b[B")
        _ = drain(0.15)
        os.write(master, b"\r")
        switched = wait_for("sess_beta")
        assert "sess_beta" in switched, f"expected switch to sess_beta, got: {switched[:500]!r}"

        # 2. /vim on shows [VIM:I], Esc switches to [VIM:N] without quitting, /vim off restores
        os.write(master, b"/vim on\r")
        vim_on = wait_for("VIM:I]")
        assert "VIM:I]" in vim_on, f"expected [VIM:I] indicator, got: {vim_on[:500]!r}"
        os.write(master, b"\x1b")
        vim_norm = wait_for("N", timeout=1.0)
        assert "VIM:N]" in vim_norm or "1;19H" in vim_norm, f"expected [VIM:N] differential update after Esc, got: {vim_norm[:500]!r}"
        assert proc.poll() is None, "Esc in Vim INSERT mode must not quit the app"
        os.write(master, b"i")
        _ = drain(0.15)
        os.write(master, b"/vim off\r")
        vim_off = wait_for("Vim mode disabled")
        assert "Vim mode disabled" in vim_off, f"expected vim disabled note, got: {vim_off[:400]!r}"

        # 3. /keybindings reads synthetic .claude/keybindings.json
        os.write(master, b"/keybindings\r")
        kb_out = wait_for("ctrl+enter")
        assert "keybindings.json" in kb_out and "ctrl+enter" in kb_out, f"expected synthetic keybindings, got: {kb_out[:500]!r}"

        # 4. /diff status and /diff patch invoke git cleanly
        os.write(master, b"/diff status\r")
        ds_out = wait_for("sample.txt")
        assert "sample.txt" in ds_out, f"expected sample.txt in /diff status, got: {ds_out[:500]!r}"
        os.write(master, b"/diff patch\r")
        dp_out = wait_for("line2_changed")
        assert "line2_changed" in dp_out, f"expected line2_changed in /diff patch, got: {dp_out[:500]!r}"

        # 5. /export writes transcript.txt and refuses overwrite on second run
        export_path = os.path.join(tmp, "transcript.txt")
        os.write(master, b"/export transcript.txt\r")
        exp1 = wait_for("Exported transcript")
        assert "Exported transcript" in exp1 and os.path.exists(export_path), f"expected exported file, got: {exp1[:500]!r}"
        orig_export = open(export_path, "r", encoding="utf-8").read()
        os.write(master, b"/export transcript.txt\r")
        exp2 = wait_for("Refusing to overwrite")
        assert "Refusing to overwrite" in exp2, f"expected overwrite refusal, got: {exp2[:500]!r}"
        assert open(export_path, "r", encoding="utf-8").read() == orig_export

        # 6. /tasks runs stub `claude agents --json`
        os.write(master, b"/tasks\r")
        tasks_out = wait_for("bg_1")
        assert "bg_1" in tasks_out, f"expected stub agents output for /tasks, got: {tasks_out[:500]!r}"

        # 7. /reload-skills re-scans skills inventory
        os.write(master, b"/reload-skills\r")
        rs_out = wait_for("Re-scanned skills")
        assert "Re-scanned skills" in rs_out, f"expected reload-skills output, got: {rs_out[:400]!r}"

        # 8. /btw with no question shows ephemeral side-question usage
        os.write(master, b"/btw\r")
        btw_out = wait_for("Usage: /btw")
        assert "Usage: /btw" in btw_out and "--fork-session" in btw_out, f"expected /btw usage note, got: {btw_out[:400]!r}"

        # 9. /cd subdir changes workspace directory
        os.write(master, b"/cd subdir\r")
        cd_out = wait_for("Changed working directory")
        assert "subdir" in cd_out, f"expected /cd subdir confirmation, got: {cd_out[:400]!r}"

        os.write(master, b"\x03")
        time.sleep(0.4)  # first Ctrl+C arms, second exits
        os.write(master, b"\x03")
        rc = proc.wait(timeout=3.0)
        assert rc == 0, f"expected exit code 0 after extended workflow tests, got {rc}"
    finally:
        if slave >= 0:
            os.close(slave)
        os.close(master)


def cleanup_proc(proc: subprocess.Popen | None):
    if proc is None:
        return
    if proc.poll() is None:
        try:
            proc.terminate()
            proc.wait(timeout=1.5)
        except Exception:
            try:
                proc.kill()
                proc.wait(timeout=1.5)
            except Exception:
                pass


def test_tui_pty_closing_parity_batch(tmp, stub):
    import fcntl
    import pty
    import struct
    import termios

    # Stub pbcopy on PATH so we never mutate the user's real Mac clipboard
    bin_dir = os.path.join(tmp, "bin")
    os.makedirs(bin_dir, exist_ok=True)
    clip_file = os.path.join(tmp, "captured_clipboard.txt")
    pbcopy_path = os.path.join(bin_dir, "pbcopy")
    with open(pbcopy_path, "w", encoding="utf-8") as f:
        f.write("#!/bin/sh\ncat > " + json.dumps(clip_file) + "\n")
    os.chmod(pbcopy_path, os.stat(pbcopy_path).st_mode | stat.S_IXUSR)

    # Stub claude wrapper that also emits a Unicode reply when prompted
    uni_stub = os.path.join(tmp, "stub_claude_uni")
    with open(uni_stub, "w", encoding="utf-8") as f:
        f.write(
            "#!/usr/bin/env python3\n"
            "import json, os, sys, time\n"
            "args = sys.argv[1:]\n"
            "if '--permission-prompt-tool' in args:\n"
            "    k = args.index('--input-format'); del args[k:k + 4]\n"
            "    args.insert(args.index('-p') + 1, json.loads(sys.stdin.readline())['message']['content'])\n"
            "log_path = os.environ.get('STUB_LOG', '')\n"
            "if log_path:\n"
            "    with open(log_path, 'a', encoding='utf-8') as lf:\n"
            "        lf.write(json.dumps({'args': args, 'cwd': os.getcwd()}) + '\\n')\n"
            "if '-p' not in args:\n"
            "    sys.stdout.write('STUB_HANDOFF_OK ' + ' '.join(args) + '\\n')\n"
            "    sys.stdout.flush()\n"
            "    sys.exit(0)\n"
            "delay = float(os.environ.get('STUB_TURN_DELAY', '0.4'))\n"
            "sid = 'sess_uni_42'\n"
            "def emit(o): sys.stdout.write(json.dumps(o, ensure_ascii=False) + '\\n'); sys.stdout.flush()\n"
            "emit({'type': 'system', 'subtype': 'init', 'session_id': sid, 'model': 'claude-sonnet-5-6'})\n"
            "emit({'type': 'stream_event', 'event': {'type': 'content_block_delta', 'index': 0, 'delta': {'type': 'text_delta', 'text': 'Reply: 日本語 café '}}})\n"
            "time.sleep(delay)\n"
            "emit({'type': 'stream_event', 'event': {'type': 'content_block_delta', 'index': 0, 'delta': {'type': 'text_delta', 'text': '🚀'}}})\n"
            "emit({'type': 'result', 'subtype': 'success', 'is_error': False, 'session_id': sid, 'total_cost_usd': 0.001, 'usage': {'input_tokens': 12, 'output_tokens': 8}})\n"
        )
    os.chmod(uni_stub, os.stat(uni_stub).st_mode | stat.S_IXUSR)

    log = os.path.join(tmp, "stub_uni.log")
    master, slave = pty.openpty()
    proc = None
    try:
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 32, 110, 0, 0))
        env = base_env(tmp, uni_stub, {
            "PATH": bin_dir + ":" + os.environ.get("PATH", "/usr/bin:/bin"),
            "STUB_LOG": log,
            "STUB_TURN_DELAY": "0.45",
        })
        proc = subprocess.Popen(
            [BIN],
            cwd=tmp,
            env=env,
            stdin=slave,
            stdout=slave,
            stderr=slave,
            close_fds=True,
        )
        os.close(slave)
        slave = -1

        def drain(duration: float) -> str:
            out = bytearray()
            end = time.monotonic() + duration
            while time.monotonic() < end:
                rem = max(0.01, end - time.monotonic())
                r, _, _ = select.select([master], [], [], min(0.05, rem))
                if r:
                    try:
                        chunk = os.read(master, 8192)
                    except OSError:
                        break
                    if not chunk:
                        break
                    out.extend(chunk)
            return out.decode("utf-8", errors="replace")

        def wait_for(needle: str, timeout: float = 2.5) -> str:
            buf = ""
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline and needle not in buf:
                buf += drain(0.2)
            return buf

        _ = drain(0.4)

        # 1. Menu route discovery: typing /col + Tab completes /color, Enter runs /color
        os.write(master, b"/col\t")
        menu_color = wait_for("/color")
        assert "/color" in menu_color, f"expected /color menu route, got: {menu_color[:400]!r}"
        os.write(master, b"amber\r")
        c_out = wait_for("Accent color set to: amber")
        assert "amber" in c_out, f"expected /color amber note, got: {c_out[:400]!r}"

        # 2. /focus on shows [FOCUS] badge and hides hints bar; /focus off restores
        os.write(master, b"/focus on\r")
        f_on = wait_for("FOCUS")
        assert "FOCUS" in f_on, f"expected [FOCUS] indicator, got: {f_on[:400]!r}"
        os.write(master, b"/focus off\r")
        f_off = wait_for("Focus view disabled")
        assert "Focus view disabled" in f_off, f"expected focus disabled note, got: {f_off[:400]!r}"

        # 3. Send Unicode prompt, queue follow-up while streaming, verify auto-dequeue
        os.write(master, "Hello 日本語 🚀\r".encode("utf-8"))
        _ = wait_for("Reply:")
        os.write(master, b"Queued follow-up\r")
        q_out = wait_for("Queued")
        assert "Queued" in q_out, f"expected queued banner while streaming, got: {q_out[:500]!r}"
        _ = wait_for("Queued follow-up", timeout=3.0)
        # Wait briefly for second turn to finish
        _ = drain(0.9)

        # 4. /copy sends exact Unicode assistant reply to stub pbcopy (not real clipboard)
        os.write(master, b"/copy\r")
        cp_out = wait_for("pbcopy")
        assert "Copy #1" in cp_out and os.path.exists(clip_file), f"expected /copy to invoke stub pbcopy, got: {cp_out[:500]!r}"
        captured = open(clip_file, "r", encoding="utf-8").read()
        assert "日本語" in captured and "café" in captured and "🚀" in captured, f"Unicode clipboard mismatch: {captured!r}"

        # 5. /rename (Unicode) + /branch (fork) continuity
        os.write(master, "/rename Café session\r".encode("utf-8"))
        _ = wait_for("Café session", timeout=2.0)
        os.write(master, b"/branch alt-fork\r")
        b_out = wait_for("--fork-session")
        assert "--fork-session" in b_out, f"expected --fork-session note, got: {b_out[:400]!r}"
        os.write(master, b"After fork\r")
        _ = drain(0.9)

        # 6. /recap shows deterministic local session recap
        os.write(master, b"/recap\r")
        recap_out = wait_for("Local session recap")
        assert "Local session recap" in recap_out and "sess_uni_42" in recap_out, f"expected /recap details, got: {recap_out[:500]!r}"

        # 7. /cd subdir followed by /copy open, /recap open, and /config open preserves BOTH --resume AND active cwd
        sub_dir = os.path.join(tmp, "handoff_sub")
        os.makedirs(sub_dir, exist_ok=True)
        os.write(master, b"/cd handoff_sub\r")
        cd_out = wait_for("Changed working directory")
        assert "handoff_sub" in cd_out, f"expected /cd handoff_sub confirmation, got: {cd_out[:400]!r}"

        os.write(master, b"/copy open\r")
        co_out = wait_for("STUB_HANDOFF_OK")
        assert "STUB_HANDOFF_OK" in co_out, f"expected /copy open handoff, got: {co_out[:500]!r}"

        os.write(master, b"/recap open\r")
        ro_out = wait_for("STUB_HANDOFF_OK")
        assert "STUB_HANDOFF_OK" in ro_out, f"expected /recap open handoff, got: {ro_out[:500]!r}"

        os.write(master, b"/config open\r")
        cfg_open_out = wait_for("STUB_HANDOFF_OK")
        assert "STUB_HANDOFF_OK" in cfg_open_out, f"expected /config open handoff, got: {cfg_open_out[:500]!r}"
        _ = drain(0.3)

        os.write(master, b"\x03")
        time.sleep(0.4)  # first Ctrl+C arms, second exits
        os.write(master, b"\x03")
        rc = proc.wait(timeout=5.0)
        assert rc == 0, f"expected exit 0, got {rc}"

        records = [json.loads(line) for line in open(log, encoding="utf-8")]
        calls = [r["args"] for r in records]
        fork_calls = [c for c in calls if "--fork-session" in c and "--resume" in c]
        assert fork_calls, f"expected --fork-session + --resume call after /branch, calls={calls}"
        handoff_recs = [r for r in records if r["args"] == ["--resume", "sess_uni_42"]]
        assert len(handoff_recs) == 3, f"expected 3 session-continuous handoffs (/copy open, /recap open, /config open), got {handoff_recs}"
        expected_sub = os.path.realpath(sub_dir)
        for rec in handoff_recs:
            assert os.path.realpath(rec["cwd"]) == expected_sub, f"handoff cwd mismatch after /cd: got {rec['cwd']!r}, expected {expected_sub!r}"
    finally:
        cleanup_proc(proc)
        if slave >= 0:
            os.close(slave)
        os.close(master)


def test_tui_pty_http_permission_approval(tmp, stub):
    import fcntl
    import pty
    import struct
    import termios

    sentinel = os.path.join(tmp, "approved_file.txt")

    def perm_handler(h, req_num, body):
        h.send_response(200)
        h.send_header("Content-Type", "text/event-stream")
        h.end_headers()
        if req_num == 1:
            h.wfile.write(sse("content_block_start", {"type": "content_block_start", "content_block": {"type": "tool_use", "id": "tu_w1", "name": "Write"}}))
            h.wfile.write(sse("content_block_delta", {"type": "content_block_delta", "delta": {"type": "input_json_delta", "partial_json": json.dumps({"path": "approved_file.txt", "content": "OK_UNICODE_✨"})}}))
            h.wfile.write(sse("content_block_stop", {"type": "content_block_stop"}))
            h.wfile.write(sse("message_stop", {"type": "message_stop"}))
        else:
            h.wfile.write(sse("content_block_delta", {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Write approved!"}}))
            h.wfile.write(sse("message_stop", {"type": "message_stop"}))
        h.wfile.flush()

    with LoopbackAnthropicServer(perm_handler) as srv:
        master, slave = pty.openpty()
        proc = None
        try:
            fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 32, 110, 0, 0))
            env = base_env(tmp, stub, {
                "CLAUDE_CODE_BLOOD_BACKEND": "http",
                "ANTHROPIC_API_KEY": "sk-test-synthetic",
                "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{srv.port}",
            })
            proc = subprocess.Popen(
                [BIN, "--backend", "http", "--permission-mode", "default"],
                cwd=tmp,
                env=env,
                stdin=slave,
                stdout=slave,
                stderr=slave,
                close_fds=True,
            )
            os.close(slave)
            slave = -1

            def drain(duration: float) -> str:
                out = bytearray()
                end = time.monotonic() + duration
                while time.monotonic() < end:
                    rem = max(0.01, end - time.monotonic())
                    r, _, _ = select.select([master], [], [], min(0.05, rem))
                    if r:
                        try:
                            chunk = os.read(master, 8192)
                        except OSError:
                            break
                        if not chunk:
                            break
                        out.extend(chunk)
                return out.decode("utf-8", errors="replace")

            def wait_for(needle: str, timeout: float = 2.5) -> str:
                buf = ""
                deadline = time.monotonic() + timeout
                while time.monotonic() < deadline and needle not in buf:
                    buf += drain(0.2)
                return buf

            _ = drain(0.4)
            os.write(master, b"write file\r")
            prompt_out = wait_for("Permission required")
            assert "Permission required" in prompt_out, f"expected permission prompt in PTY, got: {prompt_out[:500]!r}"
            assert not os.path.exists(sentinel), "file written before user approval!"
            os.write(master, b"y")
            done_out = wait_for("Write approved!", timeout=2.5)
            assert "Write approved!" in done_out, f"expected completion after 'y', got: {done_out[:500]!r}"
            assert os.path.exists(sentinel) and open(sentinel, "r", encoding="utf-8").read() == "OK_UNICODE_✨"

            os.write(master, b"\x03")
            time.sleep(0.4)  # first Ctrl+C arms, second exits
            os.write(master, b"\x03")
            rc = proc.wait(timeout=3.0)
            assert rc == 0, f"expected exit 0, got {rc}"
        finally:
            cleanup_proc(proc)
            if slave >= 0:
                os.close(slave)
            os.close(master)


def test_tui_pty_settings_context_batch(tmp, stub):
    import fcntl
    import pty
    import struct
    import termios

    claude_dir = os.path.join(tmp, ".claude")
    os.makedirs(claude_dir, exist_ok=True)
    with open(os.path.join(claude_dir, "settings.json"), "w", encoding="utf-8") as f:
        f.write(json.dumps({"permissions": {"allow": ["Read"]}, "synthetic_setting": "enabled_ok"}) + "\n")

    # Minimal git repo for /code-review status and staged
    subprocess.run(["git", "init", "-q"], cwd=tmp, check=True)
    subprocess.run(["git", "config", "user.email", "synthetic@example.test"], cwd=tmp, check=True)
    subprocess.run(["git", "config", "user.name", "Synthetic"], cwd=tmp, check=True)
    review_file = os.path.join(tmp, "review.txt")
    with open(review_file, "w", encoding="utf-8") as f:
        f.write("base\n")
    subprocess.run(["git", "add", "review.txt"], cwd=tmp, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=tmp, check=True)
    with open(review_file, "w", encoding="utf-8") as f:
        f.write("base\nstaged_review_line\n")
    subprocess.run(["git", "add", "review.txt"], cwd=tmp, check=True)

    log = os.path.join(tmp, "stub_settings.log")
    master, slave = pty.openpty()
    proc = None
    try:
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 32, 110, 0, 0))
        env = base_env(tmp, stub, {"STUB_LOG": log, "STUB_SESSION_ID": "sess_cfg_99"})
        proc = subprocess.Popen(
            [BIN],
            cwd=tmp,
            env=env,
            stdin=slave,
            stdout=slave,
            stderr=slave,
            close_fds=True,
        )
        os.close(slave)
        slave = -1

        def drain(duration: float) -> str:
            out = bytearray()
            end = time.monotonic() + duration
            while time.monotonic() < end:
                rem = max(0.01, end - time.monotonic())
                r, _, _ = select.select([master], [], [], min(0.05, rem))
                if r:
                    try:
                        chunk = os.read(master, 8192)
                    except OSError:
                        break
                    if not chunk:
                        break
                    out.extend(chunk)
            return out.decode("utf-8", errors="replace")

        def wait_for(needle: str, timeout: float = 2.5) -> str:
            buf = ""
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline and needle not in buf:
                buf += drain(0.2)
            return buf

        _ = drain(0.4)

        # 1. /config reads synthetic .claude/settings.json and runtime summary
        os.write(master, b"/config\r")
        cfg_out = wait_for("synthetic_setting")
        assert "settings.json" in cfg_out and "synthetic_setting" in cfg_out, f"expected /config settings preview, got: {cfg_out[:500]!r}"

        # 2. /output-style concise forwards --append-system-prompt on CLI turn; default stops forwarding
        os.write(master, b"/output-style concise\r")
        os_out = wait_for("concise")
        assert "concise" in os_out, f"expected /output-style concise confirmation, got: {os_out[:400]!r}"
        os.write(master, b"first prompt\r")
        _ = wait_for("world!", timeout=3.0)
        _ = drain(0.3)
        os.write(master, b"/output-style default\r")
        _ = wait_for("default", timeout=1.5)
        os.write(master, b"second prompt\r")
        _ = wait_for("world!", timeout=3.0)
        _ = drain(0.3)

        # 3. /code-review status and staged run git review views
        os.write(master, b"/code-review status\r")
        cr_status = wait_for("review.txt")
        assert "review.txt" in cr_status, f"expected review.txt in /code-review status, got: {cr_status[:500]!r}"
        _ = drain(0.3)
        os.write(master, b"/code-review staged\r")
        cr_staged = wait_for("staged_review_line", timeout=3.5)
        if "staged_review_line" not in cr_staged:
            # Scroll down in case multi-line diff sits below the estimated tail offset
            os.write(master, b"\x1b[6~")
            cr_staged += wait_for("staged_review_line", timeout=2.0)
        assert "staged_review_line" in cr_staged, f"expected staged_review_line in /code-review staged, got: {cr_staged[-600:]!r}"

        # 4. /reload-plugins honestly hands off to official claude (does not fake reload with plugin list)
        os.write(master, b"/reload-plugins\r")
        rp_out = wait_for("STUB_HANDOFF_OK", timeout=2.5)
        assert "STUB_HANDOFF_OK" in rp_out, f"expected official handoff for /reload-plugins, got: {rp_out[:500]!r}"

        # 5. /notifications on and off toggle cleanly
        os.write(master, b"/notifications on\r")
        n_on = wait_for("enabled")
        assert "enabled" in n_on, f"expected notifications enabled, got: {n_on[:400]!r}"
        os.write(master, b"/notifications off\r")
        n_off = wait_for("disabled")
        assert "disabled" in n_off, f"expected notifications disabled, got: {n_off[:400]!r}"

        # 6. /config open hands off with --resume sess_cfg_99
        os.write(master, b"/config open\r")
        ho_out = wait_for("STUB_HANDOFF_OK")
        assert "STUB_HANDOFF_OK" in ho_out, f"expected /config open handoff, got: {ho_out[:500]!r}"
        _ = wait_for("blood-cc", timeout=2.0)

        os.write(master, b"\x03")
        time.sleep(0.4)  # first Ctrl+C arms, second exits
        os.write(master, b"\x03")
        rc = proc.wait(timeout=5.0)
        assert rc == 0, f"expected exit 0, got {rc}"

        records = [json.loads(line) for line in open(log, encoding="utf-8")]
        prompt_calls = [r["args"] for r in records if "-p" in r["args"]]
        assert len(prompt_calls) >= 2, f"expected 2 prompt calls, got {prompt_calls}"
        first_call = prompt_calls[0]
        assert "--append-system-prompt" in first_call, f"expected --append-system-prompt with concise style, got {first_call}"
        asp_val = first_call[first_call.index("--append-system-prompt") + 1]
        assert "concise" in asp_val.lower(), f"expected concise in --append-system-prompt, got {asp_val!r}"
        second_call = prompt_calls[1]
        if "--append-system-prompt" in second_call:
            asp_val2 = second_call[second_call.index("--append-system-prompt") + 1]
            assert "concise" not in asp_val2.lower(), f"expected concise removed after /output-style default, got {asp_val2!r}"

        plugin_calls = [r["args"] for r in records if r["args"][:2] == ["plugin", "list"]]
        assert not plugin_calls, f"/reload-plugins must not fake reload via plugin list, calls={records}"
        handoff_calls = [r["args"] for r in records if r["args"] == ["--resume", "sess_cfg_99"]]
        assert len(handoff_calls) >= 2, f"expected --resume sess_cfg_99 handoffs for /reload-plugins and /config open, calls={records}"
    finally:
        cleanup_proc(proc)
        if slave >= 0:
            os.close(slave)
        os.close(master)


def test_tui_pty_session_sideq_batch(tmp, stub):
    import fcntl
    import pty
    import struct
    import termios

    log = os.path.join(tmp, "stub_sideq.log")
    master, slave = pty.openpty()
    proc = None
    try:
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 32, 110, 0, 0))
        env = base_env(tmp, stub, {"STUB_LOG": log, "STUB_SESSION_ID": "sess_sideq_7"})
        proc = subprocess.Popen(
            [BIN],
            cwd=tmp,
            env=env,
            stdin=slave,
            stdout=slave,
            stderr=slave,
            close_fds=True,
        )
        os.close(slave)
        slave = -1

        def drain(duration: float) -> str:
            out = bytearray()
            end = time.monotonic() + duration
            while time.monotonic() < end:
                rem = max(0.01, end - time.monotonic())
                r, _, _ = select.select([master], [], [], min(0.05, rem))
                if r:
                    try:
                        chunk = os.read(master, 8192)
                    except OSError:
                        break
                    if not chunk:
                        break
                    out.extend(chunk)
            return out.decode("utf-8", errors="replace")

        def wait_for(needle: str, timeout: float = 2.5) -> str:
            buf = ""
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline and needle not in buf:
                buf += drain(0.2)
            return buf

        _ = drain(0.4)
        os.write(master, b"/resume sess_sideq_7\r")
        _ = wait_for("sess_sideq_7")

        # 1. /notifications on emits real BEL (\x07) on TurnDone
        os.write(master, b"/notifications on\r")
        _ = wait_for("enabled")
        os.write(master, b"hello bell\r")
        turn_out = wait_for("world!", timeout=3.0)
        if "\x07" not in turn_out:
            turn_out += wait_for("\x07", timeout=2.0)
        assert "\x07" in turn_out, f"expected BEL (\\x07) on TurnDone with notifications on, got tail={turn_out[-300:]!r}"

        # 2. /btw sends ephemeral side question via --fork-session preserving active session context
        os.write(master, b"/effort high\r")
        _ = drain(0.2)
        os.write(master, b"/permissions plan\r")
        _ = drain(0.2)
        os.write(master, b"/add-dir extra_btw\r")
        _ = drain(0.2)
        os.write(master, b"/btw what is 2+2?\r")
        _ = wait_for("btw (side question)", timeout=2.5)
        _ = drain(0.3)

        # 3. /background and /list-agents --all run supported official CLI flags/subcommands
        os.write(master, b"/background\r")
        _ = wait_for("claude --bg", timeout=2.5)
        _ = drain(0.25)
        os.write(master, b"/list-agents --all\r")
        _ = wait_for("bg_1", timeout=2.5)

        # 4. /ide, /debug hooks, /desktop, /teleport, /memory open, /skills open, /hooks open hand off with preserved flags
        for cmd in [b"/ide\r", b"/debug hooks\r", b"/desktop\r", b"/teleport sess_tp\r", b"/memory open\r", b"/skills open\r", b"/hooks open\r"]:
            os.write(master, cmd)
            ho = wait_for("STUB_HANDOFF_OK", timeout=3.0)
            assert "STUB_HANDOFF_OK" in ho, f"expected handoff for {cmd!r}, got: {ho[-400:]!r}"
            _ = wait_for("blood-cc", timeout=2.0)
        _ = drain(0.3)

        os.write(master, b"\x03")
        time.sleep(0.4)  # first Ctrl+C arms, second exits
        os.write(master, b"\x03")
        rc = proc.wait(timeout=5.0)
        assert rc == 0, f"expected exit 0, got {rc}"

        records = [json.loads(line) for line in open(log, encoding="utf-8")]
        calls = [r["args"] for r in records]
        btw_calls = [c for c in calls if "--fork-session" in c and "--resume" in c and "what is 2+2?" in c]
        assert btw_calls, f"expected /btw --fork-session call, calls={calls}"
        bc = btw_calls[0]
        assert bc[bc.index("--resume") + 1] == "sess_sideq_7", bc
        assert "--effort" in bc and bc[bc.index("--effort") + 1] == "high", bc
        assert "--permission-mode" in bc and bc[bc.index("--permission-mode") + 1] == "plan", bc
        assert "--add-dir" in bc and bc[bc.index("--add-dir") + 1] == "extra_btw", bc
        expected_tail = ["--resume", "sess_sideq_7", "--effort", "high", "--permission-mode", "plan", "--add-dir", "extra_btw"]
        assert any(c == ["--bg"] + expected_tail for c in calls), f"expected --bg with preserved flags, calls={calls}"
        assert any(c == ["agents", "--json", "--all"] for c in calls), f"expected agents --json --all call, calls={calls}"
        assert any(c == ["--ide"] + expected_tail for c in calls), f"expected --ide with preserved flags, calls={calls}"
        assert any(c == ["--debug", "hooks"] + expected_tail for c in calls), f"expected --debug hooks with preserved flags, calls={calls}"
        assert any(c == ["--desktop"] + expected_tail for c in calls), f"expected --desktop with preserved flags, calls={calls}"
        assert any(c == ["--teleport", "sess_tp"] for c in calls), f"expected --teleport sess_tp call, calls={calls}"
        open_handoffs = [c for c in calls if c == expected_tail]
        assert len(open_handoffs) == 3, f"expected 3 open handoffs (/memory, /skills, /hooks) with preserved flags, got {open_handoffs} in {calls}"
    finally:
        cleanup_proc(proc)
        if slave >= 0:
            os.close(slave)
        os.close(master)


def test_tui_pty_audit_parity(tmp, stub):
    import fcntl
    import pty
    import struct
    import termios

    # 1. Config precedence: explicit http without ANTHROPIC_API_KEY fails loudly (no silent fallback)
    env_no_key = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": tmp,
        "PWD": tmp,
        "CLAUDE_BIN": stub,
    }
    r_flag = subprocess.run([BIN, "--backend", "http", "-p", "hi"], cwd=tmp, env=env_no_key, capture_output=True, text=True)
    assert r_flag.returncode != 0 and "ANTHROPIC_API_KEY" in r_flag.stderr, r_flag

    env_env_http = dict(env_no_key)
    env_env_http["CLAUDE_CODE_BLOOD_BACKEND"] = "http"
    r_env = subprocess.run([BIN, "-p", "hi"], cwd=tmp, env=env_env_http, capture_output=True, text=True)
    assert r_env.returncode != 0 and "ANTHROPIC_API_KEY" in r_env.stderr, r_env

    env_bad = dict(env_no_key)
    env_bad["CLAUDE_CODE_BLOOD_BACKEND"] = "invalid_backend"
    r_bad = subprocess.run([BIN, "-p", "hi"], cwd=tmp, env=env_bad, capture_output=True, text=True)
    assert r_bad.returncode != 0 and "Invalid CLAUDE_CODE_BLOOD_BACKEND" in r_bad.stderr, r_bad

    # 2. --max-turns is explicitly rejected in CLI mode; --system-prompt (replace) and
    #    --append-system-prompt (append) are forwarded distinctly, and omitted preserves defaults.
    log = os.path.join(tmp, "stub_audit.log")
    env_cli_override = dict(env_no_key)
    env_cli_override.update({
        "ANTHROPIC_API_KEY": "sk-unused-when-cli-forced",
        "STUB_LOG": log,
        "STUB_SESSION_ID": "sess_audit_1",
    })
    r_mt = subprocess.run(
        [BIN, "--backend", "cli", "--max-turns", "7", "hello"],
        cwd=tmp,
        env=env_cli_override,
        capture_output=True,
        text=True,
    )
    assert r_mt.returncode != 0 and "--max-turns" in r_mt.stderr, r_mt

    c_rep, c_app, c_both, c_def = [
        tui_turn_args(tmp, env_cli_override, ["--backend", "cli"] + extra, "hello", log)
        for extra in (["--system-prompt", "REPLACE_SYS"], ["--append-system-prompt", "APPEND_SYS"],
                      ["--system-prompt", "REPLACE_BOTH", "--append-system-prompt", "APPEND_BOTH"], [])
    ]
    assert "--max-turns" not in c_rep and "--append-system-prompt" not in c_rep, c_rep
    assert "--system-prompt" in c_rep and c_rep[c_rep.index("--system-prompt") + 1] == "REPLACE_SYS", c_rep
    assert "--system-prompt" not in c_app, c_app
    assert "--append-system-prompt" in c_app and c_app[c_app.index("--append-system-prompt") + 1] == "APPEND_SYS", c_app
    assert "--system-prompt" in c_both and c_both[c_both.index("--system-prompt") + 1] == "REPLACE_BOTH", c_both
    assert "--append-system-prompt" in c_both and c_both[c_both.index("--append-system-prompt") + 1] == "APPEND_BOTH", c_both
    assert "--system-prompt" not in c_def and "--append-system-prompt" not in c_def, c_def

    # 2b. HTTP loopback semantics: default preserves base+CLAUDE.md, --system-prompt replaces,
    #     --append-system-prompt appends, and both combine cleanly without default base/CLAUDE.md.
    with open(os.path.join(tmp, "CLAUDE.md"), "w", encoding="utf-8") as f:
        f.write("PROJECT_MD_SENTINEL\n")

    def sys_handler(h, req_num, body):
        h.send_response(200)
        h.send_header("Content-Type", "text/event-stream")
        h.end_headers()
        h.wfile.write(sse("content_block_delta", {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "SYS_OK"}}))
        h.wfile.write(sse("message_stop", {"type": "message_stop"}))
        h.wfile.flush()

    with LoopbackAnthropicServer(sys_handler) as srv:
        env_http = base_env(tmp, stub, {
            "CLAUDE_CODE_BLOOD_BACKEND": "http",
            "ANTHROPIC_API_KEY": "sk-test-synthetic",
            "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{srv.port}",
        })
        for extra_args in [
            [],
            ["--system-prompt", "HTTP_REPLACE_ONLY"],
            ["--append-system-prompt", "HTTP_APPEND_ONLY"],
            ["--system-prompt", "HTTP_REPLACE_BOTH", "--append-system-prompt", "HTTP_APPEND_BOTH"],
        ]:
            rh = subprocess.run([BIN, "-p", "--backend", "http"] + extra_args + ["ping"], cwd=tmp, env=env_http, capture_output=True, text=True, timeout=5)
            assert rh.returncode == 0 and "SYS_OK" in rh.stdout, (extra_args, rh)

        systems = [r["body"].get("system", "") for r in srv.requests]
        assert len(systems) == 4, systems
        s_def, s_rep, s_app, s_both = systems
        assert "running inside blood-cc" in s_def and "PROJECT_MD_SENTINEL" in s_def, s_def
        assert s_rep == "HTTP_REPLACE_ONLY", f"expected exact replacement, got {s_rep!r}"
        assert "running inside blood-cc" in s_app and "PROJECT_MD_SENTINEL" in s_app and s_app.endswith("HTTP_APPEND_ONLY"), s_app
        assert s_both == "HTTP_REPLACE_BOTH\n\nHTTP_APPEND_BOTH", f"expected replace+append without default, got {s_both!r}"

    # 3. /branch without an active session does NOT pass --fork-session; with a session ID it passes both
    log2 = os.path.join(tmp, "stub_audit_tui.log")
    master, slave = pty.openpty()
    proc = None
    try:
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 32, 110, 0, 0))
        env_tui = base_env(tmp, stub, {"STUB_LOG": log2, "STUB_SESSION_ID": "sess_audit_2"})
        proc = subprocess.Popen([BIN], cwd=tmp, env=env_tui, stdin=slave, stdout=slave, stderr=slave, close_fds=True)
        os.close(slave)
        slave = -1

        def drain(duration: float) -> str:
            out = bytearray()
            end = time.monotonic() + duration
            while time.monotonic() < end:
                rem = max(0.01, end - time.monotonic())
                r, _, _ = select.select([master], [], [], min(0.05, rem))
                if r:
                    try:
                        chunk = os.read(master, 8192)
                    except OSError:
                        break
                    if not chunk:
                        break
                    out.extend(chunk)
            return out.decode("utf-8", errors="replace")

        def wait_for(needle: str, timeout: float = 2.5) -> str:
            buf = ""
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline and needle not in buf:
                buf += drain(0.2)
            return buf

        _ = drain(0.4)
        os.write(master, b"/branch no-session-yet\r")
        b_no = wait_for("No active session to fork")
        assert "No active session to fork" in b_no, f"expected honest /branch guard, got: {b_no[-400:]!r}"
        os.write(master, b"first turn no fork\r")
        _ = wait_for("world!", timeout=3.0)
        _ = drain(0.25)

        os.write(master, b"/branch with-session\r")
        b_yes = wait_for("Next turn will fork session")
        assert "Next turn will fork session" in b_yes and "sess_audit_2" in b_yes, f"expected fork confirmation, got: {b_yes[-400:]!r}"
        os.write(master, b"second turn forked\r")
        _ = wait_for("world!", timeout=3.0)
        _ = drain(0.25)

        os.write(master, b"\x03")
        time.sleep(0.4)  # first Ctrl+C arms, second exits
        os.write(master, b"\x03")
        rc = proc.wait(timeout=3.0)
        assert rc == 0, f"expected exit 0, got {rc}"

        tui_calls = [json.loads(line)["args"] for line in open(log2, encoding="utf-8")]
        assert len(tui_calls) >= 2, tui_calls
        assert "--fork-session" not in tui_calls[0] and "--max-turns" not in tui_calls[0], tui_calls[0]
        assert "--fork-session" in tui_calls[1] and "--resume" in tui_calls[1] and tui_calls[1][tui_calls[1].index("--resume") + 1] == "sess_audit_2", tui_calls[1]
    finally:
        cleanup_proc(proc)
        if slave >= 0:
            os.close(slave)
        os.close(master)


def test_permission_modes_and_backend_gating(tmp, stub):
    import fcntl
    import pty
    import struct
    import termios

    log = os.path.join(tmp, "stub_modes.log")
    env_cli = base_env(tmp, stub, {"STUB_LOG": log, "STUB_SESSION_ID": "sess_pm_1"})

    # 1. All 7 permission modes on subscription CLI backend: default omits flag; all 6 official values forward verbatim
    all_modes = ["default", "acceptEdits", "auto", "manual", "dontAsk", "plan", "bypassPermissions"]
    calls = [tui_turn_args(tmp, env_cli, ["--backend", "cli", "--permission-mode", m], f"mode {m}", log) for m in all_modes]
    for m, args in zip(all_modes, calls):
        if m == "default":
            assert "--permission-mode" not in args, f"default should omit --permission-mode: {args}"
        else:
            assert "--permission-mode" in args, f"expected --permission-mode for {m}: {args}"
            got = args[args.index("--permission-mode") + 1]
            assert got == m, f"expected --permission-mode {m}, got {got!r} in {args}"

    # 2. HTTP backend rejects auto and dontAsk explicitly (no silent downgrade), allows manual
    def ok_handler(h, req_num, body):
        h.send_response(200)
        h.send_header("Content-Type", "text/event-stream")
        h.end_headers()
        h.wfile.write(sse("content_block_delta", {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "PM_OK"}}))
        h.wfile.write(sse("message_stop", {"type": "message_stop"}))
        h.wfile.flush()

    with LoopbackAnthropicServer(ok_handler) as srv:
        env_http = base_env(tmp, stub, {
            "CLAUDE_CODE_BLOOD_BACKEND": "http",
            "ANTHROPIC_API_KEY": "sk-test-synthetic",
            "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{srv.port}",
        })
        for bad_http_mode in ["auto", "dontAsk"]:
            rb = subprocess.run(
                [BIN, "-p", "--backend", "http", "--permission-mode", bad_http_mode, "ping"],
                cwd=tmp,
                env=env_http,
                capture_output=True,
                text=True,
            )
            assert rb.returncode != 0 and bad_http_mode in rb.stderr and "subscription CLI" in rb.stderr, (bad_http_mode, rb)

        rm = subprocess.run(
            [BIN, "-p", "--backend", "http", "--permission-mode", "manual", "ping"],
            cwd=tmp,
            env=env_http,
            capture_output=True,
            text=True,
        )
        assert rm.returncode == 0 and "PM_OK" in rm.stdout, rm

    # 3. Interactive PTY: /permissions switches and displays auto/manual/dontAsk on CLI,
    #    refuses /backend http while in auto, allows /backend http in manual, and refuses /permissions dontAsk on HTTP.
    log_tui = os.path.join(tmp, "stub_modes_tui.log")
    master, slave = pty.openpty()
    proc = None
    try:
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 32, 110, 0, 0))
        env_tui = base_env(tmp, stub, {
            "STUB_LOG": log_tui,
            "ANTHROPIC_API_KEY": "sk-test-synthetic",
            "CLAUDE_CODE_BLOOD_BACKEND": "cli",
        })
        proc = subprocess.Popen([BIN, "--backend", "cli"], cwd=tmp, env=env_tui, stdin=slave, stdout=slave, stderr=slave, close_fds=True)
        os.close(slave)
        slave = -1

        def drain(duration: float) -> str:
            out = bytearray()
            end = time.monotonic() + duration
            while time.monotonic() < end:
                rem = max(0.01, end - time.monotonic())
                r, _, _ = select.select([master], [], [], min(0.05, rem))
                if r:
                    try:
                        chunk = os.read(master, 8192)
                    except OSError:
                        break
                    if not chunk:
                        break
                    out.extend(chunk)
            return out.decode("utf-8", errors="replace")

        def wait_for(needle: str, timeout: float = 2.5) -> str:
            buf = ""
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline and needle not in buf:
                buf += drain(0.2)
            return buf

        _ = drain(0.4)
        for m in ["auto", "dontAsk", "manual"]:
            os.write(master, f"/permissions {m}\r".encode("utf-8"))
            out = wait_for(f"Permission mode set to: {m}")
            assert f"Permission mode set to: {m}" in out, f"expected mode {m} confirmation, got: {out[-400:]!r}"

        os.write(master, b"/permissions auto\r")
        _ = wait_for("Permission mode set to: auto")
        os.write(master, b"/backend http\r")
        refused = wait_for("Cannot switch to HTTP backend")
        assert "Cannot switch to HTTP backend" in refused and "auto" in refused, f"expected refusal switching to http in auto mode, got: {refused[-400:]!r}"

        os.write(master, b"/permissions manual\r")
        _ = wait_for("Permission mode set to: manual")
        os.write(master, b"/backend http\r")
        switched = wait_for("Switched backend to: Direct Anthropic API")
        assert "Direct Anthropic API" in switched, f"expected switch to HTTP in manual mode, got: {switched[-400:]!r}"

        os.write(master, b"/permissions dontAsk\r")
        refused2 = wait_for("only supported on the subscription CLI backend")
        assert "dontAsk" in refused2 and "subscription CLI" in refused2, f"expected refusal setting dontAsk on HTTP, got: {refused2[-400:]!r}"

        os.write(master, b"\x03")
        time.sleep(0.4)  # first Ctrl+C arms, second exits
        os.write(master, b"\x03")
        rc = proc.wait(timeout=3.0)
        assert rc == 0, f"expected exit 0, got {rc}"
    finally:
        cleanup_proc(proc)
        if slave >= 0:
            os.close(slave)
        os.close(master)


def test_cli_startup_flags_and_validation(tmp, stub):
    import fcntl
    import pty
    import struct
    import termios

    extra_dir = os.path.join(tmp, "extra_ctx")
    os.makedirs(extra_dir, exist_ok=True)
    settings_file = os.path.join(tmp, "custom-settings.json")
    with open(settings_file, "w", encoding="utf-8") as f:
        f.write(json.dumps({"permissions": {"allow": ["Read"]}}) + "\n")

    # 1. Subscription CLI backend forwards all 6 flags verbatim in -p mode
    log = os.path.join(tmp, "stub_startup.log")
    env_cli = base_env(tmp, stub, {"STUB_LOG": log, "STUB_SESSION_ID": "sess_flags_1"})
    args = tui_turn_args(tmp, env_cli, ["--backend", "cli",
            "--model", "claude-opus-4-6",
            "--fallback-model", "claude-sonnet-4-6",
            "--allowedTools", "Read,Glob",
            "--allowed-tools", "Bash(git *)",
            "--disallowedTools", "Write",
            "--disallowed-tools", "Edit",
            "--add-dir", extra_dir,
            "--settings", settings_file,
            "--setting-sources", "project,local"], "check flags", log)
    # 2. Invalid --setting-sources and missing values rejected loudly
    for bad_args, needle in [
        (["--setting-sources", "bogus", "hi"], "setting-sources"),
        (["--setting-sources", "user,invalid", "hi"], "setting-sources"),
        (["--allowedTools"], "allowedTools"),
        (["--disallowed-tools", "   ", "hi"], "disallowed-tools"),
        (["--add-dir"], "add-dir"),
        (["--settings", "", "hi"], "settings"),
        (["--fallback-model"], "fallback-model"),
    ]:
        rb = subprocess.run([BIN, "--backend", "cli"] + bad_args, cwd=tmp, env=env_cli, input="", capture_output=True, text=True, timeout=5)
        assert rb.returncode != 0 and needle in rb.stderr, (bad_args, rb)

    # 3. Direct HTTP backend explicitly rejects all 6 CLI-only options (no silent ignore)
    env_http = base_env(tmp, stub, {
        "CLAUDE_CODE_BLOOD_BACKEND": "http",
        "ANTHROPIC_API_KEY": "sk-test-synthetic",
    })
    for cli_only_args, needle in [
        (["--allowedTools", "Read"], "allowedTools"),
        (["--disallowedTools", "Bash"], "disallowedTools"),
        (["--add-dir", extra_dir], "add-dir"),
        (["--settings", settings_file], "settings"),
        (["--setting-sources", "project"], "setting-sources"),
        (["--fallback-model", "claude-sonnet-4-6"], "fallback-model"),
    ]:
        rh = subprocess.run([BIN, "-p", "--backend", "http"] + cli_only_args + ["hi"], cwd=tmp, env=env_http, capture_output=True, text=True)
        assert rh.returncode != 0 and needle in rh.stderr and "subscription CLI" in rh.stderr, (cli_only_args, rh)

    # 4. TUI: startup --add-dir is seeded into state, blocks /backend http, and exits cleanly
    log_tui = os.path.join(tmp, "stub_startup_tui.log")
    master, slave = pty.openpty()
    proc = None
    try:
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 32, 110, 0, 0))
        env_tui = base_env(tmp, stub, {
            "STUB_LOG": log_tui,
            "ANTHROPIC_API_KEY": "sk-test-synthetic",
            "CLAUDE_CODE_BLOOD_BACKEND": "cli",
        })
        proc = subprocess.Popen(
            [BIN, "--backend", "cli", "--add-dir", extra_dir],
            cwd=tmp,
            env=env_tui,
            stdin=slave,
            stdout=slave,
            stderr=slave,
            close_fds=True,
        )
        os.close(slave)
        slave = -1

        def drain(duration: float) -> str:
            out = bytearray()
            end = time.monotonic() + duration
            while time.monotonic() < end:
                rem = max(0.01, end - time.monotonic())
                r, _, _ = select.select([master], [], [], min(0.05, rem))
                if r:
                    try:
                        chunk = os.read(master, 8192)
                    except OSError:
                        break
                    if not chunk:
                        break
                    out.extend(chunk)
            return out.decode("utf-8", errors="replace")

        def wait_for(needle: str, timeout: float = 2.5) -> str:
            buf = ""
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline and needle not in buf:
                buf += drain(0.2)
            return buf

        _ = drain(0.4)
        os.write(master, b"/backend http\r")
        refused = wait_for("Cannot switch to HTTP backend")
        assert "Cannot switch to HTTP backend" in refused, f"expected refusal switching to http with --add-dir active, got: {refused[-400:]!r}"

        os.write(master, b"\x03")
        time.sleep(0.4)  # first Ctrl+C arms, second exits
        os.write(master, b"\x03")
        rc = proc.wait(timeout=5.0)
        assert rc == 0, f"expected exit 0, got {rc}"
    finally:
        cleanup_proc(proc)
        if slave >= 0:
            os.close(slave)
        os.close(master)


def test_session_startup_flags_and_validation(tmp, stub):
    import fcntl
    import pty
    import struct
    import termios

    log = os.path.join(tmp, "stub_session_flags.log")
    env_cli = base_env(tmp, stub, {"STUB_LOG": log, "STUB_SESSION_ID": "sess_sflags_1"})
    args = tui_turn_args(tmp, env_cli, ["--backend", "cli",
            "--effort", "high",
            "--autocompact", "auto",
            "-n", "Sprint Plan",
            "--session-id", "11111111-2222-3333-4444-555555555555",
            "--no-session-persistence"], "check session flags", log)
    # Validation errors & conflict checks
    for bad_args, needle in [
        (["--effort", "extreme", "hi"], "effort"),
        (["--effort"], "effort"),
        (["--autocompact", "   ", "hi"], "autocompact"),
        (["--name"], "name"),
        (["--session-id", "   ", "hi"], "session-id"),
        (["--session-id", "abc", "--resume", "def", "hi"], "cannot be combined"),
        (["--session-id", "abc", "--continue", "hi"], "cannot be combined"),
    ]:
        rb = subprocess.run([BIN, "--backend", "cli"] + bad_args, cwd=tmp, env=env_cli, input="", capture_output=True, text=True, timeout=5)
        assert rb.returncode != 0 and needle in rb.stderr, (bad_args, rb)

    # HTTP mode explicitly rejects all 5 CLI-only flags
    env_http = base_env(tmp, stub, {
        "CLAUDE_CODE_BLOOD_BACKEND": "http",
        "ANTHROPIC_API_KEY": "sk-test-synthetic",
    })
    for cli_only_args, needle in [
        (["--effort", "high"], "effort"),
        (["--autocompact", "auto"], "autocompact"),
        (["--name", "demo"], "name"),
        (["--session-id", "11111111-2222-3333-4444-555555555555"], "session-id"),
        (["--no-session-persistence"], "no-session-persistence"),
    ]:
        rh = subprocess.run([BIN, "-p", "--backend", "http"] + cli_only_args + ["hi"], cwd=tmp, env=env_http, capture_output=True, text=True)
        assert rh.returncode != 0 and needle in rh.stderr and "subscription CLI" in rh.stderr, (cli_only_args, rh)

    # TUI: startup --effort is seeded into state and blocks /backend http
    master, slave = pty.openpty()
    proc = None
    try:
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 32, 110, 0, 0))
        env_tui = base_env(tmp, stub, {
            "ANTHROPIC_API_KEY": "sk-test-synthetic",
            "CLAUDE_CODE_BLOOD_BACKEND": "cli",
        })
        proc = subprocess.Popen(
            [BIN, "--backend", "cli", "--effort", "xhigh"],
            cwd=tmp,
            env=env_tui,
            stdin=slave,
            stdout=slave,
            stderr=slave,
            close_fds=True,
        )
        os.close(slave)
        slave = -1

        def drain(duration: float) -> str:
            out = bytearray()
            end = time.monotonic() + duration
            while time.monotonic() < end:
                rem = max(0.01, end - time.monotonic())
                r, _, _ = select.select([master], [], [], min(0.05, rem))
                if r:
                    try:
                        chunk = os.read(master, 8192)
                    except OSError:
                        break
                    if not chunk:
                        break
                    out.extend(chunk)
            return out.decode("utf-8", errors="replace")

        def wait_for(needle: str, timeout: float = 2.5) -> str:
            buf = ""
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline and needle not in buf:
                buf += drain(0.2)
            return buf

        _ = drain(0.4)
        os.write(master, b"/backend http\r")
        refused = wait_for("Cannot switch to HTTP backend")
        assert "Cannot switch to HTTP backend" in refused, f"expected refusal switching to http with --effort active, got: {refused[-400:]!r}"

        os.write(master, b"\x03")
        time.sleep(0.4)  # first Ctrl+C arms, second exits
        os.write(master, b"\x03")
        rc = proc.wait(timeout=5.0)
        assert rc == 0, f"expected exit 0, got {rc}"
    finally:
        cleanup_proc(proc)
        if slave >= 0:
            os.close(slave)
        os.close(master)


def test_extensibility_budget_flags_and_validation(tmp, stub):
    import fcntl
    import pty
    import struct
    import termios

    mcp_file = os.path.join(tmp, "mcp.json")
    with open(mcp_file, "w", encoding="utf-8") as f:
        f.write(json.dumps({"mcpServers": {}}) + "\n")
    plugin_dir = os.path.join(tmp, "my_plugin")
    os.makedirs(plugin_dir, exist_ok=True)

    log = os.path.join(tmp, "stub_ext_flags.log")
    env_cli = base_env(tmp, stub, {"STUB_LOG": log, "STUB_SESSION_ID": "sess_ext_1"})
    args = tui_turn_args(tmp, env_cli, ["--backend", "cli",
            "--mcp-config", mcp_file,
            "--mcp-config", '{"mcpServers":{}}',
            "--strict-mcp-config",
            "--agent", "reviewer",
            "--agents", '{"reviewer":{"prompt":"review"}}',
            "--plugin-dir", plugin_dir,
            "--max-budget-usd", "1.50"], "check ext flags", log)
    # Validation errors
    for bad_args, needle in [
        (["--mcp-config"], "mcp-config"),
        (["--mcp-config", "   ", "hi"], "mcp-config"),
        (["--agent"], "agent"),
        (["--agents", "", "hi"], "agents"),
        (["--plugin-dir"], "plugin-dir"),
        (["--max-budget-usd"], "max-budget-usd"),
        (["--max-budget-usd", "0", "hi"], "max-budget-usd"),
        (["--max-budget-usd", "-1.25", "hi"], "max-budget-usd"),
        (["--max-budget-usd", "abc", "hi"], "max-budget-usd"),
    ]:
        rb = subprocess.run([BIN, "--backend", "cli"] + bad_args, cwd=tmp, env=env_cli, input="", capture_output=True, text=True, timeout=5)
        assert rb.returncode != 0 and needle in rb.stderr, (bad_args, rb)

    # HTTP mode explicitly rejects all 6 CLI-only flags
    env_http = base_env(tmp, stub, {
        "CLAUDE_CODE_BLOOD_BACKEND": "http",
        "ANTHROPIC_API_KEY": "sk-test-synthetic",
    })
    for cli_only_args, needle in [
        (["--mcp-config", mcp_file], "mcp-config"),
        (["--strict-mcp-config"], "strict-mcp-config"),
        (["--agent", "reviewer"], "agent"),
        (["--agents", '{"r":{}}'], "agents"),
        (["--plugin-dir", plugin_dir], "plugin-dir"),
        (["--max-budget-usd", "2.00"], "max-budget-usd"),
    ]:
        rh = subprocess.run([BIN, "-p", "--backend", "http"] + cli_only_args + ["hi"], cwd=tmp, env=env_http, capture_output=True, text=True)
        assert rh.returncode != 0 and needle in rh.stderr and "subscription CLI" in rh.stderr, (cli_only_args, rh)

    # TUI: startup --max-budget-usd blocks /backend http
    master, slave = pty.openpty()
    proc = None
    try:
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 32, 110, 0, 0))
        env_tui = base_env(tmp, stub, {
            "ANTHROPIC_API_KEY": "sk-test-synthetic",
            "CLAUDE_CODE_BLOOD_BACKEND": "cli",
        })
        proc = subprocess.Popen(
            [BIN, "--backend", "cli", "--max-budget-usd", "3.00"],
            cwd=tmp,
            env=env_tui,
            stdin=slave,
            stdout=slave,
            stderr=slave,
            close_fds=True,
        )
        os.close(slave)
        slave = -1

        def drain(duration: float) -> str:
            out = bytearray()
            end = time.monotonic() + duration
            while time.monotonic() < end:
                rem = max(0.01, end - time.monotonic())
                r, _, _ = select.select([master], [], [], min(0.05, rem))
                if r:
                    try:
                        chunk = os.read(master, 8192)
                    except OSError:
                        break
                    if not chunk:
                        break
                    out.extend(chunk)
            return out.decode("utf-8", errors="replace")

        def wait_for(needle: str, timeout: float = 2.5) -> str:
            buf = ""
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline and needle not in buf:
                buf += drain(0.2)
            return buf

        _ = drain(0.4)
        os.write(master, b"/backend http\r")
        refused = wait_for("Cannot switch to HTTP backend")
        assert "Cannot switch to HTTP backend" in refused, f"expected refusal switching to http with --max-budget-usd active, got: {refused[-400:]!r}"

        os.write(master, b"\x03")
        time.sleep(0.4)  # first Ctrl+C arms, second exits
        os.write(master, b"\x03")
        rc = proc.wait(timeout=5.0)
        assert rc == 0, f"expected exit 0, got {rc}"
    finally:
        cleanup_proc(proc)
        if slave >= 0:
            os.close(slave)
        os.close(master)


def test_headless_execution_flags_and_validation(tmp, stub):
    log = os.path.join(tmp, "stub_headless_flags.log")
    env_cli = base_env(tmp, stub, {"STUB_LOG": log, "STUB_SESSION_ID": "sess_hl_1"})

    # 3. Validation errors
    for bad_args, needle in [
        (["--output-format", "yaml", "hi"], "output-format"),
        (["--output-format"], "output-format"),
        (["--input-format", "xml", "hi"], "input-format"),
        (["--json-schema", "   ", "hi"], "json-schema"),
    ]:
        rb = subprocess.run([BIN, "--backend", "cli"] + bad_args, cwd=tmp, env=env_cli, input="", capture_output=True, text=True, timeout=5)
        assert rb.returncode != 0 and needle in rb.stderr, (bad_args, rb)

    # 4. HTTP mode explicitly rejects all 9 CLI-only flags
    env_http = base_env(tmp, stub, {
        "CLAUDE_CODE_BLOOD_BACKEND": "http",
        "ANTHROPIC_API_KEY": "sk-test-synthetic",
    })
    for cli_only_args, needle in [
        (["--output-format", "json"], "output-format"),
        (["--input-format", "stream-json"], "input-format"),
        (["--json-schema", '{"type":"object"}'], "json-schema"),
        (["--verbose"], "verbose"),
        (["--bare"], "bare"),
        (["--restricted"], "restricted"),
        (["--safe-mode"], "safe-mode"),
        (["--disable-slash-commands"], "disable-slash-commands"),
        (["--brief"], "brief"),
    ]:
        rh = subprocess.run([BIN, "-p", "--backend", "http"] + cli_only_args + ["hi"], cwd=tmp, env=env_http, capture_output=True, text=True)
        assert rh.returncode != 0 and needle in rh.stderr and "subscription CLI" in rh.stderr, (cli_only_args, rh)


def test_workflow_handoff_flags_and_validation(tmp, stub):
    log = os.path.join(tmp, "stub_wf_flags.log")
    env_cli = base_env(tmp, stub, {"STUB_LOG": log, "STUB_SESSION_ID": "sess_wf_1"})

    a1 = tui_turn_args(tmp, env_cli, ["--backend", "cli", "-w", "feat-x", "--tmux=classic", "--from-pr", "123", "--chrome"], "check workflow flags", log)
    a2 = tui_turn_args(tmp, env_cli, ["--backend", "cli", "--worktree", "--tmux", "--from-pr", "--no-chrome"], "check bare optional flags", log)

    assert a1[a1.index("--worktree") + 1] == "feat-x", a1
    assert "--tmux=classic" in a1, a1
    assert a1[a1.index("--from-pr") + 1] == "123", a1
    assert "--chrome" in a1 and "--no-chrome" not in a1, a1

    assert "--worktree" in a2, a2
    assert "--tmux" in a2, a2
    assert "--from-pr" in a2, a2
    assert "--no-chrome" in a2 and "--chrome" not in a2, a2

    # Conflict checks
    for bad_args, needle in [
        (["--tmux", "hi"], "requires --worktree"),
        (["--chrome", "--no-chrome", "hi"], "cannot be combined"),
    ]:
        rb = subprocess.run([BIN, "--backend", "cli"] + bad_args, cwd=tmp, env=env_cli, input="", capture_output=True, text=True, timeout=5)
        assert rb.returncode != 0 and needle in rb.stderr, (bad_args, rb)

    # HTTP mode explicitly rejects all CLI-only workflow flags
    env_http = base_env(tmp, stub, {
        "CLAUDE_CODE_BLOOD_BACKEND": "http",
        "ANTHROPIC_API_KEY": "sk-test-synthetic",
    })
    for cli_only_args, needle in [
        (["--worktree"], "worktree"),
        (["--tmux"], "tmux"),
        (["--from-pr", "12"], "from-pr"),
        (["--chrome"], "chrome"),
        (["--no-chrome"], "chrome"),
    ]:
        rh = subprocess.run([BIN, "-p", "--backend", "http"] + cli_only_args + ["hi"], cwd=tmp, env=env_http, capture_output=True, text=True)
        assert rh.returncode != 0 and needle in rh.stderr and "subscription CLI" in rh.stderr, (cli_only_args, rh)


def main():
    tests = [
        test_cli_flags_and_errors,
        test_stub_print_mode_partial_streaming,
        test_cli_print_and_subcommands_pass_through_exactly,
        test_stub_subprocess_errors,
        test_stub_cancellation_sigint,
        test_http_sse_partial_streaming_and_auth_error,
        test_http_tool_round_trip_read,
        test_http_permission_denial_in_print_mode,
        test_tui_pty_render_and_exit,
        test_tui_pty_handoff_and_semantic_compact,
        test_tui_pty_extended_workflows,
        test_tui_pty_closing_parity_batch,
        test_tui_pty_http_permission_approval,
        test_tui_pty_settings_context_batch,
        test_tui_pty_session_sideq_batch,
        test_tui_pty_audit_parity,
        test_permission_modes_and_backend_gating,
        test_cli_startup_flags_and_validation,
        test_session_startup_flags_and_validation,
        test_extensibility_budget_flags_and_validation,
        test_headless_execution_flags_and_validation,
        test_workflow_handoff_flags_and_validation,
    ]
    failed = 0
    for t in tests:
        tmp = tempfile.mkdtemp(prefix="blood_cc_e2e_")
        try:
            stub = write_stub_claude(tmp)
            t(tmp, stub)
            print(f"PASS  {t.__name__}")
        except Exception as e:
            failed += 1
            print(f"FAIL  {t.__name__}: {e}")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    print(f"\nE2E summary: {len(tests) - failed}/{len(tests)} passed, {failed} failed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
