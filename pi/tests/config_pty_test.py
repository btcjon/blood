#!/usr/bin/env python3
"""`blood-pi config` toggles skills and prompts the way pi records them."""
import json, os, pty, re, select, signal, subprocess, tempfile, time

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blood-pi")
ANSI = re.compile(rb"\x1b\[[0-9;?]*[a-zA-Z]")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        agent = os.path.join(tmp, "agent")
        write(agent + "/skills/alpha/SKILL.md", "---\nname: alpha\ndescription: a\n---\nbody\n")
        write(agent + "/prompts/greet.md", "say hello\n")
        write(agent + "/settings.json", json.dumps({"theme": "dark", "custom": {"n": [1.50, True, None]}, "skills": ["!zzz*"]}))
        env = {"PATH": os.environ["PATH"], "HOME": tmp, "TERM": "xterm-256color", "PI_CODING_AGENT_DIR": agent}
        pid, fd = pty.fork()
        if pid == 0:
            os.chdir(tmp)
            os.execve(BIN, [BIN, "config"], env)
        seen = bytearray()

        def pump(text):
            end = time.time() + 20
            while time.time() < end:
                if text in ANSI.sub(b"", bytes(seen)).decode(errors="replace"):
                    seen.clear()
                    return
                if select.select([fd], [], [], 0.1)[0]:
                    seen.extend(os.read(fd, 65536))
            raise AssertionError((text, bytes(seen)[-700:]))

        def saved():
            with open(agent + "/settings.json") as f:
                return json.load(f)

        try:
            pump("[x] skills/alpha/SKILL.md")
            os.write(fd, b" ")
            pump("[ ] skills/alpha/SKILL.md")
            data = saved()
            assert data["skills"] == ["!zzz*", "-skills/alpha/SKILL.md"], data
            assert data["theme"] == "dark" and data["custom"] == {"n": [1.5, True, None]}, data
            print("PASS a toggle is saved and other settings are kept")
            os.write(fd, b"\x1b[B")
            time.sleep(0.3)
            os.write(fd, b" ")
            pump("[ ] prompts/greet.md")
            assert saved()["prompts"] == ["-prompts/greet.md"], saved()
            os.write(fd, b" ")
            pump("[x] prompts/greet.md")
            assert saved()["prompts"] == ["+prompts/greet.md"], saved()
            os.write(fd, b" ")
            pump("[ ] prompts/greet.md")
            os.write(fd, b"q")
            deadline = time.time() + 10
            while os.waitpid(pid, os.WNOHANG) == (0, 0):
                assert time.time() < deadline, "config did not quit"
                if select.select([fd], [], [], 0.1)[0]:
                    try:
                        os.read(fd, 65536)
                    except OSError:
                        pass
            print("PASS space toggles back and q quits")
        finally:
            try:
                os.kill(pid, signal.SIGKILL)
                os.close(fd)
                os.waitpid(pid, 0)
            except (ProcessLookupError, ChildProcessError, OSError):
                pass
        for cmd in ("/skills", "/prompts"):
            r = subprocess.run([BIN, "--mode", "rpc", "--no-session"], cwd=tmp, env=env, capture_output=True, text=True, timeout=30,
                               input=json.dumps({"type": "get_commands", "id": "1"}) + "\n")
            assert "alpha" not in r.stdout and "greet" not in r.stdout, r.stdout[-600:]
        write(agent + "/settings.json", "{}")
        r = subprocess.run([BIN, "--mode", "rpc", "--no-session"], cwd=tmp, env=env, capture_output=True, text=True, timeout=30,
                           input=json.dumps({"type": "get_commands", "id": "1"}) + "\n")
        assert "alpha" in r.stdout and "greet" in r.stdout, r.stdout[-600:]
        print("PASS disabled resources are not loaded")
    print("CONFIG_PTY_ALL_OK")


if __name__ == "__main__":
    main()
