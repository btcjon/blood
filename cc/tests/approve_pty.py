#!/usr/bin/env python3
"""Plan path: Claude's tool requests reach the user, and y / n / a answer them."""
import json, os, pty, re, select, signal, subprocess, tempfile, time

BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "claude_code_blood")
STUB = r'''#!/usr/bin/env python3
import json, os, sys
def emit(o): sys.stdout.write(json.dumps(o, separators=(",", ":")) + "\n"); sys.stdout.flush()
prompt = json.loads(sys.stdin.readline())["message"]["content"]
emit({"type": "system", "subtype": "init", "session_id": "s1", "model": "m-test"})
for n, tool in enumerate(prompt.split()):
    emit({"type": "stream_event", "event": {"type": "message_stop"}})
    emit({"type": "control_request", "request_id": "r%d" % n, "request": {"subtype": "can_use_tool", "tool_name": tool, "input": {"command": "run-%s-%d" % (tool, n)}}})
    reply = json.loads(sys.stdin.readline())["response"]
    assert reply["request_id"] == "r%d" % n
    with open(os.environ["STUB_LOG"], "a") as f: f.write(tool + " " + reply["response"]["behavior"] + "\n")
emit({"type": "result", "subtype": "success", "session_id": "s1"})
assert sys.stdin.read() == ""
with open(os.environ["STUB_LOG"], "a") as f: f.write("closed\n")
'''

def main():
    with tempfile.TemporaryDirectory() as tmp:
        stub, log = os.path.join(tmp, "stub"), os.path.join(tmp, "log")
        open(stub, "w").write(STUB); os.chmod(stub, 0o755)
        env = {"PATH": os.environ["PATH"], "HOME": tmp, "TERM": "xterm-256color", "CLAUDE_BIN": stub, "STUB_LOG": log, "PWD": tmp}
        pid, fd = pty.fork()
        if pid == 0:
            os.chdir(tmp); os.execve(BIN, [BIN, "--model", "m-test"], env)
        seen = bytearray()
        def pump(seconds, until=None):
            end = time.time() + seconds
            while time.time() < end and not (until and until()):
                if select.select([fd], [], [], 0.1)[0]:
                    try: seen.extend(os.read(fd, 65536))
                    except OSError: return
        def lines():
            return open(log).read().splitlines() if os.path.exists(log) else []
        def answer(key, count):
            pump(1.5); assert len(lines()) == count - 1, ("answered without asking", lines())
            os.write(fd, key); pump(10, lambda: len(lines()) >= count)
            assert len(lines()) >= count, ("no answer", lines(), bytes(seen[-800:]))
        try:
            pump(2)
            os.write(fd, b"Bash Write Bash\r")
            answer(b"y", 1); answer(b"n", 2); answer(b"a", 3)
            pump(10, lambda: "closed" in lines())
            assert lines() == ["Bash allow", "Write deny", "Bash allow", "closed"], lines()
            assert b"run-Bash-0" in seen, "the command was not shown"
            print("PASS y allows, n denies, and stdin closes after the result")
            pump(1); os.write(fd, b"Bash Write\r")
            pump(10, lambda: len(lines()) >= 5)
            assert lines()[4] == "Bash allow", lines()
            pump(1.5); assert len(lines()) == 5, ("'always Bash' also allowed Write", lines())
            os.write(fd, b"\x1b"); pump(10, lambda: len(lines()) >= 6)
            assert lines()[5] == "Write deny", lines()
            print("PASS 'always' covers that tool only, across turns; Esc denies")
        finally:
            try: os.kill(pid, signal.SIGKILL)
            except ProcessLookupError: pass
            os.close(fd); os.waitpid(pid, 0)

if __name__ == "__main__":
    main()
