#!/usr/bin/env python3
"""Check that /init sends a safe repository-guide request to the active backend."""
import os
from pathlib import Path
import stat
import tempfile
import time

from tui_pty_test import PtySession, STUB_SCRIPT, read_log

# Never read the developer's real Codex config: results must not depend on it.
_CODEX_HOME = tempfile.TemporaryDirectory(prefix="blood_codex_home_")
os.environ["CODEX_HOME"] = _CODEX_HOME.name


def main():
    binary = os.environ.get("BLOOD_CODEX_TEST_BIN", str(Path(__file__).resolve().parent.parent / "blood-codex"))
    with tempfile.TemporaryDirectory(prefix="blood-codex-init-") as tmp:
        root = Path(tmp)
        guide = root / "AGENTS.md"
        guide.write_text("Existing guide must survive.\n")
        stub = root / "codex"
        stub.write_text(STUB_SCRIPT)
        stub.chmod(stub.stat().st_mode | stat.S_IEXEC)
        ctrl = root / "ctrl"
        ctrl.mkdir()
        log = root / "log"
        env = {**os.environ, "TERM": "xterm-256color", "STUB_LOG": str(log), "STUB_CTRL": str(ctrl)}
        session = PtySession([binary, "--codex-bin", str(stub), "-C", str(root)], env, root)
        try:
            session.wait_for("ChatGPT (pro)")
            session.send_line("/init")
            deadline = time.monotonic() + 10
            turns = []
            while time.monotonic() < deadline:
                turns = [r["recv"] for r in read_log(log) if r.get("recv", {}).get("method") == "turn/start"]
                if turns:
                    break
                session.pump(0.05)
            assert turns, "No turn/start for /init"
            prompt = turns[-1]["params"]["input"][0]["text"]
            assert "AGENTS.md" in prompt and "do not modify or overwrite" in prompt, prompt
            assert guide.read_text() == "Existing guide must survive.\n"
        finally:
            session.close()
    print("PASS: /init requests a repository guide and preserves existing instructions")


if __name__ == "__main__":
    main()
