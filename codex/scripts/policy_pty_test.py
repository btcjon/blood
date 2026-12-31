#!/usr/bin/env python3
"""
Durable PTY regression suite for blood-codex approval/sandbox policy display,
narrow-width header visibility, terminal resize, policy synchronization across
new/resumed/next turns, explicit --auto-approve vs approval_policy="never",
and Esc cancellation of modal approval/permissions requests.
"""
import fcntl
import json
import os
import pty
import re
import select
import signal
import struct
import subprocess
import sys
import tempfile
import termios
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / "blood-codex"
CSI_RE = re.compile(r"\x1b\[([0-9;?]*)([ -/]*[@-~])")
OSC_RE = re.compile(r"\x1b\][^\x07]*\x07")


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("█", " "))


class MiniScreen:
    """Minimal ANSI screen grid for asserting exact rendered header rows."""

    def __init__(self, cols: int, rows: int) -> None:
        self.cols = cols
        self.rows = rows
        self.grid = [[" "] * cols for _ in range(rows)]
        self.r = 0
        self.c = 0

    def resize(self, cols: int, rows: int) -> None:
        self.cols = cols
        self.rows = rows
        self.grid = [[" "] * cols for _ in range(rows)]
        self.r = 0
        self.c = 0

    def feed(self, s: str) -> None:
        s = OSC_RE.sub("", s)
        i = 0
        n = len(s)
        while i < n:
            ch = s[i]
            if ch == "\x1b":
                if i + 1 < n and s[i + 1] == "[":
                    m = CSI_RE.match(s, i)
                    if m:
                        params, final = m.group(1), m.group(2)
                        i = m.end()
                        if final in ("H", "f"):
                            parts = params.split(";") if params else []
                            self.r = max(0, min(self.rows - 1, (int(parts[0]) - 1) if parts and parts[0].isdigit() else 0))
                            self.c = max(0, min(self.cols - 1, (int(parts[1]) - 1) if len(parts) > 1 and parts[1].isdigit() else 0))
                        elif final == "G":
                            self.c = max(0, min(self.cols - 1, (int(params) - 1) if params.isdigit() else 0))
                        elif final == "d":
                            self.r = max(0, min(self.rows - 1, (int(params) - 1) if params.isdigit() else 0))
                        elif final == "K":
                            mode = int(params) if params.isdigit() else 0
                            if mode == 0:
                                for x in range(self.c, self.cols):
                                    self.grid[self.r][x] = " "
                            elif mode == 2:
                                self.grid[self.r] = [" "] * self.cols
                        elif final == "J" and (int(params) if params.isdigit() else 0) == 2:
                            self.grid = [[" "] * self.cols for _ in range(self.rows)]
                        elif final == "C":
                            self.c = min(self.cols - 1, self.c + (int(params) if params.isdigit() else 1))
                        elif final == "D":
                            self.c = max(0, self.c - (int(params) if params.isdigit() else 1))
                        elif final == "A":
                            self.r = max(0, self.r - (int(params) if params.isdigit() else 1))
                        elif final == "B":
                            self.r = min(self.rows - 1, self.r + (int(params) if params.isdigit() else 1))
                        continue
                i += 1
            elif ch == "\r":
                self.c = 0
                i += 1
            elif ch == "\n":
                self.r = min(self.rows - 1, self.r + 1)
                i += 1
            elif ch == "\b":
                self.c = max(0, self.c - 1)
                i += 1
            elif ord(ch) >= 32:
                if 0 <= self.r < self.rows and 0 <= self.c < self.cols:
                    self.grid[self.r][self.c] = ch
                    self.c += 1
                i += 1
            else:
                i += 1

    def top_row(self) -> str:
        return "".join(self.grid[0]).rstrip()

    def full_text(self) -> str:
        return "\n".join("".join(row).rstrip() for row in self.grid)


STUB_SCRIPT = r'''#!/usr/bin/env python3
import json
import os
import sys
from pathlib import Path

LOG = Path(os.environ["STUB_LOG"])


def emit(obj):
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def log(obj):
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj) + "\n")


def main():
    if sys.argv[1:2] != ["app-server"]:
        sys.exit(2)
    tid = "thr_pol_1"
    turn_seq = 0
    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        msg = json.loads(raw)
        log({"recv": msg})
        m = msg.get("method")
        mid = msg.get("id")
        p = msg.get("params") or {}
        if m == "initialize":
            emit({"id": mid, "result": {"userAgent": "stub-codex/0.180"}})
        elif m == "initialized":
            pass
        elif m == "account/read":
            emit({"id": mid, "result": {"account": {"type": "chatgpt", "planType": "pro"}, "requiresOpenaiAuth": True}})
        elif m == "thread/start":
            emit({"id": mid, "result": {"thread": {"id": tid}}})
        elif m == "thread/resume":
            tid = p.get("threadId", tid)
            emit({"id": mid, "result": {"thread": {"id": tid}}})
        elif m == "config/value/write":
            emit({"id": mid, "result": {}})
        elif m == "turn/start":
            turn_seq += 1
            turn_id = f"turn_{turn_seq}"
            emit({"id": mid, "result": {"turn": {"id": turn_id}}})
            prompt_text = "".join(it.get("text", "") for it in p.get("input", []) if it.get("type") == "text")
            if "TRIGGER_CMD" in prompt_text:
                emit({
                    "id": 900 + turn_seq,
                    "method": "item/commandExecution/requestApproval",
                    "params": {"command": "echo hi", "cwd": p.get("cwd", "/tmp"), "reason": "unexpected cmd"},
                })
                ans_line = sys.stdin.readline()
                if ans_line:
                    log({"approval_resp": json.loads(ans_line)})
                emit({"method": "turn/completed", "params": {"threadId": tid, "turn": {"id": turn_id, "status": "completed"}}})
            elif "TRIGGER_PERM" in prompt_text:
                emit({
                    "id": 950 + turn_seq,
                    "method": "item/permissions/requestApproval",
                    "params": {"reason": "unexpected perm", "permissions": {"network": {"enabled": True}}},
                })
                ans_line = sys.stdin.readline()
                if ans_line:
                    log({"perm_resp": json.loads(ans_line)})
                emit({"method": "turn/completed", "params": {"threadId": tid, "turn": {"id": turn_id, "status": "completed"}}})
            else:
                emit({"method": "turn/completed", "params": {"threadId": tid, "turn": {"id": turn_id, "status": "completed"}}})
        elif m == "turn/interrupt":
            emit({"id": mid, "result": {}})
        elif mid is not None:
            emit({"id": mid, "result": {}})


if __name__ == "__main__":
    main()
'''


class PtyHarness:
    def __init__(self, argv, env, cwd: Path, cols: int = 80, rows: int = 24) -> None:
        self.scr = MiniScreen(cols, rows)
        self.raw = bytearray()
        self.master, slave = pty.openpty()
        fcntl.ioctl(self.master, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        self.proc = subprocess.Popen(
            argv,
            stdin=slave,
            stdout=slave,
            stderr=slave,
            env=env,
            cwd=str(cwd),
            preexec_fn=os.setsid,
        )
        os.close(slave)

    def set_size(self, cols: int, rows: int) -> None:
        self.scr.resize(cols, rows)
        fcntl.ioctl(self.master, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        if self.proc.poll() is None:
            try:
                os.killpg(os.getpgid(self.proc.pid), signal.SIGWINCH)
            except ProcessLookupError:
                pass

    def pump(self, secs: float = 0.15) -> None:
        deadline = time.time() + secs
        while time.time() < deadline:
            r, _, _ = select.select([self.master], [], [], 0.05)
            if r:
                try:
                    data = os.read(self.master, 65536)
                    if data:
                        self.raw.extend(data)
                        self.scr.feed(data.decode("utf-8", errors="replace"))
                except OSError:
                    break

    def wait_screen(self, needle: str, timeout: float = 8.0, top_only: bool = False) -> str:
        deadline = time.time() + timeout
        while time.time() < deadline:
            self.pump(0.1)
            hay = self.scr.top_row() if top_only else norm(self.scr.full_text())
            if needle in hay:
                return hay
        raise AssertionError(
            f"Timed out waiting for {needle!r} (top_only={top_only}). "
            f"Top={self.scr.top_row()!r}\nFull:\n{self.scr.full_text()[-600:]}"
        )

    def wait_raw(self, needle: str, start: int = 0, timeout: float = 8.0) -> None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            self.pump(0.08)
            if needle in self.raw[start:].decode("utf-8", errors="replace"):
                return
        raise AssertionError(f"Timed out waiting for raw {needle!r}")

    def send(self, s: str) -> None:
        os.write(self.master, s.encode("utf-8"))

    def send_line(self, s: str) -> None:
        self.send(s + "\r")

    def close(self) -> None:
        if self.proc.poll() is None:
            try:
                self.send("\x03")
                self.proc.wait(timeout=3)
            except Exception:
                try:
                    os.killpg(os.getpgid(self.proc.pid), signal.SIGTERM)
                    self.proc.wait(timeout=2)
                except Exception:
                    try:
                        os.killpg(os.getpgid(self.proc.pid), signal.SIGKILL)
                        self.proc.wait(timeout=2)
                    except Exception:
                        pass
        try:
            os.close(self.master)
        except OSError:
            pass


def read_log(path: Path) -> list:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def wait_log_count(path: Path, key: str, want: int, timeout: float = 6.0) -> list:
    deadline = time.time() + timeout
    while time.time() < deadline:
        recs = read_log(path)
        if sum(1 for r in recs if key in r) >= want:
            return recs
        time.sleep(0.05)
    raise AssertionError(f"Timed out waiting for {want} {key!r} records in log: {read_log(path)}")


def wait_method_count(path: Path, method: str, want: int, timeout: float = 6.0) -> list:
    deadline = time.time() + timeout
    while time.time() < deadline:
        recs = read_log(path)
        if sum(1 for r in recs if r.get("recv", {}).get("method") == method) >= want:
            return recs
        time.sleep(0.05)
    raise AssertionError(f"Timed out waiting for {want} {method!r} records in log: {read_log(path)}")


def main() -> None:
    if not BIN.exists():
        sys.stderr.write(f"Missing binary: {BIN}\n")
        sys.exit(2)

    with tempfile.TemporaryDirectory(prefix="bc_pol_reg_") as td:
        tmp = Path(td)
        long_cwd = tmp / "very_deep_dir_alpha" / "nested_beta_component" / "project_gamma_workspace_123456"
        long_cwd.mkdir(parents=True)
        stub = tmp / "stub.py"
        stub.write_text(STUB_SCRIPT, encoding="utf-8")
        stub.chmod(0o755)
        log = tmp / "log.jsonl"
        env = os.environ.copy()
        env["STUB_LOG"] = str(log)
        env["TERM"] = "xterm-256color"
        # Keep assertions independent of the user's real Codex configuration.
        env["CODEX_HOME"] = str(tmp / "codex-home")
        (tmp / "codex-home").mkdir()

        # A: Narrow header, resize, policy changes, and /auto-approve under never,
        #    active-thread next turn/start, /new thread/start, /resume thread/resume, unexpected requests under never.
        s = PtyHarness([str(BIN), "--codex-bin", str(stub), "-C", str(long_cwd)], env, long_cwd, cols=80, rows=24)
        try:
            s.wait_screen("workspace-write | ask", top_only=True)
            print("[PASS] 1. 80x24 initial header keeps workspace-write | ask visible with long cwd")

            s.set_size(110, 32)
            s.wait_screen("workspace-write | ask", top_only=True)
            s.set_size(80, 24)
            s.wait_screen("workspace-write | ask", top_only=True)
            print("[PASS] 2. Resize 110x32 -> 80x24 preserves sandbox | approve_tag")

            s.send_line("/permissions read-only")
            s.wait_screen("read-only | ask", top_only=True)
            print("[PASS] 3. /permissions read-only updates header immediately")

            s.send_line("/config set approval_policy never")
            s.wait_screen("read-only | no-ask", top_only=True)
            print("[PASS] 4. /config set approval_policy never syncs header to no-ask")

            s.send_line("/auto-approve")
            s.wait_screen("read-only | auto", top_only=True)
            s.send_line("/auto-approve")
            s.wait_screen("read-only | no-ask", top_only=True)
            print("[PASS] 5. /auto-approve ON->OFF under never restores no-ask")

            s.send_line("/config set sandbox_mode danger-full-access")
            s.wait_screen("danger-full-access | no-ask", top_only=True)
            print("[PASS] 6. /config set sandbox_mode danger-full-access syncs header")

            # Existing thread next turn/start MUST enforce synced sandboxPolicy + approvalPolicy
            s.send_line("TRIGGER_CMD")
            recs = wait_log_count(log, "approval_resp", 1)
            turns = [r["recv"] for r in recs if r.get("recv", {}).get("method") == "turn/start"]
            assert turns, recs
            tp = turns[-1]["params"]
            assert tp.get("sandboxPolicy") == {"type": "dangerFullAccess"}, tp
            assert tp.get("approvalPolicy") == "never", tp
            assert [r["approval_resp"] for r in recs if "approval_resp" in r][-1]["result"]["decision"] == "decline"
            print("[PASS] 7. Existing-thread turn/start enforces synced dangerFullAccess + never and declines unexpected cmd")
            s.wait_screen("Send a prompt...")

            s.send_line("TRIGGER_PERM")
            recs = wait_log_count(log, "perm_resp", 1)
            assert [r["perm_resp"] for r in recs if "perm_resp" in r][-1]["result"]["permissions"] == {}
            s.wait_screen("Send a prompt...")
            print("[PASS] 8. Unexpected permissions request under never returns empty permissions {}")

            # /new and /resume MUST carry synced sandbox + approvalPolicy
            s.send_line("/new")
            wait_method_count(log, "thread/start", 2)
            s.send_line("/resume thr_pol_resumed")
            recs = wait_method_count(log, "thread/resume", 1)
            ts_calls = [r["recv"]["params"] for r in recs if r.get("recv", {}).get("method") == "thread/start"]
            tr_calls = [r["recv"]["params"] for r in recs if r.get("recv", {}).get("method") == "thread/resume"]
            assert ts_calls[-1]["sandbox"] == "danger-full-access" and ts_calls[-1]["approvalPolicy"] == "never", ts_calls[-1]
            assert tr_calls[-1]["sandbox"] == "danger-full-access" and tr_calls[-1]["approvalPolicy"] == "never", tr_calls[-1]
            print("[PASS] 9. /new (thread/start) and /resume (thread/resume) carry synced policy")
        finally:
            s.close()

        # B: Explicit --auto-approve accepts unexpected cmd & grants permissions
        log.unlink(missing_ok=True)
        s2 = PtyHarness([str(BIN), "--codex-bin", str(stub), "-C", str(long_cwd), "--auto-approve"], env, long_cwd, cols=80, rows=24)
        try:
            s2.wait_screen("workspace-write | auto", top_only=True)
            s2.send_line("TRIGGER_CMD")
            wait_log_count(log, "approval_resp", 1)
            s2.wait_screen("Send a prompt...")
            s2.send_line("TRIGGER_PERM")
            recs = wait_log_count(log, "perm_resp", 1)
            assert [r["approval_resp"] for r in recs if "approval_resp" in r][-1]["result"]["decision"] == "accept"
            assert [r["perm_resp"] for r in recs if "perm_resp" in r][-1]["result"]["permissions"] != {}
            print("[PASS] 10. Explicit --auto-approve accepts cmd and grants requested permissions")
        finally:
            s2.close()

        # C: Esc during pending modal command approval & permissions request
        log.unlink(missing_ok=True)
        s3 = PtyHarness([str(BIN), "--codex-bin", str(stub), "-C", str(long_cwd)], env, long_cwd, cols=80, rows=24)
        try:
            s3.wait_raw("LIVE]")
            s3.pump(0.15)
            mark = len(s3.raw)
            s3.send_line("TRIGGER_CMD")
            s3.wait_raw("[y] Accept", start=mark)
            s3.send("\x1b")
            recs = wait_log_count(log, "approval_resp", 1)
            assert [r["approval_resp"] for r in recs if "approval_resp" in r][-1]["result"]["decision"] == "decline"
            s3.wait_screen("Send a prompt...")
            print("[PASS] 11. Esc during pending command approval modal sends decision='decline'")

            mark = len(s3.raw)
            s3.send_line("TRIGGER_PERM")
            s3.wait_raw("network", start=mark)
            s3.send("\x1b")
            recs = wait_log_count(log, "perm_resp", 1)
            pr = [r["perm_resp"] for r in recs if "perm_resp" in r][-1]["result"]
            assert pr["permissions"] == {} and pr["scope"] == "turn", pr
            print("[PASS] 12. Esc during pending permissions modal sends permissions={} scope=turn")
        finally:
            s3.close()

    print("\nALL 12 POLICY / RESIZE / SYNC / CANCEL REGRESSION CHECKS PASSED")


if __name__ == "__main__":
    main()
