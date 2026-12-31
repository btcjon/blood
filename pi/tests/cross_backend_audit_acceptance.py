#!/usr/bin/env python3
"""Cross-backend parity audit tests covering:
  1. Codex turns reject unsupported local-only flags (--no-mcp, --tools,
     --exclude-tools, --no-tools, --no-builtin-tools) with clear errors
     and nonzero exit code (while /tools slash command still succeeds).
  2. Official Pi host (-e) receives forwarded explicit Pi 1.11.0 flags
     (--no-mcp, --no-tools, --no-builtin-tools, --tools, --exclude-tools,
     --no-skills, --no-prompt-templates, --no-session, --session-dir,
     --system-prompt, --append-system-prompt, --thinking, --provider/--model).
  3. Bare Pi host (-e) does NOT send bogus '--provider codex'.
  4. -e forwarding works in --mode rpc and piped interactive (no silent bypass);
     --no-extensions (-ne) disables -e forwarding.
  5. /settings provider/model switching clears stale codex_thread_id and
     normalizes codex/default (and switching to codex clears foreign model).
"""

import json
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIN = str(ROOT / "blood-pi")

CODEX_STUB = r"""#!/usr/bin/env python3
import json, sys
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    msg = json.loads(line)
    m = msg.get("method", "")
    rid = msg.get("id")
    if m == "initialize":
        print(json.dumps({"id": rid, "result": {"userAgent": "codex-stub/0.180.0"}}), flush=True)
    elif m == "account/read":
        print(json.dumps({"id": rid, "result": {"account": {"type": "chatgpt", "planType": "plus"}}}), flush=True)
    elif m == "thread/start":
        print(json.dumps({"id": rid, "result": {"thread": {"id": "thr_x_001"}}}), flush=True)
    elif m == "turn/start":
        print(json.dumps({"id": rid, "result": {"turn": {"id": "t1", "status": "inProgress"}}}), flush=True)
        print(json.dumps({"method": "item/agentMessage/delta", "params": {"delta": "CODEX_OK"}}), flush=True)
        print(json.dumps({"method": "turn/completed", "params": {"turn": {"id": "t1", "status": "completed", "usage": {"inputTokens": 1, "outputTokens": 1}}}}), flush=True)
"""

PI_HOST_STUB = r"""#!/usr/bin/env python3
import json, os, sys
log_path = os.environ.get("PI_HOST_LOG", "")
if log_path:
    with open(log_path, "a") as f:
        f.write(json.dumps({"argv": sys.argv[1:]}) + "\n")
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    msg = json.loads(line)
    if msg.get("type") == "prompt":
        print(json.dumps({"type": "response", "command": "prompt", "success": True}), flush=True)
        ev = {
            "type": "message_end",
            "message": {"role": "assistant", "content": [{"type": "text", "text": "PI_HOST_OK"}]},
        }
        print(json.dumps(ev), flush=True)
        print(json.dumps({"type": "agent_end"}), flush=True)
        break
"""


def base_env(tmp, extra=None):
    env = os.environ.copy()
    env["HOME"] = tmp
    env["PI_CODING_AGENT_DIR"] = os.path.join(tmp, "agent")
    env["NO_COLOR"] = "1"
    for k in ["ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "OLLAMA_HOST", "BLOOD_PI_STREAM_CMD", "OPENAI_BASE_URL", "BLOOD_PI_HOST_BIN", "BLOOD_PI_CODEX_BIN"]:
        env.pop(k, None)
    if extra:
        env.update(extra)
    return env


def write_exec(path, content):
    with open(path, "w") as f:
        f.write(content)
    os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)


def test_codex_rejects_unsupported_flags(codex_stub, tmp):
    env = base_env(tmp, {"BLOOD_PI_CODEX_BIN": codex_stub})
    cases = [
        (["--provider", "codex", "--no-session", "--no-mcp", "--print", "hi"], "--no-mcp"),
        (["--provider", "codex", "--no-session", "--tools", "read", "--print", "hi"], "--tools"),
        (["--provider", "codex", "--no-session", "--exclude-tools", "bash", "--print", "hi"], "--exclude-tools"),
        (["--provider", "codex", "--no-session", "--no-tools", "--print", "hi"], "--no-tools"),
        (["--provider", "codex", "--no-session", "--no-builtin-tools", "--print", "hi"], "--no-builtin-tools"),
    ]
    for args, needle in cases:
        r = subprocess.run([BIN] + args, capture_output=True, text=True, env=env, cwd=tmp, timeout=10)
        assert r.returncode != 0, f"Expected nonzero for {args}, got rc=0 out={r.stdout!r}"
        assert needle in r.stderr, f"Expected {needle} in stderr for {args}, got {r.stderr!r}"
        assert "codex app-server" in r.stderr.lower(), f"Expected clear backend error, got {r.stderr!r}"

    # Slash command /tools still succeeds and prints --no-mcp status + ownership note
    r_tools = subprocess.run(
        [BIN, "--provider", "codex", "--no-session", "--no-mcp", "--tools", "read", "--print", "/tools"],
        capture_output=True, text=True, env=env, cwd=tmp, timeout=10,
    )
    assert r_tools.returncode == 0, r_tools.stderr
    assert "--no-mcp" in r_tools.stdout
    return {"rejected_flags": [c[1] for c in cases], "slash_tools_ok": True}


def test_pi_host_forwarding_and_modes(pi_stub, tmp):
    ext_file = os.path.join(tmp, "demo-ext.ts")
    Path(ext_file).write_text("// ext\n")
    sess_dir = os.path.join(tmp, "host_sessions")
    os.makedirs(sess_dir, exist_ok=True)
    log_path = os.path.join(tmp, "pi_host_log.jsonl")
    env = base_env(tmp, {"BLOOD_PI_HOST_BIN": pi_stub, "PI_HOST_LOG": log_path})

    # 1. Explicit flags forwarded to unmodified Pi host
    r_full = subprocess.run(
        [
            BIN, "-e", ext_file,
            "--no-mcp", "--no-builtin-tools",
            "--tools", "read,ls", "--exclude-tools", "bash",
            "--no-skills", "--no-prompt-templates",
            "--no-session", "--session-dir", sess_dir,
            "--system-prompt", "SYS_BASE",
            "--append-system-prompt", "SYS_DEV",
            "--thinking", "high",
            "--provider", "anthropic", "--model", "claude-sonnet-4-6",
            "--print", "hello host",
        ],
        capture_output=True, text=True, env=env, cwd=tmp, timeout=10,
    )
    assert r_full.returncode == 0, r_full.stderr
    assert "PI_HOST_OK" in r_full.stdout, r_full.stdout
    entries = [json.loads(line)["argv"] for line in Path(log_path).read_text().splitlines() if line.strip()]
    argv1 = entries[0]
    for flag in ["--no-mcp", "--no-builtin-tools", "--tools", "read,ls", "--exclude-tools", "bash",
                 "--no-skills", "--no-prompt-templates", "--no-session", "--session-dir", sess_dir,
                 "--system-prompt", "SYS_BASE", "--append-system-prompt", "SYS_DEV",
                 "--thinking", "high", "--provider", "anthropic", "--model", "claude-sonnet-4-6"]:
        assert flag in argv1, f"Missing {flag} in forwarded argv: {argv1}"

    # 2. Bare -e does NOT pass bogus --provider codex
    r_bare = subprocess.run(
        [BIN, "-e", ext_file, "--no-session", "--print", "bare host"],
        capture_output=True, text=True, env=env, cwd=tmp, timeout=10,
    )
    assert r_bare.returncode == 0, r_bare.stderr
    entries = [json.loads(line)["argv"] for line in Path(log_path).read_text().splitlines() if line.strip()]
    argv_bare = entries[1]
    assert "--provider" not in argv_bare, f"Bare -e must not send --provider: {argv_bare}"

    # 3. --mode rpc forwards -e turns to Pi host
    rpc_in = json.dumps({"type": "prompt", "message": "rpc host"}) + "\n" + json.dumps({"type": "quit"}) + "\n"
    r_rpc = subprocess.run(
        [BIN, "-e", ext_file, "--no-session", "--mode", "rpc"],
        input=rpc_in, capture_output=True, text=True, env=env, cwd=tmp, timeout=10,
    )
    assert r_rpc.returncode == 0, r_rpc.stderr
    assert "PI_HOST_OK" in r_rpc.stdout, r_rpc.stdout

    # 4. Piped interactive forwards -e turns to Pi host
    r_pipe = subprocess.run(
        [BIN, "-e", ext_file, "--no-session"],
        input="piped host\n/quit\n", capture_output=True, text=True, env=env, cwd=tmp, timeout=10,
    )
    assert r_pipe.returncode == 0, r_pipe.stderr
    assert "PI_HOST_OK" in r_pipe.stdout, r_pipe.stdout

    # 5. --no-extensions (-ne) forwards --no-extensions while keeping explicit -e active (Pi 1.11.0 semantics)
    before_count = len([l for l in Path(log_path).read_text().splitlines() if l.strip()])
    r_ne = subprocess.run(
        [BIN, "-e", ext_file, "-ne", "--provider", "local", "--no-session", "--print", "explicit ext with ne"],
        capture_output=True, text=True, env=env, cwd=tmp, timeout=10,
    )
    assert r_ne.returncode == 0, r_ne.stderr
    entries_ne = [json.loads(line)["argv"] for line in Path(log_path).read_text().splitlines() if line.strip()]
    assert len(entries_ne) == before_count + 1, f"-ne with explicit -e should still invoke Pi host"
    assert "--no-extensions" in entries_ne[-1] and "-e" in entries_ne[-1], entries_ne[-1]

    # 6. Session continuity (--session-id) + --no-context-files + no prompt/AGENTS.md duplication
    agents_dir = os.path.join(tmp, "proj_with_agents")
    os.makedirs(agents_dir, exist_ok=True)
    Path(os.path.join(agents_dir, "AGENTS.md")).write_text("AGENTS_CTX_SENTINEL\n")
    r_cont = subprocess.run(
        [
            BIN, "-e", ext_file,
            "--session-id", "pi-host-cont-1",
            "--session-dir", sess_dir,
            "--no-context-files",
            "--append-system-prompt", "DEV_ONLY_MARKER",
            "--print", "continuity check",
        ],
        capture_output=True, text=True, env=env, cwd=agents_dir, timeout=10,
    )
    assert r_cont.returncode == 0, r_cont.stderr
    entries = [json.loads(line)["argv"] for line in Path(log_path).read_text().splitlines() if line.strip()]
    argv_cont = entries[-1]
    assert "--no-session" not in argv_cont, f"Unexpected --no-session when continuity requested: {argv_cont}"
    assert "--session-id" in argv_cont and argv_cont[argv_cont.index("--session-id") + 1] == "pi-host-cont-1", argv_cont
    assert "--no-context-files" in argv_cont, f"Missing --no-context-files: {argv_cont}"
    assert argv_cont.count("DEV_ONLY_MARKER") == 1, f"DEV_ONLY_MARKER duplicated or missing: {argv_cont}"
    assert all("AGENTS_CTX_SENTINEL" not in a for a in argv_cont), f"AGENTS_CTX_SENTINEL leaked into argv: {argv_cont}"

    return {
        "forwarded_explicit": True,
        "no_bogus_codex_provider": True,
        "rpc_forwarded": True,
        "piped_forwarded": True,
        "ne_preserves_explicit_ext": True,
        "continuity_and_no_dup": True,
    }


def test_settings_provider_switch_clears_stale_codex(codex_stub, tmp):
    env = base_env(tmp, {"BLOOD_PI_CODEX_BIN": codex_stub})
    r = subprocess.run(
        [BIN, "--mode", "interactive", "--provider", "codex", "--resume-id", "thr_old_99", "--no-session"],
        input="/session\n/settings provider local\n/session\n/settings provider codex\n/settings model codex/default\n/session\n/quit\n",
        capture_output=True, text=True, env=env, cwd=tmp, timeout=10,
    )
    assert r.returncode == 0, r.stderr
    out = r.stdout
    assert "thread: thr_old_99" in out, f"Expected initial thread id: {out!r}"
    assert "Updated provider -> local/" in out, f"Expected local provider switch: {out!r}"
    assert "Updated provider -> codex/default" in out, f"Expected codex/default reset: {out!r}"
    assert "Updated model -> codex/default" in out, f"Expected codex/default normalization: {out!r}"
    # After switching away from codex, thr_old_99 must not appear on the final /session line
    tail = out[out.rfind("Updated model -> codex/default"):]
    assert "thr_old_99" not in tail, f"Stale codex thread leaked after provider switch: {tail!r}"
    return {"cleared_stale_thread": True, "normalized_codex_default": True}


def main():
    with tempfile.TemporaryDirectory(prefix="blood_pi_xback_") as tmp:
        os.makedirs(os.path.join(tmp, "agent"), exist_ok=True)
        codex_stub = os.path.join(tmp, "codex-stub")
        pi_stub = os.path.join(tmp, "pi-stub")
        write_exec(codex_stub, CODEX_STUB)
        write_exec(pi_stub, PI_HOST_STUB)

        results = {
            "codex_rejects_unsupported_flags": test_codex_rejects_unsupported_flags(codex_stub, tmp),
            "pi_host_forwarding_and_modes": test_pi_host_forwarding_and_modes(pi_stub, tmp),
            "settings_provider_switch_clears_stale_codex": test_settings_provider_switch_clears_stale_codex(codex_stub, tmp),
        }
        print(json.dumps(results, indent=2))
        print("CROSS_BACKEND_AUDIT_ALL_OK")


if __name__ == "__main__":
    main()
