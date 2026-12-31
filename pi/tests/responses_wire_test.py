#!/usr/bin/env python3
"""OpenAI Responses API: request shape and reasoning replay across a tool call and a resume."""
import json
import os
import tempfile

from wire_stub import BIN, PI, Stub, responses


def reply(path, body, count):
    last = body["input"][-1]
    if last.get("type") != "function_call_output" and last.get("role") == "user" and count % 2 == 1:
        return responses(reasoning=("rs_1", "ENCRYPTED=="), tool=("call_1", "fc_1", "read", {"path": "note.txt"}))
    return responses("DONE")


def shape(seen):
    first, second = seen[0][2], seen[1][2]
    items = [i for i in second["input"] if i.get("type") in ("reasoning", "function_call", "function_call_output")]
    return {
        "path": seen[0][0],
        "keys": [first.get(k) for k in ("stream", "store", "max_output_tokens", "reasoning", "include")],
        "role": first["input"][0]["role"],
        "items": [(i["type"], i.get("id"), i.get("call_id"), i.get("encrypted_content")) for i in items],
    }


def main():
    stub = Stub(reply)
    models = {"providers": {"openai": {"baseUrl": "BASE/v1"}}}
    args = ["--model", "openai/gpt-5.1"]
    kwargs = dict(models=models, env={"OPENAI_API_KEY": "k"}, files={"note.txt": "hello\n"})
    done = stub.run(args, **kwargs)
    assert "DONE" in done.stdout and len(stub.seen) == 2, (done.stdout, len(stub.seen))
    ours = shape(stub.seen)
    assert ours == {
        "path": "/v1/responses",
        "keys": [True, False, 128000, {"effort": "medium", "summary": "auto"}, ["reasoning.encrypted_content"]],
        "role": "developer",
        "items": [("reasoning", "rs_1", None, "ENCRYPTED=="), ("function_call", "fc_1", "call_1", None),
                  ("function_call_output", None, "call_1", None)],
    }, ours
    assert stub.seen[0][2]["prompt_cache_key"] == stub.seen[1][2]["prompt_cache_key"]
    if PI:
        stub.run(args, binary=PI, **kwargs)
        theirs = shape(stub.seen)
        assert ours == theirs, ("differs from pi", ours, theirs)
    print("PASS reasoning item replayed with its function call, same shape as pi")

    # The reasoning item survives a saved session and a resume.
    with tempfile.TemporaryDirectory() as sessions:
        extra = args + ["--session-dir", sessions]
        stub.run(extra, session=True, cwd=sessions, **kwargs)
        stub.run(extra + ["--continue"], session=True, cwd=sessions, **kwargs)
        replayed = [i for i in stub.seen[0][2]["input"] if i.get("type") == "reasoning"]
        assert replayed and replayed[0]["encrypted_content"] == "ENCRYPTED==", stub.seen[0][2]["input"]
    print("PASS reasoning replayed after --continue")
    stub.close()


if __name__ == "__main__":
    main()
