#!/usr/bin/env python3
"""Themes by name from themes folders, settings and packages, pi's color forms
(compared with pi on a terminal) and the system theme."""
import json, os, pty, re, select, shutil, signal, subprocess, time
from stublib import BIN, PI, Env, Stub, have_pi, write

PI_DARK = os.path.expanduser("~/.local/lib/node_modules/@earendil-works/pi-coding-agent/dist/modes/interactive/theme/dark.json")
PI_COLORS = os.path.expanduser("~/.local/lib/node_modules/@earendil-works/pi-coding-agent/node_modules/@earendil-works/pi-tui/dist/colors.js")
ROLES = {"accent": "okhsl(295 50% 67%)", "muted": "soft", "userMessageText": "oklch(70% 0.15 200)", "text": "#abc",
         "toolTitle": "okhsl(52 67% 67%)", "border": "oklch(0.6 0.4 30)"}


def theme(name, colors=ROLES):
    return json.dumps({"name": name, "vars": {"soft": "softer", "softer": "okhsl(229 6% 47%)"}, "colors": colors})


def full_theme(name):
    base = json.load(open(PI_DARK))
    base["name"] = name
    base["vars"].update({"soft": "softer", "softer": "okhsl(229 6% 47%)"})
    base["colors"].update(ROLES)
    return json.dumps(base)


def screen(argv, env, cwd, keys=b"", wait=2.5):
    """What a program writes to a terminal in `wait` seconds after it goes quiet."""
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(cwd)
        os.execve(argv[0], argv, env)
    seen = bytearray()

    def pump(seconds):
        end = time.time() + seconds
        while time.time() < end:
            if select.select([fd], [], [], 0.1)[0]:
                try:
                    seen.extend(os.read(fd, 65536))
                except OSError:
                    return

    try:
        pump(wait)
        os.write(fd, keys)
        pump(wait)
    finally:
        os.kill(pid, signal.SIGKILL)
        os.close(fd)
        os.waitpid(pid, 0)
    return bytes(seen).decode(errors="replace")


def main():
    stub = Stub()
    env = Env(stub)

    def say(command, *flags):
        return env.run("--no-session", *flags, "-p", command).stdout.strip()

    assert say("/theme").startswith("Current theme: ThemeKind.System"), say("/theme")
    print("PASS the system theme is the default")

    write(env.agent + "/themes/mine.json", theme("mine"))
    write(env.work + "/.pi/themes/project.json", theme("proj"))
    write(env.tmp + "/extra/listed.json", theme("listed"))
    write(env.tmp + "/extra/off.json", theme("switched-off"))
    write(env.tmp + "/pkg/package.json", json.dumps({"name": "p", "pi": {"themes": ["./colors"]}}))
    write(env.tmp + "/pkg/colors/packed.json", theme("packed"))
    write(env.tmp + "/loose.json", theme("loose"))
    write(env.agent + "/settings.json", json.dumps({"themes": [env.tmp + "/extra", "!off.json"], "packages": [env.tmp + "/pkg"]}))
    listed = say("/theme", "--approve")
    for name in ("system", "dark", "light", "mine", "proj", "listed", "packed"):
        assert re.search(r"\b%s\b" % name, listed), (name, listed)
    assert "switched-off" not in listed, listed
    assert "proj" not in say("/theme", "--no-approve")
    assert "loose" in say("/theme", "--theme", env.tmp + "/loose.json")
    assert "mine" not in say("/theme", "--no-themes")
    print("PASS themes are found in user, project, settings and package folders, project ones only when trusted")

    for name in ("mine", "listed", "packed", "loose"):
        extra = ["--theme", env.tmp + "/loose.json"] if name == "loose" else []
        assert say("/theme " + name, *extra) == "Switched theme to %s." % name, say("/theme " + name, *extra)
    assert say("/theme", "--use-theme", "mine").startswith("Current theme: mine")
    assert say("/theme", "--use-theme", "light/packed").startswith("Current theme: packed")
    assert "Unknown theme 'nope'" in say("/theme nope")
    write(env.agent + "/themes/bad.json", theme("bad", {"accent": "nothing"}))
    assert "invalid color" in say("/theme bad")
    os.remove(env.agent + "/themes/bad.json")
    print("PASS themes are chosen by name, --use-theme and light/dark pairs")

    write(env.agent + "/themes/both.json", full_theme("both") if os.path.exists(PI_DARK) else theme("both"))
    write(env.agent + "/settings.json", json.dumps({"theme": "both"}))
    terminal = dict(env.env, TERM="xterm-256color", COLORTERM="truecolor", OPENAI_API_KEY="k")
    mine = screen([BIN, "--no-session", "--provider", "openai", "--model", "gpt-4o", "--base-url", stub.base + "/v1"],
                  terminal, env.work, b"hello\r")
    codes = lambda out: set(re.findall(r"38;2;\d+;\d+;\d+", out))
    assert len(codes(mine)) >= 3, codes(mine)
    plain = screen([BIN, "--no-session", "--use-theme", "system", "--provider", "openai", "--model", "gpt-4o",
                    "--base-url", stub.base + "/v1"], terminal, env.work, b"hello\r")
    assert not codes(plain) and "38;5;5m" in plain, (codes(plain), plain[-500:])
    print("PASS a theme colors the terminal, and the system theme uses the terminal's own colors")

    if have_pi() and shutil.which("node"):
        theirs = screen([PI, "--no-session", "--provider", "stub", "--model", "stub-1"], dict(terminal, PI_OFFLINE="1"),
                        env.work, b"hello\r", wait=5)
        shared = codes(mine) & codes(theirs)
        assert len(shared) >= 3, (sorted(codes(mine)), sorted(codes(theirs)))
        # Every color form converts to what pi's own color code computes.
        values = ["#abc", "okhsl(229 6% 47%)"] + [v for v in ROLES.values() if v != "soft"]
        script = ("import(process.argv[1]).then(c=>console.log(JSON.stringify(JSON.parse(process.argv[2])"
                  ".map(v=>c.colorToRgb(c.parseColor(v))))))")
        out = subprocess.run(["node", "-e", script, PI_COLORS, json.dumps(values)], capture_output=True, text=True,
                             check=True).stdout
        expected = {"38;2;%d;%d;%d" % (c["r"], c["g"], c["b"]) for c in json.loads(out)}
        assert codes(mine) <= expected, (codes(mine) - expected, expected)
        print("PASS the same theme gives the color codes pi computes and shows")
    else:
        print("SKIP side by side: pi is not installed")
    shutil.rmtree(env.tmp)


if __name__ == "__main__":
    main()
