#!/usr/bin/env python3
"""Keys stay out of argv and URLs, request files are private and removed, idle timeout."""
import os
import stat
import subprocess
import tempfile
import time

from wire_stub import Stub, default_reply

SECRET = "sk-test-not-a-real-key-7Q"


def main():
    with tempfile.TemporaryDirectory() as tmpdir:
        watched = {}

        def reply(path, body, count):
            # While the request is in flight: look at process arguments and the body file.
            watched["ps"] = subprocess.run(["ps", "-axww", "-o", "command="], capture_output=True, text=True).stdout
            watched["files"] = {n: stat.S_IMODE(os.stat(os.path.join(tmpdir, n)).st_mode)
                                for n in os.listdir(tmpdir) if n.startswith("blood_pi_req")}
            watched["path"] = path
            return default_reply(path, body, count)

        stub = Stub(reply)
        cases = [("anthropic/claude-haiku-4-5", "ANTHROPIC_API_KEY", "x-api-key"),
                 ("openai/gpt-5.1", "OPENAI_API_KEY", "authorization"),
                 ("google/gemini-2.5-pro", "GEMINI_API_KEY", "x-goog-api-key")]
        models = {"providers": {"anthropic": {"baseUrl": "BASE"}, "openai": {"baseUrl": "BASE/v1"},
                                "google": {"baseUrl": "BASE/v1beta"}}}
        for model, variable, header in cases:
            stub.run(["--model", model], models=models, env={variable: SECRET, "TMPDIR": tmpdir})
            assert SECRET in stub.seen[0][1][header], stub.seen[0][1]
            assert "curl" in watched["ps"], "curl not running"
            assert SECRET not in watched["ps"], [l for l in watched["ps"].splitlines() if SECRET in l]
            assert SECRET not in watched["path"], watched["path"]
            assert list(watched["files"].values()) == [0o600], watched["files"]
            assert not [n for n in os.listdir(tmpdir) if n.startswith("blood_pi_req")], os.listdir(tmpdir)
            print("PASS %s: key only in a header, not in argv or URL; 0600 body file removed" % model)
        stub.close()

    def slow(path, body, count):
        time.sleep(8)
        return default_reply(path, body, count)

    stub = Stub(slow)
    started = time.time()
    done = stub.run(["--model", "openai/gpt-5.1"], models={"providers": {"openai": {"baseUrl": "BASE/v1"}}},
                    env={"OPENAI_API_KEY": "k"}, settings={"httpIdleTimeoutMs": 2000, "retry": {"enabled": False}}, ok=False)
    took = time.time() - started
    assert took < 7.5 and "timed out" in done.stdout + done.stderr, (took, done.stdout, done.stderr)
    print("PASS idle timeout from settings httpIdleTimeoutMs (%.1fs); default is 300s" % took)
    stub.close()


if __name__ == "__main__":
    main()
