#!/usr/bin/env python3
"""pi's compaction entry, file lists, split turns, per-model window and overrides."""
import json
import os
import re
import subprocess
import tempfile

from wire_stub import BIN, PI, Stub, completions

WINDOW = 50000
MODELS = {"providers": {"mine": {"baseUrl": "BASE/v1", "api": "openai-completions", "apiKey": "k",
                                 "models": [{"id": "m1", "contextWindow": WINDOW}]}}}


def reply(path, body, count):
    last = body["messages"][-1]
    text = json.dumps(body["messages"])
    if "context summarization assistant" in text:
        return completions("SUMMARY_%d" % count)
    if last["role"] == "user" and "READ_NOW" in json.dumps(last["content"]):
        return completions(tool=("call_1", "read", {"path": "note.txt"}))
    if last["role"] == "tool" and count == 2:
        return completions(tool=("call_2", "write", {"path": "out.txt", "content": "x"}))
    return completions("REPLY_%d" % count, usage={"prompt_tokens": 30000, "completion_tokens": 100})


def scenario(stub, binary, settings_after, resume_with=None):
    """Turn 1 reads and writes files; turn 2 runs over the threshold."""
    with tempfile.TemporaryDirectory() as tmp:
        agent = os.path.join(tmp, "agent")
        os.makedirs(agent)
        with open(os.path.join(tmp, "note.txt"), "w") as f:
            f.write("hello\n")
        with open(os.path.join(agent, "models.json"), "w") as f:
            f.write(json.dumps(MODELS).replace("BASE", stub.base))
        env = {"PATH": os.environ["PATH"], "HOME": tmp, "PI_CODING_AGENT_DIR": agent}

        def run(prompt, settings, *extra):
            with open(os.path.join(agent, "settings.json"), "w") as f:
                json.dump(settings, f)
            stub.seen.clear()
            done = subprocess.run([binary, "--model", "mine/m1", *(["--approval", "allow"] if binary == BIN else []), *extra, "-p", prompt], cwd=tmp, env=env,
                                  capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
            assert done.returncode == 0, (done.returncode, done.stdout, done.stderr)
            return [body for _, _, body in stub.seen]

        def entries():
            found = []
            for root, _, names in os.walk(os.path.join(agent, "sessions")):
                for name in names:
                    with open(os.path.join(root, name)) as f:
                        found += [json.loads(line) for line in f if line.strip()]
            return found

        first = run("READ_NOW", {})
        assert len(first) == 3, len(first)
        second = run("SECOND", settings_after, "-c")
        compaction = [e for e in entries() if e["type"] == "compaction"]
        if resume_with:
            binary = resume_with
        third = run("THIRD", {}, "-c")
        return second, compaction, entries(), third


def summary_prompts(requests):
    out = []
    for body in requests:
        if "context summarization assistant" in json.dumps(body["messages"][0]):
            content = body["messages"][-1]["content"]
            out.append(content if isinstance(content, str) else "".join(p["text"] for p in content))
    return out


def main():
    stub = Stub(reply)
    # Per-model override: only mine/m1 compacts, keeping very little.
    settings = {"compaction": {"modelOverrides": {"mine/m1": {"reserveTokens": WINDOW - 20000, "keepRecentTokens": 1}}}}
    second, compaction, all_entries, third = scenario(stub, BIN, settings)
    prompts = summary_prompts(second)
    # Once before the new prompt and once after its reply, as pi does.
    assert len(compaction) == 2, compaction
    entry = compaction[0]
    by_id = {e.get("id"): e for e in all_entries}
    assert "**Turn Context (split turn):**\n\nSUMMARY_" in entry["summary"], entry
    assert entry["details"] == {"readFiles": ["note.txt"], "modifiedFiles": ["out.txt"]}, entry
    assert "<read-files>\nnote.txt\n</read-files>\n\n<modified-files>\nout.txt\n</modified-files>" in entry["summary"]
    assert entry["tokensBefore"] >= 30100 and entry["firstKeptEntryId"] in by_id and entry["parentId"] in by_id, entry
    print("PASS compaction entry: summary, firstKeptEntryId, tokensBefore, file lists")
    joined = "\n".join(prompts)
    assert '[Assistant tool calls]: read(path="note.txt")' in joined and "[Tool result]: " in joined and "hello" in joined, joined
    assert "## Goal" in prompts[0] or "## Original Request" in prompts[0]
    print("PASS summary request uses pi's prompt and conversation form")
    sent = json.dumps(third[0]["messages"])
    assert "compacted into the following summary" in sent and "SUMMARY_" in sent and "READ_NOW" not in sent, sent[:600]
    print("PASS resumed context is summary plus kept messages")

    if PI:
        pi_second, pi_compaction, _, _ = scenario(stub, PI, settings)
        assert len(pi_compaction) == len(compaction), (compaction, pi_compaction)
        if pi_compaction:
            theirs = summary_prompts(pi_second)
            assert sorted(pi_compaction[0]) == sorted(entry) or set(entry) <= set(pi_compaction[0]), (sorted(entry), sorted(pi_compaction[0]))
            assert pi_compaction[0]["details"] == entry["details"], pi_compaction[0]
            # Tool output text comes from each program's own tools.
            def normal(texts):
                return [re.sub(r"\[Tool result\]: .*?(?=\n\n\[|\n</conversation>|\n\n# Instructions)", "[Tool result]: X", t, flags=re.S) for t in texts]
            assert normal(theirs) == normal(prompts), ("summary prompts differ", prompts, theirs)
            print("PASS entry keys, file lists and summary prompts match pi")
        else:
            print("NOTE pi did not compact in this scenario; not compared")
        _, _, _, resumed = scenario(stub, PI, settings, resume_with=BIN)
        sent = json.dumps(resumed[0]["messages"])
        assert "compacted into the following summary" in sent and "Turn Context (split turn)" in sent and "READ_NOW" not in sent, sent[:900]
        assert "THIRD" in sent, sent[:900]
        print("PASS a session compacted by pi resumes in blood-pi")
    stub.close()


if __name__ == "__main__":
    main()
