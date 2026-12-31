#!/usr/bin/env python3
"""models.json: custom providers, overrides, config values, compat, limits and costs."""
from wire_stub import BIN, PI, Stub, completions, pi_request

MODELS = """
{
  // comments and trailing commas are allowed, as in pi
  "providers": {
    "mine": {
      "baseUrl": "BASE/v1",
      "api": "openai-completions",
      "apiKey": "!printf 'from-%s' command",
      "headers": {"x-env": "$STUB_HEADER", "x-cmd": "!echo cmd-header", "x-lit": "a$$b"},
      "compat": {"supportsDeveloperRole": false, "maxTokensField": "max_tokens", "supportsStore": false},
      "models": [
        {"id": "m1", "reasoning": true, "contextWindow": 200000, "maxTokens": 7000,
         "thinkingLevelMap": {"medium": "MID"},
         "cost": {"input": 2, "output": 10, "cacheRead": 1, "cacheWrite": 3},
         "samplingParams": {"temperature": 0.5, "top_p": 0.9},},
        {"id": "plain"},
      ],
    },
    "anthropic": {
      "baseUrl": "BASE",
      "apiKey": "${STUB_KEY}",
      "modelOverrides": {"claude-haiku-4-5": {"maxTokens": 9999, "headers": {"x-override": "yes"}}}
    }
  }
}
"""
ENV = {"STUB_HEADER": "env-header", "STUB_KEY": "env-key"}


def check(seen):
    (path, headers, body), = seen
    return {
        "path": path,
        "auth": headers.get("authorization"),
        "headers": [headers.get(h) for h in ("x-env", "x-cmd", "x-lit")],
        "role": body["messages"][0]["role"],
        "max_tokens": body.get("max_tokens"),
        "max_completion_tokens": body.get("max_completion_tokens"),
        "store": body.get("store"),
        "reasoning_effort": body.get("reasoning_effort"),
        "temperature": body.get("temperature"),
        "top_p": body.get("top_p"),
    }


def main():
    stub = Stub(lambda path, body, n: completions(usage={"prompt_tokens": 1000, "completion_tokens": 100}) if "chat" in path else __import__("wire_stub").anthropic())

    args = ["--model", "mine/m1"]
    stub.run(args, models=MODELS, env=ENV)
    ours = check(stub.seen)
    assert ours == {
        "path": "/v1/chat/completions", "auth": "Bearer from-command",
        "headers": ["env-header", "cmd-header", "a$b"], "role": "system",
        "max_tokens": 7000, "max_completion_tokens": None, "store": None,
        "reasoning_effort": "MID", "temperature": 0.5, "top_p": 0.9,
    }, ours
    theirs = pi_request(stub, args, models=MODELS, env=ENV)
    if theirs is not None:
        theirs = check(theirs)
        assert ours == theirs, ("differs from pi", ours, theirs)
    print("PASS custom provider: apiKey !cmd, $VAR headers, compat, limits, thinkingLevelMap, samplingParams")

    # Defaults for a bare custom model: no reasoning, pi's 128k window / 16384 output.
    stub.run(["--model", "mine/plain"], models=MODELS, env=ENV)
    body = stub.seen[0][2]
    assert body["max_tokens"] == 16384 and "reasoning_effort" not in body, body
    print("PASS custom model defaults")

    args = ["--model", "anthropic/claude-haiku-4-5"]
    stub.run(args, models=MODELS, env=ENV)
    path, headers, body = stub.seen[0]
    assert path == "/v1/messages" and headers["x-api-key"] == "env-key", (path, headers)
    assert headers["x-override"] == "yes" and body["max_tokens"] == 9999, (headers, body["max_tokens"])
    theirs = pi_request(stub, args, models=MODELS, env=ENV)
    if theirs is not None:
        assert theirs[0][2]["max_tokens"] == 9999 and theirs[0][1]["x-override"] == "yes", theirs[0][1]
    print("PASS built-in provider baseUrl, ${VAR} apiKey and modelOverrides")

    # Cost from the model's prices reaches the session file.
    done = stub.run(["--model", "mine/m1"], models=MODELS, env=ENV, session=True)
    usage = [e["message"]["usage"] for s in done.sessions for e in s
             if e.get("type") == "message" and e["message"].get("role") == "assistant"]
    assert usage and abs(usage[0]["cost"]["total"] - 0.003) < 1e-9, usage
    print("PASS custom cost recorded in the session")
    # An unresolvable header stops the request with pi's message.
    broken = MODELS.replace('"x-lit": "a$$b"', '"x-gone": "$NOT_SET"')
    for binary in [b for b in (BIN, PI) if b]:
        done = stub.run(["--model", "mine/m1"], binary=binary, models=broken, env=ENV, ok=False)
        assert not stub.seen and 'header "x-gone" from environment variable: NOT_SET' in done.stderr + done.stdout, (done.stdout, done.stderr)
    print("PASS unresolved header is reported and nothing is sent")
    stub.close()


if __name__ == "__main__":
    main()
