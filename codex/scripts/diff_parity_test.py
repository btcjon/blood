#!/usr/bin/env python3
"""Exercise /diff against staged, unstaged and untracked changes in a temporary repo."""

import os
from pathlib import Path
import stat
import subprocess
import tempfile

from tui_pty_test import PtySession, STUB_SCRIPT

# Never read the developer's real Codex config: results must not depend on it.
_CODEX_HOME = tempfile.TemporaryDirectory(prefix="blood_codex_home_")
os.environ["CODEX_HOME"] = _CODEX_HOME.name


def main():
    binary = os.environ.get(
        "BLOOD_CODEX_TEST_BIN",
        str(Path(__file__).resolve().parent.parent / "blood-codex"),
    )
    with tempfile.TemporaryDirectory(prefix="blood-codex-diff-") as tmp:
        root = Path(tmp)
        repo = root / "repo"
        repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        (repo / "tracked.txt").write_text("before\n")
        subprocess.run(["git", "add", "tracked.txt"], cwd=repo, check=True)
        subprocess.run(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
             "commit", "-qm", "base"],
            cwd=repo, check=True,
        )
        (repo / "tracked.txt").write_text("CHANGED_473\n")
        (repo / "staged.txt").write_text("STAGED_692\n")
        subprocess.run(["git", "add", "staged.txt"], cwd=repo, check=True)
        (repo / "untracked file.txt").write_text("UNTRACKED_851\n")

        stub = root / "stub"
        stub.write_text(STUB_SCRIPT)
        stub.chmod(stub.stat().st_mode | stat.S_IEXEC)
        ctrl = root / "ctrl"
        ctrl.mkdir()
        env = {**os.environ, "TERM": "xterm-256color",
               "STUB_LOG": str(root / "log"), "STUB_CTRL": str(ctrl)}
        session = PtySession([binary, "--codex-bin", str(stub), "-C", str(repo)],
                             env, repo)
        try:
            session.wait_for("LIVE]")
            session.send_line("/diff")
            session.wait_for("UNTRACKED_851", timeout=15)
            assert "CHANGED_473" in session.screen_text(), "unstaged diff missing"
            session.send("\x1b[5~")  # Page Up reveals the earlier staged diff.
            session.wait_for("STAGED_692", timeout=5)
        finally:
            session.close()
        non_repo = PtySession([binary, "--codex-bin", str(stub), "-C", str(root)],
                              env, root)
        try:
            non_repo.wait_for("LIVE]")
            non_repo.send_line("/diff")
            non_repo.wait_for("Not a git repository.", timeout=15)
        finally:
            non_repo.close()
        print("PASS: /diff shows staged, unstaged, and untracked changes; handles non-repositories")


if __name__ == "__main__":
    main()
