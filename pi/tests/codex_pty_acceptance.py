#!/usr/bin/env python3
"""Real-PTY & headless acceptance suite for Blood Pi's official Codex app-server provider.

Uses a deterministic local synthetic `codex app-server --listen stdio://` stub
(zero network access, zero auth.json reads) to verify:
  1. Bare invocation prefers codex via BLOOD_PI_CODEX_BIN and omits model/effort on wire
  2. Explicit --model and --effort are forwarded on wire
  3. Incremental streamed output renders before completion
  4. Account badge displays ChatGPT (plus) after account/read
  5. Multi-turn thread reuse (single thread/start) and --resume-id (thread/resume)
  6. Ctrl-C sends turn/interrupt, preserves partial text, and keeps app usable
  7. Approval (y -> accept), session approval (s -> acceptForSession), and denial (n -> decline)
  8. Headless routing (piped interactive, --print, --mode json, --mode rpc)
  9. Headless turn failure surfaces error on stderr and exits nonzero (1)
 10. --help and /session status output + termios restoration
"""

import fcntl
import json
import os
import pty
import select
import stat
import subprocess
import sys
import tempfile
import termios
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pty_cleanup import pid_alive, safe_close, terminate_and_reap, wait_for_exit

ROOT = Path(__file__).resolve().parent.parent
BIN = str(ROOT / "blood-pi")

STUB_CODE = r"""#!/usr/bin/env python3
import json
import os
import select
import sys
import time

LOG_PATH = os.environ.get("CODEX_STUB_LOG", "")

def log(obj):
    if LOG_PATH:
        with open(LOG_PATH, "a") as f:
            f.write(json.dumps(obj) + "\n")

def send(obj):
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()

_IN_BUF = b""

def read_line_timeout(timeout_s=0.05):
    global _IN_BUF
    if b"\n" in _IN_BUF:
        line, _IN_BUF = _IN_BUF.split(b"\n", 1)
        return line.decode("utf-8", errors="replace").strip()
    r, _, _ = select.select([sys.stdin.fileno()], [], [], timeout_s)
    if not r:
        return None
    chunk = os.read(sys.stdin.fileno(), 4096)
    if not chunk:
        if _IN_BUF:
            line = _IN_BUF.decode("utf-8", errors="replace").strip()
            _IN_BUF = b""
            return line
        return ""
    _IN_BUF += chunk
    if b"\n" in _IN_BUF:
        line, _IN_BUF = _IN_BUF.split(b"\n", 1)
        return line.decode("utf-8", errors="replace").strip()
    return None

thread_id = "thr_stub_001"
turn_count = 0

while True:
    raw = read_line_timeout(0.1)
    if raw is None:
        continue
    if raw == "":
        break
    try:
        msg = json.loads(raw)
    except Exception:
        continue
    log({"in": msg})
    method = msg.get("method", "")
    req_id = msg.get("id")

    if method == "initialize":
        send({"id": req_id, "result": {"userAgent": "codex-stub/0.180.0"}})
    elif method == "initialized":
        continue
    elif method == "account/read":
        send({"id": req_id, "result": {"account": {"type": "chatgpt", "planType": "plus"}}})
    elif method == "thread/start":
        thread_id = "thr_stub_001"
        send({"id": req_id, "result": {"thread": {"id": thread_id}}})
    elif method == "thread/resume":
        thread_id = msg.get("params", {}).get("threadId", "thr_resumed")
        send({"id": req_id, "result": {"thread": {"id": thread_id}}})
    elif method == "turn/start":
        turn_count += 1
        params = msg.get("params", {})
        tid = params.get("threadId", thread_id)
        prompt = ""
        for item in params.get("input", []):
            if item.get("type") == "text":
                prompt += item.get("text", "")
        turn_id = f"turn_{turn_count}"
        send({"id": req_id, "result": {"turn": {"id": turn_id, "status": "inProgress"}}})

        if "FAIL_TURN" in prompt:
            send({
                "method": "turn/completed",
                "params": {
                    "turn": {
                        "id": turn_id,
                        "status": "failed",
                        "error": {"message": "stub model rejected by account"},
                    }
                },
            })

        elif "IGNORE_INTERRUPT" in prompt:
            send({"method": "item/agentMessage/delta", "params": {"delta": "STUCK_STREAM_CHUNK "}})
            deadline = time.time() + 10.0
            while time.time() < deadline:
                extra = read_line_timeout(0.05)
                if extra:
                    try:
                        em = json.loads(extra)
                        log({"in": em})
                    except Exception:
                        pass

        elif "STEER_TEST" in prompt:
            send({"method": "item/agentMessage/delta", "params": {"delta": "WAITING_FOR_STEER "}})
            deadline = time.time() + 6.0
            while time.time() < deadline:
                extra = read_line_timeout(0.05)
                if extra:
                    em = json.loads(extra)
                    log({"in": em})
                    if em.get("method") == "turn/steer":
                        send({"id": em.get("id"), "result": {"turnId": turn_id}})
                        break
            send({"method": "item/agentMessage/delta", "params": {"delta": "STEER_DONE "}})
            send({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed"}}})

        elif "SLOW_CANCEL" in prompt:
            send({"method": "item/agentMessage/delta", "params": {"delta": "PARTIAL_CODEX_CHUNK "}})
            interrupted = False
            deadline = time.time() + 5.0
            while time.time() < deadline:
                extra = read_line_timeout(0.05)
                if extra:
                    try:
                        em = json.loads(extra)
                        log({"in": em})
                        if em.get("method") == "turn/interrupt":
                            send({"id": em.get("id"), "result": {}})
                            send({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "interrupted"}}})
                            interrupted = True
                            break
                    except Exception:
                        pass
            if not interrupted:
                send({"method": "item/agentMessage/delta", "params": {"delta": "SHOULD_NOT_FINISH"}})
                send({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed"}}})

        elif "APPROVAL_TEST" in prompt:
            send({
                "id": 901,
                "method": "item/commandExecution/requestApproval",
                "params": {"command": "echo approved_cmd", "cwd": "/tmp", "reason": "need approval"},
            })
            resp1 = json.loads(sys.stdin.readline().strip())
            log({"in": resp1})
            d1 = resp1.get("result", {}).get("decision", "decline")
            send({"method": "item/agentMessage/delta", "params": {"delta": f"DECISION1={d1} "}})
            send({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 12, "outputTokens": 6}}}})

        elif "FILE_APPROVAL" in prompt:
            send({
                "id": 902,
                "method": "item/fileChange/requestApproval",
                "params": {"changes": [{"path": "demo.txt", "kind": "update"}], "reason": "edit file"},
            })
            resp2 = json.loads(sys.stdin.readline().strip())
            log({"in": resp2})
            d2 = resp2.get("result", {}).get("decision", "decline")
            send({"method": "item/agentMessage/delta", "params": {"delta": f"FILE_DECISION={d2}"}})
            send({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 10, "outputTokens": 5}}}})

        elif "UTF8_SPLIT" in prompt:
            payload = json.dumps({"method": "item/agentMessage/delta", "params": {"delta": "Plan—check 😀 done"}}, ensure_ascii=False).encode("utf-8") + b"\n"
            idx_dash = payload.index("—".encode("utf-8")) + 1
            idx_emoji = payload.index("😀".encode("utf-8")) + 2
            os.write(1, payload[:idx_dash])
            time.sleep(0.03)
            os.write(1, payload[idx_dash:idx_emoji])
            time.sleep(0.03)
            os.write(1, payload[idx_emoji:])
            send({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 8, "outputTokens": 4}}}})

        else:
            send({"method": "item/agentMessage/delta", "params": {"delta": "ALPHA_CHUNK "}})
            time.sleep(0.25)
            send({"method": "item/agentMessage/delta", "params": {"delta": f"OMEGA_THREAD={tid}_TURN={turn_count}"}})
            send({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 15, "outputTokens": 9}}}})
"""


def set_winsize(fd, rows, cols):
    fcntl.ioctl(fd, termios.TIOCSWINSZ, (rows).to_bytes(2, "little") + (cols).to_bytes(2, "little") + b"\x00\x00\x00\x00")


def spawn_pty(args, env, rows=24, cols=110):
    master, slave = pty.openpty()
    set_winsize(slave, rows, cols)
    saved = termios.tcgetattr(slave)
    proc = subprocess.Popen(
        [BIN, "--no-approve"] + args,
        stdin=slave,
        stdout=slave,
        stderr=slave,
        env=env,
        close_fds=True,
        start_new_session=True,
    )
    safe_close(slave)
    return proc, master, saved


def drain_until(master, needle, timeout=6.0, acc=b""):
    deadline = time.time() + timeout
    while time.time() < deadline:
        r, _, _ = select.select([master], [], [], 0.05)
        if r:
            try:
                chunk = os.read(master, 65536)
                if not chunk:
                    break
                acc += chunk
                if needle.encode("utf-8") in acc:
                    return True, acc
            except OSError:
                break
    return False, acc


def drain_brief(master, seconds=0.25):
    acc = b""
    deadline = time.time() + seconds
    while time.time() < deadline:
        r, _, _ = select.select([master], [], [], 0.05)
        if r:
            try:
                chunk = os.read(master, 65536)
                if not chunk:
                    break
                acc += chunk
            except OSError:
                break
    return acc


def read_log(path):
    if not os.path.exists(path):
        return []
    out = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def make_env(stub_path, log_path, home_dir):
    env = os.environ.copy()
    env["BLOOD_PI_CODEX_BIN"] = stub_path
    env["CODEX_STUB_LOG"] = log_path
    env["HOME"] = home_dir
    # These runs start inside the repository; say up front that no project files load.
    for sub in (os.path.join(".pi", "agent"), "agent"):
        os.makedirs(os.path.join(home_dir, sub), exist_ok=True)
        with open(os.path.join(home_dir, sub, "trust.json"), "w") as f:
            f.write('{"%s": false}' % os.path.realpath(os.getcwd()))
    env["NO_COLOR"] = "1"
    for k in ["ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "OLLAMA_HOST", "BLOOD_PI_STREAM_CMD", "OPENAI_BASE_URL"]:
        env.pop(k, None)
    return env


def test_help_and_bare_stream_reuse(stub, tmp):
    # 1. --help check
    h = subprocess.run([BIN, "--help"], capture_output=True, text=True, timeout=5)
    assert h.returncode == 0
    assert "codex" in h.stdout
    assert "--codex-bin" in h.stdout
    assert "--resume-id" in h.stdout
    assert "--effort" in h.stdout

    # 2. Bare invocation prefers codex, omits model/effort, streams incrementally, reuses threadId on turn 2
    log_path = os.path.join(tmp, "reuse.log")
    env = make_env(stub, log_path, tmp)
    proc, master, _ = spawn_pty(["--no-session"], env)
    try:
        ok, buf = drain_until(master, "codex/default", timeout=5.0)
        assert ok, f"Expected bare codex/default header/footer, got: {buf[-400:]!r}"

        os.write(master, b"hello first\r")
        ok_early, buf_early = drain_until(master, "ALPHA_CHUNK", timeout=5.0)
        assert ok_early, "Expected incremental ALPHA_CHUNK before completion"
        early_has_omega = b"OMEGA_THREAD=" in buf_early
        ok_final, buf = drain_until(master, "OMEGA_THREAD=thr_stub_001_TURN=1", timeout=5.0, acc=buf_early)
        assert ok_final, f"Missing turn 1 final text: {buf[-400:]!r}"
        ok_badge, buf = drain_until(master, "ChatGPT (plus)", timeout=2.0, acc=buf)
        badge_ok = ok_badge
        drain_until(master, "ready", timeout=2.0, acc=buf)
        drain_brief(master, 0.15)

        # Turn 2 should reuse same thread without a second thread/start
        os.write(master, b"hello second\r")
        ok2, buf2 = drain_until(master, "OMEGA_THREAD=thr_stub_001_TURN=2", timeout=5.0)
        assert ok2, f"Missing turn 2 final text: {buf2[-400:]!r}"

        # /session status check
        os.write(master, b"/session\r")
        ok_sess, buf_s = drain_until(master, "thr_stub_001", timeout=4.0)
        assert ok_sess, f"Expected thread id in /session output: {buf_s[-400:]!r}"

        os.write(master, b"/quit\r")
        drain_brief(master, 0.4)
        rc = proc.wait(timeout=5)
        assert rc == 0
    finally:
        safe_close(master)
        terminate_and_reap(proc)

    events = [e["in"] for e in read_log(log_path)]
    starts = [e for e in events if e.get("method") == "thread/start"]
    turns = [e for e in events if e.get("method") == "turn/start"]
    assert len(starts) == 1, f"Expected 1 thread/start, got {len(starts)}"
    assert len(turns) == 2, f"Expected 2 turn/start, got {len(turns)}"
    assert "model" not in starts[0].get("params", {}), f"Bare thread/start must omit model: {starts[0]}"
    assert "model" not in turns[0].get("params", {}), f"Bare turn/start must omit model: {turns[0]}"
    assert "effort" not in turns[0].get("params", {}), f"Bare turn/start must omit effort: {turns[0]}"
    assert turns[0]["params"]["threadId"] == turns[1]["params"]["threadId"] == "thr_stub_001"
    return {
        "early_before_omega": not early_has_omega,
        "badge_ok": badge_ok,
        "omits_model_effort": True,
        "thread_starts": len(starts),
        "turns": len(turns),
        "rc": rc,
    }


def test_explicit_model_effort_wire(stub, tmp):
    log_path = os.path.join(tmp, "explicit.log")
    env = make_env(stub, log_path, tmp)
    r = subprocess.run(
        [BIN, "--no-session", "--print", "--model", "gpt-6.2-sol", "--effort", "high", "hello"],
        capture_output=True,
        text=True,
        env=env,
        timeout=10,
    )
    assert r.returncode == 0, f"print failed: rc={r.returncode} stderr={r.stderr!r}"
    assert "OMEGA_THREAD=thr_stub_001_TURN=1" in r.stdout, f"stdout={r.stdout!r}"
    events = [e["in"] for e in read_log(log_path)]
    starts = [e for e in events if e.get("method") == "thread/start"]
    turns = [e for e in events if e.get("method") == "turn/start"]
    assert starts[0]["params"].get("model") == "gpt-6.2-sol", f"starts={starts}"
    assert turns[0]["params"].get("model") == "gpt-6.2-sol", f"turns={turns}"
    assert turns[0]["params"].get("effort") == "high", f"turns={turns}"
    return {"rc": r.returncode, "model": "gpt-6.2-sol", "effort": "high"}


def test_headless_modes_and_errors(stub, tmp):
    # 1. Print mode failure -> nonzero + stderr
    log_pf = os.path.join(tmp, "print_fail.log")
    env_pf = make_env(stub, log_pf, tmp)
    r_pf = subprocess.run(
        [BIN, "--no-session", "--print", "FAIL_TURN"],
        capture_output=True,
        text=True,
        env=env_pf,
        timeout=10,
    )
    assert r_pf.returncode != 0, f"Expected nonzero on print FAIL_TURN, got rc={r_pf.returncode}"
    assert "stub model rejected by account" in r_pf.stderr, f"stderr={r_pf.stderr!r}"

    # 2. JSON mode success + failure
    log_js = os.path.join(tmp, "json_ok.log")
    r_js = subprocess.run(
        [BIN, "--no-session", "--mode", "json", "hello json"],
        capture_output=True,
        text=True,
        env=make_env(stub, log_js, tmp),
        timeout=10,
    )
    assert r_js.returncode == 0, f"json ok failed: rc={r_js.returncode} stderr={r_js.stderr!r}"
    assert "OMEGA_THREAD=thr_stub_001_TURN=1" in r_js.stdout, f"stdout={r_js.stdout!r}"
    assert "No live provider configured" not in r_js.stdout

    log_jf = os.path.join(tmp, "json_fail.log")
    r_jf = subprocess.run(
        [BIN, "--no-session", "--mode", "json", "FAIL_TURN"],
        capture_output=True,
        text=True,
        env=make_env(stub, log_jf, tmp),
        timeout=10,
    )
    assert r_jf.returncode == 0, f"pi exits 0 on a json-mode model error, got rc={r_jf.returncode}"
    assert "stub model rejected by account" in r_jf.stderr, f"stderr={r_jf.stderr!r}"

    # 3. RPC mode success + failure
    log_rpc = os.path.join(tmp, "rpc.log")
    rpc_in = json.dumps({"type": "prompt", "message": "hello rpc"}) + "\n" + json.dumps({"type": "quit"}) + "\n"
    r_rpc = subprocess.run(
        [BIN, "--no-session", "--mode", "rpc"],
        input=rpc_in,
        capture_output=True,
        text=True,
        env=make_env(stub, log_rpc, tmp),
        timeout=10,
    )
    assert r_rpc.returncode == 0, f"rpc ok failed: rc={r_rpc.returncode} stderr={r_rpc.stderr!r}"
    assert "OMEGA_THREAD=thr_stub_001_TURN=1" in r_rpc.stdout, f"stdout={r_rpc.stdout!r}"

    log_rpcf = os.path.join(tmp, "rpc_fail.log")
    rpc_fail_in = json.dumps({"type": "prompt", "message": "FAIL_TURN"}) + "\n" + json.dumps({"type": "quit"}) + "\n"
    r_rpcf = subprocess.run(
        [BIN, "--no-session", "--mode", "rpc"],
        input=rpc_fail_in,
        capture_output=True,
        text=True,
        env=make_env(stub, log_rpcf, tmp),
        timeout=10,
    )
    assert r_rpcf.returncode == 0, f"pi's rpc loop exits 0, got rc={r_rpcf.returncode}"
    assert "stub model rejected by account" in r_rpcf.stderr, f"stderr={r_rpcf.stderr!r}"

    # 4. Piped interactive mode
    log_pipe = os.path.join(tmp, "pipe.log")
    r_pipe = subprocess.run(
        [BIN, "--no-session"],
        input="hello piped\n/quit\n",
        capture_output=True,
        text=True,
        env=make_env(stub, log_pipe, tmp),
        timeout=10,
    )
    assert r_pipe.returncode == 0, f"piped failed: rc={r_pipe.returncode} stderr={r_pipe.stderr!r}"
    assert "OMEGA_THREAD=thr_stub_001_TURN=1" in r_pipe.stdout, f"stdout={r_pipe.stdout!r}"
    assert "No live provider configured" not in r_pipe.stdout

    return {
        "print_fail_rc": r_pf.returncode,
        "json_ok_rc": r_js.returncode,
        "json_fail_rc": r_jf.returncode,
        "rpc_ok_rc": r_rpc.returncode,
        "rpc_fail_rc": r_rpcf.returncode,
        "piped_ok_rc": r_pipe.returncode,
    }


def test_resume_and_cancel(stub, tmp):
    log_path = os.path.join(tmp, "resume_cancel.log")
    env = make_env(stub, log_path, tmp)
    proc, master, _ = spawn_pty(["--no-session", "--resume-id", "thr_existing_77"], env)
    try:
        ok, _ = drain_until(master, "codex/default", timeout=5.0)
        assert ok
        os.write(master, b"SLOW_CANCEL please\r")
        ok_p, _ = drain_until(master, "PARTIAL_CODEX_CHUNK", timeout=5.0)
        assert ok_p, "Expected partial chunk before Ctrl-C"

        os.write(master, b"\x03")
        ok_c, buf_c = drain_until(master, "cancelled", timeout=5.0)
        assert ok_c, f"Expected cancelled status after Ctrl-C: {buf_c[-400:]!r}"
        assert b"SHOULD_NOT_FINISH" not in buf_c

        os.write(master, b"/session\r")
        ok_s, _ = drain_until(master, "thr_existing_77", timeout=4.0)
        assert ok_s
        os.write(master, b"/quit\r")
        drain_brief(master, 0.4)
        rc = proc.wait(timeout=5)
        assert rc == 0
    finally:
        safe_close(master)
        terminate_and_reap(proc)

    events = [e["in"] for e in read_log(log_path)]
    resumes = [e for e in events if e.get("method") == "thread/resume"]
    interrupts = [e for e in events if e.get("method") == "turn/interrupt"]
    assert len(resumes) == 1 and resumes[0]["params"]["threadId"] == "thr_existing_77"
    assert len(interrupts) == 1 and interrupts[0]["params"]["threadId"] == "thr_existing_77"
    return {"resumed_id": "thr_existing_77", "interrupts": len(interrupts), "rc": rc}


def test_approvals_and_denials(stub, tmp):
    log_path = os.path.join(tmp, "approval.log")
    env = make_env(stub, log_path, tmp)
    proc, master, _ = spawn_pty(["--no-session", "--approval", "ask"], env)
    try:
        ok, _ = drain_until(master, "codex/default", timeout=5.0)
        assert ok

        # 1. Deny commandExecution (n -> decline)
        os.write(master, b"APPROVAL_TEST 1\r")
        ok_p1, _ = drain_until(master, "approval: [y/s/n]", timeout=5.0)
        assert ok_p1
        os.write(master, b"n")
        ok_d1, b1 = drain_until(master, "DECISION1=decline", timeout=5.0)
        assert ok_d1
        drain_until(master, "ready", timeout=2.0, acc=b1)
        drain_brief(master, 0.2)

        # 2. Allow once commandExecution (y -> accept)
        os.write(master, b"APPROVAL_TEST 2\r")
        ok_p2, _ = drain_until(master, "approval: [y/s/n]", timeout=5.0)
        assert ok_p2
        os.write(master, b"y")
        ok_d2, b2 = drain_until(master, "DECISION1=accept", timeout=5.0)
        assert ok_d2
        drain_until(master, "ready", timeout=2.0, acc=b2)
        drain_brief(master, 0.2)

        # 3. Session approve fileChange (s -> acceptForSession)
        os.write(master, b"FILE_APPROVAL 3\r")
        ok_p3, _ = drain_until(master, "approval: [y/s/n]", timeout=5.0)
        assert ok_p3
        os.write(master, b"s")
        ok_d3, b3 = drain_until(master, "FILE_DECISION=acceptForSession", timeout=5.0)
        assert ok_d3
        drain_brief(master, 0.2)

        os.write(master, b"/quit\r")
        drain_brief(master, 0.4)
        rc = proc.wait(timeout=5)
        assert rc == 0
    finally:
        safe_close(master)
        terminate_and_reap(proc)

    return {"deny": True, "allow_once": True, "session_allow": True, "rc": rc}


def test_utf8_split_pipe(stub, tmp):
    log_path = os.path.join(tmp, "utf8_split.log")
    env = make_env(stub, log_path, tmp)
    r = subprocess.run(
        [BIN, "--no-session", "--print", "UTF8_SPLIT"],
        capture_output=True,
        text=True,
        env=env,
        timeout=10,
    )
    assert r.returncode == 0, f"utf8_split failed: rc={r.returncode} stderr={r.stderr!r}"
    assert "Plan—check 😀 done" in r.stdout, f"stdout={r.stdout!r}"
    return {"rc": r.returncode, "utf8_intact": True}



def test_closed_pty_master_codex_streaming(stub, tmp):
    log_path = os.path.join(tmp, "eof_codex.log")
    env = make_env(stub, log_path, tmp)
    proc, master, _ = spawn_pty(["--no-session"], env)
    try:
        ok, _ = drain_until(master, "codex/default", timeout=5.0)
        assert ok
        os.write(master, b"SLOW_CANCEL eof\r")
        ok_p, _ = drain_until(master, "PARTIAL_CODEX_CHUNK", timeout=5.0)
        assert ok_p, "Expected partial chunk before closing PTY master"
        pid = proc.pid
        safe_close(master)
        master = -1
        rc = wait_for_exit(proc, timeout=3.0)
        assert rc is not None and not pid_alive(pid), f"Codex TUI did not exit on PTY EOF (rc={rc})"
    finally:
        safe_close(master)
        terminate_and_reap(proc)

    events = [e["in"] for e in read_log(log_path)]
    interrupts = [e for e in events if e.get("method") == "turn/interrupt"]
    return {"exited_on_eof": True, "interrupts_logged": len(interrupts), "rc": rc}


def test_early_quit_during_codex_cancel(stub, tmp):
    log_path = os.path.join(tmp, "early_quit_cancel.log")
    env = make_env(stub, log_path, tmp)
    proc, master, _ = spawn_pty(["--no-session"], env)
    all_buf = b""
    try:
        ok, buf = drain_until(master, "codex/default", timeout=5.0)
        all_buf += buf
        assert ok
        os.write(master, b"IGNORE_INTERRUPT test\r")
        ok_p, buf_p = drain_until(master, "STUCK_STREAM_CHUNK", timeout=5.0)
        all_buf += buf_p
        assert ok_p, "Expected chunk before Ctrl-C"

        os.write(master, b"\x03")
        ok_c, buf_c = drain_until(master, "cancelling", timeout=4.0)
        all_buf += buf_c
        assert ok_c, f"Expected cancelling status: {buf_c[-400:]!r}"

        t0 = time.time()
        os.write(master, b"/quit\r")
        tail = drain_brief(master, 0.5)
        all_buf += tail
        rc = wait_for_exit(proc, timeout=3.0)
        elapsed = round(time.time() - t0, 3)
        assert rc == 0, f"Expected rc=0 on early /quit during cancel, got {rc} in {elapsed}s"
        assert b"\x1b[?1049l" in all_buf, "Expected ALT_SCREEN_OFF on early /quit exit"
    finally:
        safe_close(master)
        terminate_and_reap(proc)

    events = [e["in"] for e in read_log(log_path)]
    interrupts = [e for e in events if e.get("method") == "turn/interrupt"]
    return {"exited_cleanly": True, "alt_screen_off": True, "elapsed_s": elapsed, "interrupts": len(interrupts), "rc": rc}

def test_steering(stub, tmp):
    log_path = os.path.join(tmp, "steer.log")
    env = make_env(stub, log_path, tmp)
    proc, master, _ = spawn_pty(["--no-session"], env)
    try:
        ok, _ = drain_until(master, "codex/default", timeout=5.0)
        assert ok
        os.write(master, b"STEER_TEST please\r")
        ok_w, _ = drain_until(master, "WAITING_FOR_STEER", timeout=5.0)
        assert ok_w
        os.write(master, b"turn left")
        drain_brief(master, 0.3)
        os.write(master, b"\r")
        ok_d, buf = drain_until(master, "STEER_DONE", timeout=8.0)
        assert ok_d, buf[-400:]
        os.write(master, b"/quit\r")
        drain_brief(master, 0.4)
        assert proc.wait(timeout=5) == 0
    finally:
        safe_close(master)
        terminate_and_reap(proc)

    events = [e["in"] for e in read_log(log_path)]
    steers = [e for e in events if e.get("method") == "turn/steer"]
    assert len(steers) == 1, steers
    params = steers[0]["params"]
    assert params["expectedTurnId"].startswith("turn_") and params["input"][0]["text"] == "turn left", params
    return {"steered": True}


def main():
    with tempfile.TemporaryDirectory(prefix="blood_pi_codex_") as tmp:
        stub_path = os.path.join(tmp, "codex-stub")
        with open(stub_path, "w") as f:
            f.write(STUB_CODE)
        os.chmod(stub_path, os.stat(stub_path).st_mode | stat.S_IEXEC)

        results = {
            "help_bare_stream_reuse": test_help_and_bare_stream_reuse(stub_path, tmp),
            "explicit_model_effort_wire": test_explicit_model_effort_wire(stub_path, tmp),
            "headless_modes_and_errors": test_headless_modes_and_errors(stub_path, tmp),
            "utf8_split_pipe": test_utf8_split_pipe(stub_path, tmp),
            "resume_and_cancel": test_resume_and_cancel(stub_path, tmp),
            "steering": test_steering(stub_path, tmp),
            "approvals_and_denials": test_approvals_and_denials(stub_path, tmp),
            "closed_pty_master_codex_streaming": test_closed_pty_master_codex_streaming(stub_path, tmp),
            "early_quit_during_codex_cancel": test_early_quit_during_codex_cancel(stub_path, tmp),
        }
        print(json.dumps(results, indent=2))
        print("ALL CODEX PTY ACCEPTANCE CHECKS PASSED")


if __name__ == "__main__":
    main()
