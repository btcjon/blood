#!/usr/bin/env python3
"""Prompt caching markers, stream usage including cache tokens, and cost, per API."""
from wire_stub import PI, Stub, anthropic, completions, google, responses

MODELS = {"providers": {
    "anthropic": {"baseUrl": "BASE"}, "openai": {"baseUrl": "BASE/v1"}, "google": {"baseUrl": "BASE/v1beta"},
    "mine": {"baseUrl": "BASE/v1", "api": "openai-completions", "apiKey": "k",
             "models": [{"id": "m1", "cost": {"input": 1, "output": 2, "cacheRead": 0.5, "cacheWrite": 0}}]},
}}
ENV = {"ANTHROPIC_API_KEY": "k", "OPENAI_API_KEY": "k", "GEMINI_API_KEY": "k"}


def reply(path, body, count):
    if "streamGenerate" in path:
        return google(usage={"promptTokenCount": 1000, "cachedContentTokenCount": 600, "candidatesTokenCount": 30, "thoughtsTokenCount": 20})
    if "/messages" in path:
        return anthropic(usage={"input_tokens": 400, "output_tokens": 50, "cache_read_input_tokens": 600, "cache_creation_input_tokens": 100})
    if "/responses" in path:
        return responses(usage={"input_tokens": 1000, "output_tokens": 50, "total_tokens": 1050, "input_tokens_details": {"cached_tokens": 600}})
    return completions(usage={"prompt_tokens": 1000, "completion_tokens": 50, "prompt_tokens_details": {"cached_tokens": 600}})


def usage_of(done):
    found = [e["message"]["usage"] for s in done.sessions for e in s
             if e.get("type") == "message" and e["message"].get("role") == "assistant"]
    u = found[-1]
    return {"input": u["input"], "output": u["output"], "cacheRead": u["cacheRead"],
            "cacheWrite": u["cacheWrite"], "cost": round(u["cost"]["total"], 9)}


def main():
    stub = Stub(reply)
    for model in ("anthropic/claude-haiku-4-5", "openai/gpt-5.1", "google/gemini-2.5-pro", "mine/m1"):
        args = ["--model", model]
        done = stub.run(args, models=MODELS, env=ENV, session=True)
        ours = usage_of(done)
        path, headers, body = stub.seen[0]
        assert ours["cacheRead"] == 600 and ours["cost"] > 0, ours
        assert ours["input"] == 400, ours
        if PI_AVAILABLE:
            done = stub.run(args, binary=PI, models=MODELS, env=ENV, session=True)
            theirs = usage_of(done)
            assert ours == theirs, (model, "differs from pi", ours, theirs)
        if model.startswith("anthropic"):
            assert body["system"][0]["cache_control"] == {"type": "ephemeral"}, body["system"]
            assert body["messages"][-1]["content"][-1]["cache_control"] == {"type": "ephemeral"}
            assert body["tools"][-1]["cache_control"] == {"type": "ephemeral"}
        if model.startswith("openai"):
            assert body["prompt_cache_key"] and "prompt_cache_retention" not in body, body.keys()
        if model.startswith("mine"):
            assert body["stream_options"] == {"include_usage": True}, body
        print("PASS %s: %s" % (model, ours))

    stub.run(["--model", "anthropic/claude-haiku-4-5"], models=MODELS, env={**ENV, "PI_CACHE_RETENTION": "long"})
    assert stub.seen[0][2]["system"][0]["cache_control"] == {"type": "ephemeral", "ttl": "1h"}, stub.seen[0][2]["system"]
    stub.run(["--model", "openai/gpt-5.1"], models=MODELS, env={**ENV, "PI_CACHE_RETENTION": "long"})
    assert stub.seen[0][2]["prompt_cache_retention"] == "24h"
    stub.run(["--model", "anthropic/claude-haiku-4-5"], models=MODELS, env={**ENV, "PI_CACHE_RETENTION": "none"})
    assert "cache_control" not in str(stub.seen[0][2])
    print("PASS PI_CACHE_RETENTION long and none")
    stub.close()


PI_AVAILABLE = PI is not None
if __name__ == "__main__":
    main()
