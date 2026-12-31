#!/usr/bin/env python3
"""Loopback wire test for the Azure, Cloudflare and Bedrock providers (no paid calls)."""
import json
import os
import pty
import select
import signal
import time
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blood-pi")
seen = []


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        seen.append((self.path, {k.lower(): v for k, v in self.headers.items()}, body))
        if self.path.endswith("/converse"):
            out = json.dumps({"output": {"message": {"content": [{"text": "BEDROCK_OK"}]}}, "usage": {"inputTokens": 1, "outputTokens": 1}, "stopReason": "end_turn"})
            kind = "application/json"
        elif self.path.endswith("/responses"):
            out = 'data: {"type":"response.output_text.delta","output_index":0,"delta":"CHAT_OK"}\n\ndata: {"type":"response.completed","response":{"usage":{"input_tokens":1,"output_tokens":1}}}\n\n'
            kind = "text/event-stream"
        else:
            out = 'data: {"choices":[{"delta":{"content":"CHAT_OK"}}]}\n\ndata: [DONE]\n\n'
            kind = "text/event-stream"
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out.encode())


def run(provider, env_extra, base, model=None):
    seen.clear()
    with tempfile.TemporaryDirectory() as tmp:
        env = {"PATH": os.environ["PATH"], "HOME": tmp, "PI_CODING_AGENT_DIR": os.path.join(tmp, "agent"), **env_extra}
        cmd = [BIN, "--no-session", "--provider", provider, "-p", "hi"]
        if base:
            cmd[1:1] = ["--base-url", base]
        if model:
            cmd[1:1] = ["--model", model]
        r = subprocess.run(cmd, cwd=tmp, env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, (provider, r.returncode, r.stdout, r.stderr)
    assert len(seen) == 1, (provider, len(seen), r.stdout, r.stderr)
    return r.stdout, seen[0]


def run_tty(provider, env_extra, base, expect):
    """Interactive mode streams on a worker thread, a separate path from -p."""
    with tempfile.TemporaryDirectory() as tmp:
        env = {"PATH": os.environ["PATH"], "HOME": tmp, "TERM": "xterm-256color", "PI_CODING_AGENT_DIR": os.path.join(tmp, "agent"), **env_extra}
        pid, fd = pty.fork()
        if pid == 0:
            os.chdir(tmp)
            os.execve(BIN, [BIN, "--no-session", "--provider", provider, "--base-url", base], env)
        out = b""

        def pump(until, limit=20):
            nonlocal out
            end = time.time() + limit
            while time.time() < end:
                if select.select([fd], [], [], 0.1)[0]:
                    try:
                        chunk = os.read(fd, 65536)
                    except OSError:
                        return
                    if not chunk:
                        return
                    out += chunk
                if until and until in out:
                    return

        try:
            pump(None, 1.5)
            os.write(fd, b"hi\r")
            pump(expect.encode())
            assert expect.encode() in out, (provider, out[-600:])
        finally:
            os.kill(pid, signal.SIGKILL)
            os.close(fd)
            os.waitpid(pid, 0)


def main():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"

    out, (path, headers, body) = run("azure-openai-responses", {"AZURE_OPENAI_API_KEY": "az", "AZURE_OPENAI_BASE_URL": base, "AZURE_OPENAI_DEPLOYMENT_NAME_MAP": "gpt-6.2-sol=prod5"}, None)
    assert "CHAT_OK" in out and path == "/openai/v1/responses" and headers["api-key"] == "az" and body["model"] == "prod5", (out, path, body["model"])
    print("PASS azure: endpoint, api-key header, deployment map")

    out, (path, headers, body) = run("cloudflare-workers-ai", {"CLOUDFLARE_API_KEY": "cf", "CLOUDFLARE_ACCOUNT_ID": "acct"}, base)
    assert "CHAT_OK" in out and path == "/chat/completions" and headers["authorization"] == "Bearer cf", (out, path)
    print("PASS cloudflare workers ai")

    out, (path, headers, body) = run("cloudflare-ai-gateway", {"CLOUDFLARE_API_KEY": "cf", "CLOUDFLARE_ACCOUNT_ID": "acct", "CLOUDFLARE_GATEWAY_ID": "gw"}, base)
    assert "CHAT_OK" in out and headers["cf-aig-authorization"] == "Bearer cf" and body["model"] == "workers-ai/@cf/zai-org/glm-5.3", (out, headers, body["model"])
    print("PASS cloudflare ai gateway")

    out, (path, headers, body) = run("amazon-bedrock", {"AWS_BEARER_TOKEN_BEDROCK": "br"}, base, "a.model-v1:0")
    assert "BEDROCK_OK" in out and path == "/model/a.model-v1%3A0/converse" and headers["authorization"] == "Bearer br", (out, path)
    assert body["messages"][0] == {"role": "user", "content": [{"text": "hi"}]} and body["toolConfig"]["tools"], body["messages"]
    print("PASS bedrock bearer")

    # Claude on Bedrock: thinking, cache points and the model's real output limit.
    out, (path, headers, body) = run("amazon-bedrock", {"AWS_BEARER_TOKEN_BEDROCK": "br"}, base, "us.anthropic.claude-haiku-4-5-20251001-v1:0")
    assert body["inferenceConfig"] == {"maxTokens": 64000}, body["inferenceConfig"]
    assert body["additionalModelRequestFields"]["thinking"] == {"type": "enabled", "budget_tokens": 8192, "display": "summarized"}, body["additionalModelRequestFields"]
    assert body["system"][-1] == {"cachePoint": {"type": "default"}} and body["messages"][-1]["content"][-1] == {"cachePoint": {"type": "default"}}, body["messages"]
    print("PASS bedrock thinking, cache points, max tokens")

    out, (path, headers, body) = run("amazon-bedrock", {"AWS_ACCESS_KEY_ID": "AKIDEXAMPLE", "AWS_SECRET_ACCESS_KEY": "secretexample", "AWS_SESSION_TOKEN": "tok", "AWS_REGION": "us-west-2"}, base)
    auth = headers["authorization"]
    assert "BEDROCK_OK" in out and auth.startswith("AWS4-HMAC-SHA256 Credential=AKIDEXAMPLE/") and "/us-west-2/bedrock/aws4_request" in auth, (out, auth)
    assert headers["x-amz-security-token"] == "tok"
    print("PASS bedrock sigv4")
    run_tty("amazon-bedrock", {"AWS_BEARER_TOKEN_BEDROCK": "br"}, base, "BEDROCK_OK")
    run_tty("azure-openai-responses", {"AZURE_OPENAI_API_KEY": "az"}, base, "CHAT_OK")
    print("PASS interactive bedrock and azure replies render")
    srv.shutdown()
    print("CLOUD_PROVIDER_WIRE_ALL_OK")


if __name__ == "__main__":
    main()
