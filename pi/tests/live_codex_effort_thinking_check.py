#!/usr/bin/env python3
"""Live Mac host check for --effort and /show-thinking toggle on a real Codex turn.

Run this outside the sandbox (uses existing official Codex ChatGPT sign-in).
Strictly requires the official Codex provider on both turns and computed
assistant answers that do NOT appear in the prompt, so local fallback mode
or echoed prompts can never false-pass.

Does NOT read token files, does NOT run `pi update`, and does NOT touch any
already-running interactive blood-pi process.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BLOOD_PI = os.path.join(ROOT, "blood-pi")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pty_cleanup import ManagedPty, read_until, wait_for_exit

FALLBACK_MARKERS = (
    "local mode",
    "no live provider",
    "no external api key",
    "received:",
    "xai/",
)


def find_codex_bin():
    explicit = os.environ.get("CODEX_BIN", "") or os.environ.get("BLOOD_PI_CODEX_BIN", "")
    if explicit:
        return explicit if os.path.exists(explicit) else ""
    for cand in (
        "/opt/homebrew/bin/codex",
        shutil.which("codex") or "",
    ):
        if cand and os.path.exists(cand):
            return cand
    return ""


def has_fallback_marker(text):
    low = text.lower()
    for m in FALLBACK_MARKERS:
        if m in low:
            return m
    return None


def main():
    codex_bin = find_codex_bin()
    if not codex_bin:
        print("FAIL: official codex CLI not found (checked CODEX_BIN, /opt/homebrew/bin/codex, PATH).", file=sys.stderr)
        return 1

    with tempfile.TemporaryDirectory(prefix="blood_pi_codex_live_") as agent_dir:
        env = os.environ.copy()
        env["NO_COLOR"] = "1"
        env["PI_CODING_AGENT_DIR"] = agent_dir
        for k in (
            "ANTHROPIC_API_KEY",
            "OPENAI_API_KEY",
            "GEMINI_API_KEY",
            "XAI_API_KEY",
            "OLLAMA_HOST",
            "BLOOD_PI_STREAM_CMD",
            "OPENAI_BASE_URL",
            "BLOOD_PI_HOST_BIN",
        ):
            env.pop(k, None)

        results = {"codex_bin": codex_bin}

        # 1. Headless live Codex turn with explicit --provider codex and --effort low.
        #    Prompt asks for a computed integer (42) NOT present in the prompt itself.
        prompt_print = "Compute 17 + 25 and output only the integer result."
        r_eff = subprocess.run(
            [
                BLOOD_PI,
                "--no-session",
                "--provider", "codex",
                "--codex-bin", codex_bin,
                "--effort", "low",
                "--print", prompt_print,
            ],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        print_fb = has_fallback_marker(r_eff.stdout)
        print_has_42 = bool(re.search(r"\b42\b", r_eff.stdout))
        results["effort_low_print"] = {
            "rc": r_eff.returncode,
            "has_computed_42": print_has_42,
            "fallback_marker": print_fb,
            "stdout": r_eff.stdout.strip()[:400],
            "stderr": r_eff.stderr.strip()[:400],
        }

        # 2. Interactive PTY live Codex turn with --provider codex, --effort medium,
        #    and exact /show-thinking display toggle messages.
        #    Prompt asks for a computed integer (57) NOT present in the prompt itself.
        with ManagedPty(
            [
                BLOOD_PI,
                "--no-session",
                "--provider", "codex",
                "--codex-bin", codex_bin,
                "--effort", "medium",
            ],
            cwd=ROOT,
            env=env,
            rows=28,
            cols=100,
        ) as session:
            init_buf = read_until(session.master_fd, lambda b: b"codex/" in b or b"Ready." in b, timeout=8.0)
            init_text = init_buf.decode("utf-8", errors="replace")
            has_codex_header = "codex/" in init_text

            # First /show-thinking toggles default (visible) -> hidden.
            session.send(b"/show-thinking\r")
            buf_t1 = read_until(
                session.master_fd,
                lambda b: b"Thinking blocks hidden." in b or b"Thinking blocks visible." in b,
                timeout=4.0,
            )
            # Second /show-thinking toggles back -> opposite state.
            session.send(b"/show-thinking\r")
            buf_t2 = read_until(
                session.master_fd,
                lambda b: (
                    (b"Thinking blocks visible." in b and b"Thinking blocks hidden." in buf_t1)
                    or (b"Thinking blocks hidden." in b and b"Thinking blocks visible." in buf_t1)
                ),
                timeout=4.0,
            )
            t1_text = buf_t1.decode("utf-8", errors="replace")
            t2_text = buf_t2.decode("utf-8", errors="replace")
            saw_hidden = ("Thinking blocks hidden." in t1_text) or ("Thinking blocks hidden." in t2_text)
            saw_visible = ("Thinking blocks visible." in t1_text) or ("Thinking blocks visible." in t2_text)

            # Live Codex turn with computed answer 57.
            session.send(b"Compute 19 * 3 and output only the integer result.\r")
            buf_turn = read_until(session.master_fd, lambda b: b"57" in b, timeout=60.0)
            # Wait for the turn to settle back to idle before sending /session and /quit.
            buf_turn += read_until(session.master_fd, lambda b: b"ready" in b, timeout=8.0)
            turn_text = buf_turn.decode("utf-8", errors="replace")
            turn_fb = has_fallback_marker(turn_text)
            turn_has_57 = bool(re.search(r"\b57\b", turn_text))

            # Confirm a Codex thread ID was created via /session.
            session.send(b"\x15/session\r")
            buf_sess = read_until(session.master_fd, lambda b: b"thr_" in b or b"codex/" in b, timeout=5.0)
            sess_text = buf_sess.decode("utf-8", errors="replace")
            has_codex_thread = ("codexThreadId" in sess_text) or ("thr_" in sess_text) or ("codex/" in sess_text)

            session.send(b"\x15/quit\r")
            read_until(session.master_fd, lambda b: b"\x1b[?1049l" in b, timeout=5.0)
            rc_tui = wait_for_exit(session.proc, timeout=5.0)

        results["thinking_toggle_tui_live"] = {
            "rc": rc_tui,
            "has_codex_header": has_codex_header,
            "has_codex_thread": has_codex_thread,
            "saw_hidden_msg": saw_hidden,
            "saw_visible_msg": saw_visible,
            "has_computed_57": turn_has_57,
            "fallback_marker": turn_fb,
        }

        print(json.dumps(results, indent=2))
        failures = []
        if r_eff.returncode != 0:
            failures.append(f"effort_low_print.rc={r_eff.returncode}")
        if not print_has_42:
            failures.append("effort_low_print missing computed 42")
        if print_fb:
            failures.append(f"effort_low_print fell back ({print_fb})")
        if rc_tui != 0:
            failures.append(f"thinking_toggle_tui_live.rc={rc_tui}")
        if not has_codex_header:
            failures.append("TUI header did not show codex/ provider")
        if not (saw_hidden and saw_visible):
            failures.append("TUI did not emit both 'Thinking blocks hidden.' and 'Thinking blocks visible.'")
        if not turn_has_57:
            failures.append("TUI live Codex turn missing computed 57")
        if turn_fb:
            failures.append(f"TUI turn fell back ({turn_fb})")
        if failures:
            print("FAIL: " + "; ".join(failures), file=sys.stderr)
            return 1
        print("LIVE CODEX EFFORT & THINKING CHECK PASSED")
        return 0


if __name__ == "__main__":
    sys.exit(main())
