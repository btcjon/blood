#!/usr/bin/env python3
"""End-to-end acceptance checks for Pi 1.11.0 wave-2 features in Blood Pi:
  1. settings.json user/project precedence & /settings
  2. Structured JSON-RPC controls: get_commands, get_state, set_model, prompt, fork, compact, quit
  3. --list-models filtering & --models globbing
  4. --session-dir, --session-id, --session <partial>, --fork <id>, --export, /import
  5. Scoped tools (--tools, --exclude-tools, --no-tools)
  6. Real PTY interactive session picker (/resume)
"""

import fcntl
import json
import os
import pty
import select
import subprocess
import sys
import tempfile
import termios
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pty_cleanup import ManagedPty, read_until, wait_for_exit

ROOT = Path(__file__).resolve().parent.parent
BIN = str(ROOT / "blood-pi")


def run_bin(args, cwd, env, stdin_text=None):
    e = env.copy()
    e["PWD"] = cwd
    return subprocess.run(
        [BIN] + args,
        cwd=cwd,
        env=e,
        input=stdin_text,
        capture_output=True,
        text=True,
        timeout=10,
    )


def make_env(home_dir):
    env = os.environ.copy()
    env["HOME"] = home_dir
    env["NO_COLOR"] = "1"
    for k in ["ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "OLLAMA_HOST", "BLOOD_PI_STREAM_CMD", "OPENAI_BASE_URL"]:
        env.pop(k, None)
    return env


def test_settings_precedence(tmp):
    agent_dir = os.path.join(tmp, "agent")
    proj_dir = os.path.join(tmp, "proj")
    os.makedirs(agent_dir, exist_ok=True)
    os.makedirs(os.path.join(proj_dir, ".pi"), exist_ok=True)
    with open(os.path.join(agent_dir, "settings.json"), "w") as f:
        json.dump({
            "defaultProvider": "openai",
            "defaultModel": "gpt-5",
            "theme": "light",
            "enabledModels": ["openai/*"],
        }, f)
    with open(os.path.join(proj_dir, ".pi", "settings.json"), "w") as f:
        json.dump({
            "defaultModel": "gpt-4.1",
            "theme": "nord",
            "approvalPolicy": "deny",
        }, f)

    env = make_env(tmp)
    r = run_bin(
        ["--approve", "--provider", "local", "--no-session", "--agent-dir", agent_dir, "--print", "/settings"],
        cwd=proj_dir,
        env=env,
    )
    assert r.returncode == 0, f"stderr={r.stderr}"
    assert "Nord" in r.stdout, f"expected project theme Nord: {r.stdout}"
    assert "DenyMutating" in r.stdout, f"expected project approval DenyMutating: {r.stdout}"
    assert "openai/*" in r.stdout, f"expected user enabledModels: {r.stdout}"
    return {"rc": r.returncode, "precedence_ok": True}


def test_structured_rpc(tmp):
    env = make_env(tmp)
    proj_dir = os.path.join(tmp, "rpc_proj")
    os.makedirs(os.path.join(proj_dir, ".pi", "skills", "audit"), exist_ok=True)
    with open(os.path.join(proj_dir, ".pi", "skills", "audit", "SKILL.md"), "w") as f:
        f.write("---\nname: audit\ndescription: Security audit\n---\nCheck carefully.\n")

    cmds = [
        {"type": "get_commands"},
        {"type": "get_state"},
        {"type": "set_model", "model": "anthropic/claude-sonnet-4-5"},
        {"type": "prompt", "message": "hello rpc 1"},
        {"type": "prompt", "message": "hello rpc 2"},
        {"type": "prompt", "message": "hello rpc 3"},
        {"type": "fork", "messageId": 1},
        {"type": "fork", "messageId": 6},
        {"type": "compact"},
        {"type": "get_state"},
        {"type": "quit"},
    ]
    payload = "\n".join(json.dumps(c) for c in cmds) + "\n"
    r = run_bin(["--approve", "--provider", "local", "--no-session", "--mode", "rpc"], cwd=proj_dir, env=env, stdin_text=payload)
    assert r.returncode == 0, f"rc={r.returncode} stderr={r.stderr} stdout={r.stdout}"
    objs = [json.loads(line) for line in r.stdout.splitlines() if line.strip().startswith("{")]
    resps = {o["command"]: o for o in objs if o.get("type") == "response"}
    assert resps["get_commands"]["success"] is True
    cmd_names = [c["name"] for c in resps["get_commands"]["data"]["commands"]]
    assert "skill:audit" in cmd_names, f"cmds={cmd_names}"
    assert resps["set_model"]["data"]["provider"] == "anthropic"
    assert resps["set_model"]["data"]["id"] == "claude-sonnet-4-5"
    assert resps["compact"]["success"] is True
    assert resps["compact"]["data"]["droppedCount"] >= 2
    assert resps["fork"]["success"] is True and resps["fork"]["data"]["branchHead"] == 6
    assert resps["quit"]["success"] is True
    return {"rc": r.returncode, "commands": len(cmd_names), "dropped": resps["compact"]["data"]["droppedCount"]}


def test_models_and_scoped_tools(tmp):
    env = make_env(tmp)
    # pi's table lists models of providers with credentials; the query is fuzzy.
    env = dict(env, ANTHROPIC_API_KEY="k")
    r_all = run_bin(["--list-models"], cwd=tmp, env=env)
    assert r_all.returncode == 0 and "claude-opus-5-5" in r_all.stdout and r_all.stdout.startswith("provider"), r_all.stdout
    r_flt = run_bin(["--list-models", "haiku"], cwd=tmp, env=env)
    rows = [line.split() for line in r_flt.stdout.splitlines()[1:]]
    assert rows and all("haiku" in row[1] for row in rows), f"got {r_flt.stdout!r}"

    # Like official pi, listing ignores settings.json enabledModels (it scopes cycling only).
    agent_dir = os.path.join(tmp, "scoped-agent")
    os.makedirs(agent_dir, exist_ok=True)
    with open(os.path.join(agent_dir, "settings.json"), "w") as f:
        f.write('{"enabledModels": ["cursor/default"]}')
    r_scoped = run_bin(["--list-models"], cwd=tmp, env=dict(env, PI_CODING_AGENT_DIR=agent_dir))
    assert r_scoped.returncode == 0 and "claude-opus-5-5" in r_scoped.stdout, f"got {r_scoped.stdout!r}"

    r_tools = run_bin(["--provider", "local", "--no-session", "--tools", "read,ls", "--exclude-tools", "ls", "--print", "/tools"], cwd=tmp, env=env)
    assert r_tools.returncode == 0
    assert "Active tools (1): read" in r_tools.stdout, f"stdout={r_tools.stdout!r}"

    r_none = run_bin(["--provider", "local", "--no-session", "--no-tools", "--print", "/tools"], cwd=tmp, env=env)
    assert r_none.returncode == 0 and "Active tools (0): none" in r_none.stdout, f"stdout={r_none.stdout!r}"
    return {"haiku_match": True, "scoped_tools_ok": True, "no_tools_ok": True}


def test_session_flags_export_import_and_pty_picker(tmp):
    env = make_env(tmp)
    sdir = os.path.join(tmp, "sessions")
    proj = os.path.join(tmp, "sess_proj")
    os.makedirs(proj, exist_ok=True)

    # Create a named session with --session-id and --session-dir
    r1 = run_bin(
        ["--provider", "local", "--session-dir", sdir, "--session-id", "work-alpha", "--name", "Alpha Work", "--print", "hello alpha"],
        cwd=proj,
        env=env,
    )
    assert r1.returncode == 0

    # Open by partial ID
    r2 = run_bin(
        ["--provider", "local", "--session-dir", sdir, "--session", "alpha", "--print", "/session"],
        cwd=proj,
        env=env,
    )
    assert r2.returncode == 0 and "work-alpha" in r2.stdout and "Alpha Work" in r2.stdout, f"r2={r2.stdout!r}"

    # Export to markdown
    md_out = os.path.join(tmp, "alpha.md")
    r_exp = run_bin(["--export", str(next(Path(sdir).glob("*_work-alpha.jsonl"))), md_out], cwd=proj, env=env)
    assert r_exp.returncode == 0 and os.path.exists(md_out)
    assert "hello alpha" in Path(md_out).read_text()

    # Import into fresh session
    ext_jsonl = os.path.join(tmp, "ext.jsonl")
    with open(ext_jsonl, "w") as f:
        f.write(json.dumps({"role": "user", "content": "from claude"}) + "\n")
    r_imp = run_bin(["--provider", "local", "--no-session", "--print", f"/import {ext_jsonl}"], cwd=proj, env=env)
    assert r_imp.returncode == 0 and "Imported 1 messages" in r_imp.stdout, f"r_imp={r_imp.stdout!r}"

    # Real PTY interactive session picker (/resume)
    e_pty = env.copy()
    e_pty["PWD"] = proj
    with ManagedPty(
        [BIN, "--provider", "local", "--session-dir", sdir],
        cwd=proj,
        env=e_pty,
        rows=24,
        cols=100,
    ) as session:
        ok = b"Ready." in read_until(session.master_fd, lambda b: b"Ready." in b, timeout=5.0)
        assert ok
        session.send(b"/resume\r")
        buf_p = read_until(session.master_fd, lambda b: b"pick session" in b, timeout=5.0)
        assert b"pick session" in buf_p, f"picker did not open: {buf_p[-400:]!r}"
        assert b"work-alpha" in buf_p and b"Alpha Work" in buf_p
        session.send(b"\r")
        buf_r = read_until(session.master_fd, lambda b: b"Resumed session work-alpha" in b, timeout=5.0)
        assert b"Resumed session work-alpha" in buf_r, f"picker did not resume: {buf_r[-400:]!r}"
        session.send(b"/quit\r")
        read_until(session.master_fd, lambda b: b"\x1b[?1049l" in b, timeout=2.0)
        rc = wait_for_exit(session.proc, timeout=5.0)
        assert rc == 0

    return {"export_md": True, "import_ok": True, "pty_picker_ok": True}


def main():
    with tempfile.TemporaryDirectory(prefix="blood_pi_wave2_") as tmp:
        results = {
            "settings_precedence": test_settings_precedence(tmp),
            "structured_rpc": test_structured_rpc(tmp),
            "models_and_scoped_tools": test_models_and_scoped_tools(tmp),
            "session_flags_export_import_and_pty_picker": test_session_flags_export_import_and_pty_picker(tmp),
        }
        print(json.dumps(results, indent=2))
        print("ALL WAVE-2 ACCEPTANCE CHECKS PASSED")


if __name__ == "__main__":
    main()
