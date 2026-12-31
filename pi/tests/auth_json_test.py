#!/usr/bin/env python3
"""auth.json, config values, PI_CODING_AGENT_DIR, precedence and Anthropic token variables."""
from wire_stub import PI, Stub, pi_request

MODELS = {"providers": {"anthropic": {"baseUrl": "BASE"}, "openai": {"baseUrl": "BASE/v1", "apiKey": "from-models"}}}
ANTHROPIC = ["--model", "anthropic/claude-haiku-4-5"]
OPENAI = ["--model", "openai/gpt-5.1"]


def keys(seen):
    headers = seen[0][1]
    return headers.get("x-api-key"), headers.get("authorization")


def case(stub, label, args, want, **kwargs):
    kwargs.setdefault("models", MODELS)
    stub.run(args, **kwargs)
    got = keys(stub.seen)
    assert got == want, (label, got, want)
    theirs = pi_request(stub, args, **kwargs)
    if theirs is not None:
        assert keys(theirs) == want, (label, "pi differs", keys(theirs), want)
    print("PASS", label)


def key(value, **extra):
    return {"anthropic": {"type": "api_key", "key": value, **extra}}


def main():
    stub = Stub()
    case(stub, "literal key in PI_CODING_AGENT_DIR/auth.json", ANTHROPIC, ("stored", None), auth=key("stored"))
    case(stub, "!command", ANTHROPIC, ("from-cmd", None), auth=key("!printf from-cmd"))
    case(stub, "$VAR and ${VAR} with literals", ANTHROPIC, ("pre-A-B-$", None),
         auth=key("pre-$ONE-${TWO}-$$"), env={"ONE": "A", "TWO": "B"})
    case(stub, "per-credential env wins over the environment", ANTHROPIC, ("own", None),
         auth=key("$SCOPED", env={"SCOPED": "own"}), env={"SCOPED": "outer"})
    case(stub, "auth.json beats the environment", ANTHROPIC, ("stored", None),
         auth=key("stored"), env={"ANTHROPIC_API_KEY": "env"})
    case(stub, "models.json apiKey beats the environment", OPENAI, (None, "Bearer from-models"),
         env={"OPENAI_API_KEY": "env"})
    case(stub, "auth.json beats models.json", OPENAI, (None, "Bearer stored"),
         auth={"openai": {"type": "api_key", "key": "stored"}})
    case(stub, "--api-key beats everything", OPENAI + ["--api-key", "flag"], (None, "Bearer flag"),
         auth={"openai": {"type": "api_key", "key": "stored"}})
    case(stub, "ANTHROPIC_AUTH_TOKEN is sent as a bearer token", ANTHROPIC, (None, "Bearer tok"),
         env={"ANTHROPIC_AUTH_TOKEN": "tok", "ANTHROPIC_API_KEY": "env"})
    case(stub, "ANTHROPIC_OAUTH_TOKEN beats ANTHROPIC_API_KEY", ANTHROPIC, ("oat-like", None),
         env={"ANTHROPIC_OAUTH_TOKEN": "oat-like", "ANTHROPIC_API_KEY": "env"})

    # Claude plan tokens are not sent: blood-pi does not implement that sign-in.
    stub.run(ANTHROPIC, models=MODELS, env={"ANTHROPIC_OAUTH_TOKEN": "sk-ant-oat01-x", "ANTHROPIC_API_KEY": "env"})
    assert keys(stub.seen) == ("env", None), keys(stub.seen)
    print("PASS plan OAuth token is skipped")
    stub.close()


if __name__ == "__main__":
    main()
