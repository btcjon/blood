#!/usr/bin/env python3
"""Esc stops a running turn without quitting; a model-less system event keeps the model; an open silent pipe does not hang."""
import os, pty, select, signal, subprocess, tempfile, time

BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "claude_code_blood")
STUB = r'''#!/bin/sh
echo "$@" >> "$STUB_LOG"
case "$*" in *permission-prompt-tool*) read -r said; echo "$said" >> "$STUB_LOG.in";; esac
/bin/pwd -P > "$STUB_LOG.cwd"
printf '{"type":"system","subtype":"init","session_id":"s1","model":"m-test"}\n'
printf '{"type":"system","subtype":"status","session_id":"s1"}\n'
case "$*" in *slow*) sleep 30;; esac
printf '{"type":"stream_event","event":{"type":"content_block_delta","delta":{"type":"text_delta","text":"STUB_REPLY"}}}\n'
printf '{"type":"result","subtype":"success","session_id":"s1"}\n'
'''

def main():
    with tempfile.TemporaryDirectory() as tmp:
        stub = os.path.join(tmp, "stub"); log = os.path.join(tmp, "log")
        open(stub, "w").write(STUB); os.chmod(stub, 0o755)
        env = {"PATH": os.environ["PATH"], "HOME": tmp, "TERM": "xterm-256color", "CLAUDE_BIN": stub, "STUB_LOG": log}
        pid, fd = pty.fork()
        if pid == 0:
            os.chdir(tmp); os.execve(BIN, [BIN, "--model", "m-test"], env)
        def pump(seconds, until=None):
            end = time.time() + seconds
            while time.time() < end and not (until and until()):
                if select.select([fd], [], [], 0.1)[0]:
                    try: os.read(fd, 65536)
                    except OSError: return
        def calls():
            return open(log).read().splitlines() if os.path.exists(log) else []
        try:
            pump(2)
            os.write(fd, b"slow one\r"); pump(20, lambda: len(calls()) == 1); pump(1)
            start = time.time()
            os.write(fd, b"\x1b"); pump(3)
            assert os.waitpid(pid, os.WNOHANG)[0] == 0, "Esc during a turn quit the app"
            os.write(fd, b"next\r"); pump(15, lambda: len(calls()) == 2)
            assert len(calls()) == 2 and time.time() - start < 20, "the turn was not stopped"
            assert "--model m-test" in calls()[1], calls()[1]
            print("PASS Esc stops the turn and keeps the model")
            pump(2)
            os.write(fd, b"\x1b"); pump(1); os.write(fd, b"\x1b"); pump(2)
            assert os.waitpid(pid, os.WNOHANG)[0] == 0, "idle Esc quit"
            os.write(fd, b"draft\x03"); pump(1)
            assert os.waitpid(pid, os.WNOHANG)[0] == 0, "one Ctrl+C quit"
            os.write(fd, b"!echo shell-$((40+2))\r"); pump(3)
            assert len(calls()) == 2, "a ! command was sent to the model"
            os.write(fd, b"two\\\r"); pump(1); assert len(calls()) == 2, "a continued line was sent early"
            os.write(fd, b"lines\r"); pump(15, lambda: len(calls()) == 3)
            assert len(calls()) == 3, calls()
            said = open(log + ".in").read()
            assert "shell-42" in said and "two\nlines" in said, said
            pump(2)
            os.write(fd, b"\x03"); pump(0.5); os.write(fd, b"\x03"); ended = []
            def gone():
                got, status = os.waitpid(pid, os.WNOHANG)
                if got: ended.append(status)
                return bool(got)
            pump(10, gone)
            assert ended == [0], ("second Ctrl+C did not quit cleanly", ended)
            print("PASS Esc never quits; ! runs locally; backslash continues; Ctrl+C twice quits")
        finally:
            try: os.kill(pid, signal.SIGKILL)
            except ProcessLookupError: pass
            os.close(fd)
            try: os.waitpid(pid, 0)
            except ChildProcessError: pass
        p = subprocess.Popen([BIN, "-p", "hi"], cwd=tmp, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        assert p.wait(timeout=20) == 0, p.returncode
        print("PASS silent open pipe does not hang")
        subprocess.run([BIN, "-p", "hi"], cwd=tmp, env=dict(env, PWD="/"), stdin=subprocess.DEVNULL, capture_output=True, timeout=20, check=True)
        got = open(log + ".cwd").read().strip()
        assert got == os.path.realpath(tmp), got
        print("PASS a stale PWD does not move the model to another folder")

if __name__ == "__main__":
    main()
