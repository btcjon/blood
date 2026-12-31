#!/usr/bin/env python3
"""/approve allows one retry of the latest auto-review denial, without auto-approval."""

import os
from pathlib import Path
import stat
import tempfile
import time

from tui_pty_test import PtySession, STUB_SCRIPT, read_log

# Never read the developer's real Codex config: results must not depend on it.
_CODEX_HOME = tempfile.TemporaryDirectory(prefix="blood_codex_home_")
os.environ["CODEX_HOME"] = _CODEX_HOME.name

# Shape copied from codex 0.180.0 `item/autoApprovalReview/completed`.
DENIAL = '''
            elif text == "DO_DENIAL":
                emit({"method": "item/autoApprovalReview/completed", "params": {
                    "threadId": thread_id, "turnId": turn_id, "reviewId": "rev-9",
                    "targetItemId": "call-9", "startedAtMs": 11, "completedAtMs": 12,
                    "decisionSource": "agent",
                    "review": {"status": "denied", "riskLevel": "high",
                               "userAuthorization": "low", "rationale": "too risky"},
                    "action": {"type": "command", "source": "unifiedExec",
                               "command": "touch outside", "cwd": "/tmp"}}})
                emit({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed"}}})

            elif text == "DO_UNKNOWN":'''


def main():
    binary = os.environ.get(
        "BLOOD_CODEX_TEST_BIN",
        str(Path(__file__).resolve().parent.parent / "blood-codex"),
    )
    stub_source = STUB_SCRIPT.replace('\n            elif text == "DO_UNKNOWN":', DENIAL, 1)
    stub_source = stub_source.replace(
        '        elif method == "turn/start":',
        '        elif method == "thread/approveGuardianDeniedAction":\n'
        '            emit({"id": mid, "result": {}})\n'
        '        elif method == "turn/start":', 1)
    with tempfile.TemporaryDirectory(prefix="blood-codex-approve-") as tmp:
        root = Path(tmp)
        stub = root / "codex"
        stub.write_text(stub_source)
        stub.chmod(stub.stat().st_mode | stat.S_IEXEC)
        ctrl = root / "ctrl"
        ctrl.mkdir()
        log = root / "log"
        env = {**os.environ, "TERM": "xterm-256color",
               "STUB_LOG": str(log), "STUB_CTRL": str(ctrl)}
        session = PtySession([binary, "--codex-bin", str(stub), "-C", str(root)], env, root)

        def sent(method):
            return [r["recv"] for r in read_log(log)
                    if r.get("recv", {}).get("method") == method]

        try:
            session.wait_for("ChatGPT (pro)")
            session.send_line("/approve")
            session.wait_for("No auto-review denial to approve")
            assert not sent("thread/approveGuardianDeniedAction")

            session.send_line("DO_DENIAL")
            session.wait_for("Type /approve to allow one retry")
            time.sleep(0.2)
            session.send_line("/approve")
            session.wait_for("Approved one retry")
            (request,) = sent("thread/approveGuardianDeniedAction")
            params = request["params"]
            assert params["threadId"] == "thr_pty_1", params
            event = params["event"]
            assert event["id"] == "rev-9" and event["target_item_id"] == "call-9", event
            assert event["status"] == "denied" and event["risk_level"] == "high", event
            assert event["action"] == {"type": "command", "source": "unified_exec",
                                       "command": "touch outside", "cwd": "/tmp"}, event

            time.sleep(0.2)
            session.send_line("AFTER")
            session.wait_for("ECHO_OK")
            turn = sent("turn/start")[-1]["params"]
            assert turn.get("approvalPolicy") == "on-request", turn
        finally:
            session.close()
    print("PASS: /approve records one retry in-app without enabling auto-approval")


if __name__ == "__main__":
    main()
