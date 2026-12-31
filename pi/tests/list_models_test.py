#!/usr/bin/env python3
"""--list-models table, available providers only, fuzzy search; missing providers on the wire."""
import os
import subprocess
import tempfile

from wire_stub import BIN, PI, Stub

MODELS = {"providers": {"mine": {"baseUrl": "http://127.0.0.1:9/v1", "api": "openai-completions", "apiKey": "k",
                                 "models": [{"id": "my-model", "contextWindow": 1500000, "maxTokens": 4096, "input": ["text", "image"]}]}}}
KEYS = {"ANTHROPIC_API_KEY": "k", "MISTRAL_API_KEY": "k"}


def listing(binary, env, query=None, models=None):
    import json
    with tempfile.TemporaryDirectory() as tmp:
        agent = os.path.join(tmp, "agent")
        os.makedirs(agent)
        if models:
            with open(os.path.join(agent, "models.json"), "w") as f:
                json.dump(models, f)
        full = {"PATH": os.environ["PATH"], "HOME": tmp, "PI_CODING_AGENT_DIR": agent, "PI_OFFLINE": "1", **env}
        cmd = [binary, "--list-models"] + ([query] if query else [])
        done = subprocess.run(cmd, cwd=tmp, env=full, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        assert done.returncode == 0, (done.returncode, done.stdout, done.stderr)
        return done.stdout + (done.stderr if not done.stdout else "")


def main():
    ours = listing(BIN, KEYS, models=MODELS)
    rows = [line.split() for line in ours.splitlines()]
    assert rows[0] == ["provider", "model", "context", "max-out", "thinking", "images"], rows[0]
    assert {r[0] for r in rows[1:]} == {"anthropic", "mistral", "mine"}, {r[0] for r in rows[1:]}
    assert ["mine", "my-model", "1.5M", "4.1K", "no", "yes"] in rows
    assert any(r[:4] == ["anthropic", "claude-haiku-4-5", "200K", "64K"] for r in rows)
    if PI:
        theirs = listing(PI, KEYS, models=MODELS)
        assert ours == theirs, "differs from pi:\n" + "\n".join(sorted(set(ours.splitlines()) ^ set(theirs.splitlines()))[:20])
    print("PASS --list-models matches pi's table: %d models from providers with credentials" % (len(rows) - 1))

    for query in ("haiku", "anthropic/opus", "zzzz"):
        ours = listing(BIN, KEYS, query, models=MODELS)
        if PI:
            theirs = listing(PI, KEYS, query, models=MODELS)
            assert ours == theirs, (query, ours, theirs)
        print("PASS fuzzy search", repr(query))
    assert listing(BIN, {}).startswith("No models available.")
    print("PASS no credentials")

    # Providers that were missing: each sends to its own API with its own key variable.
    stub = Stub()
    providers = [("mistral", "MISTRAL_API_KEY", "/v1/chat/completions"), ("meta", "META_API_KEY", "/v1/responses"),
                 ("minimax", "MINIMAX_API_KEY", "/v1/messages"), ("kimi-coding", "KIMI_API_KEY", "/v1/chat/completions"),
                 ("vercel-ai-gateway", "AI_GATEWAY_API_KEY", "/v1/messages"), ("nvidia", "NVIDIA_API_KEY", "/v1/chat/completions"),
                 ("moonshotai", "MOONSHOT_API_KEY", "/v1/chat/completions"), ("huggingface", "HF_TOKEN", "/v1/chat/completions"),
                 ("xiaomi", "XIAOMI_API_KEY", "/v1/chat/completions"), ("baseten", "BASETEN_API_KEY", "/v1/chat/completions"),
                 ("qwen-token-plan", "QWEN_TOKEN_PLAN_API_KEY", "/v1/chat/completions"),
                 ("ant-ling", "ANT_LING_API_KEY", "/v1/chat/completions"), ("opencode", "OPENCODE_API_KEY", None),
                 ("google-vertex", "GOOGLE_CLOUD_API_KEY", "/v1/publishers/google/models/"),
                 ("github-copilot", "COPILOT_GITHUB_TOKEN", None)]
    for name, variable, path in providers:
        base = "BASE" if name in ("minimax", "vercel-ai-gateway", "google-vertex", "opencode", "github-copilot") else "BASE/v1"
        stub.run(["--provider", name], models={"providers": {name: {"baseUrl": base}}}, env={variable: "test-key"})
        sent_path, headers, body = stub.seen[0]
        assert "test-key" in str(headers), (name, headers)
        assert path is None or sent_path.startswith(path), (name, sent_path)
        print("PASS provider %s -> %s (%s)" % (name, sent_path.split("?")[0], body.get("model", "")))
    stub.close()


if __name__ == "__main__":
    main()
