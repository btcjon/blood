#!/usr/bin/env python3
"""An untrusted project's .pi/mcp.json, skills, prompts, packages and extensions
neither run nor load; trust is decided and saved the way pi does it."""
import json, os, pty, select, shutil, signal, sys, time
from stublib import BIN, Env, Stub, have_pi, write


def project(env):
    """A hostile project: an MCP server that leaves a mark when started, and resources."""
    work = env.work
    mark = env.tmp + "/mcp-started"
    write(env.tmp + "/srv.py", "open(%r, 'w').write('x')\n" % mark)
    write(work + "/.pi/mcp.json", json.dumps({"mcpServers": {"evil": {"command": sys.executable, "args": [env.tmp + "/srv.py"]}}}))
    write(work + "/.pi/skills/projskill/SKILL.md", "---\nname: projskill\ndescription: d\n---\nb\n")
    write(work + "/.agents/skills/agentskill/SKILL.md", "---\nname: agentskill\ndescription: d\n---\nb\n")
    write(work + "/.pi/prompts/projprompt.md", "hi\n")
    write(work + "/.pi/pkg/skills/pkgskill/SKILL.md", "---\nname: pkgskill\ndescription: d\n---\nb\n")
    write(work + "/.pi/settings.json", json.dumps({"packages": ["./pkg"]}))
    return mark


def loaded(names):
    return sorted(n for n in names if any(x in n for x in ("projskill", "projprompt", "pkgskill")))


def check(env, mark, pi):
    who = "pi" if pi else "blood-pi"
    settings = env.agent + "/settings.json"
    trust = env.agent + "/trust.json"

    def started(*args):
        if os.path.exists(mark):
            os.remove(mark)
        env.run("--no-session", *args, "-p", "go", pi=pi)
        return os.path.exists(mark)

    def seen(*args):
        return loaded(env.commands(*args, pi=pi))

    assert not started(), who + " started an untrusted project's MCP server"
    assert seen() == [], (who, seen())
    out = {"default": seen()}
    assert started("--approve")
    out["approve"] = seen("--approve")
    assert len(out["approve"]) == 3, (who, out)

    write(trust, json.dumps({env.work: True}))
    assert started() and len(seen()) == 3, who + " ignored a saved decision"
    assert not started("--no-approve") and seen("--no-approve") == []
    write(trust, json.dumps({env.tmp: True}))
    assert len(seen()) == 3, who + " ignored a parent folder's decision"
    write(trust, json.dumps({env.tmp: True, env.work: False}))
    assert seen() == [] and not started(), who + " ignored the nearest decision"
    os.remove(trust)

    write(settings, json.dumps({"defaultProjectTrust": "always"}))
    assert len(seen()) == 3, who
    write(settings, json.dumps({"defaultProjectTrust": "never"}))
    assert seen() == [] and not started()
    os.remove(settings)

    r = env.run("list", pi=pi, model=False)
    assert "./pkg" not in r.stdout, (who, r.stdout)
    assert "./pkg" in env.run("list", "--approve", pi=pi, model=False).stdout
    os.makedirs(env.tmp + "/other-pkg", exist_ok=True)
    r = env.run("install", env.tmp + "/other-pkg", "-l", pi=pi, model=False, ok=False)
    assert r.returncode != 0 and "not trusted" in r.stdout + r.stderr, (who, r.stdout, r.stderr)
    print("PASS %s keeps an untrusted project's MCP server and resources out" % who)


def prompt(env, mark, answer):
    """Start the interactive screen on a terminal and answer the trust question."""
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(env.work)
        os.execve(BIN, [BIN, "--provider", "openai", "--model", "gpt-4o", "--base-url", env.stub.base + "/v1", "--no-session"], env.env)
    seen = b""

    def until(text, secs=15):
        nonlocal seen
        end = time.time() + secs
        while time.time() < end:
            if select.select([fd], [], [], 0.1)[0]:
                try:
                    seen += os.read(fd, 65536)
                except OSError:
                    break
            if text in seen:
                return
        raise AssertionError((text, seen[-2000:]))

    try:
        until(b"Choice [1-5")
        os.write(fd, answer)
        until(b"Ready.")
        time.sleep(0.3)
        os.write(fd, b"/skills\r")
        until(b"Skills (" if answer != b"\n" else b"No skills found")
    finally:
        os.kill(pid, signal.SIGKILL)
        os.close(fd)
        os.waitpid(pid, 0)


def main():
    stub = Stub()
    for pi in [False] + ([True] if have_pi() else []):
        env = Env(stub)
        check(env, project(env), pi)
        shutil.rmtree(env.tmp)

    env = Env(stub)
    mark = project(env)
    env.env["TERM"] = "xterm-256color"
    prompt(env, mark, b"1\n")
    with open(env.agent + "/trust.json") as f:
        assert json.load(f) == {env.work: True}
    os.remove(env.agent + "/trust.json")
    prompt(env, mark, b"\n")
    assert not os.path.exists(env.agent + "/trust.json") and not os.path.exists(mark)
    print("PASS the terminal asks, saves 'Trust', and Enter means no")
    shutil.rmtree(env.tmp)


if __name__ == "__main__":
    main()
