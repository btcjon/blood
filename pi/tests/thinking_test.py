#!/usr/bin/env python3
"""Default thinking medium, clamped per model, and settings.thinkingBudgets."""
from wire_stub import PI, Stub

MODELS = {"providers": {
    "anthropic": {"baseUrl": "BASE"}, "openai": {"baseUrl": "BASE/v1"}, "google": {"baseUrl": "BASE/v1beta"},
    "mine": {"baseUrl": "BASE/v1", "api": "openai-completions", "apiKey": "k", "models": [
        {"id": "low-high", "reasoning": True, "thinkingLevelMap": {"off": None, "minimal": None, "medium": None}},
        {"id": "deep", "reasoning": True, "compat": {"thinkingFormat": "deepseek"}},
        {"id": "kwargs", "reasoning": True, "compat": {"thinkingFormat": "chat-template", "chatTemplateKwargs": {
            "enable_thinking": {"$var": "thinking.enabled"}, "effort": {"$var": "thinking.effort", "omitWhenOff": True}, "fixed": 1}}},
        {"id": "dumb"}]},
}}
ENV = {"ANTHROPIC_API_KEY": "k", "OPENAI_API_KEY": "k", "GEMINI_API_KEY": "k"}
BUDGETS = {"thinkingBudgets": {"medium": 3000, "high": 5000}}


def thinking(seen):
    path, headers, body = seen[0]
    out = {}
    for name in ("thinking", "reasoning_effort", "reasoning", "chat_template_kwargs"):
        if name in body:
            out[name] = body[name]
    if isinstance(out.get("thinking"), dict):
        out["thinking"] = {k: v for k, v in out["thinking"].items() if k in ("type", "budget_tokens")}
    if "generationConfig" in body:
        out["google"] = body["generationConfig"].get("thinkingConfig")
    return out


def main():
    stub = Stub()
    cases = [
        ("anthropic/claude-haiku-4-5", [], None, {"thinking": {"type": "enabled", "budget_tokens": 8192}}),
        ("anthropic/claude-haiku-4-5", ["--thinking", "xhigh"], None, {"thinking": {"type": "enabled", "budget_tokens": 16384}}),
        ("anthropic/claude-haiku-4-5", [], BUDGETS, {"thinking": {"type": "enabled", "budget_tokens": 3000}}),
        ("anthropic/claude-haiku-4-5", ["--thinking", "off"], None, {"thinking": {"type": "disabled"}}),
        ("google/gemini-2.5-pro", ["--thinking", "high"], BUDGETS, {"google": {"includeThoughts": True, "thinkingBudget": 5000}}),
        ("google/gemini-3.1-pro-preview", ["--thinking", "minimal"], None, {"google": {"includeThoughts": True, "thinkingLevel": "LOW"}}),
        ("openai/gpt-5.1", [], None, {"reasoning": {"effort": "medium", "summary": "auto"}}),
        ("openai/gpt-5.1", ["--thinking", "max"], None, {"reasoning": {"effort": "high", "summary": "auto"}}),
        ("mine/low-high", [], None, {"reasoning_effort": "high"}),
        ("mine/low-high", ["--thinking", "off"], None, {"reasoning_effort": "low"}),
        ("mine/deep", [], None, {"thinking": {"type": "enabled"}, "reasoning_effort": "medium"}),
        ("mine/deep", ["--thinking", "off"], None, {"thinking": {"type": "disabled"}}),
        ("mine/kwargs", ["--thinking", "low"], None, {"chat_template_kwargs": {"enable_thinking": True, "effort": "low", "fixed": 1}}),
        ("mine/kwargs", ["--thinking", "off"], None, {"chat_template_kwargs": {"enable_thinking": False, "fixed": 1}}),
        ("mine/dumb", ["--thinking", "high"], None, {}),
        ("mine/deep:high", [], None, {"thinking": {"type": "enabled"}, "reasoning_effort": "high"}),
    ]
    for model, extra, settings, want in cases:
        args = ["--model", model, *extra]
        stub.run(args, models=MODELS, env=ENV, settings=settings)
        ours = thinking(stub.seen)
        assert ours == want, (model, extra, ours, want)
        if PI:
            stub.run(args, binary=PI, models=MODELS, env=ENV, settings=settings)
            theirs = thinking(stub.seen)
            assert theirs == want, (model, extra, "pi differs", theirs, want)
        print("PASS", model, " ".join(extra), "(thinkingBudgets)" if settings else "", "->", want)
    stub.close()


if __name__ == "__main__":
    main()
