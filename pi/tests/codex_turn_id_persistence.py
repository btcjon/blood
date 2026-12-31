#!/usr/bin/env python3
"""Check saved user turns retain Codex IDs and older sessions still load."""
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import time

from codex_pty_acceptance import STUB_CODE
from pty_cleanup import ManagedPty, read_until, wait_for_exit


def read_rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def messages(path):
    return [row["message"] for row in read_rows(path) if row.get("type") == "message"]


def main():
    binary = str(Path(__file__).resolve().parent.parent / "blood-pi")
    with tempfile.TemporaryDirectory(prefix="blood-pi-turn-ids-") as tmp:
        root = Path(tmp)
        stub = root / "codex"
        stub.write_text(STUB_CODE)
        stub.chmod(stub.stat().st_mode | stat.S_IEXEC)
        env = {**os.environ, "CODEX_STUB_LOG": str(root / "wire"),
               "PI_CODING_AGENT_DIR": str(root / "agent")}
        args = [binary, "--print", "--provider", "codex", "--codex-bin", str(stub),
                "--session-dir", str(root), "--session-id", "turn-test"]
        first = subprocess.run(args + ["first"], cwd=root, env=env, capture_output=True, text=True, timeout=15)
        assert first.returncode == 0, first.stderr
        (path,) = root.glob("*_turn-test.jsonl")
        users = [m for m in messages(path) if m.get("content") == "first"]
        assert users and users[0].get("codexTurnId") == "turn_1", users
        rows = read_rows(path)
        for row in rows:
            row.get("message", {}).pop("codexTurnId", None)
        path.write_text("".join(json.dumps(row) + "\n" for row in rows))
        second = subprocess.run(args + ["second"], cwd=root, env=env, capture_output=True, text=True, timeout=15)
        assert second.returncode == 0, second.stderr
        after = messages(path)
        assert any(m.get("content") == "first" for m in after), "older message lost"
        assert any(m.get("content") == "second" and m.get("codexTurnId") == "turn_1" for m in after), after
        tty_args = [binary, "--provider", "codex", "--codex-bin", str(stub),
                    "--session-dir", str(root), "--session-id", "tty-turn"]
        with ManagedPty(tty_args, cwd=tmp, env={**env, "TERM": "xterm-256color"}, rows=28, cols=100) as session:
            read_until(session.master_fd, lambda b: b"Ready." in b, timeout=8)
            session.send(b"interactive\r")
            result = read_until(session.master_fd, lambda b: b"OMEGA_THREAD" in b, timeout=12)
            assert b"OMEGA_THREAD" in result
            time.sleep(0.8)
            session.send(b"\x15/quit\r")
            read_until(session.master_fd, lambda b: b"\x1b[?1049l" in b, timeout=8)
            assert wait_for_exit(session.proc, timeout=8) == 0
        tty_rows = messages(next(root.glob("*_tty-turn.jsonl")))
        assert any(m.get("content") == "interactive" and m.get("codexTurnId") == "turn_1" for m in tty_rows), tty_rows
    print("PASS: Codex turn IDs persist and older messages still load")


if __name__ == "__main__":
    main()
