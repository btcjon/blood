#!/usr/bin/env python3
"""System prompt, context files, project trust, offline and approvals, matched against pi 1.12.0."""
import json, os, pty, select, time
import parity_stub as P


def main():
    stub = P.Stub()
    box = P.Box(stub)
    agent_ctx = box.write("home/.pi/agent/AGENTS.md", "ctx-agent\n")
    parent_ctx = box.write("AGENTS.md", "ctx-parent\n")
    box.write("proj/CLAUDE.md", "ctx-proj\n")

    assert box.run("--no-session", "-p", "hi").returncode == 0
    s = stub.system()
    assert s.startswith("You are a coding assistant running inside pi, a coding agent harness."), s[:200]
    for part in ("<tools>\n- read: Read file contents\n- bash: Execute bash commands (ls, grep, find, etc.)\n- edit: ",
                 "- write: Create or overwrite files\n\nAdditional tools may be available.\n</tools>",
                 "<rules>\n- Use bash for file operations like ls, rg, find\n- Use read to examine files instead of cat or sed.",
                 "- Be concise in your responses\n- Show file paths clearly when working with files\n</rules>",
                 "<model>\nYou are powered by the model gpt-5 (provider: openai).\n</model>",
                 "<date>\n20", "<cwd>\n%s\n</cwd>" % box.proj,
                 '<project_instructions path="%s">\nctx-agent\n\n</project_instructions>' % agent_ctx,
                 '<project_instructions path="%s">' % parent_ctx):
        assert part in s, (part, s)
    assert s.index("ctx-agent") < s.index("ctx-parent") < s.index("ctx-proj")
    assert box.run("--no-session", "-nc", "-p", "hi").returncode == 0
    assert "project_context" not in stub.system()
    print("PASS pi system prompt and context files")

    box.write("home/.pi/agent/SYSTEM.md", "GLOBAL-SYSTEM")
    box.write("home/.pi/agent/APPEND_SYSTEM.md", "GLOBAL-APPEND")
    assert box.run("--no-session", "-p", "hi").returncode == 0
    s = stub.system()
    assert s.startswith("GLOBAL-SYSTEM\n\n<addendum>\nGLOBAL-APPEND\n</addendum>"), s
    assert "<tools>" not in s and "ctx-proj" in s and "<cwd>" in s
    box.write("proj/custom.txt", "FROM-FILE")
    r = box.run("--no-session", "--system-prompt", "custom.txt", "--append-system-prompt", "lit",
                "--append-system-prompt", "custom.txt", "-p", "hi")
    assert r.returncode == 0, r
    s = stub.system()
    assert s.startswith("FROM-FILE\n\n<addendum>\nlit\n\nFROM-FILE\n</addendum>"), s
    print("PASS SYSTEM.md, APPEND_SYSTEM.md and prompt files")

    box.write("proj/.pi/SYSTEM.md", "PROJECT-SYSTEM")
    box.write("proj/.pi/settings.json", '{"defaultProvider": "openai", "defaultModel": "gpt-4.1"}')
    base = ["--provider", "openai", "--base-url", stub.url, "--no-session"]

    def seen(*args):
        r = box.run(*(base + list(args) + ["-p", "hi"]), base=False)
        assert r.returncode == 0, r
        return stub.system().split("\n")[0], stub.bodies[-1]["model"]

    assert seen() == ("GLOBAL-SYSTEM", "gpt-6.2-sol"), seen()
    assert seen("-a") == ("PROJECT-SYSTEM", "gpt-4.1"), seen("-a")
    box.write("home/.pi/agent/settings.json", '{"defaultProjectTrust": "always"}')
    assert seen() == ("PROJECT-SYSTEM", "gpt-4.1")
    assert seen("-na") == ("GLOBAL-SYSTEM", "gpt-6.2-sol")
    box.write("home/.pi/agent/trust.json", json.dumps({box.root: False}))
    assert seen() == ("GLOBAL-SYSTEM", "gpt-6.2-sol")
    box.write("home/.pi/agent/trust.json", json.dumps({box.proj: True}))
    box.write("home/.pi/agent/settings.json", '{"defaultProjectTrust": "never"}')
    assert seen() == ("PROJECT-SYSTEM", "gpt-4.1")
    print("PASS project trust gates .pi settings and SYSTEM.md")

    os.remove(os.path.join(box.agent, "trust.json"))
    os.remove(os.path.join(box.agent, "settings.json"))
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(box.proj)
        os.execve(P.BIN, [P.BIN] + box.args + ["--no-session"], box.env)
    out, end = b"", time.time() + 20
    answered = False
    while time.time() < end and b"Ready." not in out:
        if select.select([fd], [], [], 0.1)[0]:
            out += os.read(fd, 4096)
        if not answered and b"Choice [1-5" in out:
            os.write(fd, b"1\r")
            answered = True
    os.write(fd, b"/quit\r")
    time.sleep(1)
    os.close(fd)
    os.waitpid(pid, 0)
    assert answered, out[-500:]
    assert json.load(open(os.path.join(box.agent, "trust.json"))) == {box.proj: True}
    print("PASS a terminal asks once and remembers")

    for extra, env in ((["--offline"], {}), ([], {"PI_OFFLINE": "1"})):
        stub.bodies.clear()
        r = box.run("--no-session", *extra, "-p", "online", env=env)
        assert r.returncode == 0 and len(stub.bodies) == 1 and "reply to online" in r.stdout, r
    print("PASS offline still calls the model")

    made = os.path.join(box.proj, "made.txt")
    assert box.run("--no-session", "-p", "TOOL").returncode == 0
    assert os.path.exists(made)
    os.remove(made)
    assert box.run("--no-session", "--approval", "deny", "-p", "TOOL").returncode == 0
    assert not os.path.exists(made)
    print("PASS tools run without approval unless --approval restricts")


main()
