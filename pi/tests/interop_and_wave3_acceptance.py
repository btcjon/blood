#!/usr/bin/env python3
"""Wave 3 acceptance tests for blood-pi:
1. Real process cwd resolution via POSIX getcwd (bc_getcwd) ignoring stale PWD env var.
2. Package/config delegation to official Pi runtime:
   - Fails nonzero without mutating settings.json when no Pi runtime is present.
   - Delegates exact argv and exit code when BLOOD_PI_HOST_BIN is set (fixture forwarding test).
3. Fixture MCP stdio server: initialize -> notifications/initialized -> tools/list & tools/call.
4. Fixture Pi RPC host bridge forwarding test (-e extension and prompt).
   Note: real /Users/you/.local/bin/pi runtime execution must be verified on host
   if sandbox blocks access to ~/.local/bin/pi.
5. Wave 3 flags: -- end-of-options with dash prompt, --use-theme, --no-themes, /share HTML snapshot,
   and truthful Codex tool-restriction note in /tools.
"""

import json
import os
import subprocess
import sys
import tempfile

BIN = os.path.abspath("./blood-pi")


def run_cmd(args, cwd=None, env=None, input_text=None):
    return subprocess.run(
        [BIN] + args,
        cwd=cwd,
        env=env,
        input=input_text,
        capture_output=True,
        text=True,
        timeout=20,
    )


def base_env(home_dir, agent_dir=None, extra=None):
    env = os.environ.copy()
    env["HOME"] = home_dir
    env["NO_COLOR"] = "1"
    env.pop("BLOOD_PI_HOST_BIN", None)
    if agent_dir:
        env["PI_CODING_AGENT_DIR"] = agent_dir
    if extra:
        env.update(extra)
    return env


def test_real_cwd_ignores_stale_pwd():
    with tempfile.TemporaryDirectory() as tmp:
        home = os.path.join(tmp, "home")
        agent = os.path.join(tmp, "agent")
        proj = os.path.join(tmp, "proj")
        os.makedirs(os.path.join(proj, ".pi"), exist_ok=True)
        os.makedirs(home, exist_ok=True)
        os.makedirs(agent, exist_ok=True)
        with open(os.path.join(proj, ".pi", "settings.json"), "w") as f:
            json.dump({"defaultModel": "cwd-sentinel-model", "packages": ["npm:cwd-check"]}, f)

        env = base_env(home, agent, {"PWD": "/nonexistent/stale/pwd"})
        r = run_cmd(["list", "--approve"], cwd=proj, env=env)
        assert r.returncode == 0, f"list failed: rc={r.returncode} stderr={r.stderr}"
        assert "npm:cwd-check" in r.stdout, f"expected cwd package in list output, got: {r.stdout!r}"

        r2 = run_cmd(["--approve", "--print", "/settings"], cwd=proj, env=env)
        assert r2.returncode == 0, f"/settings failed: rc={r2.returncode} stderr={r2.stderr}"
        assert "cwd-sentinel-model" in r2.stdout, f"expected project model from real cwd, got: {r2.stdout!r}"
    print("PASS: real_cwd_ignores_stale_pwd")


def test_package_delegation_honest():
    with tempfile.TemporaryDirectory() as tmp:
        home = os.path.join(tmp, "home")
        agent = os.path.join(tmp, "agent")
        proj = os.path.join(tmp, "proj")
        os.makedirs(home, exist_ok=True)
        os.makedirs(agent, exist_ok=True)
        os.makedirs(proj, exist_ok=True)
        env = base_env(home, agent)

        # Without official Pi runtime, blood-pi manages packages itself: a source that
        # does not exist fails and is not recorded.
        s_path = os.path.join(proj, ".pi", "settings.json")
        for sub_args in (["install", "./fixture-pkg", "-l"], ["remove", "./fixture-pkg", "-l"]):
            r_missing = run_cmd(sub_args, cwd=proj, env=env)
            assert r_missing.returncode != 0, f"expected nonzero for {sub_args}, got 0"
        assert run_cmd(["update"], cwd=proj, env=env).returncode == 0
        assert not os.path.exists(s_path), "install must not fake-write .pi/settings.json without Pi host"

        # Non-interactive config must print read-only settings summary + TTY note (no TUI escape codes).
        r_cfg_ntty = run_cmd(["config"], cwd=proj, env=env)
        assert r_cfg_ntty.returncode == 0, f"non-TTY config failed: rc={r_cfg_ntty.returncode} err={r_cfg_ntty.stderr}"
        assert "\x1b[" not in r_cfg_ntty.stdout, f"non-TTY config leaked escape codes: {r_cfg_ntty.stdout!r}"
        assert "requires a TTY" in r_cfg_ntty.stdout, f"expected TTY note in non-TTY config: {r_cfg_ntty.stdout!r}"

        # With BLOOD_PI_HOST_BIN set, verify exact argv + exit code forwarding (fixture).
        log_file = os.path.join(tmp, "host_calls.jsonl")
        host_script = os.path.join(tmp, "forwarding_pi_fixture.py")
        with open(host_script, "w") as f:
            f.write(
                f"""#!/usr/bin/env python3
import json, os, sys
with open({log_file!r}, "a") as lf:
    lf.write(json.dumps({{"argv": sys.argv[1:], "cwd": os.getcwd()}}) + "\\n")
sys.stdout.write("DELEGATED:" + " ".join(sys.argv[1:]) + "\\n")
if "FAIL_CODE" in sys.argv:
    sys.stderr.write("delegated error\\n")
    sys.exit(42)
"""
            )
        os.chmod(host_script, 0o755)
        env_host = base_env(home, agent, {"BLOOD_PI_HOST_BIN": host_script})

        r_inst = run_cmd(["install", "./local-pkg", "-l"], cwd=proj, env=env_host)
        assert r_inst.returncode == 0 and "DELEGATED:install ./local-pkg -l" in r_inst.stdout, (
            f"rc={r_inst.returncode} out={r_inst.stdout!r} err={r_inst.stderr!r}"
        )
        r_upd = run_cmd(["update"], cwd=proj, env=env_host)
        assert r_upd.returncode == 0 and "DELEGATED:update" in r_upd.stdout
        r_ls = run_cmd(["list"], cwd=proj, env=env_host)
        assert r_ls.returncode == 0 and "DELEGATED:list" in r_ls.stdout
        r_err = run_cmd(["install", "FAIL_CODE"], cwd=proj, env=env_host)
        assert r_err.returncode == 42 and "delegated error" in r_err.stderr, (
            f"expected forwarded exit code 42, got rc={r_err.returncode} err={r_err.stderr!r}"
        )
    print("PASS: package_delegation_honest (fixture forwarding)")


def test_mcp_stdio_probe():
    with tempfile.TemporaryDirectory() as tmp:
        home = os.path.join(tmp, "home")
        agent = os.path.join(tmp, "agent")
        os.makedirs(home, exist_ok=True)
        os.makedirs(agent, exist_ok=True)
        mcp_script = os.path.join(tmp, "fixture_mcp.py")
        with open(mcp_script, "w") as f:
            f.write(
                """import json, sys
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    msg = json.loads(line)
    mid = msg.get("id")
    method = msg.get("method", "")
    if method == "initialize":
        resp = {"jsonrpc":"2.0","id":mid,"result":{"protocolVersion":"2024-11-05","capabilities":{"tools":{}},"serverInfo":{"name":"fixture","version":"1.0"}}}
        sys.stdout.write(json.dumps(resp) + "\\n"); sys.stdout.flush()
    elif method == "tools/list":
        resp = {"jsonrpc":"2.0","id":mid,"result":{"tools":[{"name":"echo_tool","description":"Echoes text"}]}}
        sys.stdout.write(json.dumps(resp) + "\\n"); sys.stdout.flush()
    elif method == "tools/call":
        args = msg.get("params", {}).get("arguments", {})
        resp = {"jsonrpc":"2.0","id":mid,"result":{"content":[{"type":"text","text":"ECHO:" + str(args.get("text",""))}]}}
        sys.stdout.write(json.dumps(resp) + "\\n"); sys.stdout.flush()
"""
            )
        env = base_env(home, agent)

        r_add = run_cmd(["mcp", "add", "fixture-echo", "-l", "--", sys.executable, mcp_script], cwd=tmp, env=env)
        assert r_add.returncode == 0, f"mcp add failed: {r_add.stderr}"
        r_ls = run_cmd(["mcp", "list", "--approve"], cwd=tmp, env=env)
        assert r_ls.returncode == 0 and "fixture-echo" in r_ls.stdout, f"mcp list failed: {r_ls.stdout!r}"

        r_list = run_cmd(["mcp", "probe", sys.executable, mcp_script], cwd=tmp, env=env)
        assert r_list.returncode == 0, f"mcp probe list failed: rc={r_list.returncode} err={r_list.stderr}"
        assert "echo_tool" in r_list.stdout, f"expected echo_tool in probe output: {r_list.stdout!r}"

        r_call = run_cmd(
            ["mcp", "probe", sys.executable, mcp_script, "--call", "echo_tool", "--args", '{"text":"hi"}'],
            cwd=tmp,
            env=env,
        )
        assert r_call.returncode == 0, f"mcp probe call failed: rc={r_call.returncode} err={r_call.stderr}"
        assert "ECHO:hi" in r_call.stdout, f"expected ECHO:hi in probe call output: {r_call.stdout!r}"
    print("PASS: mcp_stdio_probe")


def test_pi_rpc_host_extension_bridge_fixture():
    with tempfile.TemporaryDirectory() as tmp:
        home = os.path.join(tmp, "home")
        agent = os.path.join(tmp, "agent")
        os.makedirs(home, exist_ok=True)
        os.makedirs(agent, exist_ok=True)
        ext_file = os.path.join(tmp, "fixture-ext.ts")
        with open(ext_file, "w") as f:
            f.write("// fixture extension\n")

        host_script = os.path.join(tmp, "fake_pi_host.py")
        with open(host_script, "w") as f:
            f.write(
                """#!/usr/bin/env python3
import json, sys, time
argv = sys.argv[1:]
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    msg = json.loads(line)
    if msg.get("type") == "prompt":
        prompt_text = msg.get("message", "")
        # Real Pi RPC emits a prompt-started ack BEFORE the turn/extension runs.
        sys.stdout.write(json.dumps({"type":"response","command":"prompt","success":True}) + "\\n")
        sys.stdout.flush()
        if prompt_text == "ACK_ONLY":
            time.sleep(0.1)
            break
        if prompt_text == "PROMPT_FAIL":
            sys.stdout.write(json.dumps({"type":"response","command":"prompt","success":False,"error":"boom"}) + "\\n")
            sys.stdout.flush()
            break
        time.sleep(0.25)
        txt = "HOST_OK argv=" + " ".join(argv) + " prompt=" + prompt_text
        ev = {"type":"message_end","message":{"role":"assistant","content":[{"type":"text","text":txt}]}}
        sys.stdout.write(json.dumps(ev) + "\\n"); sys.stdout.flush()
        sys.stdout.write(json.dumps({"type":"agent_end"}) + "\\n"); sys.stdout.flush()
        break
"""
            )
        os.chmod(host_script, 0o755)
        env = base_env(home, agent, {"BLOOD_PI_HOST_BIN": host_script})
        r = run_cmd(["-e", ext_file, "--print", "hello ext"], cwd=tmp, env=env)
        assert r.returncode == 0, f"pi host bridge failed: rc={r.returncode} err={r.stderr}"
        assert "HOST_OK" in r.stdout, f"expected HOST_OK after prompt ack, got: {r.stdout!r}"
        assert "agent_end" in r.stdout, f"expected agent_end in output, got: {r.stdout!r}"
        assert "-e" in r.stdout and "fixture-ext.ts" in r.stdout, f"expected -e ext forwarded, got: {r.stdout!r}"
        assert "hello ext" in r.stdout, f"expected prompt forwarded, got: {r.stdout!r}"

        # Regression guard: prompt ack alone without agent_end/assistant/notify must fail nonzero.
        r_ack = run_cmd(["-e", ext_file, "--print", "ACK_ONLY"], cwd=tmp, env=env)
        assert r_ack.returncode != 0, f"expected nonzero on ack-only exit, got rc=0 out={r_ack.stdout!r}"
        assert "before extension or turn completed" in r_ack.stderr, f"unexpected stderr: {r_ack.stderr!r}"

        # Interactive TUI -e path in a real PTY using the same unmodified Pi host bridge.
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from pty_cleanup import ManagedPty, read_until, wait_for_exit

        with ManagedPty([BIN, "--no-session", "-e", ext_file], cwd=tmp, env=env, rows=24, cols=100) as session:
            read_until(session.master_fd, lambda b: b"Ready." in b, timeout=5.0)
            session.send(b"/bpiping\r")
            tui_out = read_until(session.master_fd, lambda b: b"HOST_OK" in b, timeout=8.0)
            assert b"HOST_OK" in tui_out, f"TUI -e did not render HOST_OK: {tui_out[-500:]!r}"
            session.send(b"/quit\r")
            read_until(session.master_fd, lambda b: b"\x1b[?1049l" in b, timeout=3.0)
            rc_tui = wait_for_exit(session.proc, timeout=4.0)
            assert rc_tui == 0, f"TUI -e exited nonzero: {rc_tui}"
    print("PASS: pi_rpc_host_extension_bridge_fixture")


def test_wave3_flags_share_and_codex_tools_note():
    with tempfile.TemporaryDirectory() as tmp:
        home = os.path.join(tmp, "home")
        agent = os.path.join(tmp, "agent")
        os.makedirs(home, exist_ok=True)
        os.makedirs(agent, exist_ok=True)
        env = base_env(home, agent)

        # -- end-of-options with dash prompt
        r_dash = run_cmd(["--provider", "local", "--print", "--", "-dash-prompt"], cwd=tmp, env=env)
        assert r_dash.returncode == 0, f"-- dash prompt failed: rc={r_dash.returncode} err={r_dash.stderr}"

        # --use-theme and --no-themes
        r_theme = run_cmd(["--provider", "local", "--use-theme", "nord/dark", "--print", "/theme"], cwd=tmp, env=env)
        assert r_theme.returncode == 0, f"--use-theme failed: {r_theme.stderr}"
        assert "themekind.dark" in r_theme.stdout.lower(), f"a light/dark pair picks dark by default, got: {r_theme.stdout!r}"

        r_notheme = run_cmd(["--provider", "local", "--no-themes", "--use-theme", "nord", "--print", "/theme"], cwd=tmp, env=env)
        assert r_notheme.returncode == 0, f"--no-themes failed: {r_notheme.stderr}"
        assert "themekind.nord" in r_notheme.stdout.lower(), f"--no-themes keeps built-in themes, got: {r_notheme.stdout!r}"

        # /share local HTML snapshot
        share_out = os.path.join(tmp, "shared_session.html")
        r_share = run_cmd(["--provider", "local", "--print", f"/share {share_out}"], cwd=tmp, env=env)
        assert r_share.returncode == 0, f"/share failed: {r_share.stderr}"
        assert os.path.exists(share_out), f"expected share html created at {share_out}"

        # Truthful Codex tool-restriction note in /tools
        env_codex = base_env(home, agent, {"BLOOD_PI_CODEX_BIN": "/bin/echo"})
        r_tools = run_cmd(["--provider", "codex", "--tools", "read", "--print", "/tools"], cwd=tmp, env=env_codex)
        assert r_tools.returncode == 0, f"/tools failed: rc={r_tools.returncode} err={r_tools.stderr}"
        out_l = r_tools.stdout.lower()
        assert "codex" in out_l and ("sandbox" in out_l or "enforce" in out_l or "restriction" in out_l), (
            f"expected truthful codex tool restriction note, got: {r_tools.stdout!r}"
        )
    print("PASS: wave3_flags_share_and_codex_tools_note")


def main():
    test_real_cwd_ignores_stale_pwd()
    test_package_delegation_honest()
    test_mcp_stdio_probe()
    test_pi_rpc_host_extension_bridge_fixture()
    test_wave3_flags_share_and_codex_tools_note()
    print("ALL WAVE-3 INTEROP ACCEPTANCE CHECKS PASSED")


if __name__ == "__main__":
    main()
