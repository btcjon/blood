#!/usr/bin/env python3
"""PTY test for the model, thinking and editor keys plus /hotkeys, /copy and /trust."""
import json, os, pty, re, select, signal, tempfile, time

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blood-pi")
ANSI = re.compile(rb"\x1b\[[0-9;?]*[a-zA-Z]")


def main():
    with tempfile.TemporaryDirectory() as tmp:
        agent = os.path.join(tmp, "agent")
        os.makedirs(agent)
        tools = os.path.join(tmp, "tools")
        os.makedirs(tools)
        for name, body in (("pbcopy", 'cat > "$HOME/clip"'), ("fake-editor", 'printf "/hotkeys\\n" > "$1"')):
            with open(os.path.join(tools, name), "w") as f:
                f.write("#!/bin/sh\n" + body + "\n")
            os.chmod(os.path.join(tools, name), 0o755)
        with open(os.path.join(agent, "keybindings.json"), "w") as f:
            json.dump({"app.model.cycleForward": "ctrl+y"}, f)
        env = {"PATH": tools + ":" + os.environ["PATH"], "HOME": tmp, "TERM": "xterm-256color", "EDITOR": "fake-editor",
               "PI_CODING_AGENT_DIR": agent, "ANTHROPIC_API_KEY": "x"}
        pid, fd = pty.fork()
        if pid == 0:
            os.chdir(tmp)
            os.execve(BIN, [BIN, "--no-session", "--provider", "anthropic", "--model", "claude-sonnet-4-5"], env)

        def send(data, expect=None, limit=15):
            out = b""
            os.write(fd, data)
            end = time.time() + limit
            while time.time() < end:
                if select.select([fd], [], [], 0.2)[0]:
                    out += os.read(fd, 65536)
                elif expect is None and out:
                    break
                if expect and expect.encode() in ANSI.sub(b"", out):
                    return out
            assert expect is None, (data, expect, ANSI.sub(b"", out)[-700:])
            return out

        try:
            send(b"", None, 2)
            send(b"\x19", "Switched model to anthropic/claude-fable-5")
            print("PASS remapped key cycles the model")
            send(b"\x1b[Z", "reasoning ")
            print("PASS shift+tab cycles thinking")
            send(b"\x07", "/hotkeys")
            send(b"\r", "next thinking level")
            print("PASS external editor fills the prompt and /hotkeys lists keys")
            send(b"/copy\r", "No reply to copy yet")
            send(b"/trust no\r", "ignored")
            assert list(json.load(open(os.path.join(agent, "trust.json"))).values()) == [False]
            print("PASS /copy and /trust")
        finally:
            os.kill(pid, signal.SIGKILL)
            os.close(fd)
            os.waitpid(pid, 0)
    print("KEYS_PTY_ALL_OK")


if __name__ == "__main__":
    main()
