#!/usr/bin/env python3
"""End-to-end checks against the installed official `codex`, with no OpenAI usage.

Real `codex exec` / `codex app-server` talk to a fake Responses API on localhost,
under a temporary HOME and CODEX_HOME. The user's account and config are untouched.
Skips when `codex` is not installed. BLOOD_CODEX_TEST_CODEX overrides its path.
"""

import itertools
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from tui_pty_test import PtySession

ROOT = Path(__file__).resolve().parent.parent
BIN = os.environ.get("BLOOD_CODEX_TEST_BIN", str(ROOT / "blood-codex"))
CODEX = os.environ.get("BLOOD_CODEX_TEST_CODEX") or shutil.which("codex")

REQUESTS = []
COUNTER = itertools.count(1)
OUTSIDE = ""  # file the fake model tries to create outside the workspace


class FakeResponses(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))) or b"{}")
        REQUESTS.append(req)
        number = next(COUNTER)
        items = req.get("input", [])
        users = [c.get("text", "") for m in items if m.get("role") == "user"
                 for c in m.get("content", [])]
        last = users[-1] if users else ""
        ran_tool = any(m.get("type") == "function_call_output" for m in items[-2:])
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.end_headers()

        def event(kind, **fields):
            data = json.dumps(dict(type=kind, **fields))
            self.wfile.write(f"event: {kind}\ndata: {data}\n\n".encode())
            self.wfile.flush()

        def message(text):
            return {"type": "message", "role": "assistant", "id": f"msg_{number}",
                    "content": [{"type": "output_text", "text": text}]}

        def completed():
            event("response.completed", response={"id": rid, "usage": {
                "input_tokens": 7, "input_tokens_details": None, "output_tokens": 3,
                "output_tokens_details": None, "total_tokens": 10}})

        rid = f"resp_{number}"
        event("response.created", response={"id": rid})
        schema = (req.get("text") or {}).get("format", {})
        if schema.get("type") == "json_schema" and "outcome" in json.dumps(schema):
            # The auto-reviewer asking whether to allow an action: deny it.
            event("response.output_item.done", item=message(json.dumps({
                "outcome": "deny", "risk_level": "high", "user_authorization": "low",
                "rationale": "fake reviewer says no"})))
        elif "FAIL" in last:
            event("response.failed", response={"id": rid, "error": {
                "code": "invalid_prompt", "message": "fake failure"}})
            return
        elif "RUNCMD" in last and not ran_tool:
            event("response.output_item.done", item={
                "type": "function_call", "name": "exec_command", "call_id": f"c{number}",
                "arguments": json.dumps({"cmd": f"touch {OUTSIDE}",
                                         "sandbox_permissions": "require_escalated",
                                         "justification": "need write"})})
        else:
            event("response.output_item.added", item=dict(message(""), content=[]))
            try:
                event("response.output_text.delta", delta="FAKE_REPLY",
                      item_id=f"msg_{number}", output_index=0, content_index=0)
                if "SLOW" in last:
                    for _ in range(100):
                        time.sleep(0.1)
                        event("response.output_text.delta", delta=".",
                              item_id=f"msg_{number}", output_index=0, content_index=0)
            except OSError:
                return
            event("response.output_item.done", item=message("FAKE_REPLY"))
        completed()


def last_user_text():
    items = REQUESTS[-1]["input"]
    return [c["text"] for m in items if m.get("role") == "user" for c in m["content"]][-1]


def main():
    global OUTSIDE
    if not CODEX:
        print("SKIP: official codex CLI not found")
        return
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeResponses)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory(prefix="blood-codex-real-") as tmp:
        root = Path(tmp).resolve()
        work, home, codex_home = root / "work", root / "home", root / "codex-home"
        for directory in (work, home, codex_home):
            directory.mkdir()
        outside_git = root / "plain"
        outside_git.mkdir()
        subprocess.run(["git", "init", "-q", str(work)], check=True, stdin=subprocess.DEVNULL)
        OUTSIDE = str(root / "outside.txt")
        config = (
            'model = "fake-model"\nmodel_provider = "fake"\n'
            '[model_providers.fake]\nname = "fake"\nwire_api = "responses"\n'
            f'base_url = "http://127.0.0.1:{server.server_address[1]}/v1"\n'
            "request_max_retries = 0\nstream_max_retries = 0\n"
            # Keep Codex from cloning its curated plugin catalog from the network.
            "[features]\nplugins = false\n"
        )
        (codex_home / "config.toml").write_text(config)
        env = {k: v for k, v in os.environ.items()
               if k not in ("OPENAI_API_KEY", "CODEX_API_KEY", "BLOOD_CODEX_BIN")}
        env.update(HOME=str(home), CODEX_HOME=str(codex_home), TERM="xterm-256color")

        def run(*args, stdin=None):
            feed = {"input": stdin} if stdin is not None else {"stdin": subprocess.DEVNULL}
            return subprocess.run([BIN, "--codex-bin", CODEX, *args], cwd=work, env=env,
                                  capture_output=True, text=True, timeout=60, **feed)

        def thread_of(result):
            return next(line.split()[1] for line in result.stderr.splitlines()
                        if line.startswith("[thread]"))

        first = run("--prompt", "hello", stdin="piped-data\n")
        assert first.returncode == 0, first.stderr  # model warnings are not failures
        assert first.stdout == "FAKE_REPLY\n", first.stdout
        assert last_user_text() == "hello\n\n<stdin>\npiped-data\n</stdin>", last_user_text()
        print("PASS exec: piped stdin + prompt, warnings stay non-fatal")

        again = run("--resume-last", "--prompt", "again")
        assert again.returncode == 0 and thread_of(again) == thread_of(first), again.stderr
        only = run("--mode", "exec", stdin="stdin only\n")
        assert only.returncode == 0 and last_user_text().strip() == "stdin only", only.stderr
        refused = run("-C", str(outside_git), "--prompt", "x")
        assert refused.returncode != 0 and "trusted directory" in refused.stderr, refused.stderr
        allowed = run("-C", str(outside_git), "--skip-git-repo-check", "--prompt", "x")
        assert allowed.returncode == 0, allowed.stderr
        print("PASS exec: --resume-last, stdin-only prompt, --skip-git-repo-check")

        # Flags shared with `codex` must reach the model request.
        (codex_home / "work.config.toml").write_text('model = "profile-model"\n')
        (root / "extra").mkdir()
        pixel = work / "dot.png"
        pixel.write_bytes(bytes.fromhex(
            "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
            "1f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082"))
        for mode in ("exec", "app-server"):
            for flags, model in ((["-p", "work"], "profile-model"),
                                 (["-p", "work", "-c", "model=typed-model"], "typed-model")):
                done = run("--mode", mode, *flags, "--search", "--add-dir", str(root / "extra"),
                           "-i", "dot.png", "--prompt", "flags")
                assert done.returncode == 0, done.stderr
                sent = json.dumps(REQUESTS[-1])
                assert REQUESTS[-1]["model"] == model, (mode, REQUESTS[-1]["model"])
                assert "web_search" in sent, (mode, "no web search tool")
                assert str(root / "extra") in sent, (mode, "extra writable folder missing")
                assert "dot.png" in sent, (mode, "image missing")
        before = len(REQUESTS)
        session = PtySession([BIN, "--codex-bin", CODEX, "-c", "model=typed-model", "asked-up-front"], cwd=str(work), env=env)
        try:
            session.wait_for("FAKE_REPLY", timeout=30)
            assert len(REQUESTS) == before + 1 and last_user_text() == "asked-up-front", last_user_text()
            assert REQUESTS[-1]["model"] == "typed-model", REQUESTS[-1]["model"]
        finally:
            session.close()
        # Keys and prefixes behave as in the official screen.
        (work / "note.txt").write_text("hello-from-note\n")
        session = PtySession([BIN, "--codex-bin", CODEX], cwd=str(work), env=env)
        try:
            session.wait_for("Send a prompt", timeout=30)
            session.wait_for("Thread:", timeout=30)
            sent = len(REQUESTS)
            session.send("!cat note.txt"); session.pump(0.5); session.send("\r")
            session.wait_for("hello-from-note", timeout=30)
            deadline = time.time() + 30
            while "working..." in session.screen_text() and time.time() < deadline:
                session.pump(0.2)
            assert "working..." not in session.screen_text(), "the shell command never finished"
            session.send("see @not")
            session.wait_for("FILES", timeout=30)
            session.send("\t"); session.pump(0.5)
            session.wait_for("see note.txt", timeout=10)
            assert len(REQUESTS) == sent, "nothing above should reach the model"
            session.send("\x03"); session.pump(1.0)
            assert session.proc.poll() is None, "Ctrl+C with a draft must not quit"
            session.send("\x1b[Z")
            session.wait_for("[PLAN]", timeout=10)
            session.send("first\\"); session.pump(0.5); session.send("\r"); session.pump(0.5)
            session.send("second"); session.pump(0.5); session.send("\r")
            session.wait_for("FAKE_REPLY", timeout=30)
            assert last_user_text() == "first\nsecond", repr(last_user_text())
        finally:
            session.close()
        print("PASS tui: !command, @file, Ctrl+C, Shift+Tab and backslash newline")
        missing = run("-p", "nope", "--mode", "app-server", "--prompt", "x")
        assert missing.returncode != 0 and "profile not found" in missing.stderr, missing.stderr
        status = run("login", "status")
        assert "Not logged in" in status.stdout + status.stderr, (status.stdout, status.stderr)
        assert "goals" in run("features", "list").stdout
        print("PASS flags: -p, -c, --search, --add-dir, -i reach the model in exec and app-server")

        for mode in ("exec", "app-server"):
            failed = run("--mode", mode, "--prompt", "FAIL")
            assert failed.returncode != 0 and "fake failure" in failed.stderr, failed.stderr
        piped = run("--mode", "app-server", "--prompt", "hi", stdin="more\n")
        assert piped.returncode == 0, piped.stderr
        assert last_user_text() == "hi\n\n<stdin>\nmore\n</stdin>", last_user_text()
        assert "[usage] in=7 out=3" in piped.stderr, piped.stderr
        assert "userMessage" not in piped.stderr, piped.stderr
        cancelled = run("--mode", "app-server", "--cancel-after-delta", "--prompt", "SLOW")
        assert cancelled.returncode == 0 and "[cancelled]" in cancelled.stderr, cancelled.stderr
        print("PASS app-server: errors, piped stdin, token usage, interrupt")

        for args in (["--prompt", "x", "-C", "/nonexistent"], ["--mode", "bogus"],
                     ["--sandbox", "bogus", "--prompt", "x"], ["--mode", "app-server", "--prompt", "x",
                     "--resume-id", "nope"], []):
            bad = run(*args)
            assert bad.returncode != 0 and bad.stderr.strip(), (args, bad.returncode)
        missing = subprocess.run([BIN, "--codex-bin", "/nonexistent", "--prompt", "x"], cwd=work,
                                 env=env, stdin=subprocess.DEVNULL, capture_output=True,
                                 text=True, timeout=20)
        assert missing.returncode != 0 and "/nonexistent" in missing.stderr, missing.stderr
        print("PASS errors exit non-zero with a message")

        (codex_home / "config.toml").write_text('approvals_reviewer = "auto_review"\n' + config)
        session = PtySession([BIN, "--codex-bin", CODEX, "-C", str(work)], env, work)

        def command(text, expect):
            start = len(session.raw_text())
            session.send(text)
            session.pump(0.3)
            session.send("\r")
            session.wait_for_since(expect, start, timeout=20)
            time.sleep(0.4)

        try:
            session.wait_for("LIVE]", timeout=30)
            session.wait_for("Connected via official", timeout=30)
            command("RUNCMD", "Type /approve to allow one retry")
            command("/approve", "Approved one retry")
            command("/review", "exitedReviewMode")
            command("/shell echo shell-marker", "[ok]")
            command("/queue add queued", "FAKE_REPLY")
            session.send("SLOW")
            session.pump(0.3)
            session.send("\r")
            session.wait_for("FAKE_REPLY..", timeout=20)
            session.send("\x1b")
            session.wait_for("Turn interrupted", timeout=10)
            assert session.proc.poll() is None, "Esc must interrupt, not quit"
            command("still-here", "FAKE_REPLY")
        finally:
            session.close()
        assert session.proc.returncode == 0, session.proc.returncode
        assert not Path(OUTSIDE).exists()
        print("PASS tui: /approve, server-run turns render, Esc interrupts")
    server.shutdown()
    print("ALL REAL-CODEX CHECKS PASSED")


if __name__ == "__main__":
    sys.exit(main())
