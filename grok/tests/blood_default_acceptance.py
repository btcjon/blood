#!/usr/bin/env python3
"""Focused acceptance tests for Blood Pi-specific default provider selection
(<agent_dir>/blood-pi.json) and in-app /settings default <provider[/model]|clear>.

Covers:
  1. Fresh isolated env (no settings.json, no blood-pi.json) -> bare blood-pi uses codex.
  2. Existing generic Pi settings.json (xai / grok-4.7) without blood-pi.json -> respected.
  3. /settings default codex writes <agent_dir>/blood-pi.json without modifying settings.json
     byte-for-byte and without storing any credentials.
  4. Bare blood-pi from a completely different cwd (even with project .pi/settings.json=xai)
     uses codex and omits model/effort on the wire (never inherits grok-4.7).
  5. Explicit CLI --provider / --model flags still override blood-pi.json.
  6. Resuming a saved session preserves its provider/model/codex_thread_id continuity.
  7. /settings default clear removes blood-pi.json and restores generic settings.json fallback.
"""

import json
import os
import stat
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIN = str(ROOT / "blood-pi")

CODEX_STUB = r"""#!/usr/bin/env python3
import json, os, sys
log_path = os.environ.get("CODEX_WIRE_LOG", "")
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    msg = json.loads(line)
    if log_path:
        with open(log_path, "a") as f:
            f.write(json.dumps(msg) + "\n")
    m = msg.get("method", "")
    rid = msg.get("id")
    if m == "initialize":
        print(json.dumps({"id": rid, "result": {"userAgent": "codex-stub/0.180.0"}}), flush=True)
    elif m == "account/read":
        print(json.dumps({"id": rid, "result": {"account": {"type": "chatgpt", "planType": "plus"}}}), flush=True)
    elif m == "thread/start":
        print(json.dumps({"id": rid, "result": {"thread": {"id": "thr_bp_new_1"}}}), flush=True)
    elif m == "thread/resume":
        tid = msg.get("params", {}).get("threadId", "thr_bp_resumed")
        print(json.dumps({"id": rid, "result": {"thread": {"id": tid}}}), flush=True)
    elif m == "turn/start":
        print(json.dumps({"id": rid, "result": {"turn": {"id": "t1", "status": "inProgress"}}}), flush=True)
        print(json.dumps({"method": "item/agentMessage/delta", "params": {"delta": "DEFAULT_CODEX_OK"}}), flush=True)
        print(json.dumps({"method": "turn/completed", "params": {"turn": {"id": "t1", "status": "completed", "usage": {"inputTokens": 2, "outputTokens": 3}}}}), flush=True)
"""


def base_env(home, agent_dir, codex_stub, wire_log, extra=None):
    env = os.environ.copy()
    env["HOME"] = home
    env["PI_CODING_AGENT_DIR"] = agent_dir
    env["BLOOD_PI_CODEX_BIN"] = codex_stub
    env["CODEX_WIRE_LOG"] = wire_log
    env["NO_COLOR"] = "1"
    for k in [
        "ANTHROPIC_API_KEY",
        "OPENAI_API_KEY",
        "GEMINI_API_KEY",
        "OLLAMA_HOST",
        "BLOOD_PI_STREAM_CMD",
        "OPENAI_BASE_URL",
        "BLOOD_PI_HOST_BIN",
        "PI_OFFLINE",
        "PI_CODING_AGENT_SESSION_DIR",
    ]:
        env.pop(k, None)
    if extra:
        env.update(extra)
    return env


def write_exec(path, content):
    Path(path).write_text(content)
    os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)


def read_wire(path):
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text().splitlines() if line.strip()]


def main():
    with tempfile.TemporaryDirectory(prefix="blood_pi_default_") as tmp:
        home = os.path.join(tmp, "home")
        agent_dir = os.path.join(home, ".pi", "agent")
        other_cwd = os.path.join(tmp, "other_project")
        sess_dir = os.path.join(tmp, "sessions")
        os.makedirs(agent_dir, exist_ok=True)
        os.makedirs(os.path.join(other_cwd, ".pi"), exist_ok=True)
        os.makedirs(sess_dir, exist_ok=True)

        codex_stub = os.path.join(tmp, "codex-stub")
        wire_log = os.path.join(tmp, "codex_wire.jsonl")
        write_exec(codex_stub, CODEX_STUB)
        env = base_env(home, agent_dir, codex_stub, wire_log)

        # 1. Fresh isolated env: bare blood-pi uses codex and omits model/effort
        r_fresh = subprocess.run(
            [BIN, "--no-session", "--print", "hello fresh"],
            capture_output=True, text=True, env=env, cwd=tmp, timeout=10,
        )
        assert r_fresh.returncode == 0, f"fresh failed: {r_fresh.stderr}"
        assert "DEFAULT_CODEX_OK" in r_fresh.stdout, r_fresh.stdout
        frames = read_wire(wire_log)
        ts = [f["params"] for f in frames if f.get("method") == "thread/start"]
        tn = [f["params"] for f in frames if f.get("method") == "turn/start"]
        assert ts and "model" not in ts[-1], f"fresh thread/start should omit model: {ts}"
        assert tn and "model" not in tn[-1] and "effort" not in tn[-1], f"fresh turn/start should omit model/effort: {tn}"

        # 2. Existing generic Pi settings.json (xai / grok-4.7) without blood-pi.json is respected
        pi_settings_path = os.path.join(agent_dir, "settings.json")
        orig_pi_settings = json.dumps({"defaultProvider": "xai", "defaultModel": "grok-4.7", "theme": "nord"}, indent=2) + "\n"
        Path(pi_settings_path).write_text(orig_pi_settings)

        # 8b. -na also skips project-local .pi/skills and .pi/prompts
        proj_skill_dir = os.path.join(other_cwd, ".pi", "skills", "untrusted")
        os.makedirs(proj_skill_dir, exist_ok=True)
        Path(os.path.join(proj_skill_dir, "SKILL.md")).write_text("---\nname: untrusted\ndescription: skip me\n---\nBODY\n")
        r_na_sk = subprocess.run(
            [BIN, "--no-session", "-na", "--print", "/skills"],
            capture_output=True, text=True, env=env, cwd=other_cwd, timeout=10,
        )
        assert r_na_sk.returncode == 0, r_na_sk.stderr
        assert "untrusted" not in r_na_sk.stdout, f"-na leaked project skill: {r_na_sk.stdout}"

        # 9. blood-pi mcp --help exits 0 with usage on stdout
        r_mcph = subprocess.run([BIN, "mcp", "--help"], capture_output=True, text=True, env=env, cwd=tmp, timeout=10)
        assert r_mcph.returncode == 0 and "probe" in r_mcph.stdout, f"mcp --help failed: rc={r_mcph.returncode} out={r_mcph.stdout!r} err={r_mcph.stderr!r}"

        # 10. RPC set_model supports :<thinking> shorthand
        rpc_cmds = (
            json.dumps({"type": "set_model", "model": "codex/gpt-6.2-sol:high"}) + "\n"
            + json.dumps({"type": "get_state"}) + "\n"
            + json.dumps({"type": "quit"}) + "\n"
        )
        r_rpc_t = subprocess.run(
            [BIN, "--no-session", "--offline", "--mode", "rpc"],
            input=rpc_cmds, capture_output=True, text=True, env=env, cwd=tmp, timeout=10,
        )
        assert r_rpc_t.returncode == 0, r_rpc_t.stderr
        assert '"effort":"high"' in r_rpc_t.stdout and '"model":"gpt-6.2-sol"' in r_rpc_t.stdout, r_rpc_t.stdout

        r_xai = subprocess.run(
            [BIN, "--no-session", "--print", "/settings"],
            capture_output=True, text=True, env=env, cwd=tmp, timeout=10,
        )
        assert r_xai.returncode == 0, r_xai.stderr
        assert "provider:      xai" in r_xai.stdout, r_xai.stdout
        assert "model:         grok-4.7" in r_xai.stdout, r_xai.stdout
        assert "bloodDefault:  (unset; falls back to settings.json)" in r_xai.stdout, r_xai.stdout

        # 3. In-app /settings default codex creates blood-pi.json without touching settings.json or storing credentials
        r_set = subprocess.run(
            [BIN, "--no-session", "--print", "/settings default codex"],
            capture_output=True, text=True, env=env, cwd=tmp, timeout=10,
        )
        assert r_set.returncode == 0, r_set.stderr
        assert "Saved Blood Pi default -> codex/default" in r_set.stdout, r_set.stdout
        bp_path = os.path.join(agent_dir, "blood-pi.json")
        assert os.path.exists(bp_path), "blood-pi.json was not created"
        bp_data = json.loads(Path(bp_path).read_text())
        assert bp_data == {"defaultProvider": "codex"}, f"unexpected blood-pi.json contents: {bp_data}"
        assert Path(pi_settings_path).read_text() == orig_pi_settings, "official Pi settings.json was modified!"

        # 4. Bare blood-pi from a completely different cwd (even with project .pi/settings.json=xai) uses codex
        Path(os.path.join(other_cwd, ".pi", "settings.json")).write_text(
            json.dumps({"defaultProvider": "xai", "defaultModel": "grok-4.7"})
        )
        Path(wire_log).write_text("")
        r_any = subprocess.run(
            [BIN, "--no-session", "--print", "hello from other cwd"],
            capture_output=True, text=True, env=env, cwd=other_cwd, timeout=10,
        )
        assert r_any.returncode == 0, f"other_cwd failed: {r_any.stderr}"
        assert "DEFAULT_CODEX_OK" in r_any.stdout, r_any.stdout
        frames = read_wire(wire_log)
        ts = [f["params"] for f in frames if f.get("method") == "thread/start"]
        tn = [f["params"] for f in frames if f.get("method") == "turn/start"]
        assert ts and "model" not in ts[-1], f"expected model omitted, got {ts}"
        assert tn and "model" not in tn[-1] and "effort" not in tn[-1], f"expected model/effort omitted, got {tn}"

        # 5. Explicit CLI --provider / --model choices still override blood-pi.json
        r_exp_prov = subprocess.run(
            [BIN, "--no-session", "--provider", "openai", "--model", "gpt-5", "--print", "/settings"],
            capture_output=True, text=True, env=env, cwd=other_cwd, timeout=10,
        )
        assert r_exp_prov.returncode == 0, r_exp_prov.stderr
        assert "provider:      openai" in r_exp_prov.stdout, r_exp_prov.stdout
        assert "model:         gpt-5" in r_exp_prov.stdout, r_exp_prov.stdout

        Path(wire_log).write_text("")
        r_exp_mdl = subprocess.run(
            [BIN, "--no-session", "--model", "gpt-6.2-sol", "--print", "explicit model"],
            capture_output=True, text=True, env=env, cwd=other_cwd, timeout=10,
        )
        assert r_exp_mdl.returncode == 0, r_exp_mdl.stderr
        frames = read_wire(wire_log)
        tn = [f["params"] for f in frames if f.get("method") == "turn/start"]
        assert tn and tn[-1].get("model") == "gpt-6.2-sol", f"expected explicit model gpt-6.2-sol: {tn}"

        # 6. Saved session continuity is preserved even when blood-pi.json=codex
        # 6a. Saved local session resumes as local (not clobbered by blood-pi.json=codex)
        r_save_local = subprocess.run(
            [BIN, "--session-dir", sess_dir, "--session-id", "sess-local-1", "--provider", "local", "--print", "hi local"],
            capture_output=True, text=True, env=env, cwd=other_cwd, timeout=10,
        )
        assert r_save_local.returncode == 0, r_save_local.stderr
        r_res_local = subprocess.run(
            [BIN, "--session-dir", sess_dir, "--session-id", "sess-local-1", "--print", "/session"],
            capture_output=True, text=True, env=env, cwd=other_cwd, timeout=10,
        )
        assert r_res_local.returncode == 0, r_res_local.stderr
        assert "model: local/" in r_res_local.stdout, f"local session lost provider on resume: {r_res_local.stdout}"

        # 6b. Saved Codex session preserves its codex_thread_id on resume
        Path(wire_log).write_text("")
        r_save_cx = subprocess.run(
            [BIN, "--session-dir", sess_dir, "--session-id", "sess-codex-1", "--print", "turn one"],
            capture_output=True, text=True, env=env, cwd=other_cwd, timeout=10,
        )
        assert r_save_cx.returncode == 0, r_save_cx.stderr
        Path(wire_log).write_text("")
        r_res_cx = subprocess.run(
            [BIN, "--session-dir", sess_dir, "--session-id", "sess-codex-1", "--print", "turn two"],
            capture_output=True, text=True, env=env, cwd=other_cwd, timeout=10,
        )
        assert r_res_cx.returncode == 0, r_res_cx.stderr
        frames = read_wire(wire_log)
        resumes = [f["params"] for f in frames if f.get("method") == "thread/resume"]
        assert resumes and resumes[-1].get("threadId") == "thr_bp_new_1", f"expected thread/resume thr_bp_new_1: {frames}"

        # 6c. --model [provider/]id:<thinking> shorthand + explicit --effort wins + non-thinking tag preserved
        Path(wire_log).write_text("")
        r_sh = subprocess.run(
            [BIN, "--no-session", "--model", "codex/gpt-6.2-sol:high", "--print", "shorthand high"],
            capture_output=True, text=True, env=env, cwd=other_cwd, timeout=10,
        )
        assert r_sh.returncode == 0, r_sh.stderr
        frames = read_wire(wire_log)
        tn = [f["params"] for f in frames if f.get("method") == "turn/start"]
        assert tn and tn[-1].get("model") == "gpt-6.2-sol" and tn[-1].get("effort") == "high", f"shorthand mismatch: {tn}"

        Path(wire_log).write_text("")
        r_ov = subprocess.run(
            [BIN, "--no-session", "--model", "gpt-6.2-sol:low", "--effort", "medium", "--print", "explicit effort wins"],
            capture_output=True, text=True, env=env, cwd=other_cwd, timeout=10,
        )
        assert r_ov.returncode == 0, r_ov.stderr
        frames = read_wire(wire_log)
        tn = [f["params"] for f in frames if f.get("method") == "turn/start"]
        assert tn and tn[-1].get("model") == "gpt-6.2-sol" and tn[-1].get("effort") == "medium", f"effort override mismatch: {tn}"

        r_tag = subprocess.run(
            [BIN, "--no-session", "--offline", "--model", "ollama/qwen3-coder:7b", "--print", "/settings"],
            capture_output=True, text=True, env=env, cwd=other_cwd, timeout=10,
        )
        assert r_tag.returncode == 0, r_tag.stderr
        assert "model:         qwen3-coder:7b" in r_tag.stdout, f"ollama tag stripped: {r_tag.stdout}"

        # 7. /settings default clear removes blood-pi.json and restores generic settings.json fallback
        r_clear = subprocess.run(
            [BIN, "--no-session", "--print", "/settings default clear"],
            capture_output=True, text=True, env=env, cwd=tmp, timeout=10,
        )
        assert r_clear.returncode == 0, r_clear.stderr
        assert not os.path.exists(bp_path), "blood-pi.json was not removed on clear"
        r_after = subprocess.run(
            [BIN, "--no-session", "--print", "/settings"],
            capture_output=True, text=True, env=env, cwd=tmp, timeout=10,
        )
        assert r_after.returncode == 0, r_after.stderr
        assert "provider:      xai" in r_after.stdout, r_after.stdout
        # 8. --no-approve (-na) skips project-local .pi/settings.json
        Path(pi_settings_path).write_text(json.dumps({"defaultProvider": "local", "defaultModel": "blood-local"}))
        r_na = subprocess.run(
            [BIN, "--no-session", "-na", "--print", "/settings"],
            capture_output=True, text=True, env=env, cwd=other_cwd, timeout=10,
        )
        assert r_na.returncode == 0, r_na.stderr
        assert "provider:      local" in r_na.stdout, f"-na did not ignore project .pi/settings.json: {r_na.stdout}"
        Path(pi_settings_path).write_text(orig_pi_settings)

        assert Path(pi_settings_path).read_text() == orig_pi_settings, "official Pi settings.json was modified!"

        print(json.dumps({
            "fresh_uses_codex": True,
            "generic_xai_respected_when_unset": True,
            "in_app_set_preserves_pi_settings": True,
            "any_cwd_overrides_project_xai": True,
            "explicit_cli_overrides_default": True,
            "saved_session_continuity": True,
            "clear_restores_fallback": True,
            "thinking_suffix_and_effort_override": True,
            "no_approve_skips_project_settings": True,
            "mcp_help_and_rpc_thinking_suffix": True,
        }, indent=2))
        print("BLOOD_DEFAULT_ALL_OK")


if __name__ == "__main__":
    main()
