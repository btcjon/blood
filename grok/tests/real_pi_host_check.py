#!/usr/bin/env python3
"""Host-side verification script for Blood Pi against the real official Pi runtime.

Run this outside the sandbox (where /Users/you/.local/bin/pi is accessible).
Uses an isolated PI_CODING_AGENT_DIR in a temp directory so it never modifies
your real ~/.pi/agent settings or touches any running interactive blood-pi.
"""

import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BLOOD_PI = os.path.join(ROOT, "blood-pi")
REAL_PI = os.environ.get("PI_BIN", os.path.expanduser("~/.local/bin/pi"))


def run(cmd, cwd, env, timeout=60):
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)


def main():
    if not os.path.exists(REAL_PI):
        print(f"ERROR: real Pi binary not found at {REAL_PI}", file=sys.stderr)
        return 2

    with tempfile.TemporaryDirectory(prefix="blood_pi_real_host_") as tmp:
        agent_dir = os.path.join(tmp, "agent")
        proj_dir = os.path.join(tmp, "proj")
        pkg_dir = os.path.join(tmp, "fixture-pkg")
        os.makedirs(agent_dir, exist_ok=True)
        os.makedirs(proj_dir, exist_ok=True)
        os.makedirs(os.path.join(pkg_dir, "extensions"), exist_ok=True)

        # Minimal local Pi package + extension fixture.
        with open(os.path.join(pkg_dir, "package.json"), "w") as f:
            json.dump({
                "name": "blood-pi-fixture-pkg",
                "version": "0.0.1",
                "pi": {"extensions": ["./extensions/ping.ts"]},
            }, f, indent=2)

        ext_path = os.path.join(pkg_dir, "extensions", "ping.ts")
        with open(ext_path, "w") as f:
            f.write("""export default function (pi: any) {
  pi.registerCommand("bpiping", {
    description: "Fixture command verifying real extension execution",
    handler: async (_args: string, ctx: any) => {
      if (ctx?.ui?.notify) {
        ctx.ui.notify("BLOOD_PI_REAL_EXT_OK", "info");
      }
    },
  });
}
""")

        env = os.environ.copy()
        env["PI_CODING_AGENT_DIR"] = agent_dir
        env.pop("BLOOD_PI_HOST_BIN", None)
        env["NO_COLOR"] = "1"

        results = {}

        # 1. install local package
        r_inst = run([BLOOD_PI, "install", pkg_dir], proj_dir, env)
        results["install"] = {"rc": r_inst.returncode, "stdout": r_inst.stdout.strip(), "stderr": r_inst.stderr.strip()}
        assert r_inst.returncode == 0, f"install failed: {results['install']}"

        # 2. list via blood-pi and official pi
        r_list = run([BLOOD_PI, "list"], proj_dir, env)
        r_pi_list = run([REAL_PI, "list"], proj_dir, env)
        results["list"] = {"rc": r_list.returncode, "matches_pkg": pkg_dir in r_list.stdout}
        results["official_pi_list"] = {"rc": r_pi_list.returncode, "matches_pkg": pkg_dir in r_pi_list.stdout}
        assert r_list.returncode == 0 and pkg_dir in r_list.stdout, f"blood-pi list missing pkg: {r_list.stdout!r}"
        assert r_pi_list.returncode == 0 and pkg_dir in r_pi_list.stdout, f"official pi list missing pkg: {r_pi_list.stdout!r}"

        # 3. Never run `blood-pi update` / `pi update` as a parity check:
        #    it upgrades the global Pi installation (e.g., 1.11.0 -> 1.12.0).

        # 4. Non-interactive config must print read-only merged settings (no TUI escape codes).
        r_cfg = run([BLOOD_PI, "config"], proj_dir, env, timeout=15)
        results["config_noninteractive"] = {
            "rc": r_cfg.returncode,
            "has_escape_codes": "\x1b[" in r_cfg.stdout,
            "has_tty_note": "requires a TTY" in r_cfg.stdout,
            "stdout": r_cfg.stdout.strip()[:400],
            "stderr": r_cfg.stderr.strip()[:400],
        }
        assert r_cfg.returncode == 0 and "\x1b[" not in r_cfg.stdout, f"non-TTY config leaked escape codes: {results['config_noninteractive']}"

        # 5. -e extension execution via --print (must NOT exit early on prompt ack)
        r_ext = run([BLOOD_PI, "--no-session", "-e", ext_path, "--print", "/bpiping"], proj_dir, env, timeout=30)
        results["ext_print"] = {
            "rc": r_ext.returncode,
            "saw_marker": "BLOOD_PI_REAL_EXT_OK" in r_ext.stdout,
            "stdout": r_ext.stdout.strip()[:800],
            "stderr": r_ext.stderr.strip()[:400],
        }

        # 6. -e extension execution inside normal interactive TUI (real PTY)
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from pty_cleanup import ManagedPty, read_until, wait_for_exit

        with ManagedPty(
            [BLOOD_PI, "--no-session", "-e", ext_path],
            cwd=proj_dir,
            env=env,
            rows=24,
            cols=100,
        ) as session:
            read_until(session.master_fd, lambda b: b"Ready." in b, timeout=5.0)
            session.send(b"/bpiping\r")
            tui_out = read_until(session.master_fd, lambda b: b"BLOOD_PI_REAL_EXT_OK" in b, timeout=20.0)
            saw_tui_marker = b"BLOOD_PI_REAL_EXT_OK" in tui_out
            session.send(b"/quit\r")
            read_until(session.master_fd, lambda b: b"\x1b[?1049l" in b, timeout=3.0)
            tui_rc = wait_for_exit(session.proc, timeout=4.0)
        results["ext_tui_pty"] = {
            "rc": tui_rc,
            "saw_marker": saw_tui_marker,
        }

        print(json.dumps(results, indent=2))
        if (
            not results["ext_print"]["saw_marker"]
            or results["ext_print"]["rc"] != 0
            or not results["ext_tui_pty"]["saw_marker"]
            or results["ext_tui_pty"]["rc"] != 0
        ):
            return 1
        print("REAL PI HOST CHECK PASSED")
        return 0


if __name__ == "__main__":
    sys.exit(main())
