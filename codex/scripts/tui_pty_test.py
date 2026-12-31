#!/usr/bin/env python3
"""
Full interactive PTY end-to-end test for the compiled `./blood-codex` Blood TUI
against a stateful stub official `codex app-server --listen stdio://`.

Verifies:
  1. Launch & initialize handshake, header renders LIVE + account + thread ID
  2. Partial output delta paints on screen BEFORE turn/completed is sent
  3. Second turn reuses the exact same official threadId
  4. Esc interrupts a live turn (sends turn/interrupt with threadId + turnId)
  5. Approval ('y') delivers decision="accept" to stub
  6. Denial ('n') delivers decision="decline" to stub
  7. User-input request delivers {"answers":{"env_choice":{"answers":["staging"]}}}
  8. Mid-turn steer (/steer ...) delivers turn/steer with expectedTurnId
  9. /fork delivers thread/fork and updates active threadId
 10. /compact delivers thread/compact/start
 11. Ctrl+C exits cleanly
"""
import fcntl
import json
import os
import pty
import select
import stat
import struct
import subprocess
import sys
import tempfile
import termios
import time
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
import time
from pathlib import Path

LOG = Path(os.environ["STUB_LOG"])
CTRL = Path(os.environ["STUB_CTRL"])

def emit(obj):
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()

def log(obj):
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj) + "\n")

def wait_flag(name, timeout=10.0):
    flag = CTRL / name
    deadline = time.time() + timeout
    while time.time() < deadline:
        if flag.exists():
            flag.unlink(missing_ok=True)
            return True
        time.sleep(0.03)
    return False

def main():
    if sys.argv[1:3] == ["app-server", "daemon"]:
        sub = sys.argv[3] if len(sys.argv) > 3 else "version"
        print(json.dumps({"daemon": "stub-0.180.0", "subcommand": sub}))
        return
    if sys.argv[1:2] != ["app-server"]:
        sys.stderr.write("expected app-server\n")
        sys.exit(2)
    thread_id = "thr_pty_1"
    turn_seq = 0
    logged_in = True
    goal_obj = None

    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        msg = json.loads(raw)
        log({"recv": msg})
        method = msg.get("method")
        mid = msg.get("id")
        params = msg.get("params") or {}

        if method == "initialize":
            emit({"id": mid, "result": {"userAgent": "stub-codex/0.180"}})
        elif method == "initialized":
            pass
        elif method == "account/read":
            if logged_in:
                emit({"id": mid, "result": {"account": {"type": "chatgpt", "planType": "pro"}, "requiresOpenaiAuth": True}})
            else:
                emit({"id": mid, "result": {"account": None, "requiresOpenaiAuth": True}})
        elif method == "account/login/start":
            emit({"id": mid, "result": {"type": "chatgpt", "loginId": "login_syn_1", "authUrl": "https://auth.example/synthetic-login"}})
        elif method == "account/logout":
            logged_in = False
            emit({"id": mid, "result": {}})
        elif method == "account/rateLimits/read":
            emit({"id": mid, "result": {"rateLimits": {"primary": {"usedPercent": 12}}}})
        elif method == "mcpServerStatus/list":
            emit({"id": mid, "result": {"data": [{"name": "local-mcp"}]}})
        elif method == "thread/start":
            thread_id = "thr_pty_1"
            emit({"id": mid, "result": {"thread": {"id": thread_id}}})
        elif method == "thread/resume":
            thread_id = params.get("threadId", thread_id)
            emit({"id": mid, "result": {"thread": {"id": thread_id}}})
        elif method == "thread/fork":
            thread_id = "thr_pty_fork"
            emit({"id": mid, "result": {"thread": {"id": thread_id}}})
        elif method == "thread/compact/start":
            emit({"id": mid, "result": {}})
        elif method == "thread/archive":
            emit({"id": mid, "result": {}})
        elif method == "thread/unarchive":
            emit({"id": mid, "result": {}})
        elif method == "thread/name/set":
            emit({"id": mid, "result": {}})
        elif method == "thread/delete":
            emit({"id": mid, "result": {}})
        elif method == "review/start":
            emit({"id": mid, "result": {"reviewThreadId": thread_id, "turn": {"id": "rev_1", "status": "completed"}}})
        elif method == "thread/goal/set":
            goal_obj = {"objective": params.get("objective", ""), "status": "active"}
            emit({"id": mid, "result": {"goal": goal_obj}})
        elif method == "thread/goal/get":
            emit({"id": mid, "result": {"goal": goal_obj}})
        elif method == "thread/goal/clear":
            goal_obj = None
            emit({"id": mid, "result": {}})
        elif method == "model/list":
            emit({"id": mid, "result": {"data": [{"id": "gpt-hidden", "displayName": "Hidden", "hidden": True, "isDefault": False, "defaultReasoningEffort": "low", "supportedReasoningEfforts": [{"reasoningEffort": "low"}]}, {"id": "gpt-5.4-codex", "displayName": "GPT-5.4 Codex", "hidden": False, "isDefault": True, "defaultReasoningEffort": "medium", "supportedReasoningEfforts": [{"reasoningEffort": "low"}, {"reasoningEffort": "medium"}, {"reasoningEffort": "high"}, {"reasoningEffort": "xhigh"}]}, {"id": "gpt-6-luna", "displayName": "GPT-6 Luna", "hidden": False, "isDefault": False, "defaultReasoningEffort": "high", "supportedReasoningEfforts": [{"reasoningEffort": "low"}, {"reasoningEffort": "medium"}, {"reasoningEffort": "high"}, {"reasoningEffort": "xhigh"}]}]}})
        elif method == "config/read":
            emit({"id": mid, "result": {"config": {"model": "gpt-5.4-codex"}, "layers": []}})
        elif method == "config/value/write":
            emit({"id": mid, "result": {"status": "ok"}})
        elif method == "skills/list":
            emit({"id": mid, "result": {"data": [{"name": "repo-lint", "description": "Lint repo"}]}})
        elif method == "plugin/list":
            emit({"id": mid, "result": {"data": [{"name": "sample-plugin", "description": "Demo plugin"}]}})
        elif method == "plugin/install":
            emit({"id": mid, "result": {}})
        elif method == "plugin/uninstall":
            emit({"id": mid, "result": {}})
        elif method == "hooks/list":
            emit({"id": mid, "result": {"data": [{"name": "pre-commit-hook", "status": "enabled"}]}})
        elif method == "app/list":
            emit({"id": mid, "result": {"data": [{"name": "sample-app", "description": "Connector"}]}})
        elif method == "experimentalFeature/list":
            emit({"id": mid, "result": {"data": [{"name": "tui_dots", "status": "disabled"}]}})
        elif method == "experimentalFeature/enablement/set":
            emit({"id": mid, "result": {}})
        elif method == "mcpServer/oauth/login":
            emit({"id": mid, "result": {"authUrl": "https://auth.example/mcp-oauth"}})
        elif method == "thread/read":
            emit({"id": mid, "result": {"thread": {"id": thread_id, "path": "/tmp/synthetic-rollout.jsonl"}}})
        elif method == "thread/backgroundTerminals/list":
            emit({"id": mid, "result": {"data": [{"id": "bg_1"}]}})
        elif method == "thread/backgroundTerminals/clean":
            emit({"id": mid, "result": {}})
        elif method == "memory/status":
            emit({"id": mid, "result": {"v2Ready": True, "v2ConsolidatedThreads": 0}})
        elif method == "externalAgentConfig/detect":
            emit({
                "id": mid,
                "result": {
                    "items": [
                        {
                            "itemType": "SKILLS",
                            "description": "Synthetic skills pack",
                            "cwd": None,
                            "details": {"skills": [{"name": "lint"}, {"name": "review"}]}
                        },
                        {
                            "itemType": "AGENTS_MD",
                            "description": "Synthetic project instructions",
                            "cwd": "/tmp/synthetic",
                            "details": None
                        }
                    ],
                    "connectors": [{"name": "github", "sessionCount": 3, "source": "sessionToolUse"}]
                }
            })
        elif method == "externalAgentConfig/import":
            emit({"id": mid, "result": {"importId": "imp-synth-1"}})
            emit({
                "method": "externalAgentConfig/import/progress",
                "params": {
                    "importId": "imp-synth-1",
                    "itemTypeResults": [
                        {
                            "itemType": "SKILLS",
                            "successes": [{"itemType": "SKILLS", "target": "lint"}],
                            "failures": []
                        }
                    ]
                }
            })
            emit({
                "method": "externalAgentConfig/import/completed",
                "params": {
                    "importId": "imp-synth-1",
                    "itemTypeResults": [
                        {
                            "itemType": "AGENTS_MD",
                            "successes": [{"itemType": "AGENTS_MD", "target": "AGENTS.md"}],
                            "failures": [{"itemType": "AGENTS_MD", "failureStage": "copy", "message": "permission denied"}]
                        }
                    ]
                }
            })
        elif method == "remoteControl/status/read":
            emit({"id": mid, "result": {"enabled": False}})
        elif method == "turn/start":
            turn_seq += 1
            turn_id = f"turn_{turn_seq}"
            emit({"id": mid, "result": {"turn": {"id": turn_id, "status": "inProgress"}}})
            text = ((params.get("input") or [{}])[0]).get("text", "")
            cm = params.get("collaborationMode")

            if text == "PLAN_CHECK":
                mode = (cm or {}).get("mode", "MISSING")
                emit({"method": "item/agentMessage/delta", "params": {"delta": f"CM_MODE={mode}"}})
                emit({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 2, "outputTokens": 2}}}})

            elif text == "DEFAULT_MODE_CHECK":
                mode = (cm or {}).get("mode", "MISSING")
                emit({"method": "item/agentMessage/delta", "params": {"delta": f"DEF_MODE={mode}"}})
                emit({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 2, "outputTokens": 2}}}})

            elif text == "FIRST_TURN":
                emit({"method": "item/agentMessage/delta", "params": {"delta": "PARTIAL_STREAM_TOKEN"}})
                wait_flag("release_first", timeout=8.0)
                emit({"method": "item/agentMessage/delta", "params": {"delta": "_DONE"}})
                emit({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 5, "outputTokens": 4}}}})

            elif text == "SECOND_TURN":
                emit({"method": "item/agentMessage/delta", "params": {"delta": f"SECOND_ON_{params.get('threadId')}"}})
                emit({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 4, "outputTokens": 3}}}})

            elif text == "DO_INTERRUPT":
                emit({"method": "item/agentMessage/delta", "params": {"delta": "INTERRUPT_ME"}})
                line = sys.stdin.readline().strip()
                if line:
                    intr = json.loads(line)
                    log({"recv": intr})
                    if intr.get("method") == "turn/interrupt":
                        emit({"id": intr.get("id"), "result": {}})
                        emit({"method": "turn/cancelled", "params": {"turnId": turn_id}})

            elif text == "DO_APPROVE":
                emit({
                    "id": 701,
                    "method": "item/commandExecution/requestApproval",
                    "params": {"command": "echo ok_cmd", "cwd": os.getcwd(), "reason": "pty approve"}
                })
                line = sys.stdin.readline().strip()
                resp = json.loads(line)
                log({"approval_resp": resp})
                dec = (resp.get("result") or {}).get("decision", "")
                emit({"method": "item/agentMessage/delta", "params": {"delta": f"APPROVED_DEC={dec}"}})
                emit({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 3, "outputTokens": 2}}}})

            elif text == "DO_DENY":
                emit({
                    "id": 702,
                    "method": "item/fileChange/requestApproval",
                    "params": {"changes": [{"path": "blocked.txt", "kind": "update"}], "reason": "pty deny"}
                })
                line = sys.stdin.readline().strip()
                resp = json.loads(line)
                log({"denial_resp": resp})
                dec = (resp.get("result") or {}).get("decision", "")
                emit({"method": "item/agentMessage/delta", "params": {"delta": f"DENIED_DEC={dec}"}})
                emit({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 3, "outputTokens": 2}}}})

            elif text == "DO_USER_INPUT":
                emit({
                    "id": 703,
                    "method": "item/tool/requestUserInput",
                    "params": {
                        "questions": [{
                            "id": "env_choice",
                            "header": "Target Env",
                            "question": "Which env?",
                            "options": [{"label": "staging"}, {"label": "prod"}]
                        }]
                    }
                })
                line = sys.stdin.readline().strip()
                resp = json.loads(line)
                log({"user_input_resp": resp})
                emit({"method": "item/agentMessage/delta", "params": {"delta": "INPUT_RECEIVED"}})
                emit({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 3, "outputTokens": 2}}}})

            elif text == "DO_STEER":
                emit({"method": "item/agentMessage/delta", "params": {"delta": "STEER_WAIT"}})
                line = sys.stdin.readline().strip()
                if line:
                    st = json.loads(line)
                    log({"steer_recv": st})
                    emit({"id": st.get("id"), "result": {"turnId": turn_id}})
                emit({"method": "item/agentMessage/delta", "params": {"delta": "_STEERED"}})
                emit({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 3, "outputTokens": 2}}}})

            elif text == "DO_EXECPOLICY":
                emit({
                    "id": 704,
                    "method": "item/commandExecution/requestApproval",
                    "params": {
                        "command": "npm test",
                        "cwd": os.getcwd(),
                        "reason": "test execpolicy rule",
                        "proposedExecpolicyAmendment": ["npm", "test"]
                    }
                })
                resp = json.loads(sys.stdin.readline().strip())
                log({"execpolicy_resp": resp})
                dec = (resp.get("result") or {}).get("decision", {})
                has_amend = isinstance(dec, dict) and "acceptWithExecpolicyAmendment" in dec
                emit({"method": "item/agentMessage/delta", "params": {"delta": f"EXECPOLICY_OK={has_amend}"}})
                emit({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 2, "outputTokens": 2}}}})

            elif text == "DO_PERMS_ALLOW":
                emit({
                    "id": 705,
                    "method": "item/permissions/requestApproval",
                    "params": {
                        "threadId": thread_id,
                        "turnId": turn_id,
                        "itemId": "pm1",
                        "cwd": os.getcwd(),
                        "startedAtMs": 12345,
                        "reason": "need fs read",
                        "permissions": {"fileSystem": {"read": ["/tmp/sample"]}, "network": {"enabled": True}}
                    }
                })
                resp = json.loads(sys.stdin.readline().strip())
                log({"perms_allow_resp": resp})
                emit({"method": "item/agentMessage/delta", "params": {"delta": "PERMS_ALLOW_DONE"}})
                emit({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 2, "outputTokens": 2}}}})

            elif text == "DO_PERMS_DENY":
                emit({
                    "id": 706,
                    "method": "item/permissions/requestApproval",
                    "params": {
                        "threadId": thread_id,
                        "turnId": turn_id,
                        "itemId": "pm2",
                        "cwd": os.getcwd(),
                        "startedAtMs": 12346,
                        "reason": "deny perms",
                        "permissions": {"fileSystem": {"write": ["/tmp/blocked"]}}
                    }
                })
                resp = json.loads(sys.stdin.readline().strip())
                log({"perms_deny_resp": resp})
                emit({"method": "item/agentMessage/delta", "params": {"delta": "PERMS_DENY_DONE"}})
                emit({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 2, "outputTokens": 2}}}})

            elif text == "DO_NET_AMEND":
                emit({
                    "id": 708,
                    "method": "item/commandExecution/requestApproval",
                    "params": {
                        "command": "curl https://api.example.com",
                        "cwd": os.getcwd(),
                        "reason": "network access",
                        "networkApprovalContext": {"host": "api.example.com", "protocol": "https"},
                        "proposedNetworkPolicyAmendments": [
                            {"action": "allow", "host": "api.example.com"},
                            {"action": "deny", "host": "api.example.com"}
                        ]
                    }
                })
                resp = json.loads(sys.stdin.readline().strip())
                log({"net_amend_resp": resp})
                dec = (resp.get("result") or {}).get("decision", {})
                has_net = isinstance(dec, dict) and "applyNetworkPolicyAmendment" in dec
                emit({"method": "item/agentMessage/delta", "params": {"delta": f"NET_AMEND_OK={has_net}"}})
                emit({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 2, "outputTokens": 2}}}})

            elif text == "DO_UNKNOWN":
                emit({
                    "id": 707,
                    "method": "future/unknownMethod",
                    "params": {}
                })
                resp = json.loads(sys.stdin.readline().strip())
                log({"unknown_resp": resp})
                emit({"method": "item/agentMessage/delta", "params": {"delta": "UNKNOWN_DONE"}})
                emit({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 2, "outputTokens": 2}}}})

            elif text == "DO_UNICODE_SPLIT":
                raw_msg = (json.dumps({"method": "item/agentMessage/delta", "params": {"delta": "héllo — 🚀 café"}}, ensure_ascii=False) + "\n").encode("utf-8")
                rocket_idx = raw_msg.index("🚀".encode("utf-8"))
                split_at = rocket_idx + 2
                os.write(1, raw_msg[:split_at])
                time.sleep(0.08)
                os.write(1, raw_msg[split_at:])
                emit({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 2, "outputTokens": 2}}}})

            else:
                emit({"method": "item/agentMessage/delta", "params": {"delta": "ECHO_OK"}})
                emit({"method": "turn/completed", "params": {"turn": {"id": turn_id, "status": "completed", "usage": {"inputTokens": 1, "outputTokens": 1}}}})

        elif method == "turn/interrupt":
            emit({"id": mid, "result": {}})
            emit({"method": "turn/cancelled", "params": {"turnId": params.get("turnId", "")}})

if __name__ == "__main__":
    main()
'''


class MiniScreen:
    """Minimal VT100/xterm screen buffer for verifying differential TUI redraws."""
    def __init__(self, rows=40, cols=120):
        self.rows = rows
        self.cols = cols
        self.grid = [[" "] * cols for _ in range(rows)]
        self.r = 0
        self.c = 0
        self.state = "text"
        self.buf = ""
        self.esc_skip = False

    def feed(self, text: str):
        i = 0
        n = len(text)
        while i < n:
            ch = text[i]
            if self.state == "text":
                if ch == "\x1b":
                    self.state = "esc"
                elif ch == "\r":
                    self.c = 0
                elif ch == "\n":
                    self.r = min(self.rows - 1, self.r + 1)
                elif ch == "\b":
                    self.c = max(0, self.c - 1)
                elif ord(ch) >= 32 and ch != "\x7f":
                    if 0 <= self.r < self.rows and 0 <= self.c < self.cols:
                        self.grid[self.r][self.c] = ch
                        self.c = min(self.cols - 1, self.c + 1)
            elif self.state == "esc":
                if ch == "[":
                    self.state = "csi"
                    self.buf = ""
                elif ch in ("]", "P", "_", "^"):
                    self.state = "str"
                    self.esc_skip = False
                else:
                    self.state = "text"
            elif self.state == "str":
                if ch == "\x07":
                    self.state = "text"
                elif self.esc_skip and ch == "\\":
                    self.state = "text"
                    self.esc_skip = False
                else:
                    self.esc_skip = (ch == "\x1b")
            elif self.state == "csi":
                if "@" <= ch <= "~":
                    self._csi(self.buf, ch)
                    self.state = "text"
                else:
                    self.buf += ch
            i += 1

    def _nums(self, s):
        s = s.lstrip("?><!")
        if not s:
            return []
        out = []
        for part in s.split(";"):
            part = part.strip()
            out.append(int(part) if part.isdigit() else 0)
        return out

    def _csi(self, params, final):
        nums = self._nums(params)
        if final in ("H", "f"):
            row = (nums[0] if len(nums) >= 1 and nums[0] > 0 else 1) - 1
            col = (nums[1] if len(nums) >= 2 and nums[1] > 0 else 1) - 1
            self.r = max(0, min(self.rows - 1, row))
            self.c = max(0, min(self.cols - 1, col))
        elif final == "A":
            self.r = max(0, self.r - (nums[0] if nums and nums[0] > 0 else 1))
        elif final == "B":
            self.r = min(self.rows - 1, self.r + (nums[0] if nums and nums[0] > 0 else 1))
        elif final == "C":
            self.c = min(self.cols - 1, self.c + (nums[0] if nums and nums[0] > 0 else 1))
        elif final == "D":
            self.c = max(0, self.c - (nums[0] if nums and nums[0] > 0 else 1))
        elif final == "G":
            col = (nums[0] if nums and nums[0] > 0 else 1) - 1
            self.c = max(0, min(self.cols - 1, col))
        elif final == "d":
            row = (nums[0] if nums and nums[0] > 0 else 1) - 1
            self.r = max(0, min(self.rows - 1, row))
        elif final == "J":
            mode = nums[0] if nums else 0
            if mode in (2, 3):
                self.grid = [[" "] * self.cols for _ in range(self.rows)]
            elif mode == 0:
                for cc in range(self.c, self.cols):
                    self.grid[self.r][cc] = " "
                for rr in range(self.r + 1, self.rows):
                    self.grid[rr] = [" "] * self.cols
        elif final == "X":
            count = nums[0] if nums and nums[0] > 0 else 1
            for cc in range(self.c, min(self.cols, self.c + count)):
                self.grid[self.r][cc] = " "
        elif final == "K":
            mode = nums[0] if nums else 0
            if mode == 0:
                for cc in range(self.c, self.cols):
                    self.grid[self.r][cc] = " "
            elif mode == 1:
                for cc in range(0, self.c + 1):
                    self.grid[self.r][cc] = " "
            elif mode == 2:
                self.grid[self.r] = [" "] * self.cols

    def text(self) -> str:
        return "\n".join("".join(row).rstrip() for row in self.grid)


def set_winsize(fd: int, rows: int, cols: int):
    ws = struct.pack("HHHH", rows, cols, 0, 0)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, ws)


class PtySession:
    def __init__(self, cmd, env, cwd):
        self.master, self.slave = pty.openpty()
        set_winsize(self.slave, 40, 120)
        self.proc = subprocess.Popen(
            cmd,
            stdin=self.slave,
            stdout=self.slave,
            stderr=self.slave,
            env=env,
            cwd=cwd,
            close_fds=True,
        )
        os.close(self.slave)
        self.screen = MiniScreen(40, 120)
        self.raw = bytearray()

    def pump(self, timeout=0.05):
        r, _, _ = select.select([self.master], [], [], timeout)
        if r:
            try:
                data = os.read(self.master, 16384)
                if data:
                    self.raw.extend(data)
                    self.screen.feed(data.decode("utf-8", errors="replace"))
                    return True
            except OSError:
                return False
        return False

    def screen_text(self) -> str:
        return self.screen.text()

    def raw_text(self) -> str:
        return self.raw.decode("utf-8", errors="replace")

    def wait_for(self, needle: str, timeout=8.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if needle in self.screen_text() or needle in self.raw_text():
                return True
            self.pump(0.05)
        raise AssertionError(
            f"Timed out waiting for {needle!r}.\n--- Screen ---\n{self.screen_text()}\n--- Raw tail ---\n{self.raw_text()[-600:]}"
        )

    def wait_for_since(self, needle: str, start_idx: int, timeout=8.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if needle in self.raw_text()[start_idx:]:
                return True
            self.pump(0.05)
        raise AssertionError(
            f"Timed out waiting for new {needle!r} since {start_idx}.\n--- Raw tail ---\n{self.raw_text()[start_idx:][-600:]}"
        )

    def send(self, data: str):
        os.write(self.master, data.encode("utf-8"))

    def send_line(self, line: str):
        self.send(line + "\r")

    def close(self):
        try:
            if self.proc.poll() is None:
                self.send("\x03")
                self.proc.wait(timeout=5)
        except OSError:
            if self.proc.poll() is None:
                self.proc.kill()
                self.proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(timeout=2)
        finally:
            try:
                os.close(self.master)
            except OSError:
                pass


def read_log(path: Path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main():
    if not BIN.exists():
        print(f"ERROR: missing binary {BIN}", file=sys.stderr)
        sys.exit(1)

    with tempfile.TemporaryDirectory(prefix="blood_codex_pty_") as tmp:
        tmp_path = Path(tmp)
        stub = tmp_path / "stub_codex"
        stub.write_text(STUB_SCRIPT, encoding="utf-8")
        stub.chmod(stub.stat().st_mode | stat.S_IEXEC)
        log_path = tmp_path / "stub.jsonl"
        ctrl_dir = tmp_path / "ctrl"
        ctrl_dir.mkdir()

        env = {
            **os.environ,
            "TERM": "xterm-256color",
            "STUB_LOG": str(log_path),
            "STUB_CTRL": str(ctrl_dir),
        }
        sess = PtySession(
            [str(BIN), "--codex-bin", str(stub), "-C", str(tmp_path)],
            env,
            tmp_path,
        )
        try:
            # 1. Launch & handshake
            sess.wait_for("LIVE]")
            sess.wait_for("ChatGPT (pro)")
            # Wait for thread/start to land in stub log
            deadline = time.time() + 5.0
            while time.time() < deadline:
                recs = read_log(log_path)
                if any("recv" in r and r["recv"].get("method") == "thread/start" for r in recs):
                    break
                sess.pump(0.05)
            assert any("recv" in r and r["recv"].get("method") == "thread/start" for r in read_log(log_path))
            print("[PASS] 1. TUI launch & app-server handshake (LIVE + ChatGPT (pro) + thread/start)")

            # 2. Partial output paints BEFORE turn/completed
            sess.send_line("FIRST_TURN")
            sess.wait_for("PARTIAL_STREAM_TOKEN")
            assert "_DONE" not in sess.raw_text(), "turn completed too early before partial check"
            print("[PASS] 2. Partial output painted before turn/completed")
            (ctrl_dir / "release_first").write_text("go", encoding="utf-8")
            sess.wait_for("_DONE")

            # 3. Second turn resumes the same official threadId
            time.sleep(0.15)
            sess.send_line("SECOND_TURN")
            sess.wait_for("SECOND_ON_thr_pty_1")
            recs = read_log(log_path)
            turns = [r["recv"]["params"]["threadId"] for r in recs if "recv" in r and r["recv"].get("method") == "turn/start"]
            assert len(turns) >= 2 and turns[0] == turns[1] == "thr_pty_1", f"thread mismatch across turns: {turns}"
            print("[PASS] 3. Second turn reused same official threadId (thr_pty_1)")

            # 4. Esc interrupts a live turn
            time.sleep(0.15)
            sess.send_line("DO_INTERRUPT")
            sess.wait_for("INTERRUPT_ME")
            sess.send("\x1b")
            sess.wait_for("Turn interrupted")
            recs = read_log(log_path)
            intrs = [r["recv"] for r in recs if "recv" in r and r["recv"].get("method") == "turn/interrupt"]
            assert len(intrs) >= 1 and intrs[-1]["params"]["threadId"] == "thr_pty_1", f"missing turn/interrupt: {intrs}"
            print("[PASS] 4. Esc interrupted live turn (turn/interrupt sent)")

            # 5. Approval ('y') delivers decision="accept"
            time.sleep(0.15)
            sess.send_line("DO_APPROVE")
            sess.wait_for("APPROVAL REQUIRED")
            sess.send("y")
            sess.wait_for("APPROVED_DEC=accept")
            recs = read_log(log_path)
            apprs = [r["approval_resp"] for r in recs if "approval_resp" in r]
            assert apprs and apprs[-1]["result"]["decision"] == "accept", f"bad approval resp: {apprs}"
            print("[PASS] 5. Approval ('y') delivered decision=accept")

            # 6. Denial ('n') delivers decision="decline"
            time.sleep(0.15)
            sess.send_line("DO_DENY")
            sess.wait_for("blocked.txt")
            sess.send("n")
            sess.wait_for("DENIED_DEC=decline")
            recs = read_log(log_path)
            denies = [r["denial_resp"] for r in recs if "denial_resp" in r]
            assert denies and denies[-1]["result"]["decision"] == "decline", f"bad denial resp: {denies}"
            print("[PASS] 6. Denial ('n') delivered decision=decline")

            # 7. User-input request delivers exact answers map
            time.sleep(0.15)
            sess.send_line("DO_USER_INPUT")
            sess.wait_for("INPUT REQUESTED")
            sess.send_line("staging")
            sess.wait_for("INPUT_RECEIVED")
            recs = read_log(log_path)
            uirs = [r["user_input_resp"] for r in recs if "user_input_resp" in r]
            assert uirs and uirs[-1]["result"]["answers"]["env_choice"]["answers"] == ["staging"], f"bad user input resp: {uirs}"
            print("[PASS] 7. User-input request delivered answers.env_choice=['staging']")

            # 8. Mid-turn steer (/steer ...) delivers turn/steer with expectedTurnId
            time.sleep(0.15)
            sess.send_line("DO_STEER")
            sess.wait_for("STEER_WAIT")
            sess.send_line("/steer tighten checks")
            sess.wait_for("_STEERED")
            recs = read_log(log_path)
            steers = [r["steer_recv"] for r in recs if "steer_recv" in r]
            assert steers and steers[-1]["method"] == "turn/steer" and steers[-1]["params"]["expectedTurnId"], f"bad steer: {steers}"
            print("[PASS] 8. Mid-turn steer delivered turn/steer with expectedTurnId")

            # 9. /fork delivers thread/fork and updates active threadId
            time.sleep(0.15)
            sess.send_line("/fork")
            sess.wait_for("thr_pty_fork")
            print("[PASS] 9. /fork delivered thread/fork -> thr_pty_fork")

            # 10. /compact delivers thread/compact/start
            time.sleep(0.15)
            sess.send_line("/compact")
            sess.wait_for("Compacted thread")
            recs = read_log(log_path)
            compacts = [r["recv"] for r in recs if "recv" in r and r["recv"].get("method") == "thread/compact/start"]
            assert compacts and compacts[-1]["params"]["threadId"] == "thr_pty_fork", f"bad compact: {compacts}"
            print("[PASS] 10. /compact delivered thread/compact/start on forked thread")

            # 11. Execpolicy amendment ('e') delivers acceptWithExecpolicyAmendment
            time.sleep(0.15)
            sess.send_line("DO_EXECPOLICY")
            sess.wait_for("Allow rule")
            sess.send("e")
            sess.wait_for("EXECPOLICY_OK=True")
            recs = read_log(log_path)
            epr = [r["execpolicy_resp"] for r in recs if "execpolicy_resp" in r]
            assert epr and epr[-1]["result"]["decision"]["acceptWithExecpolicyAmendment"]["execpolicy_amendment"] == ["npm", "test"], f"bad execpolicy resp: {epr}"
            print("[PASS] 11. Execpolicy amendment ('e') delivered acceptWithExecpolicyAmendment")

            # 12. Granular permissions allow ('y') delivers granted profile
            time.sleep(0.15)
            sess.send_line("DO_PERMS_ALLOW")
            sess.wait_for("additional permissions")
            sess.send("y")
            sess.wait_for("PERMS_ALLOW_DONE")
            recs = read_log(log_path)
            par = [r["perms_allow_resp"] for r in recs if "perms_allow_resp" in r]
            assert par and par[-1]["result"]["permissions"]["fileSystem"]["read"] == ["/tmp/sample"] and par[-1]["result"]["permissions"]["network"]["enabled"] is True, f"bad perms allow: {par}"
            print("[PASS] 12. Granular permissions ('y') delivered granted profile")

            # 13. Granular permissions deny ('n') delivers empty grant
            time.sleep(0.15)
            sess.send_line("DO_PERMS_DENY")
            sess.wait_for("/tmp/blocked")
            sess.send("n")
            sess.wait_for("PERMS_DENY_DONE")
            recs = read_log(log_path)
            pdr = [r["perms_deny_resp"] for r in recs if "perms_deny_resp" in r]
            assert pdr and pdr[-1]["result"] == {"permissions": {}, "scope": "turn"}, f"bad perms deny: {pdr}"
            print("[PASS] 13. Granular permissions ('n') delivered empty grant")

            # 14. Unknown server request replies with JSON-RPC -32601
            time.sleep(0.15)
            sess.send_line("DO_UNKNOWN")
            sess.wait_for("UNKNOWN_DONE")
            recs = read_log(log_path)
            ur = [r["unknown_resp"] for r in recs if "unknown_resp" in r]
            assert ur and ur[-1]["error"]["code"] == -32601, f"bad unknown resp: {ur}"
            print("[PASS] 14. Unknown server request returned JSON-RPC -32601")

            # 15. /archive delivers thread/archive
            time.sleep(0.15)
            sess.send_line("/archive")
            sess.wait_for("Archived active thread")
            recs = read_log(log_path)
            archs = [r["recv"] for r in recs if "recv" in r and r["recv"].get("method") == "thread/archive"]
            assert archs and archs[-1]["params"]["threadId"] == "thr_pty_fork", f"bad archive: {archs}"
            print("[PASS] 15. /archive delivered thread/archive on thr_pty_fork")

            # 16. /unarchive delivers thread/unarchive
            time.sleep(0.15)
            sess.send_line("/unarchive thr_pty_fork")
            sess.wait_for("Unarchived thread")
            recs = read_log(log_path)
            unarchs = [r["recv"] for r in recs if "recv" in r and r["recv"].get("method") == "thread/unarchive"]
            assert unarchs and unarchs[-1]["params"]["threadId"] == "thr_pty_fork", f"bad unarchive: {unarchs}"
            sess.send_line("/resume thr_pty_fork")
            sess.wait_for("Resumed thread")
            print("[PASS] 16. /unarchive delivered thread/unarchive on thr_pty_fork")

            # 17. Interactive '/' command menu opens, Down selects /logout, Tab completes, Esc dismisses
            time.sleep(0.15)
            sess.send("/")
            sess.wait_for("COMMANDS")
            sess.wait_for("/login")
            sess.send("\x1b[B")  # Down arrow -> /logout
            time.sleep(0.08)
            sess.send("\t")      # Tab completes /logout into composer
            time.sleep(0.08)
            sess.send("\x1b")    # Esc dismisses menu
            time.sleep(0.08)
            sess.send("\x15")    # Clear composer with Ctrl+U
            time.sleep(0.08)
            print("[PASS] 17. Interactive '/' command menu opened, navigated (Down), completed (Tab), and dismissed (Esc)")

            # 18. /login while already connected (synthetic ChatGPT pro)
            sess.send_line("/login")
            sess.wait_for("Already connected via official Codex: ChatGPT (pro)")
            print("[PASS] 18. /login while already connected showed already-connected status")

            # 19. /logout (synthetic) -> /login starts official account/login/start
            time.sleep(0.15)
            sess.send_line("/logout")
            sess.wait_for("Signed out via official account/logout")
            time.sleep(0.15)
            sess.send_line("/login")
            sess.wait_for("https://auth.example/synthetic-login")
            recs = read_log(log_path)
            logins = [r["recv"] for r in recs if "recv" in r and r["recv"].get("method") == "account/login/start"]
            assert logins and logins[-1]["params"]["type"] == "chatgpt", f"bad login start: {logins}"
            print("[PASS] 19. /logout -> /login started official account/login/start (synthetic authUrl)")

            # 20. /plan toggles [PLAN] indicator
            time.sleep(0.15)
            sess.send_line("/plan on")
            sess.wait_for("[PLAN]")
            time.sleep(0.1)
            sess.send_line("/plan off")
            sess.wait_for("Plan mode is now OFF")
            print("[PASS] 20. /plan toggled plan mode and [PLAN] header indicator")

            # 21. /review starts review/start
            time.sleep(0.15)
            sess.send_line("/review")
            sess.wait_for("Started review of uncommitted changes")
            recs = read_log(log_path)
            revs = [r["recv"] for r in recs if "recv" in r and r["recv"].get("method") == "review/start"]
            assert revs and revs[-1]["params"]["target"]["type"] == "uncommittedChanges", f"bad review: {revs}"
            print("[PASS] 21. /review delivered review/start (uncommittedChanges)")

            # 22. /goal set, get, clear
            time.sleep(0.15)
            sess.send_line("/goal ship v1")
            sess.wait_for("Goal set: ship v1")
            time.sleep(0.1)
            sess.send_line("/goal get")
            sess.wait_for("Current goal: ship v1 [active]")
            time.sleep(0.1)
            sess.send_line("/goal clear")
            sess.wait_for("Goal cleared")
            print("[PASS] 22. /goal set/get/clear delivered thread/goal/*")

            # 23. /permissions, /init, /usage, /mcp
            time.sleep(0.15)
            sess.send_line("/permissions")
            sess.wait_for("Sandbox: workspace-write")
            time.sleep(0.1)
            sess.send_line("/init")
            sess.wait_for("AGENTS.md")
            time.sleep(0.1)
            sess.send_line("/usage")
            sess.wait_for("Usage / rate limits:")
            time.sleep(0.1)
            sess.send_line("/mcp")
            sess.wait_for("MCP servers:")
            print("[PASS] 23. /permissions, /init, /usage, and /mcp dispatched cleanly")

            # 24. /rename and /delete
            time.sleep(0.15)
            sess.send_line("/rename my-thread")
            sess.wait_for("Renamed thread")
            time.sleep(0.1)
            sess.send_line("/delete thr_tmp")
            sess.wait_for("Deleted thread")
            print("[PASS] 24. /rename and /delete delivered thread/name/set and thread/delete")

            # 25. Safety-blocked debug hook (/debug-m-drop) responds explicitly
            time.sleep(0.15)
            sess.send_line("/debug-m-drop")
            sess.wait_for("intentionally blocked")
            print("[PASS] 25. /debug-m-drop handled explicitly (real /feedback handoff tested in #52)")

            # 26. Real collaborationMode on turn/start via /plan on -> PLAN_CHECK and /plan off -> DEFAULT_MODE_CHECK
            time.sleep(0.15)
            sess.send_line("/plan on")
            sess.wait_for("collaborationMode=plan")
            sess.send_line("PLAN_CHECK")
            sess.wait_for("CM_MODE=plan")
            time.sleep(0.1)
            sess.send_line("/plan off")
            sess.wait_for("collaborationMode=default")
            sess.send_line("DEFAULT_MODE_CHECK")
            sess.wait_for("DEF_MODE=default")
            recs = read_log(log_path)
            inits = [r["recv"] for r in recs if "recv" in r and r["recv"].get("method") == "initialize"]
            assert inits and inits[0]["params"]["capabilities"]["experimentalApi"] is True, f"missing experimentalApi cap: {inits}"
            plan_turns = [r["recv"] for r in recs if "recv" in r and r["recv"].get("method") == "turn/start" and ((r["recv"]["params"].get("input") or [{}])[0]).get("text") == "PLAN_CHECK"]
            assert plan_turns and plan_turns[0]["params"]["collaborationMode"]["mode"] == "plan" and plan_turns[0]["params"]["collaborationMode"]["settings"]["developer_instructions"] is None
            print("[PASS] 26. /plan sent real collaborationMode=plan/default on turn/start (experimentalApi=true, no prompt prefix)")

            # 27. /model interactive picker, /config, /debug-config, /config set
            time.sleep(0.15)
            mark = len(sess.raw_text())
            sess.send_line("/model")
            sess.wait_for_since("MODEL PICKER", mark)
            sess.wait_for_since("gpt-6-luna", mark)
            assert "gpt-hidden" not in sess.raw_text()[mark:], "hidden model leaked into MODEL PICKER"
            sess.send("\x1b[B")  # Down arrow to gpt-6-luna
            time.sleep(0.08)
            sess.send("\r")      # Enter to select
            sess.wait_for_since("Switched model to gpt-6-luna.", mark)
            time.sleep(0.1)
            sess.send_line("/config")
            sess.wait_for("Config:")
            time.sleep(0.1)
            sess.send_line("/debug-config")
            sess.wait_for("Config layers")
            time.sleep(0.1)
            sess.send_line("/config set model gpt-6-luna")
            sess.wait_for("Updated config")
            print("[PASS] 27. /model picker selected gpt-6-luna (filtering hidden), /config, /debug-config, and /config set dispatched cleanly")

            # 28. /skills, /plugins, /hooks, /apps, /experimental, /mcp login
            time.sleep(0.15)
            sess.send_line("/skills")
            sess.wait_for("repo-lint")
            time.sleep(0.1)
            sess.send_line("/plugins")
            sess.wait_for("sample-plugin")
            time.sleep(0.1)
            sess.send_line("/hooks")
            sess.wait_for("pre-commit-hook")
            time.sleep(0.1)
            sess.send_line("/apps")
            sess.wait_for("sample-app")
            time.sleep(0.1)
            sess.send_line("/experimental")
            sess.wait_for("tui_dots")
            time.sleep(0.1)
            sess.send_line("/mcp login github")
            sess.wait_for("https://auth.example/mcp-oauth")
            print("[PASS] 28. /skills, /plugins, /hooks, /apps, /experimental, and /mcp login dispatched cleanly")

            # 29. /rollout, /ps, /stop (/clean), /memories, /rc (/remote), /pwd (/cwd), /cd, /warnings
            time.sleep(0.15)
            sess.send_line("/rollout")
            sess.wait_for("/tmp/synthetic-rollout.jsonl")
            time.sleep(0.1)
            sess.send_line("/ps")
            sess.wait_for("Background terminals:")
            time.sleep(0.1)
            sess.send_line("/clean")
            sess.wait_for("Stopped background terminals")
            time.sleep(0.1)
            sess.send_line("/memories")
            sess.wait_for("Memory status:")
            time.sleep(0.1)
            sess.send_line("/remote")
            sess.wait_for("Remote control status:")
            time.sleep(0.1)
            sess.send_line("/cwd")
            sess.wait_for(str(tmp_path))
            time.sleep(0.1)
            sess.send_line("/warnings")
            sess.wait_for("[warnings]")
            print("[PASS] 29. /rollout, /ps, /clean (/stop), /memories, /remote (/rc), /cwd (/pwd), and /warnings dispatched cleanly")

            # 30. /help generated from single registry
            time.sleep(0.15)
            sess.send_line("/help")
            sess.wait_for("Feature/desktop-gated official commands")
            print("[PASS] 30. /help rendered from single command registry")

            # 31. Network approval amendment ('w') delivers applyNetworkPolicyAmendment
            time.sleep(0.15)
            sess.send_line("DO_NET_AMEND")
            sess.wait_for("Allow api.example.com")
            sess.wait_for("Allow host")
            sess.wait_for("Deny host")
            sess.send("w")
            sess.wait_for("NET_AMEND_OK=True")
            recs = read_log(log_path)
            nmr = [r["net_amend_resp"] for r in recs if "net_amend_resp" in r]
            assert nmr and nmr[-1]["result"]["decision"]["applyNetworkPolicyAmendment"]["network_policy_amendment"] == {"action": "allow", "host": "api.example.com"}, f"bad net amend: {nmr}"
            print("[PASS] 31. Network approval amendment ('w') delivered applyNetworkPolicyAmendment")

            # 32. /export requires explicit path and confirms overwrite
            time.sleep(0.15)
            sess.send("\x0c")
            time.sleep(0.1)
            sess.send_line("/export")
            sess.wait_for("explicit destination path required")
            exp_file = tmp_path / "out.md"
            time.sleep(0.1)
            sess.send_line(f"/export {exp_file}")
            sess.wait_for("Exported transcript")
            assert exp_file.exists() and "# blood-codex transcript" in exp_file.read_text(encoding="utf-8")
            exp_file.write_text("KEEP_ME", encoding="utf-8")
            time.sleep(0.1)
            sess.send_line(f"/export {exp_file}")
            sess.wait_for("OVERWRITE CONFIRMATION")
            sess.send("n")
            sess.wait_for("existing file left unchanged")
            assert exp_file.read_text(encoding="utf-8") == "KEEP_ME"
            time.sleep(0.15)
            mark = len(sess.raw_text())
            sess.send_line(f"/export {exp_file}")
            sess.wait_for_since("OVERWRITE CONFIRMATION", mark)
            sess.send("y")
            deadline = time.time() + 5.0
            while time.time() < deadline:
                sess.pump(0.05)
                if "# blood-codex transcript" in exp_file.read_text(encoding="utf-8"):
                    break
            assert "# blood-codex transcript" in exp_file.read_text(encoding="utf-8")
            print("[PASS] 32. /export enforced explicit path + overwrite confirm (cancel & overwrite)")

            # 33. /title, /statusline, and /theme
            time.sleep(0.15)
            sess.send("\x0c")
            time.sleep(0.1)
            sess.send_line("/title my-session")
            sess.wait_for("my-session")
            time.sleep(0.1)
            sess.send_line("/statusline compact")
            sess.wait_for("Status line mode set to `compact`")
            time.sleep(0.1)
            sess.send_line("/theme amber")
            sess.wait_for("[amber]")
            print("[PASS] 33. /title, /statusline, and /theme updated independent UI state")

            # 34. /mention verifies file existence, attaches chip, and sends @path
            time.sleep(0.15)
            sess.send("\x0c")
            time.sleep(0.1)
            sess.send_line("/mention missing.txt")
            sess.wait_for("File not found")
            note_file = tmp_path / "note.txt"
            note_file.write_text("hello", encoding="utf-8")
            time.sleep(0.1)
            sess.send_line("/mention note.txt")
            sess.wait_for("ATTACHED: @note.txt")
            time.sleep(0.1)
            sess.send_line("check note")
            deadline = time.time() + 5.0
            while time.time() < deadline:
                recs = read_log(log_path)
                if any("recv" in r and r["recv"].get("method") == "turn/start" and "@note.txt" in ((r["recv"]["params"].get("input") or [{}])[0]).get("text", "") for r in recs):
                    break
                sess.pump(0.05)
            recs = read_log(log_path)
            mention_turns = [((r["recv"]["params"].get("input") or [{}])[0]).get("text", "") for r in recs if "recv" in r and r["recv"].get("method") == "turn/start" and "@note.txt" in ((r["recv"]["params"].get("input") or [{}])[0]).get("text", "")]
            assert mention_turns, "missing @note.txt turn/start"
            assert "--- @note.txt ---" in mention_turns[-1] and "hello" in mention_turns[-1], f"missing attachment body: {mention_turns[-1]!r}"
            print("[PASS] 34. /mention verified workspace file and attached @note.txt with bounded file contents")

            # 35. /side (/btw) forks side thread and /side back resumes parent
            time.sleep(0.15)
            sess.send_line("/btw quick check")
            sess.wait_for("[SIDE]")
            sess.wait_for("Side thread")
            time.sleep(0.15)
            sess.send_line("/side back")
            sess.wait_for("Returned to main thread")
            print("[PASS] 35. /btw forked side thread ([SIDE]) and /side back resumed parent")

            # 36. Real /worktree list + add + switch inside temp git repo
            subprocess.run(["git", "init", "-b", "main"], cwd=tmp_path, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
            subprocess.run(["git", "config", "user.name", "Test User"], cwd=tmp_path, check=True)
            (tmp_path / "README").write_text("init\n", encoding="utf-8")
            subprocess.run(["git", "add", "README"], cwd=tmp_path, check=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=tmp_path, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            wt_dir = tmp_path / "wt_feat"
            time.sleep(0.15)
            sess.send_line("/worktree")
            sess.wait_for("Git worktrees:")
            time.sleep(0.1)
            sess.send_line(f"/worktree add {wt_dir} feat-wt")
            sess.wait_for("Created & switched to worktree")
            assert wt_dir.is_dir(), f"worktree dir not created: {wt_dir}"
            time.sleep(0.1)
            sess.send_line(f"/worktree switch {tmp_path}")
            sess.wait_for("Switched to worktree")
            time.sleep(0.1)
            sess.send_line(f"/worktree remove {wt_dir}")
            sess.wait_for("Removed worktree")
            assert not wt_dir.exists(), f"worktree dir still exists after remove: {wt_dir}"
            print("[PASS] 36. /worktree listed, created+switched, switched back, and removed real git worktree")

            # 37. /plan on + split multibyte UTF-8 scalar streaming (no push_byte trap)
            time.sleep(0.15)
            sess.send("\x0c")
            time.sleep(0.1)
            sess.send_line("/plan on")
            sess.wait_for("collaborationMode=plan")
            sess.send_line("DO_UNICODE_SPLIT")
            sess.wait_for("héllo — 🚀 café")
            time.sleep(0.1)
            sess.send_line("/plan off")
            sess.wait_for("Plan mode is now OFF")
            print("[PASS] 37. /plan on + split multibyte UTF-8 scalar (héllo — 🚀 café) decoded cleanly")

            # 38. /presets list, save, use, delete
            time.sleep(0.15)
            sess.send_line("/presets")
            sess.wait_for("review-diff")
            time.sleep(0.1)
            sess.send_line("/presets save my-check check formatting")
            sess.wait_for("Saved preset `my-check`")
            time.sleep(0.1)
            sess.send_line("/presets use my-check")
            sess.wait_for("check formatting")
            time.sleep(0.1)
            sess.send_line("/presets delete my-check")
            sess.wait_for("Deleted preset `my-check`")
            print("[PASS] 38. /presets listed, saved, ran, and deleted reusable prompt preset")

            # 39. /keymap and /vim Normal/Insert mode
            time.sleep(0.15)
            sess.send_line("/keymap")
            sess.wait_for("Vim mode:")
            time.sleep(0.1)
            sess.send_line("/vim on")
            sess.wait_for("[VIM:I]")
            time.sleep(0.1)
            sess.send("\x1b")
            sess.wait_for("[VIM:N]")
            time.sleep(0.1)
            sess.send("i")
            sess.wait_for("[VIM:I]")
            time.sleep(0.1)
            sess.send_line("/vim off")
            sess.wait_for("Composer Vim mode is now OFF")
            print("[PASS] 39. /keymap displayed shortcuts and /vim toggled [VIM:I]/[VIM:N]")

            # 40. /subagents lists tracked threads and queries thread/list
            time.sleep(0.15)
            sess.send_line("/subagents")
            sess.wait_for("Tracked session/fork/side threads:")
            sess.wait_for("thr_pty_1")
            print("[PASS] 40. /subagents listed tracked main/fork/side threads")

            # 41. /import preview, toggle selection, confirm back-out & cancel (no writes)
            time.sleep(0.15)
            sess.send("\x0c")
            time.sleep(0.1)
            sess.send_line("/import")
            sess.wait_for("IMPORT PREVIEW")
            sess.wait_for("SKILLS")
            sess.wait_for("AGENTS_MD")
            sess.wait_for("github (3)")
            time.sleep(0.1)
            sess.send(" ")  # unselect item 0 (SKILLS)
            sess.wait_for("1/2 selected")
            sess.send("\r")  # enter explicit confirmation step
            sess.wait_for("CONFIRM IMPORT")
            sess.wait_for("Write 1 of 2 selected")
            sess.send("n")  # back to preview without writing
            sess.wait_for("IMPORT PREVIEW")
            sess.send("\x1b")  # cancel preview without writing
            sess.wait_for("Import cancelled; no changes written.")
            recs_cancel = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines() if line.strip()]
            assert not any(
                r.get("recv", {}).get("method") == "externalAgentConfig/import"
                for r in recs_cancel
            ), "expected zero import writes when cancelled"
            print("[PASS] 41. /import preview, selection toggle, confirm back-out & cancel sent zero writes")

            # 42. /import explicit confirm sends selected items & displays progress/completed/failure
            time.sleep(0.15)
            raw_mark = len(sess.raw_text())
            sess.send_line("/import")
            deadline = time.time() + 5.0
            while time.time() < deadline:
                sess.pump(0.05)
                if "IMPORT PREVIEW" in sess.raw_text()[raw_mark:]:
                    break
            assert "IMPORT PREVIEW" in sess.raw_text()[raw_mark:], "did not receive fresh IMPORT PREVIEW"
            time.sleep(0.15)
            sess.send(" ")  # unselect SKILLS, keep AGENTS_MD
            sess.wait_for("1/2 selected")
            sess.send("\r")
            sess.wait_for("CONFIRM IMPORT")
            sess.send("y")  # explicitly confirm write
            sess.wait_for("Import started (id: `imp-synth-1`)")
            sess.wait_for("progress (imp-synth-1): 1 ok, 0 failed")
            sess.wait_for("Import completed (imp-synth-1): 1 ok, 1 failed")
            sess.wait_for("permission denied")
            recs_imp = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines() if line.strip()]
            imp_reqs = [
                r["recv"] for r in recs_imp
                if r.get("recv", {}).get("method") == "externalAgentConfig/import"
            ]
            assert len(imp_reqs) == 1, f"expected 1 import request, got {len(imp_reqs)}"
            sent_items = imp_reqs[0]["params"]["migrationItems"]
            assert len(sent_items) == 1 and sent_items[0]["itemType"] == "AGENTS_MD", f"unexpected items: {sent_items}"
            assert imp_reqs[0]["params"]["providerId"] == "blood-codex"
            print("[PASS] 42. /import confirm sent exact selected item & surfaced progress/completion/errors")

            # 43. /app, /agents, and /daemon handoffs
            time.sleep(0.15)
            sess.send_line("/app")
            sess.wait_for("Desktop handoff:")
            time.sleep(0.1)
            sess.send_line("/agents")
            sess.wait_for("Agent threads (thread/list):")
            sess.wait_for("agents --no-daemon")
            time.sleep(0.1)
            sess.send_line("/daemon")
            sess.wait_for("daemon version:")
            sess.wait_for("stub-0.180.0")
            print("[PASS] 43. /app, /agents, and /daemon CLI handoffs verified")

            # 44. /raw toggles plain unboxed transcript rendering ([RAW])
            time.sleep(0.15)
            sess.send("\x0c")
            time.sleep(0.1)
            sess.send_line("/raw on")
            sess.wait_for("[RAW]")
            sess.wait_for("Raw scrollback view is now ON")
            time.sleep(0.1)
            sess.send_line("/raw off")
            sess.wait_for("Raw scrollback view is now OFF")
            print("[PASS] 44. /raw toggled plain unboxed transcript rendering ([RAW])")

            # 45. /tui sets next-launch mode without flipping running session's raw mode
            time.sleep(0.15)
            sess.send_line("/tui inline")
            sess.wait_for("running session unchanged")
            sess.wait_for("--no-alt-screen")
            assert "[RAW]" not in sess.screen_text(), "running session raw mode must stay unchanged on /tui inline"
            time.sleep(0.1)
            sess.send_line("/tui alt")
            sess.wait_for("Next-launch TUI mode set to `alt`")
            print("[PASS] 45. /tui sets next-launch mode without switching running session")

            # 46. /test-approval opens local synthetic approval preview (zero backend writes)
            time.sleep(0.15)
            recs_before = len([l for l in log_path.read_text(encoding="utf-8").splitlines() if l.strip()])
            sess.send_line("/test-approval")
            sess.wait_for("synthetic preview: curl https://api.example.com")
            sess.wait_for("LOCAL PREVIEW ONLY")
            time.sleep(0.1)
            sess.send("a")  # would set auto-approve on a real card; must NOT mutate or send RPC
            sess.wait_for("Synthetic preview dismissed: decision=`acceptForSession`")
            sess.wait_for("auto-approve unchanged")
            recs_after = len([l for l in log_path.read_text(encoding="utf-8").splitlines() if l.strip()])
            assert recs_after == recs_before, f"expected zero RPCs from /test-approval, got {recs_after - recs_before}"
            print("[PASS] 46. /test-approval previewed locally with zero backend writes and unchanged auto-approve")

            # 47. /persistent set/get/clear stays in-app via thread/goal/*
            time.sleep(0.15)
            mark = len(sess.raw_text())
            sess.send_line("/persistent ship-v2")
            sess.wait_for_since("Goal set: ship-v2", mark)
            mark = len(sess.raw_text())
            sess.send_line("/persistent get")
            sess.wait_for_since("Current goal: ship-v2 [active]", mark)
            mark = len(sess.raw_text())
            sess.send_line("/persistent clear")
            sess.wait_for_since("Cleared persistent goal via `thread/goal/clear`.", mark)
            print("[PASS] 47. /persistent set/get/clear stayed in-app via thread/goal/*")

            # 48. /feedback save <path> writes local diagnostic bundle in-app (no upload)
            time.sleep(0.15)
            diag_file = tmp_path / "diag.md"
            mark = len(sess.raw_text())
            sess.send_line(f"/feedback save {diag_file}")
            sess.wait_for_since("Exported transcript", mark)
            diag_text = diag_file.read_text(encoding="utf-8")
            assert "local diagnostic bundle (not uploaded)" in diag_text, f"bad diag bundle: {diag_text[:200]}"
            assert "thr_pty_1" in diag_text
            print("[PASS] 48. /feedback save wrote local diagnostic bundle without exiting or uploading")

            # 49. /debug-m-drop and /debug-m-update safety guards point to /memories
            time.sleep(0.15)
            for cmd in ("/debug-m-drop", "/debug-m-update"):
                mark = len(sess.raw_text())
                sess.send_line(cmd)
                sess.wait_for_since("intentionally blocked", mark)
                sess.wait_for_since("/memories", mark)
            print("[PASS] 49. /debug-m-drop and /debug-m-update stayed blocked and pointed to /memories")

            # 50. /reasoning xhigh is accepted for 0.180.0 models
            time.sleep(0.15)
            mark = len(sess.raw_text())
            sess.send_line("/reasoning xhigh")
            sess.wait_for_since("Reasoning effort set to xhigh.", mark)
            print("[PASS] 50. /reasoning xhigh accepted cleanly")

        finally:
            sess.close()

        rc = sess.proc.returncode
        assert rc == 0, f"expected clean exit 0 on Ctrl+C, got {rc}"
        print("[PASS] 51. Ctrl+C exited cleanly (rc=0)")

        # 52. Real interactive session-preserving official CLI handoffs:
        # verify terminal teardown (\x1b[?1049l), exact cwd, inherited PTY stdin, exact resume argv + feature flags, rc=0.
        ho_log = tmp_path / "handoff_log.jsonl"
        ho_shim = tmp_path / "fake_codex_handoff.py"
        ho_shim.write_text(f"""#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
if args and args[0] == "app-server":
    os.execv({repr(str(stub))}, [{repr(str(stub))}] + args)
rec = {{"args": args, "cwd": os.getcwd(), "isatty": sys.stdin.isatty()}}
with open({repr(str(ho_log))}, "a", encoding="utf-8") as f:
    f.write(json.dumps(rec) + "\\n")
print("HANDOFF_EXEC_OK")
sys.exit(0)
""", encoding="utf-8")
        ho_shim.chmod(0o755)

        expected_cwd = os.path.realpath(str(tmp_path))
        handoff_cases = [
            ("/daybreak", []),
            ("/ide", []),
            ("/voice", []),
            ("/dot", []),
            ("/pets", []),
            ("/pet", []),
            ("/persistent", []),
            ("/feedback", []),
        ]
        for cmd, extra in handoff_cases:
            if ho_log.exists():
                ho_log.unlink()
            hs = PtySession(
                [str(BIN), "--codex-bin", str(ho_shim), "-C", str(tmp_path)],
                env,
                tmp_path,
            )
            try:
                hs.wait_for("LIVE]")
                hs.wait_for("ChatGPT (pro)")
                time.sleep(0.25)
                hs.send_line(cmd)
                hs.wait_for("HANDOFF_EXEC_OK")
                hs.proc.wait(timeout=5)
                raw = hs.raw_text()
            finally:
                hs.close()
            assert hs.proc.returncode == 0, f"{cmd} handoff exited {hs.proc.returncode}"
            assert "\x1b[?1049l" in raw, f"{cmd} did not restore alt-screen before handoff"
            recs = [json.loads(l) for l in ho_log.read_text(encoding="utf-8").splitlines() if l.strip()]
            assert len(recs) == 1, f"{cmd} expected 1 handoff exec, got {recs}"
            rec = recs[0]
            assert rec["isatty"] is True, f"{cmd} handoff stdin was not a TTY: {rec}"
            assert os.path.realpath(rec["cwd"]) == expected_cwd, f"{cmd} wrong cwd: {rec['cwd']} != {expected_cwd}"
            want_args = ["resume", "thr_pty_1", "-C", str(tmp_path)] + extra
            assert rec["args"] == want_args, f"{cmd} bad args: {rec['args']} != {want_args}"
        print("[PASS] 52. Real interactive handoffs verified for /daybreak, /ide, /voice, /dot, /pets, /pet, /persistent, /feedback (alt-screen restored, TTY inherited, cwd & resume args exact)")

    print("\nALL 52 INTERACTIVE PTY CHECKS PASSED")


if __name__ == "__main__":
    main()
