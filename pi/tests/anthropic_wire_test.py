#!/usr/bin/env python3
"""Anthropic: signed thinking survives tool calls, adaptive thinking, model max output."""
from wire_stub import Stub, anthropic, pi_request


def reply(path, body, count):
    if count % 2 == 1:
        return anthropic(thinking=("let me look", "SIG=="), tool=("toolu_1", "read", {"path": "note.txt"}))
    return anthropic("DONE")


def shape(seen):
    first, second = seen[0][2], seen[1][2]
    assistant = [m for m in second["messages"] if m["role"] == "assistant"][0]["content"]
    # pi adds empty "system" entries (a beta for changing effort mid-conversation); skip them.
    result = [m for m in second["messages"] if m["role"] == "user"][-1]["content"][0]
    # For claude-opus-5-5 pi uses Anthropic's beta for changing effort mid-conversation:
    # the effective effort sits in trailing "system" entries. blood-pi sends the stable form.
    thinking = dict(first.get("thinking") or {})
    thinking.pop("block_binding", None)
    turns = [m for m in first["messages"] if m["role"] == "system" and m.get("output_config")]
    return {
        "max_tokens": first["max_tokens"],
        "thinking": thinking,
        "output_config": turns[-1]["output_config"] if turns else first.get("output_config"),
        "blocks": [(b["type"], b.get("thinking"), b.get("signature"), b.get("id")) for b in assistant],
        "result": (result["type"], result["tool_use_id"], result.get("cache_control")),
    }


def main():
    stub = Stub(reply)
    models = {"providers": {"anthropic": {"baseUrl": "BASE"}}}
    env = {"ANTHROPIC_API_KEY": "k"}
    for model in ("claude-opus-5-5", "claude-haiku-4-5", "claude-sonnet-4-5"):
        args = ["--model", "anthropic/" + model]
        kwargs = dict(models=models, env=env, files={"note.txt": "hello\n"})
        done = stub.run(args, session=True, **kwargs)
        assert "DONE" in done.stdout and len(stub.seen) == 2, (done.stdout, len(stub.seen))
        ours = shape(stub.seen)
        assert ours["blocks"] == [("thinking", "let me look", "SIG==", None), ("tool_use", None, None, "toolu_1")], ours
        assert ours["result"] == ("tool_result", "toolu_1", {"type": "ephemeral"}), ours
        saved = [e["message"] for s in done.sessions for e in s
                 if e.get("type") == "message" and e["message"]["role"] == "assistant"][0]
        assert saved["content"][0] == {"type": "thinking", "thinking": "let me look", "thinkingSignature": "SIG=="}, saved["content"]
        theirs = pi_request(stub, args, **kwargs)
        if theirs is not None:
            theirs = shape(theirs)
            assert ours == theirs, (model, "differs from pi", ours, theirs)
        print("PASS %s: %s, max_tokens=%d, signature replayed with the tool call" % (model, ours["thinking"]["type"], ours["max_tokens"]))
    stub.close()


if __name__ == "__main__":
    main()
