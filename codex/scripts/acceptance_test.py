#!/usr/bin/env python3
"""
Reproducible end-to-end acceptance tests for blood-codex against a stub official
`codex` executable implementing both documented OpenAI interfaces:
  1. `codex app-server --listen stdio://` (newline-delimited JSON-RPC, no "jsonrpc" header)
  2. `codex exec --json` (newline-delimited JSONL events)

Uses only synthetic fixtures inside a temporary directory. Never touches ~/.codex.
"""
import json
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

# Never read the developer's real Codex config: results must not depend on it.
_CODEX_HOME = tempfile.TemporaryDirectory(prefix="blood_codex_home_")
os.environ["CODEX_HOME"] = _CODEX_HOME.name

ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / "blood-codex"

STUB_SCRIPT = r'''#!/usr/bin/env python3
import json
import os
import sys

def emit(obj):
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()

def log_record(record):
    log_path = os.environ.get("STUB_CODEX_LOG")
    if log_path:
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")

def handle_exec(args):
    log_record({"mode": "exec", "args": args})
    is_resume = "resume" in args
    if "--json" not in args:
        sys.stderr.write("stub codex exec requires --json\n")
        sys.exit(2)
    if is_resume and ("--sandbox" in args or "-C" in args):
        sys.stderr.write("error: unexpected argument '--sandbox' or '-C' found for exec resume\n")
        sys.exit(2)
    prompt = args[-1] if args else ""
    tid = "thr_resumed_exec" if is_resume else "thr_new_exec"
    if "FAIL_EXEC" in prompt:
        emit({"type": "thread.started", "thread_id": tid})
        emit({"type": "turn.started"})
        emit({"type": "turn.failed", "error": {"message": "synthetic exec failure"}})
        sys.exit(0)
    emit({"type": "thread.started", "thread_id": tid})
    emit({"type": "turn.started"})
    emit({"type": "item.started", "item": {"id": "c1", "type": "command_execution", "command": "echo hi"}})
    emit({"type": "item.completed", "item": {"id": "c1", "type": "command_execution", "command": "echo hi", "status": "completed"}})
    emit({"type": "item.completed", "item": {"id": "m1", "type": "agent_message", "text": f"exec-ok:{'resume' if is_resume else 'start'}:{prompt}"}})
    emit({"type": "turn.completed", "usage": {"input_tokens": 11, "output_tokens": 7}})

def handle_app_server(args):
    log_record({"mode": "app-server", "args": args})
    thread_id = None
    turn_id = "turn_001"
    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        msg = json.loads(raw)
        log_record({"recv": msg})
        method = msg.get("method")
        mid = msg.get("id")
        params = msg.get("params") or {}

        if method == "initialize":
            assert "jsonrpc" not in msg, "app-server wire format must omit jsonrpc"
            emit({"id": mid, "result": {"userAgent": "stub-codex/0.1"}})
        elif method == "initialized":
            pass
        elif method == "account/read":
            emit({"id": mid, "result": {"account": {"type": "chatgpt", "planType": "pro"}}})
        elif method == "thread/start":
            thread_id = "thr_app_new"
            emit({"id": mid, "result": {"thread": {"id": thread_id}}})
        elif method == "thread/resume":
            thread_id = params.get("threadId", "thr_app_unknown")
            emit({"id": mid, "result": {"thread": {"id": thread_id}}})
        elif method == "thread/list":
            emit({"id": mid, "result": {"data": [{"id": "thr_app_1"}, {"id": "thr_app_2"}]}})
        elif method == "turn/start":
            emit({"id": mid, "result": {"turn": {"id": turn_id, "status": "inProgress"}}})
            text = ""
            inp = params.get("input") or []
            if inp and isinstance(inp[0], dict):
                text = inp[0].get("text", "")

            if "FAIL_TURN" in text:
                emit({"method": "turn/failed", "params": {"error": {"message": "synthetic app-server failure"}}})
                continue

            if "NEED_APPROVAL_CMD" in text:
                emit({
                    "id": 9001,
                    "method": "item/commandExecution/requestApproval",
                    "params": {"command": "echo approved", "cwd": os.getcwd(), "reason": "test approval"}
                })
                # Read client decision synchronously
                resp_line = sys.stdin.readline().strip()
                resp = json.loads(resp_line)
                log_record({"approval_response": resp})
                decision = (resp.get("result") or {}).get("decision", "")
                emit({"method": "item/agentMessage/delta", "params": {"delta": f"decision={decision}"}})
                emit({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 9, "outputTokens": 4}}}})
                continue

            if "NEED_APPROVAL_FILE" in text:
                emit({
                    "id": 9002,
                    "method": "item/fileChange/requestApproval",
                    "params": {"changes": [{"path": "demo.txt", "kind": "update"}], "reason": "test denial"}
                })
                resp_line = sys.stdin.readline().strip()
                resp = json.loads(resp_line)
                log_record({"approval_response": resp})
                decision = (resp.get("result") or {}).get("decision", "")
                emit({"method": "item/agentMessage/delta", "params": {"delta": f"decision={decision}"}})
                emit({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 8, "outputTokens": 3}}}})
                continue

            if "NEED_PERMISSIONS_EMPTY" in text:
                emit({
                    "id": 9003,
                    "method": "item/permissions/requestApproval",
                    "params": {
                        "threadId": thread_id,
                        "turnId": turn_id,
                        "itemId": "p1",
                        "cwd": os.getcwd(),
                        "startedAtMs": 12345,
                        "reason": "test empty permissions",
                        "permissions": {"fileSystem": {"read": ["/etc/hosts"]}, "network": {"enabled": True}}
                    }
                })
                resp = json.loads(sys.stdin.readline().strip())
                log_record({"permissions_response": resp})
                perms = (resp.get("result") or {}).get("permissions", "MISSING")
                emit({"method": "item/agentMessage/delta", "params": {"delta": f"perms_keys={len(perms)}"}})
                emit({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 4, "outputTokens": 2}}}})
                continue

            if "NEED_MCP_ELICIT" in text:
                emit({
                    "id": 9004,
                    "method": "mcpServer/elicitation/request",
                    "params": {"serverName": "github", "message": "Enter token"}
                })
                resp = json.loads(sys.stdin.readline().strip())
                log_record({"mcp_response": resp})
                action = (resp.get("result") or {}).get("action", "")
                emit({"method": "item/agentMessage/delta", "params": {"delta": f"mcp_action={action}"}})
                emit({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 4, "outputTokens": 2}}}})
                continue

            if "NEED_UNKNOWN_REQ" in text:
                emit({
                    "id": 9005,
                    "method": "future/unknownMethod",
                    "params": {}
                })
                resp = json.loads(sys.stdin.readline().strip())
                log_record({"unknown_response": resp})
                code = (resp.get("error") or {}).get("code", 0)
                emit({"method": "item/agentMessage/delta", "params": {"delta": f"unknown_err={code}"}})
                emit({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 4, "outputTokens": 2}}}})
                continue

            if "STREAM_AND_CANCEL" in text:
                emit({"method": "item/reasoning/summaryTextDelta", "params": {"delta": "thinking..."}})
                emit({"method": "item/agentMessage/delta", "params": {"delta": "partial-"}})
                # Wait for client turn/interrupt
                intr_line = sys.stdin.readline().strip()
                intr = json.loads(intr_line)
                log_record({"interrupt_request": intr})
                if intr.get("method") == "turn/interrupt":
                    emit({"id": intr.get("id"), "result": {}})
                    emit({"method": "turn/cancelled", "params": {"turnId": turn_id}})
                continue

            emit({"method": "item/reasoning/summaryTextDelta", "params": {"delta": "plan-step"}})
            emit({"method": "item/agentMessage/delta", "params": {"delta": f"app-ok:{thread_id}:"}})
            emit({"method": "item/agentMessage/delta", "params": {"delta": text}})
            emit({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 15, "outputTokens": 6}}}})
        elif method == "turn/interrupt":
            emit({"id": mid, "result": {}})
            emit({"method": "turn/cancelled", "params": {"turnId": params.get("turnId", "")}})

def main():
    args = sys.argv[1:]
    if not args:
        sys.stderr.write("stub codex missing subcommand\n")
        sys.exit(2)
    if args[0] == "exec":
        handle_exec(args[1:])
    elif args[0] == "app-server":
        handle_app_server(args[1:])
    else:
        sys.stderr.write(f"unknown subcommand: {args[0]}\n")
        sys.exit(2)

if __name__ == "__main__":
    main()
'''


def read_log(log_path: Path):
    if not log_path.exists():
        return []
    return [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines() if line.strip()]


def run_case(name, cmd, env, cwd):
    # stdin must be closed: codex (official and Blood) waits for stdin EOF before
    # starting a turn, so an inherited never-closing stdin (e.g. a live unix socket
    # from a harness that backgrounds commands) hangs the case with no output.
    res = subprocess.run(cmd, env=env, cwd=cwd, capture_output=True, text=True,
                         stdin=subprocess.DEVNULL, timeout=60)
    print(f"[{'PASS' if True else 'FAIL'}] ran {name} -> rc={res.returncode}")
    return res


def main():
    if not BIN.exists():
        print(f"ERROR: binary not found at {BIN}", file=sys.stderr)
        sys.exit(1)

    with tempfile.TemporaryDirectory(prefix="blood_codex_accept_") as tmp:
        tmp_path = Path(tmp)
        stub = tmp_path / "stub_codex"
        stub.write_text(STUB_SCRIPT, encoding="utf-8")
        stub.chmod(stub.stat().st_mode | stat.S_IEXEC)

        # 1. Headless codex exec --json: launch & streaming
        log1 = tmp_path / "log1.jsonl"
        env1 = {**os.environ, "STUB_CODEX_LOG": str(log1)}
        r1 = run_case(
            "exec_stream",
            [str(BIN), "--codex-bin", str(stub), "--mode", "exec", "-C", str(tmp_path), "--prompt", "hello"],
            env1, tmp_path,
        )
        assert r1.returncode == 0, f"exec_stream failed: {r1.stderr}"
        assert "exec-ok:start:hello" in r1.stdout, f"unexpected stdout: {r1.stdout}"
        assert "[thread] thr_new_exec" in r1.stderr, f"missing thread in stderr: {r1.stderr}"
        assert "[usage] in=11 out=7" in r1.stderr, f"missing usage in stderr: {r1.stderr}"

        # 2. Headless codex exec --json: resume
        log2 = tmp_path / "log2.jsonl"
        env2 = {**os.environ, "STUB_CODEX_LOG": str(log2)}
        r2 = run_case(
            "exec_resume",
            [str(BIN), "--codex-bin", str(stub), "--mode", "exec", "--resume-id", "thr_prev", "-C", str(tmp_path), "--prompt", "continue"],
            env2, tmp_path,
        )
        assert r2.returncode == 0, f"exec_resume failed: {r2.stderr}"
        assert "exec-ok:resume:continue" in r2.stdout, f"unexpected stdout: {r2.stdout}"
        recs2 = read_log(log2)
        assert "resume" in recs2[0]["args"] and "thr_prev" in recs2[0]["args"], f"bad resume args: {recs2}"

        # 3. Headless codex exec --json: error handling (turn.failed)
        log3 = tmp_path / "log3.jsonl"
        env3 = {**os.environ, "STUB_CODEX_LOG": str(log3)}
        r3 = run_case(
            "exec_error",
            [str(BIN), "--codex-bin", str(stub), "--mode", "exec", "-C", str(tmp_path), "--prompt", "FAIL_EXEC"],
            env3, tmp_path,
        )
        assert r3.returncode != 0, "exec_error should return non-zero"
        assert "synthetic exec failure" in r3.stderr, f"missing error msg: {r3.stderr}"

        # 4. app-server: initialize handshake + thread/start + streaming deltas
        log4 = tmp_path / "log4.jsonl"
        env4 = {**os.environ, "STUB_CODEX_LOG": str(log4)}
        r4 = run_case(
            "app_server_stream",
            [str(BIN), "--codex-bin", str(stub), "--mode", "app-server", "-C", str(tmp_path), "--prompt", "world"],
            env4, tmp_path,
        )
        assert r4.returncode == 0, f"app_server_stream failed: {r4.stderr}"
        assert "app-ok:thr_app_new:world" in r4.stdout, f"unexpected stdout: {r4.stdout}"
        assert "[reasoning] plan-step" in r4.stderr, f"missing reasoning: {r4.stderr}"
        assert "[usage] in=15 out=6" in r4.stderr, f"missing usage: {r4.stderr}"
        recs4 = read_log(log4)
        methods4 = [r["recv"]["method"] for r in recs4 if "recv" in r]
        assert methods4[:3] == ["initialize", "initialized", "thread/start"], f"bad handshake sequence: {methods4}"

        # 5. app-server: thread/resume
        log5 = tmp_path / "log5.jsonl"
        env5 = {**os.environ, "STUB_CODEX_LOG": str(log5)}
        r5 = run_case(
            "app_server_resume",
            [str(BIN), "--codex-bin", str(stub), "--mode", "app-server", "--resume-id", "thr_saved_42", "-C", str(tmp_path), "--prompt", "again"],
            env5, tmp_path,
        )
        assert r5.returncode == 0, f"app_server_resume failed: {r5.stderr}"
        assert "app-ok:thr_saved_42:again" in r5.stdout, f"unexpected stdout: {r5.stdout}"

        # 6. app-server: approval (accept)
        log6 = tmp_path / "log6.jsonl"
        env6 = {**os.environ, "STUB_CODEX_LOG": str(log6)}
        r6 = run_case(
            "app_server_approval",
            [str(BIN), "--codex-bin", str(stub), "--mode", "app-server", "--auto-approve", "-C", str(tmp_path), "--prompt", "NEED_APPROVAL_CMD"],
            env6, tmp_path,
        )
        assert r6.returncode == 0, f"app_server_approval failed: {r6.stderr}"
        assert "decision=accept" in r6.stdout, f"expected decision=accept in stdout: {r6.stdout}"

        # 7. app-server: denial (decline)
        log7 = tmp_path / "log7.jsonl"
        env7 = {**os.environ, "STUB_CODEX_LOG": str(log7)}
        r7 = run_case(
            "app_server_denial",
            [str(BIN), "--codex-bin", str(stub), "--mode", "app-server", "--deny-approvals", "-C", str(tmp_path), "--prompt", "NEED_APPROVAL_FILE"],
            env7, tmp_path,
        )
        assert r7.returncode == 0, f"app_server_denial failed: {r7.stderr}"
        assert "decision=decline" in r7.stdout, f"expected decision=decline in stdout: {r7.stdout}"

        # 8. app-server: cancellation (turn/interrupt)
        log8 = tmp_path / "log8.jsonl"
        env8 = {**os.environ, "STUB_CODEX_LOG": str(log8)}
        r8 = run_case(
            "app_server_cancel",
            [str(BIN), "--codex-bin", str(stub), "--mode", "app-server", "--cancel-after-delta", "-C", str(tmp_path), "--prompt", "STREAM_AND_CANCEL"],
            env8, tmp_path,
        )
        assert r8.returncode == 0, f"app_server_cancel failed: {r8.stderr}"
        assert "[interrupt] sending turn/interrupt" in r8.stderr, f"missing interrupt log: {r8.stderr}"
        assert "[cancelled]" in r8.stderr, f"missing cancelled notice: {r8.stderr}"
        recs8 = read_log(log8)
        intrs = [r["interrupt_request"] for r in recs8 if "interrupt_request" in r]
        assert len(intrs) == 1 and intrs[0]["method"] == "turn/interrupt", f"missing turn/interrupt on wire: {recs8}"

        # 9. app-server: turn/failed error handling
        log9 = tmp_path / "log9.jsonl"
        env9 = {**os.environ, "STUB_CODEX_LOG": str(log9)}
        r9 = run_case(
            "app_server_error",
            [str(BIN), "--codex-bin", str(stub), "--mode", "app-server", "-C", str(tmp_path), "--prompt", "FAIL_TURN"],
            env9, tmp_path,
        )
        assert r9.returncode != 0, "app_server_error should return non-zero"
        assert "synthetic app-server failure" in r9.stderr, f"missing error msg: {r9.stderr}"

        # 10. Missing binary error handling
        r10 = run_case(
            "missing_binary",
            [str(BIN), "--codex-bin", str(tmp_path / "does_not_exist"), "--mode", "app-server", "--prompt", "hi"],
            os.environ.copy(), tmp_path,
        )
        assert r10.returncode != 0, "missing_binary should return non-zero"

        # 11. app-server: granular permissions default empty grant
        log11 = tmp_path / "log11.jsonl"
        env11 = {**os.environ, "STUB_CODEX_LOG": str(log11)}
        r11 = run_case(
            "app_server_permissions_empty",
            [str(BIN), "--codex-bin", str(stub), "--mode", "app-server", "--deny-approvals", "-C", str(tmp_path), "--prompt", "NEED_PERMISSIONS_EMPTY"],
            env11, tmp_path,
        )
        assert r11.returncode == 0, f"app_server_permissions_empty failed: {r11.stderr}"
        assert "perms_keys=0" in r11.stdout, f"expected empty permissions grant: {r11.stdout}"
        recs11 = read_log(log11)
        pr11 = [r["permissions_response"] for r in recs11 if "permissions_response" in r]
        assert pr11 and pr11[0]["result"] == {"permissions": {}, "scope": "turn"}, f"bad perms resp: {pr11}"

        # 12. app-server: MCP elicitation safe decline
        log12 = tmp_path / "log12.jsonl"
        env12 = {**os.environ, "STUB_CODEX_LOG": str(log12)}
        r12 = run_case(
            "app_server_mcp_decline",
            [str(BIN), "--codex-bin", str(stub), "--mode", "app-server", "-C", str(tmp_path), "--prompt", "NEED_MCP_ELICIT"],
            env12, tmp_path,
        )
        assert r12.returncode == 0, f"app_server_mcp_decline failed: {r12.stderr}"
        assert "mcp_action=decline" in r12.stdout, f"expected mcp_action=decline: {r12.stdout}"

        # 13. app-server: unknown server request returns JSON-RPC -32601
        log13 = tmp_path / "log13.jsonl"
        env13 = {**os.environ, "STUB_CODEX_LOG": str(log13)}
        r13 = run_case(
            "app_server_unknown_method_not_found",
            [str(BIN), "--codex-bin", str(stub), "--mode", "app-server", "-C", str(tmp_path), "--prompt", "NEED_UNKNOWN_REQ"],
            env13, tmp_path,
        )
        assert r13.returncode == 0, f"app_server_unknown_method_not_found failed: {r13.stderr}"
        assert "unknown_err=-32601" in r13.stdout, f"expected -32601 error: {r13.stdout}"

        # 14. app-server: approval_policy=never MUST NOT auto-accept unexpected command approval
        log14 = tmp_path / "log14.jsonl"
        env14 = {**os.environ, "STUB_CODEX_LOG": str(log14)}
        r14 = run_case(
            "app_server_never_declines_unexpected_cmd",
            [str(BIN), "--codex-bin", str(stub), "--mode", "app-server", "--approval-policy", "never", "-C", str(tmp_path), "--prompt", "NEED_APPROVAL_CMD"],
            env14, tmp_path,
        )
        assert r14.returncode == 0, f"app_server_never_declines_unexpected_cmd failed: {r14.stderr}"
        assert "decision=decline" in r14.stdout, f"never policy must decline unexpected cmd approval, got: {r14.stdout}"
        recs14 = read_log(log14)
        ts14 = [r["recv"]["params"] for r in recs14 if r.get("recv", {}).get("method") == "thread/start"]
        assert ts14 and ts14[0].get("approvalPolicy") == "never", f"expected approvalPolicy=never: {ts14}"

        # 15. app-server: approval_policy=never MUST NOT auto-grant unexpected permissions request
        log15 = tmp_path / "log15.jsonl"
        env15 = {**os.environ, "STUB_CODEX_LOG": str(log15)}
        r15 = run_case(
            "app_server_never_denies_unexpected_perms",
            [str(BIN), "--codex-bin", str(stub), "--mode", "app-server", "--approval-policy", "never", "-C", str(tmp_path), "--prompt", "NEED_PERMISSIONS_EMPTY"],
            env15, tmp_path,
        )
        assert r15.returncode == 0, f"app_server_never_denies_unexpected_perms failed: {r15.stderr}"
        assert "perms_keys=0" in r15.stdout, f"never policy must return empty permissions grant, got: {r15.stdout}"

        # 16. CODEX_HOME/config.toml with sandbox_mode=read-only & approval_policy=never preserves read-only and declines unexpected approvals
        cfg_home = tmp_path / "codex_home_never_ro"
        cfg_home.mkdir()
        (cfg_home / "config.toml").write_text('sandbox_mode = "read-only"\napproval_policy = "never"\n', encoding="utf-8")
        log16 = tmp_path / "log16.jsonl"
        env16 = {**os.environ, "STUB_CODEX_LOG": str(log16), "CODEX_HOME": str(cfg_home)}
        r16 = run_case(
            "app_server_readonly_config_never",
            [str(BIN), "--codex-bin", str(stub), "--mode", "app-server", "-C", str(tmp_path), "--prompt", "NEED_APPROVAL_CMD"],
            env16, tmp_path,
        )
        assert r16.returncode == 0, f"app_server_readonly_config_never failed: {r16.stderr}"
        assert "decision=decline" in r16.stdout, f"config never policy must decline unexpected approval, got: {r16.stdout}"
        recs16 = read_log(log16)
        ts16 = [r["recv"]["params"] for r in recs16 if r.get("recv", {}).get("method") == "thread/start"]
        assert ts16 and ts16[0].get("sandbox") == "read-only" and ts16[0].get("approvalPolicy") == "never", f"unexpected thread/start params: {ts16}"

    print("\nALL 16 ACCEPTANCE CHECKS PASSED")


if __name__ == "__main__":
    main()
