#!/usr/bin/env python3
"""Focused acceptance suite for:
  1. Saved thread resume & fork (parent is not mutated; both remain usable)
  2. /approval ask|allow|deny wire semantics (on-request / never / untrusted)
     and ensuring unexpected requestApproval under allow/never is DECLINED
     in both TTY and non-TTY modes (never auto-accepted)
  3. Cancellation (Ctrl-C -> turn/interrupt) and child process cleanup
     (stub child PID is terminated & reaped on /quit and PTY EOF)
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
STATE_PATH = os.environ.get("CODEX_STUB_STATE", "")
PID_PATH = os.environ.get("CODEX_STUB_PID", "")

if PID_PATH:
    with open(PID_PATH, "a") as f:
        f.write(f"{os.getpid()}\n")

def log(obj):
    if LOG_PATH:
        with open(LOG_PATH, "a") as f:
            f.write(json.dumps(obj) + "\n")

def load_state():
    if STATE_PATH and os.path.exists(STATE_PATH):
        with open(STATE_PATH) as f:
            return json.load(f)
    return {"threads": {}, "next_num": 1}

def save_state(st):
    if STATE_PATH:
        with open(STATE_PATH, "w") as f:
            json.dump(st, f)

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

turn_count = 0
active_tid = ""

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
    params = msg.get("params", {}) or {}

    if method == "initialize":
        send({"id": req_id, "result": {"userAgent": "codex-stub/0.180.0"}})
    elif method == "initialized":
        continue
    elif method == "account/read":
        send({"id": req_id, "result": {"account": {"type": "chatgpt", "planType": "plus"}}})
    elif method == "thread/start":
        st = load_state()
        tid = f"thr_p_{st['next_num']}"
        st["next_num"] += 1
        st["threads"][tid] = {"history": [], "parent": None, "policy": params.get("approvalPolicy")}
        save_state(st)
        active_tid = tid
        send({"id": req_id, "result": {"thread": {"id": tid}}})
    elif method == "thread/resume":
        tid = params.get("threadId", "")
        st = load_state()
        if tid not in st["threads"]:
            send({"id": req_id, "error": {"code": -32600, "message": f"no rollout found for thread id {tid}"}})
        else:
            active_tid = tid
            if "approvalPolicy" in params:
                st["threads"][tid]["policy"] = params["approvalPolicy"]
                save_state(st)
            send({"id": req_id, "result": {"thread": {"id": tid}}})
    elif method == "thread/fork":
        src = params.get("threadId", "")
        st = load_state()
        if src not in st["threads"]:
            send({"id": req_id, "error": {"code": -32600, "message": f"no rollout found for thread id {src}"}})
        else:
            new_tid = f"thr_f_{st['next_num']}"
            st["next_num"] += 1
            st["threads"][new_tid] = {
                "history": list(st["threads"][src]["history"]),
                "parent": src,
                "policy": params.get("approvalPolicy", st["threads"][src].get("policy")),
            }
            save_state(st)
            active_tid = new_tid
            send({"id": req_id, "result": {"thread": {"id": new_tid}}})
    elif method == "turn/start":
        turn_count += 1
        tid = params.get("threadId", active_tid)
        prompt = "".join(it.get("text", "") for it in params.get("input", []) if it.get("type") == "text")
        st = load_state()
        if tid in st["threads"]:
            st["threads"][tid]["history"].append(prompt)
            if "approvalPolicy" in params:
                st["threads"][tid]["policy"] = params["approvalPolicy"]
            save_state(st)
        turn_id = f"turn_{turn_count}"
        send({"id": req_id, "result": {"turn": {"id": turn_id, "status": "inProgress"}}})

        if "UNEXPECTED_CMD_APPROVAL" in prompt:
            send({
                "id": 801,
                "method": "item/commandExecution/requestApproval",
                "params": {"command": "rm -rf /tmp/should_not_run", "cwd": "/tmp", "reason": "unexpected escalation"},
            })
            resp = json.loads(sys.stdin.readline().strip())
            log({"in": resp})
            dec = resp.get("result", {}).get("decision", "decline")
            send({"method": "item/agentMessage/delta", "params": {"delta": f"CMD_DECISION={dec}"}})
            send({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 5, "outputTokens": 3}}}})
        elif "UNEXPECTED_FILE_APPROVAL" in prompt:
            send({
                "id": 802,
                "method": "item/fileChange/requestApproval",
                "params": {"changes": [{"path": "secret.txt", "kind": "update"}], "reason": "unexpected write"},
            })
            resp = json.loads(sys.stdin.readline().strip())
            log({"in": resp})
            dec = resp.get("result", {}).get("decision", "decline")
            send({"method": "item/agentMessage/delta", "params": {"delta": f"FILE_DECISION={dec}"}})
            send({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 5, "outputTokens": 3}}}})
        elif "SLOW_HANG" in prompt:
            send({"method": "item/agentMessage/delta", "params": {"delta": "PARTIAL_WAIT "}})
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
                            break
                    except Exception:
                        pass
        else:
            hist_len = len(st["threads"].get(tid, {}).get("history", []))
            send({"method": "item/agentMessage/delta", "params": {"delta": f"TID={tid} HIST={hist_len} POL={st['threads'].get(tid, {}).get('policy')}"}})
            send({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 4, "outputTokens": 4}}}})
"""


def set_winsize(fd, rows=24, cols=110):
    fcntl.ioctl(fd, termios.TIOCSWINSZ, (rows).to_bytes(2, "little") + (cols).to_bytes(2, "little") + b"\x00\x00\x00\x00")


def spawn_pty(args, env, rows=24, cols=110):
    master, slave = pty.openpty()
    set_winsize(slave, rows, cols)
    proc = subprocess.Popen(
        [BIN, "--no-approve"] + args, stdin=slave, stdout=slave, stderr=slave,
        env=env, close_fds=True, start_new_session=True,
    )
    safe_close(slave)
    return proc, master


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


def make_env(stub_path, log_path, state_path, pid_path, home_dir):
    env = os.environ.copy()
    env["BLOOD_PI_CODEX_BIN"] = stub_path
    env["CODEX_STUB_LOG"] = log_path
    env["CODEX_STUB_STATE"] = state_path
    env["CODEX_STUB_PID"] = pid_path
    env["HOME"] = home_dir
    # These runs start inside the repository; say up front that no project files load.
    for sub in (os.path.join(".pi", "agent"), "agent"):
        os.makedirs(os.path.join(home_dir, sub), exist_ok=True)
        with open(os.path.join(home_dir, sub, "trust.json"), "w") as f:
            f.write('{"%s": false}' % os.path.realpath(os.getcwd()))
    env["PI_CODING_AGENT_DIR"] = os.path.join(home_dir, "agent")
    env["NO_COLOR"] = "1"
    for k in ["ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "OLLAMA_HOST", "BLOOD_PI_STREAM_CMD", "OPENAI_BASE_URL"]:
        env.pop(k, None)
    return env


def read_log(path):
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def read_pids(path):
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return [int(line.strip()) for line in f if line.strip().isdigit()]


def wait_pids_dead(pids, timeout=3.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if all(not pid_alive(p) for p in pids):
            return True
        time.sleep(0.05)
    return all(not pid_alive(p) for p in pids)


def test_fork_does_not_mutate_parent_and_both_usable(stub, tmp):
    sess_dir = os.path.join(tmp, "sessions_fork")
    os.makedirs(sess_dir, exist_ok=True)
    log_path = os.path.join(tmp, "fork.log")
    state_path = os.path.join(tmp, "fork_state.json")
    pid_path = os.path.join(tmp, "fork.pids")
    env = make_env(stub, log_path, state_path, pid_path, tmp)

    # 1. Start parent session with one turn
    r1 = subprocess.run(
        [BIN, "--provider", "codex", "--session-dir", sess_dir, "--session-id", "parent-s", "--print", "PARENT_MSG_1"],
        capture_output=True, text=True, env=env, timeout=10,
    )
    assert r1.returncode == 0, r1.stderr
    assert "TID=thr_p_1 HIST=1" in r1.stdout, r1.stdout

    # 2. Fork from parent-s -> new session should call thread/fork and get thr_f_2
    r2 = subprocess.run(
        [BIN, "--provider", "codex", "--session-dir", sess_dir, "--fork", "parent-s", "--session-id", "child-s", "--print", "CHILD_MSG_1"],
        capture_output=True, text=True, env=env, timeout=10,
    )
    assert r2.returncode == 0, r2.stderr
    assert "TID=thr_f_2 HIST=2" in r2.stdout, r2.stdout

    # Check parent thread was NOT mutated by child turn
    st = json.loads(Path(state_path).read_text())
    assert st["threads"]["thr_p_1"]["history"] == ["PARENT_MSG_1"], st["threads"]["thr_p_1"]
    assert st["threads"]["thr_f_2"]["history"] == ["PARENT_MSG_1", "CHILD_MSG_1"], st["threads"]["thr_f_2"]
    assert st["threads"]["thr_f_2"]["parent"] == "thr_p_1"

    # 3. Continue parent-s -> thread/resume thr_p_1, still usable and independent
    r3 = subprocess.run(
        [BIN, "--provider", "codex", "--session-dir", sess_dir, "--session", "parent-s", "--print", "PARENT_MSG_2"],
        capture_output=True, text=True, env=env, timeout=10,
    )
    assert r3.returncode == 0, r3.stderr
    assert "TID=thr_p_1 HIST=2" in r3.stdout, r3.stdout

    # 4. Continue child-s -> thread/resume thr_f_2, still usable and independent
    r4 = subprocess.run(
        [BIN, "--provider", "codex", "--session-dir", sess_dir, "--session", "child-s", "--print", "CHILD_MSG_2"],
        capture_output=True, text=True, env=env, timeout=10,
    )
    assert r4.returncode == 0, r4.stderr
    assert "TID=thr_f_2 HIST=3" in r4.stdout, r4.stdout

    st_final = json.loads(Path(state_path).read_text())
    assert st_final["threads"]["thr_p_1"]["history"] == ["PARENT_MSG_1", "PARENT_MSG_2"]
    assert st_final["threads"]["thr_f_2"]["history"] == ["PARENT_MSG_1", "CHILD_MSG_1", "CHILD_MSG_2"]
    assert wait_pids_dead(read_pids(pid_path)), f"Orphan stub pids: {read_pids(pid_path)}"
    return {"parent_id": "thr_p_1", "fork_id": "thr_f_2", "parent_unmutated": True, "both_resumable": True, "children_reaped": True}


def test_allow_never_declines_unexpected_requests_nontty(stub, tmp):
    log_path = os.path.join(tmp, "never_nontty.log")
    state_path = os.path.join(tmp, "never_nontty_state.json")
    pid_path = os.path.join(tmp, "never_nontty.pids")
    env = make_env(stub, log_path, state_path, pid_path, tmp)

    # allow (wire: never) + unexpected commandExecution requestApproval -> MUST decline
    r_cmd = subprocess.run(
        [BIN, "--provider", "codex", "--no-session", "--approval", "allow", "--print", "UNEXPECTED_CMD_APPROVAL"],
        capture_output=True, text=True, env=env, timeout=10,
    )
    assert r_cmd.returncode == 0, r_cmd.stderr
    assert "CMD_DECISION=decline" in r_cmd.stdout, f"Unexpected auto-approve! stdout={r_cmd.stdout!r}"

    # allow (wire: never) + unexpected fileChange requestApproval -> MUST decline
    r_file = subprocess.run(
        [BIN, "--provider", "codex", "--no-session", "--approval", "allow", "--print", "UNEXPECTED_FILE_APPROVAL"],
        capture_output=True, text=True, env=env, timeout=10,
    )
    assert r_file.returncode == 0, r_file.stderr
    assert "FILE_DECISION=decline" in r_file.stdout, f"Unexpected auto-approve! stdout={r_file.stdout!r}"

    # deny (wire: untrusted) + unexpected commandExecution requestApproval -> MUST decline
    r_deny = subprocess.run(
        [BIN, "--provider", "codex", "--no-session", "--approval", "deny", "--print", "UNEXPECTED_CMD_APPROVAL"],
        capture_output=True, text=True, env=env, timeout=10,
    )
    assert r_deny.returncode == 0, r_deny.stderr
    assert "CMD_DECISION=decline" in r_deny.stdout, r_deny.stdout

    # ask (wire: on-request) in non-tty -> MUST decline
    r_ask = subprocess.run(
        [BIN, "--provider", "codex", "--no-session", "--approval", "ask", "--print", "UNEXPECTED_CMD_APPROVAL"],
        capture_output=True, text=True, env=env, timeout=10,
    )
    assert r_ask.returncode == 0, r_ask.stderr
    assert "CMD_DECISION=decline" in r_ask.stdout, r_ask.stdout

    starts = [e["in"] for e in read_log(log_path) if e["in"].get("method") == "thread/start"]
    policies = [s["params"].get("approvalPolicy") for s in starts]
    assert policies == ["never", "never", "untrusted", "on-request"], f"policies={policies}"
    assert wait_pids_dead(read_pids(pid_path)), f"Orphan stub pids: {read_pids(pid_path)}"
    return {"wire_policies": policies, "unexpected_cmd_declined": True, "unexpected_file_declined": True, "children_reaped": True}


def test_allow_never_tty_and_mid_session_switch_and_cleanup(stub, tmp):
    log_path = os.path.join(tmp, "never_tty.log")
    state_path = os.path.join(tmp, "never_tty_state.json")
    pid_path = os.path.join(tmp, "never_tty.pids")
    env = make_env(stub, log_path, state_path, pid_path, tmp)

    proc, master = spawn_pty(["--provider", "codex", "--no-session"], env)
    try:
        ok, _ = drain_until(master, "codex/default", timeout=5.0)
        assert ok

        # 1. Switch to /approval allow mid-session -> turn/start carries approvalPolicy="never"
        os.write(master, b"/approval allow\r")
        ok_a, _ = drain_until(master, "ApprovalPolicy.AllowAll", timeout=4.0)
        assert ok_a

        os.write(master, b"UNEXPECTED_CMD_APPROVAL\r")
        ok_d, buf_d = drain_until(master, "CMD_DECISION=decline", timeout=5.0)
        assert ok_d, f"Expected decline under allow/never in TTY: {buf_d[-500:]!r}"
        assert b"unexpected request under allow/never policy" in buf_d, f"Missing explanatory message: {buf_d[-600:]!r}"

        # 2. Switch to /approval deny mid-session -> turn/start carries approvalPolicy="untrusted"
        os.write(master, b"/approval deny\r")
        ok_dn, _ = drain_until(master, "ApprovalPolicy.DenyMutating", timeout=4.0)
        assert ok_dn
        os.write(master, b"UNEXPECTED_FILE_APPROVAL\r")
        ok_fd, _ = drain_until(master, "FILE_DECISION=decline", timeout=5.0)
        assert ok_fd

        # 3. Cancel in-flight turn via Ctrl-C -> turn/interrupt
        os.write(master, b"SLOW_HANG\r")
        ok_p, _ = drain_until(master, "PARTIAL_WAIT", timeout=5.0)
        assert ok_p
        os.write(master, b"\x03")
        ok_c, _ = drain_until(master, "cancelled", timeout=5.0)
        assert ok_c

        # 4. Clean /quit -> child PID reaped
        os.write(master, b"/quit\r")
        rc = wait_for_exit(proc, timeout=5.0)
        assert rc == 0, f"rc={rc}"
    finally:
        safe_close(master)
        terminate_and_reap(proc)

    events = [e["in"] for e in read_log(log_path)]
    starts = [e for e in events if e.get("method") == "thread/start"]
    turns = [e for e in events if e.get("method") == "turn/start"]
    start_pols = [st["params"].get("approvalPolicy") for st in starts]
    turn_pols = [t["params"].get("approvalPolicy") for t in turns]
    assert start_pols == ["never"], f"Expected thread/start approvalPolicy=['never'], got: {start_pols}"
    assert "untrusted" in turn_pols, f"Expected untrusted in turn/start policies: {turn_pols}"
    interrupts = [e for e in events if e.get("method") == "turn/interrupt"]
    assert len(interrupts) == 1, f"Expected 1 turn/interrupt, got {len(interrupts)}"
    pids = read_pids(pid_path)
    assert len(pids) == 1 and wait_pids_dead(pids), f"Expected child reaped, pids={pids}"
    return {"start_policies": start_pols, "turn_policies": turn_pols, "interrupts": len(interrupts), "child_reaped": True, "rc": rc}


def main():
    with tempfile.TemporaryDirectory(prefix="blood_pi_aprfork_") as tmp:
        stub_path = os.path.join(tmp, "codex-stub")
        with open(stub_path, "w") as f:
            f.write(STUB_CODE)
        os.chmod(stub_path, os.stat(stub_path).st_mode | stat.S_IEXEC)

        results = {
            "fork_non_mutation_and_reuse": test_fork_does_not_mutate_parent_and_both_usable(stub_path, tmp),
            "allow_never_declines_unexpected_nontty": test_allow_never_declines_unexpected_requests_nontty(stub_path, tmp),
            "allow_never_tty_switch_and_cleanup": test_allow_never_tty_and_mid_session_switch_and_cleanup(stub_path, tmp),
        }
        print(json.dumps(results, indent=2))
        print("CODEX_APPROVAL_FORK_CLEANUP_ALL_OK")


if __name__ == "__main__":
    main()
