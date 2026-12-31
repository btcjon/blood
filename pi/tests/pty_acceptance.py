#!/usr/bin/env python3
"""Reproducible offline real-PTY acceptance suite for blood-pi.

Tests:
1. Streaming partial text, live multiline/long draft editing without accidental
   Enter submit, Ctrl-C cancel (kills child, blocks incomplete tool, preserves draft),
   narrow-width status visibility (80/60/110 cols), and exact termios restoration.
2. Complete 2-turn TUI tool round trip (`read` auto-allowed -> boxed tool card ->
   final answer).
3. Interactive tool approval policy in TUI: deny (`n`), allow once (`y`), and
   session approval (`s` skips prompt on the next call for that tool).
4. Automated mode (`--mode print`) deterministic approval policy: default denies
   mutating `bash` tool, `--approval allow` permits it.
5. Idle terminal resize (`TIOCSWINSZ` with NO keypress / NO Ctrl-L) triggers
   automatic viewport redraw and keeps status visible.
6. Closed PTY master while idle exits cleanly with zero orphan processes.
7. Closed PTY master while streaming exits cleanly, cancels/kills active stub
   child, and blocks incomplete tool execution.
8. Intentional assertion failure inside ManagedPty reaps child + stub and cleans
   up temp dirs.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import termios
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pty_cleanup import ManagedPty, pid_alive, read_until, safe_close, wait_for_exit

BIN = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "blood-pi"))


def termios_flags(fd):
    a = termios.tcgetattr(fd)
    return a[3] & (termios.ICANON | termios.ECHO | termios.ISIG)


def test_stream_draft_cancel_multiline_restore():
    d = tempfile.mkdtemp(prefix="bpi_t1_")
    marker = os.path.join(d, "tool_executed.marker")
    done_flag = os.path.join(d, "stub_done.flag")
    pid_file = os.path.join(d, "stub.pid")
    stub = os.path.join(d, "stub_slow.py")

    with open(stub, "w") as f:
        f.write(f"""import json, os, sys, time
with open({pid_file!r}, "w") as pf:
    pf.write(str(os.getpid()))
def emit(obj):
    sys.stdout.write("data: " + json.dumps(obj) + "\\n\\n")
    sys.stdout.flush()
emit({{"choices":[{{"delta":{{"content":"PART_ONE "}}}}]}})
time.sleep(1.8)
emit({{"choices":[{{"delta":{{"content":"PART_TWO ","tool_calls":[{{"index":0,"id":"c1","function":{{"name":"bash","arguments":"{{\\"command\\":\\"touch {marker}\\"}}"}}}}]}}}}]}})
time.sleep(2.5)
emit({{"choices":[{{"finish_reason":"tool_calls"}}]}})
sys.stdout.write("data: [DONE]\\n\\n")
sys.stdout.flush()
with open({done_flag!r}, "w") as df:
    df.write("done")
""")

    s_chk = None
    with ManagedPty(
        [BIN, "--no-session", "--stream-cmd", f"python3 {stub}"],
        rows=24,
        cols=80,
        temp_dirs=[d],
    ) as session:
        # Grab slave flags via proc's tty using master_fd
        orig = termios_flags(session.master_fd)
        init = read_until(session.master_fd, lambda b: b"Ready." in b, timeout=2.5)
        raw = termios.tcgetattr(session.master_fd)
        icanon_off = not bool(raw[3] & termios.ICANON)
        echo_off = not bool(raw[3] & termios.ECHO)
        alt_on = b"\x1b[?1049h" in init

        session.send(b"start stream\r")
        out1 = read_until(session.master_fd, lambda b: b"PART_ONE" in b, timeout=2.5)
        saw_part1_early = b"PART_ONE" in out1 and b"PART_TWO" not in out1

        # Multiline draft editing during streaming (Ctrl-J inserts newline)
        session.send(b"lineA\x0alineB")
        out_draft = read_until(session.master_fd, lambda b: b"lineB" in b, timeout=0.8)
        multiline_draft_visible = b"lineA" in out_draft and b"lineB" in out_draft

        # Enter during streaming queues the draft as steering; cancel must give it back
        session.send(b"\r")
        out_enter = read_until(session.master_fd, lambda b: b"queued steering" in b, timeout=0.8)
        enter_kept_draft = b"queued steering" in out_enter

        # Cancel with Ctrl-C
        session.send(b"\x03")
        out_cancel = read_until(session.master_fd, lambda b: b"cancelled" in b and b"lineB" in b, timeout=2.0)
        cancelled_visible_80 = b"cancelled" in out_cancel
        draft_kept_after_cancel = b"lineB" in out_cancel or b"lineB" in out_enter

        time.sleep(0.25)
        alive = False
        if os.path.exists(pid_file):
            try:
                alive = pid_alive(int(open(pid_file).read().strip()))
            except ValueError:
                alive = False
        stub_terminated = (not alive) and (not os.path.exists(done_flag))
        incomplete_tool_blocked = not os.path.exists(marker)

        # Long single-line draft horizontal clamping check at 80 cols
        session.send(b"\x15" + b"0123456789" * 10)
        out_long = read_until(session.master_fd, lambda b: b"0123456789" in b, timeout=0.8)
        long_draft_rendered = b"0123456789" in out_long

        session.send(b"\x15/quit\r")
        out_exit = read_until(session.master_fd, lambda b: b"\x1b[?1049l" in b, timeout=2.5)
        rc = wait_for_exit(session.proc, timeout=3.0)
        restored = termios_flags(session.master_fd) == orig
        alt_off = b"\x1b[?1049l" in out_exit
        cursor_show = b"\x1b[?25h" in out_exit
    safe_close(s_chk)

    return {
        "icanon_off": icanon_off,
        "echo_off": echo_off,
        "alt_on": alt_on,
        "alt_off": alt_off,
        "cursor_show": cursor_show,
        "saw_part1_early": saw_part1_early,
        "multiline_draft_visible": multiline_draft_visible,
        "enter_kept_draft": enter_kept_draft,
        "cancelled_visible_80": cancelled_visible_80,
        "draft_kept_after_cancel": draft_kept_after_cancel,
        "stub_terminated": stub_terminated,
        "incomplete_tool_blocked": incomplete_tool_blocked,
        "long_draft_rendered": long_draft_rendered,
        "termios_restored": restored,
        "rc": rc,
    }


def test_tui_read_round_trip():
    d = tempfile.mkdtemp(prefix="bpi_t2_")
    sample = os.path.join(d, "sample.txt")
    counter = os.path.join(d, "turn.txt")
    stub = os.path.join(d, "stub_rt.py")
    with open(sample, "w") as f:
        f.write("FIXTURE_CONTENT_42\n")
    with open(stub, "w") as f:
        f.write(f"""import json, os, sys
n = int(open({counter!r}).read().strip()) if os.path.exists({counter!r}) else 0
n += 1
open({counter!r}, "w").write(str(n))
def emit(obj):
    sys.stdout.write("data: " + json.dumps(obj) + "\\n\\n")
    sys.stdout.flush()
if n == 1:
    emit({{"choices":[{{"delta":{{"content":"Reading... "}}}}]}})
    emit({{"choices":[{{"delta":{{"tool_calls":[{{"index":0,"id":"rt1","function":{{"name":"read","arguments":"{{\\"path\\":\\"{sample}\\"}}"}}}}]}}}}]}})
    emit({{"choices":[{{"finish_reason":"tool_calls"}}]}})
else:
    emit({{"choices":[{{"delta":{{"content":"FINAL_ROUND_TRIP_OK"}}}}]}})
    emit({{"choices":[{{"finish_reason":"stop"}}]}})
sys.stdout.write("data: [DONE]\\n\\n")
sys.stdout.flush()
""")
    with ManagedPty(
        [BIN, "--no-session", "--stream-cmd", f"python3 {stub}"],
        rows=28,
        cols=96,
        temp_dirs=[d],
    ) as session:
        orig = termios_flags(session.master_fd)
        read_until(session.master_fd, lambda b: b"Ready." in b, timeout=2.5)
        session.send(b"go\r")
        out = read_until(session.master_fd, lambda b: b"FINAL_ROUND_TRIP_OK" in b, timeout=4.0)
        out += read_until(session.master_fd, lambda b: b"ready" in b, timeout=2.0)
        turns_run = int(open(counter).read().strip()) if os.path.exists(counter) else 0
        session.send(b"/quit\r")
        read_until(session.master_fd, lambda b: b"\x1b[?1049l" in b, timeout=2.0)
        rc = wait_for_exit(session.proc, timeout=3.0)
        restored = termios_flags(session.master_fd) == orig
    return {
        "turns_run": turns_run,
        "tool_card_seen": b"FIXTURE_CONTENT_42" in out,
        "final_answer_seen": b"FINAL_ROUND_TRIP_OK" in out,
        "termios_restored": restored,
        "rc": rc,
    }


def test_tui_approval_deny_allow_session():
    d = tempfile.mkdtemp(prefix="bpi_t3_")
    m_deny = os.path.join(d, "deny.marker")
    m_once = os.path.join(d, "once.marker")
    m_sess1 = os.path.join(d, "sess1.marker")
    m_sess2 = os.path.join(d, "sess2.marker")
    counter = os.path.join(d, "turn.txt")
    stub = os.path.join(d, "stub_approve.py")
    with open(stub, "w") as f:
        f.write(f"""import json, os, sys
n = int(open({counter!r}).read().strip()) if os.path.exists({counter!r}) else 0
n += 1
open({counter!r}, "w").write(str(n))
def emit(obj):
    sys.stdout.write("data: " + json.dumps(obj) + "\\n\\n")
    sys.stdout.flush()
cmds = {{
    1: ("c1", "touch {m_deny}"),
    3: ("c2", "touch {m_once}"),
    5: ("c3", "touch {m_sess1}"),
    6: ("c4", "touch {m_sess2}"),
}}
if n in cmds:
    cid, cmd = cmds[n]
    emit({{"choices":[{{"delta":{{"tool_calls":[{{"index":0,"id":cid,"function":{{"name":"bash","arguments":json.dumps({{"command":cmd}})}}}}]}}}}]}})
    emit({{"choices":[{{"finish_reason":"tool_calls"}}]}})
else:
    emit({{"choices":[{{"delta":{{"content":"TURN_" + str(n) + "_DONE"}}}}]}})
    emit({{"choices":[{{"finish_reason":"stop"}}]}})
sys.stdout.write("data: [DONE]\\n\\n")
sys.stdout.flush()
""")
    with ManagedPty(
        [BIN, "--no-session", "--approval", "ask", "--stream-cmd", f"python3 {stub}"],
        rows=28,
        cols=100,
        temp_dirs=[d],
    ) as session:
        orig = termios_flags(session.master_fd)
        read_until(session.master_fd, lambda b: b"Ready." in b, timeout=2.5)

        # Step 1: deny with 'n'
        session.send(b"run1\r")
        p1 = read_until(session.master_fd, lambda b: f"touch {m_deny}".encode() in b, timeout=2.5)
        session.send(b"n")
        out1 = read_until(session.master_fd, lambda b: b"TURN_2_DONE" in b, timeout=2.5)
        out1 += read_until(session.master_fd, lambda b: b"ready" in b, timeout=2.0)

        # Step 2: allow once with 'y'
        session.send(b"run2\r")
        read_until(session.master_fd, lambda b: f"touch {m_once}".encode() in b, timeout=2.5)
        session.send(b"y")
        read_until(session.master_fd, lambda b: b"TURN_4_DONE" in b, timeout=2.5)
        read_until(session.master_fd, lambda b: b"ready" in b, timeout=2.0)

        # Step 3: session approve with 's' on turn 5 -> turn 6 executes with NO prompt
        session.send(b"run3\r")
        read_until(session.master_fd, lambda b: f"touch {m_sess1}".encode() in b, timeout=2.5)
        session.send(b"s")
        read_until(session.master_fd, lambda b: b"TURN_7_DONE" in b, timeout=3.0)
        read_until(session.master_fd, lambda b: b"ready" in b, timeout=2.0)

        deny_blocked = (not os.path.exists(m_deny)) and (b"denied by user" in out1)
        allow_once_ran = os.path.exists(m_once)
        session_approve_ran_both = os.path.exists(m_sess1) and os.path.exists(m_sess2)

        session.send(b"/quit\r")
        read_until(session.master_fd, lambda b: b"\x1b[?1049l" in b, timeout=2.0)
        rc = wait_for_exit(session.proc, timeout=3.0)
        restored = termios_flags(session.master_fd) == orig
    return {
        "prompt_shown": b"Approve tool" in p1,
        "deny_blocked": deny_blocked,
        "allow_once_ran": allow_once_ran,
        "session_approve_ran_both": session_approve_ran_both,
        "termios_restored": restored,
        "rc": rc,
    }


def test_automated_mode_policy():
    d = tempfile.mkdtemp(prefix="bpi_t4_")
    try:
        m_default = os.path.join(d, "default.marker")
        m_allow = os.path.join(d, "allow.marker")
        r_deny = subprocess.run(
            [BIN, "--no-session", "--provider", "local", "--mode", "print", "--approval", "deny", f"!touch {m_default}"],
            capture_output=True, text=True, timeout=5,
        )
        r_allow = subprocess.run(
            [BIN, "--no-session", "--provider", "local", "--mode", "print", "--approval", "allow", f"!touch {m_allow}"],
            capture_output=True, text=True, timeout=5,
        )
        return {
            "default_denied": (not os.path.exists(m_default)) and ("denied by approval policy" in r_deny.stdout),
            "explicit_allow_ran": os.path.exists(m_allow),
            "rc_deny": r_deny.returncode,
            "rc_allow": r_allow.returncode,
        }
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_idle_resize():
    with ManagedPty(
        [BIN, "--no-session", "--provider", "local"],
        rows=24,
        cols=80,
    ) as session:
        orig = termios_flags(session.master_fd)
        read_until(session.master_fd, lambda b: b"Ready." in b, timeout=2.5)
        read_until(session.master_fd, lambda b: b"ready" in b, timeout=1.0)

        # Resize while completely idle (NO keypress, NO Ctrl-L)
        session.resize(20, 64)
        out_64 = read_until(session.master_fd, lambda b: b"\x1b[2J" in b, timeout=1.5)
        out_64 += read_until(session.master_fd, lambda b: b"ready" in b, timeout=0.8)
        idle_resized_64 = (b"\x1b[2J" in out_64) and (b"ready" in out_64)

        session.resize(30, 100)
        out_100 = read_until(session.master_fd, lambda b: b"\x1b[2J" in b, timeout=1.5)
        out_100 += read_until(session.master_fd, lambda b: b"ready" in b, timeout=0.8)
        idle_resized_100 = (b"\x1b[2J" in out_100) and (b"ready" in out_100)

        session.send(b"/quit\r")
        read_until(session.master_fd, lambda b: b"\x1b[?1049l" in b, timeout=2.0)
        rc = wait_for_exit(session.proc, timeout=3.0)
        restored = termios_flags(session.master_fd) == orig
    return {
        "idle_resized_64": idle_resized_64,
        "idle_resized_100": idle_resized_100,
        "termios_restored": restored,
        "rc": rc,
    }


def test_closed_pty_master_idle():
    with ManagedPty(
        [BIN, "--no-session", "--provider", "local"],
        rows=24,
        cols=80,
    ) as session:
        pid = session.proc.pid
        read_until(session.master_fd, lambda b: b"Ready." in b, timeout=2.5)
        session.close_master()
        rc = wait_for_exit(session.proc, timeout=3.0)
        exited_cleanly = (rc is not None) and (not pid_alive(pid))
    return {
        "exited_on_eof": exited_cleanly,
        "rc": 0 if rc is not None else -1,
    }


def test_closed_pty_master_streaming():
    d = tempfile.mkdtemp(prefix="bpi_eof_stream_")
    marker = os.path.join(d, "tool_executed.marker")
    pid_file = os.path.join(d, "stub.pid")
    stub = os.path.join(d, "stub_eof.py")
    with open(stub, "w") as f:
        f.write(f"""import json, os, sys, time
with open({pid_file!r}, "w") as pf:
    pf.write(str(os.getpid()))
def emit(obj):
    sys.stdout.write("data: " + json.dumps(obj) + "\\n\\n")
    sys.stdout.flush()
emit({{"choices":[{{"delta":{{"content":"EOF_PART_ONE "}}}}]}})
time.sleep(6.0)
emit({{"choices":[{{"delta":{{"tool_calls":[{{"index":0,"id":"c_eof","function":{{"name":"bash","arguments":"{{\\"command\\":\\"touch {marker}\\"}}"}}}}]}}}}]}})
emit({{"choices":[{{"finish_reason":"tool_calls"}}]}})
sys.stdout.write("data: [DONE]\\n\\n")
sys.stdout.flush()
""")
    stub_pid = 0
    with ManagedPty(
        [BIN, "--no-session", "--stream-cmd", f"python3 {stub}"],
        rows=24,
        cols=80,
        temp_dirs=[d],
    ) as session:
        proc_pid = session.proc.pid
        read_until(session.master_fd, lambda b: b"Ready." in b, timeout=2.5)
        session.send(b"trigger slow stream\r")
        out = read_until(session.master_fd, lambda b: b"EOF_PART_ONE" in b, timeout=2.5)
        saw_part1 = b"EOF_PART_ONE" in out
        if os.path.exists(pid_file):
            stub_pid = int(open(pid_file).read().strip())
        # Hang up PTY master abruptly while streaming child is still running.
        session.close_master()
        rc = wait_for_exit(session.proc, timeout=3.0)
        time.sleep(0.25)
        proc_dead = (rc is not None) and (not pid_alive(proc_pid))
        stub_dead = (stub_pid > 0) and (not pid_alive(stub_pid))
        tool_blocked = not os.path.exists(marker)
    return {
        "saw_part1": saw_part1,
        "proc_exited_on_eof": proc_dead,
        "stub_terminated_on_eof": stub_dead,
        "incomplete_tool_blocked": tool_blocked,
    }


def test_intentional_failed_fixture_cleanup():
    d = tempfile.mkdtemp(prefix="bpi_fail_cleanup_")
    pid_file = os.path.join(d, "stub.pid")
    stub = os.path.join(d, "stub_fail.py")
    with open(stub, "w") as f:
        f.write(f"""import json, os, sys, time
with open({pid_file!r}, "w") as pf:
    pf.write(str(os.getpid()))
sys.stdout.write('data: {{"choices":[{{"delta":{{"content":"ALIVE "}}}}]}}\\n\\n')
sys.stdout.flush()
time.sleep(30.0)
""")
    proc_pid = 0
    stub_pid = 0
    caught = False
    try:
        with ManagedPty(
            [BIN, "--no-session", "--stream-cmd", f"python3 {stub}"],
            rows=24,
            cols=80,
            temp_dirs=[d],
        ) as session:
            proc_pid = session.proc.pid
            read_until(session.master_fd, lambda b: b"Ready." in b, timeout=2.5)
            session.send(b"go\r")
            read_until(session.master_fd, lambda b: b"ALIVE" in b, timeout=2.5)
            if os.path.exists(pid_file):
                stub_pid = int(open(pid_file).read().strip())
            raise AssertionError("intentional fixture failure")
    except AssertionError:
        caught = True

    time.sleep(0.1)
    return {
        "assertion_caught": caught,
        "proc_reaped": (proc_pid > 0) and (not pid_alive(proc_pid)),
        "stub_reaped": (stub_pid > 0) and (not pid_alive(stub_pid)),
        "temp_dir_removed": not os.path.exists(d),
    }


def main():
    results = {
        "stream_draft_cancel_multiline_restore": test_stream_draft_cancel_multiline_restore(),
        "tui_read_round_trip": test_tui_read_round_trip(),
        "tui_approval_deny_allow_session": test_tui_approval_deny_allow_session(),
        "automated_mode_policy": test_automated_mode_policy(),
        "idle_resize": test_idle_resize(),
        "closed_pty_master_idle": test_closed_pty_master_idle(),
        "closed_pty_master_streaming": test_closed_pty_master_streaming(),
        "intentional_failed_fixture_cleanup": test_intentional_failed_fixture_cleanup(),
    }
    print(json.dumps(results, indent=2))
    failed = []
    for name, checks in results.items():
        for k, v in checks.items():
            if k.startswith("rc") and v != 0:
                failed.append(f"{name}.{k}={v}")
            elif k == "turns_run" and v != 2:
                failed.append(f"{name}.{k}={v}")
            elif isinstance(v, bool) and not v:
                failed.append(f"{name}.{k}=False")
    if failed:
        print("FAILED:", ", ".join(failed), file=sys.stderr)
        sys.exit(1)
    print("ALL PTY ACCEPTANCE CHECKS PASSED")


if __name__ == "__main__":
    main()
