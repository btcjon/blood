"""Shared PTY lifecycle and cleanup helpers for Blood Pi acceptance tests.

Ensures every PTY Popen runs in its own session, cleans up on AssertionError
or timeout with terminate -> wait -> kill -> wait (plus process-group killpg
escalation), closes both master/slave FDs safely, and removes temp directories.
"""

from __future__ import annotations

import errno
import fcntl
import os
import pty
import shutil
import signal
import struct
import subprocess
import termios
import time
from typing import Callable, Mapping, Optional, Sequence


def safe_close(fd: Optional[int]) -> None:
    if fd is None or fd < 0:
        return
    try:
        os.close(fd)
    except OSError:
        pass


def set_winsize(fd: int, rows: int, cols: int) -> None:
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    # Check if zombie via waitpid(WNOHANG) if it is our child.
    try:
        wpid, _ = os.waitpid(pid, os.WNOHANG)
        if wpid == pid:
            return False
    except ChildProcessError:
        pass
    return True


def terminate_and_reap(
    proc: Optional[subprocess.Popen],
    term_timeout: float = 1.5,
    kill_timeout: float = 1.5,
    use_pg: bool = True,
) -> None:
    if proc is None:
        return

    pgid: Optional[int] = None
    if use_pg:
        try:
            pgid = os.getpgid(proc.pid)
        except OSError:
            pgid = None

    def _signal_target(sig: int) -> None:
        if pgid is not None and pgid > 0:
            try:
                os.killpg(pgid, sig)
                return
            except OSError:
                pass
        try:
            if sig == signal.SIGTERM:
                proc.terminate()
            else:
                proc.kill()
        except OSError:
            pass

    if proc.poll() is None:
        _signal_target(signal.SIGTERM)
        try:
            proc.wait(timeout=term_timeout)
        except subprocess.TimeoutExpired:
            _signal_target(signal.SIGKILL)
            try:
                proc.wait(timeout=kill_timeout)
            except subprocess.TimeoutExpired:
                pass
    else:
        # Process already exited; still ensure no stray grandchildren remain in its group.
        if pgid is not None and pgid > 0:
            try:
                os.killpg(pgid, signal.SIGKILL)
            except OSError:
                pass
        try:
            proc.wait(timeout=0.5)
        except Exception:
            pass


def read_until(
    master_fd: int,
    predicate: Callable[[bytes], bool],
    timeout: float = 6.0,
    initial: bytes = b"",
) -> bytes:
    import select

    deadline = time.monotonic() + timeout
    buf = bytearray(initial)
    while time.monotonic() < deadline:
        if predicate(bytes(buf)):
            return bytes(buf)
        r, _, _ = select.select([master_fd], [], [], 0.05)
        if not r:
            continue
        try:
            chunk = os.read(master_fd, 4096)
        except OSError as exc:
            if exc.errno in (errno.EIO, errno.EBADF):
                break
            raise
        if not chunk:
            break
        buf.extend(chunk)
    return bytes(buf)


def wait_for_exit(proc: subprocess.Popen, timeout: float = 4.0) -> Optional[int]:
    try:
        return proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        return None


class ManagedPty:
    """Context manager owning a PTY pair, child process group, and optional temp dirs."""

    def __init__(
        self,
        argv: Sequence[str],
        *,
        env: Optional[Mapping[str, str]] = None,
        cwd: Optional[str] = None,
        rows: int = 28,
        cols: int = 96,
        temp_dirs: Optional[Sequence[str]] = None,
        term_timeout: float = 1.5,
        kill_timeout: float = 1.5,
    ) -> None:
        self.argv = list(argv)
        self.env = dict(env) if env is not None else None
        self.cwd = cwd
        self.rows = rows
        self.cols = cols
        self.temp_dirs = list(temp_dirs) if temp_dirs else []
        self.term_timeout = term_timeout
        self.kill_timeout = kill_timeout
        self.master_fd: Optional[int] = None
        self.slave_fd: Optional[int] = None
        self.proc: Optional[subprocess.Popen] = None

    def __enter__(self) -> "ManagedPty":
        self.master_fd, self.slave_fd = pty.openpty()
        set_winsize(self.slave_fd, self.rows, self.cols)
        self.proc = subprocess.Popen(
            self.argv,
            stdin=self.slave_fd,
            stdout=self.slave_fd,
            stderr=self.slave_fd,
            env=self.env,
            cwd=self.cwd,
            close_fds=True,
            start_new_session=True,
        )
        safe_close(self.slave_fd)
        self.slave_fd = None
        return self

    def close_master(self) -> None:
        safe_close(self.master_fd)
        self.master_fd = None

    def send(self, data: bytes) -> None:
        if self.master_fd is None:
            raise RuntimeError("PTY master is already closed")
        os.write(self.master_fd, data)

    def resize(self, rows: int, cols: int) -> None:
        if self.master_fd is None:
            raise RuntimeError("PTY master is already closed")
        set_winsize(self.master_fd, rows, cols)
        if self.proc is not None and self.proc.poll() is None:
            try:
                os.kill(self.proc.pid, signal.SIGWINCH)
            except OSError:
                pass

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        safe_close(self.slave_fd)
        self.slave_fd = None
        safe_close(self.master_fd)
        self.master_fd = None
        # Give blood-pi a brief window to notice PTY EOF/hangup and cancel any active
        # child process cleanly before escalating to SIGTERM/SIGKILL.
        if self.proc is not None and self.proc.poll() is None:
            try:
                self.proc.wait(timeout=0.6)
            except subprocess.TimeoutExpired:
                pass
        terminate_and_reap(
            self.proc,
            term_timeout=self.term_timeout,
            kill_timeout=self.kill_timeout,
            use_pg=True,
        )
        for td in self.temp_dirs:
            if td and os.path.exists(td):
                shutil.rmtree(td, ignore_errors=True)
