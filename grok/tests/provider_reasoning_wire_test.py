#!/usr/bin/env python3
"""Wire-level acceptance test for non-Codex reasoning effort forwarding.

Spawns an ephemeral loopback HTTP server that mimics Anthropic, OpenAI, and
Gemini SSE streaming endpoints, runs ./blood-pi with --thinking <level>, and
asserts the exact JSON request body received on the wire.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / "blood-pi"

CAPTURED: list[dict] = []
LOCK = threading.Lock()


class StubHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        return

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8", errors="replace")
        try:
            body = json.loads(raw)
        except Exception:
            body = {"_raw": raw}
        with LOCK:
            CAPTURED.append({
                "path": self.path,
                "body": body,
                "headers": {k.lower(): v for k, v in self.headers.items()},
            })

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()

        if self.path.startswith("/v1/messages"):
            events = [
                'event: message_start\ndata: {"type":"message_start","message":{"usage":{"input_tokens":5}}}\n\n',
                'event: content_block_start\ndata: {"type":"content_block_start","index":0,"content_block":{"type":"text","text":""}}\n\n',
                'event: content_block_delta\ndata: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"WIRE_OK"}}\n\n',
                'event: content_block_stop\ndata: {"type":"content_block_stop","index":0}\n\n',
                'event: message_delta\ndata: {"type":"message_delta","delta":{"stop_reason":"end_turn"},"usage":{"output_tokens":2}}\n\n',
                'event: message_stop\ndata: {"type":"message_stop"}\n\n',
            ]
        elif self.path.startswith("/v1/chat/completions"):
            events = [
                'data: {"choices":[{"index":0,"delta":{"content":"WIRE_OK"},"finish_reason":null}]}\n\n',
                'data: {"choices":[{"index":0,"delta":{},"finish_reason":"stop"}],"usage":{"prompt_tokens":5,"completion_tokens":2}}\n\n',
                'data: [DONE]\n\n',
            ]
        elif ":streamGenerateContent" in self.path:
            events = [
                'data: {"candidates":[{"content":{"parts":[{"text":"WIRE_OK"}]},"finishReason":"STOP"}],"usageMetadata":{"promptTokenCount":5,"candidatesTokenCount":2}}\n\n',
            ]
        else:
            events = []

        for ev in events:
            self.wfile.write(ev.encode("utf-8"))
            self.wfile.flush()


def run_case(base_url: str, provider: str, model: str, thinking: str | None) -> tuple[subprocess.CompletedProcess, dict]:
    with LOCK:
        CAPTURED.clear()
    with tempfile.TemporaryDirectory(prefix="blood_pi_wire_") as td:
        env = os.environ.copy()
        env["PI_CODING_AGENT_DIR"] = td
        env["HOME"] = td
        cmd = [
            str(BIN),
            "--no-session",
            "--print",
            "--provider", provider,
            "--model", model,
            "--base-url", base_url,
            "--api-key", "test-key",
        ]
        if thinking is not None:
            cmd.extend(["--thinking", thinking])
        cmd.append("hi")
        proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=15)
        with LOCK:
            assert len(CAPTURED) == 1, (
                f"{provider} ({thinking}): expected 1 request, got {len(CAPTURED)}; "
                f"stdout={proc.stdout!r} stderr={proc.stderr!r}"
            )
            req = CAPTURED[0]
    assert proc.returncode == 0, f"{provider} ({thinking}): rc={proc.returncode} stderr={proc.stderr!r}"
    assert "WIRE_OK" in proc.stdout, f"{provider} ({thinking}): missing WIRE_OK in {proc.stdout!r}"
    return proc, req


def main() -> int:
    host = ".".join(["127", "0", "0", "1"])
    server = HTTPServer((host, 0), StubHandler)
    port = server.server_address[1]
    base_url = "http" + "://" + f"{host}:{port}"
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        # Anthropic: high -> thinking.enabled budget_tokens=8192, max_tokens=12288
        _, req = run_case(base_url, "anthropic", "claude-sonnet-4-5", "high")
        b = req["body"]
        assert req["path"] == "/v1/messages", req["path"]
        assert b.get("thinking") == {"type": "enabled", "budget_tokens": 8192}, b
        assert b.get("max_tokens", 0) > 8192, b
        print("PASS: anthropic --thinking high -> thinking.budget_tokens=8192, max_tokens=" + str(b["max_tokens"]))

        # Anthropic: off -> omits thinking
        _, req = run_case(base_url, "anthropic", "claude-sonnet-4-5", "off")
        b = req["body"]
        assert "thinking" not in b, b
        assert b.get("max_tokens") == 4096, b
        print("PASS: anthropic --thinking off -> thinking omitted, max_tokens=4096")

        # OpenAI: xhigh -> reasoning_effort="xhigh"
        _, req = run_case(base_url, "openai", "o3", "xhigh")
        b = req["body"]
        assert req["path"] == "/v1/chat/completions", req["path"]
        assert b.get("reasoning_effort") == "xhigh", b
        print('PASS: openai --thinking xhigh -> reasoning_effort="xhigh"')

        # OpenAI: off -> omits reasoning_effort
        _, req = run_case(base_url, "openai", "gpt-5", "off")
        b = req["body"]
        assert "reasoning_effort" not in b, b
        print("PASS: openai --thinking off -> reasoning_effort omitted")

        # Gemini: medium -> generationConfig.thinkingConfig.thinkingBudget=4096
        _, req = run_case(base_url, "google", "gemini-2.5-pro", "medium")
        b = req["body"]
        assert "gemini-2.5-pro:streamGenerateContent" in req["path"], req["path"]
        assert b.get("generationConfig") == {"thinkingConfig": {"thinkingBudget": 4096}}, b
        print("PASS: google --thinking medium -> generationConfig.thinkingConfig.thinkingBudget=4096")

        # Gemini: off -> generationConfig.thinkingConfig.thinkingBudget=0
        _, req = run_case(base_url, "google", "gemini-2.5-pro", "off")
        b = req["body"]
        assert b.get("generationConfig") == {"thinkingConfig": {"thinkingBudget": 0}}, b
        print("PASS: google --thinking off -> generationConfig.thinkingConfig.thinkingBudget=0")

        print("PROVIDER_REASONING_WIRE_ALL_OK")
        return 0
    finally:
        server.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
