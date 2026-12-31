#!/usr/bin/env python3
"""Check that /thinking changes the next Codex turn rather than display visibility."""

import json
import os
from pathlib import Path
import stat
import tempfile
import time

from codex_pty_acceptance import STUB_CODE
from pty_cleanup import ManagedPty, read_until, wait_for_exit


def main():
    binary = os.environ.get(
        "BLOOD_PI_TEST_BIN", str(Path(__file__).resolve().parent.parent / "blood-pi")
    )
    with tempfile.TemporaryDirectory(prefix="blood-pi-thinking-") as tmp:
        root = Path(tmp)
        stub = root / "codex"
        stub.write_text(STUB_CODE)
        stub.chmod(stub.stat().st_mode | stat.S_IEXEC)
        log = root / "wire.jsonl"
        env = {**os.environ, "TERM": "xterm-256color",
               "CODEX_STUB_LOG": str(log), "PI_CODING_AGENT_DIR": str(root / "agent")}
        with ManagedPty([binary, "--no-session", "--provider", "codex",
                         "--codex-bin", str(stub)],
                        cwd=tmp, env=env, rows=28, cols=100) as session:
            read_until(session.master_fd,
                       lambda b: b"codex/" in b or b"Ready." in b, timeout=8)
            session.send(b"/thinking\r")
            picker = read_until(session.master_fd, lambda b: b"reasoning effort" in b, timeout=8)
            assert b"reasoning effort" in picker
            session.send(b"\x1b")
            time.sleep(0.15)
            session.send(b"/thinking\r")
            picker = read_until(session.master_fd, lambda b: b"reasoning effort" in b, timeout=8)
            assert b"reasoning effort" in picker
            session.send(b"\x1b[B\x1b[B\r")
            note = read_until(session.master_fd,
                              lambda b: b"Reasoning effort set to high" in b,
                              timeout=8)
            assert b"Reasoning effort set to high" in note
            session.send(b"/thinking low\r")
            assert b"Reasoning effort set to low" in read_until(
                session.master_fd, lambda b: b"Reasoning effort set to low" in b, timeout=8)
            session.send(b"/thinking high\r")
            assert b"Reasoning effort set to high" in read_until(
                session.master_fd, lambda b: b"Reasoning effort set to high" in b, timeout=8)
            session.send(b"hello\r")
            deadline = time.monotonic() + 12
            turns = []
            while time.monotonic() < deadline and not turns:
                read_until(session.master_fd, lambda b: False, timeout=0.2)
                if log.exists():
                    entries = [json.loads(line).get("in", {})
                               for line in log.read_text().splitlines() if line.strip()]
                    turns = [row for row in entries if row.get("method") == "turn/start"]
            assert turns and turns[0].get("params", {}).get("effort") == "high", turns
            session.send(b"\x15/quit\r")
            read_until(session.master_fd, lambda b: b"\x1b[?1049l" in b, timeout=5)
            assert wait_for_exit(session.proc, timeout=5) == 0
    print("PASS: /thinking picker selects high for the next Codex turn")


if __name__ == "__main__":
    main()
