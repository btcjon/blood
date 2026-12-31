#!/usr/bin/env python3
"""Focused PTY acceptance checks for /fork and /tree selectors."""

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
from pty_cleanup import safe_close, terminate_and_reap

ROOT = Path(__file__).resolve().parent.parent
BIN = str(ROOT / "blood-pi")

STUB_CODE = r"""#!/usr/bin/env python3
import json
import os
import select
import sys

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

thread_id = "thr_parent_001"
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
        thread_id = "thr_parent_001"
        send({"id": req_id, "result": {"thread": {"id": thread_id}}})
    elif method == "thread/resume":
        thread_id = msg.get("params", {}).get("threadId", "thr_resumed")
        send({"id": req_id, "result": {"thread": {"id": thread_id}}})
    elif method == "thread/fork":
        thread_id = "thr_fork_002"
        send({"id": req_id, "result": {"thread": {"id": thread_id}}})
    elif method == "turn/start":
        turn_count += 1
        params = msg.get("params", {})
        tid = params.get("threadId", thread_id)
        turn_id = f"turn_{turn_count}"
        send({"id": req_id, "result": {"turn": {"id": turn_id, "status": "inProgress"}}})
        send({"method": "item/agentMessage/delta", "params": {"delta": f"REPLY_{tid}_{turn_id}"}})
        send({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 5, "outputTokens": 3}}}})
"""


def set_winsize(fd, rows, cols):
    fcntl.ioctl(fd, termios.TIOCSWINSZ, (rows).to_bytes(2, "little") + (cols).to_bytes(2, "little") + b"\x00\x00\x00\x00")


def spawn_pty(args, env, rows=28, cols=110):
    master, slave = pty.openpty()
    set_winsize(slave, rows, cols)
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
    return proc, master


def drain_until(master, needle, timeout=5.0, acc=b""):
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
    env["PI_CODING_AGENT_DIR"] = os.path.join(home_dir, "agent")
    env["NO_COLOR"] = "1"
    for k in ["ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "OLLAMA_HOST", "BLOOD_PI_STREAM_CMD", "OPENAI_BASE_URL"]:
        env.pop(k, None)
    return env


def test_fork_selector_creates_new_session_and_forwards_before_turn_id(stub, tmp):
    sess_dir = os.path.join(tmp, "sessions_fork")
    os.makedirs(sess_dir, exist_ok=True)
    log_path = os.path.join(tmp, "fork.log")
    env = make_env(stub, log_path, tmp)
    proc, master = spawn_pty(["--session-dir", sess_dir, "--session-id", "parent-sess"], env)
    all_buf = b""
    try:
        ok, buf = drain_until(master, "codex/default", timeout=5.0)
        all_buf += buf
        assert ok, f"Missing codex/default: {buf[-400:]!r}"

        os.write(master, b"FIRST_PROMPT\r")
        ok1, buf1 = drain_until(master, "REPLY_thr_parent_001_turn_1", timeout=5.0)
        all_buf += buf1
        assert ok1, f"Missing turn 1 reply: {buf1[-400:]!r}"
        drain_brief(master, 0.15)

        os.write(master, b"SECOND_PROMPT\r")
        ok2, buf2 = drain_until(master, "REPLY_thr_parent_001_turn_2", timeout=5.0)
        all_buf += buf2
        assert ok2, f"Missing turn 2 reply: {buf2[-400:]!r}"
        drain_brief(master, 0.15)

        # Open /fork selector (defaults to last user message: SECOND_PROMPT)
        os.write(master, b"/fork\r")
        ok_f, buf_f = drain_until(master, "fork from user message (2/2)", timeout=4.0)
        all_buf += buf_f
        assert ok_f, f"Missing /fork selector header: {buf_f[-500:]!r}"

        # Move Up to FIRST_PROMPT (1/2) and select with Enter
        os.write(master, b"\x1b[A")
        ok_up, buf_up = drain_until(master, "fork from user message (1/2)", timeout=4.0)
        all_buf += buf_up
        assert ok_up, f"Expected /fork selection to move to 1/2: {buf_up[-500:]!r}"

        os.write(master, b"\r")
        ok_sel, buf_sel = drain_until(master, "Forked 'parent-sess' -> 'parent-sess-fork-1'", timeout=4.0)
        all_buf += buf_sel
        assert ok_sel, f"Expected fork confirmation: {buf_sel[-600:]!r}"
        # Selected prompt text should be placed in the editor
        ok_pre, buf_pre = drain_until(master, "π › FIRST_PROMPT", timeout=4.0, acc=buf_sel)
        all_buf += buf_pre
        assert ok_pre, f"Expected selected text in editor: {buf_pre[-400:]!r}"

        # Submit the prefilled prompt (with Enter) to trigger thread/fork on Codex backend
        os.write(master, b"\r")
        ok_after, buf_after = drain_until(master, "REPLY_thr_fork_002_turn_1", timeout=5.0)
        all_buf += buf_after
        assert ok_after, f"Expected reply on forked thread: {buf_after[-600:]!r}"

        os.write(master, b"/quit\r")
        tail = drain_brief(master, 0.4)
        all_buf += tail
        rc = proc.wait(timeout=5)
        assert rc == 0, f"Expected rc=0, got {rc}"
    finally:
        safe_close(master)
        terminate_and_reap(proc)

    assert b"\x1b[?1049l" in all_buf, "Expected ALT_SCREEN_OFF on exit"

    events = [e["in"] for e in read_log(log_path)]
    forks = [e for e in events if e.get("method") == "thread/fork"]
    assert len(forks) == 1, f"Expected 1 thread/fork, got {forks}"
    fparams = forks[0].get("params", {})
    assert fparams.get("threadId") == "thr_parent_001", f"Unexpected threadId: {fparams}"
    assert fparams.get("beforeTurnId") == "turn_1", f"Expected beforeTurnId=turn_1, got {fparams}"

    # Verify parent session file remained unchanged with both user messages
    parent_files = [p for p in Path(sess_dir).glob("*.jsonl") if "parent-sess.jsonl" in p.name]
    assert len(parent_files) == 1, f"Expected parent-sess.jsonl in {os.listdir(sess_dir)}"
    parent_text = parent_files[0].read_text()
    assert "FIRST_PROMPT" in parent_text and "SECOND_PROMPT" in parent_text, "Parent session must stay unchanged"
    assert "turn_1" in parent_text and "turn_2" in parent_text

    fork_files = [p for p in Path(sess_dir).glob("*.jsonl") if "parent-sess-fork-1" in p.name]
    assert len(fork_files) == 1, f"Expected fork session file in {os.listdir(sess_dir)}"
    return {
        "before_turn_id": fparams.get("beforeTurnId"),
        "parent_unchanged": True,
        "alt_screen_off": True,
        "rc": rc,
    }


def test_fork_older_codex_message_missing_turn_id_errors(stub, tmp):
    sess_dir = os.path.join(tmp, "sessions_old")
    os.makedirs(sess_dir, exist_ok=True)
    log_path = os.path.join(tmp, "fork_old.log")
    env = make_env(stub, log_path, tmp)

    # Copy the real session saved by test 1 and strip codex_turn_id to simulate an older session.
    src_parent = next((Path(tmp) / "sessions_fork").glob("*_parent-sess.jsonl"))
    raw_lines = [ln for ln in src_parent.read_text().splitlines() if ln.strip()]
    # Rewrite it in the older blood-pi layout, which must still load.
    msgs = []
    for row in (json.loads(ln) for ln in raw_lines[1:]):
        body = row.get("message")
        if not body or body["role"] not in ("user", "assistant"):
            continue
        content = body["content"]
        if not isinstance(content, str):
            content = "".join(b.get("text", "") for b in content)
        n = len(msgs) + 1
        msgs.append({"id": n, "parent_id": n - 1, "role": body["role"].capitalize(), "content": content,
                     "codex_turn_id": "", "thinking": "", "tool_call": None, "tool_calls": [], "tool_result": None,
                     "images": [], "model": "", "tokens_in": 0, "tokens_out": 0, "entry_id": ""})
    meta = {"id": "legacy", "name": "", "cwd": tmp, "provider": "codex", "model": "default",
            "codex_thread_id": "thr_old_99", "branch_head": len(msgs), "next_id": len(msgs) + 1}
    old_sess_path = os.path.join(sess_dir, "legacy.jsonl")
    with open(old_sess_path, "w") as f:
        f.write(json.dumps(meta) + "\n")
        for m in msgs:
            f.write(json.dumps(m) + "\n")

    proc, master = spawn_pty(["--session-dir", sess_dir, "--session", old_sess_path], env)
    all_buf = b""
    try:
        ok, buf = drain_until(master, "FIRST_PROMPT", timeout=5.0)
        all_buf += buf
        assert ok, f"Missing resumed legacy message: {buf[-400:]!r}"

        os.write(master, b"/fork\r")
        ok_f, buf_f = drain_until(master, "fork from user message (2/2)", timeout=4.0)
        all_buf += buf_f
        assert ok_f, f"Missing /fork selector: {buf_f[-400:]!r}"

        os.write(master, b"\r")
        ok_err, buf_err = drain_until(master, "no saved turn ID for this older message", timeout=4.0)
        all_buf += buf_err
        assert ok_err, f"Expected explicit missing turn ID error: {buf_err[-500:]!r}"

        os.write(master, b"/quit\r")
        tail = drain_brief(master, 0.4)
        all_buf += tail
        rc = proc.wait(timeout=5)
        assert rc == 0
    finally:
        safe_close(master)
        terminate_and_reap(proc)

    events = [e["in"] for e in read_log(log_path)]
    forks = [e for e in events if e.get("method") == "thread/fork"]
    assert len(forks) == 0, f"Must not send thread/fork when turn ID is missing: {forks}"
    return {"explicit_error": True, "no_thread_fork_sent": True, "rc": rc}


def test_tree_selector_navigates_and_switches_head(stub, tmp):
    sess_dir = os.path.join(tmp, "sessions_tree")
    os.makedirs(sess_dir, exist_ok=True)
    log_path = os.path.join(tmp, "tree.log")
    env = make_env(stub, log_path, tmp)
    proc, master = spawn_pty(["--session-dir", sess_dir, "--session-id", "tree-sess"], env)
    all_buf = b""
    try:
        ok, buf = drain_until(master, "codex/default", timeout=5.0)
        all_buf += buf
        assert ok

        os.write(master, b"NODE_ONE\r")
        ok1, buf1 = drain_until(master, "REPLY_thr_parent_001_turn_1", timeout=5.0)
        all_buf += buf1
        assert ok1
        drain_brief(master, 0.15)

        os.write(master, b"NODE_TWO\r")
        ok2, buf2 = drain_until(master, "REPLY_thr_parent_001_turn_2", timeout=5.0)
        all_buf += buf2
        assert ok2
        drain_brief(master, 0.15)

        os.write(master, b"/tree\r")
        ok_t, buf_t = drain_until(master, "session tree (4/4, head=#4)", timeout=4.0)
        all_buf += buf_t
        assert ok_t, f"Missing /tree selector: {buf_t[-500:]!r}"

        # Move Up twice: #4 -> #3 -> #2
        os.write(master, b"\x1b[A\x1b[A")
        ok_m, buf_m = drain_until(master, "session tree (2/4, head=#4)", timeout=4.0)
        all_buf += buf_m
        assert ok_m, f"Expected /tree selection at 2/4: {buf_m[-500:]!r}"

        os.write(master, b"\r")
        ok_sw, buf_sw = drain_until(master, "Switched active branch head to #2.", timeout=4.0)
        all_buf += buf_sw
        assert ok_sw, f"Expected head switch confirmation: {buf_sw[-500:]!r}"

        os.write(master, b"/quit\r")
        tail = drain_brief(master, 0.4)
        all_buf += tail
        rc = proc.wait(timeout=5)
        assert rc == 0
    finally:
        safe_close(master)
        terminate_and_reap(proc)

    assert b"\x1b[?1049l" in all_buf, "Expected ALT_SCREEN_OFF on exit"
    return {"switched_head_to": 2, "alt_screen_off": True, "rc": rc}


def main():
    with tempfile.TemporaryDirectory(prefix="blood_pi_fork_tree_") as tmp:
        stub_path = os.path.join(tmp, "codex-stub")
        with open(stub_path, "w") as f:
            f.write(STUB_CODE)
        os.chmod(stub_path, os.stat(stub_path).st_mode | stat.S_IEXEC)

        results = {
            "fork_selector_and_before_turn_id": test_fork_selector_creates_new_session_and_forwards_before_turn_id(stub_path, tmp),
            "fork_older_missing_turn_id_error": test_fork_older_codex_message_missing_turn_id_errors(stub_path, tmp),
            "tree_selector_navigate_and_switch": test_tree_selector_navigates_and_switches_head(stub_path, tmp),
        }
        print(json.dumps(results, indent=2))
        print("FORK_TREE_PTY_ALL_OK")


if __name__ == "__main__":
    main()
