#!/usr/bin/env python3
"""The built-in tools and the tool-selection flags, run through blood-pi and,
when it is installed, real pi with the same files and the same stub model."""
import base64, json, os, re, shutil, struct, zlib
from stublib import Env, Stub, calls_then_done, have_pi, text_of, write


def png(w, h):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = b"".join(b"\0" + b"\x80" * (w * 3) for _ in range(h))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def fixtures(work):
    write(work + "/a.txt", "alpha\nbeta\ngamma\n")
    write(work + "/many.txt", "".join("line %d\n" % i for i in range(3000)))
    write(work + "/wide.txt", "".join("%04d %s\n" % (i, "x" * 95) for i in range(900)))
    write(work + "/one.txt", "y" * 60000 + "\nnext\n")
    write(work + "/crlf.txt", "one\r\ntwo\r\nsay \u201chi\u201d  \r\nkeep  \r\n")
    write(work + "/e.txt", "red green blue\nred\n")
    write(work + "/src/deep/x.ts", "const Needle = 1\n" + "z" * 600 + " needle\n")
    write(work + "/src/y.ts", "before\nneedle here\nafter\n")
    write(work + "/.hidden", "needle\n")
    write(work + "/.gitignore", "ignored.log\n")
    write(work + "/ignored.log", "needle\n")
    os.makedirs(work + "/.git", exist_ok=True)
    write(work + "/.git/HEAD", "ref: refs/heads/main\n")
    os.makedirs(work + "/Zdir", exist_ok=True)
    with open(work + "/small.png", "wb") as f:
        f.write(png(4, 3))
    with open(work + "/big.png", "wb") as f:
        f.write(png(2600, 10))


CALLS = [
    ("read", {"path": "a.txt"}),
    ("read", {"path": "a.txt", "offset": 2, "limit": 1}),
    ("read", {"path": "a.txt", "offset": 9}),
    ("read", {"path": "many.txt"}),
    ("read", {"path": "wide.txt"}),
    ("read", {"path": "one.txt"}),
    ("read", {"path": "./a.txt"}),
    ("write", {"path": "new/w.txt", "content": "hi\n"}),
    ("edit", {"path": "crlf.txt", "edits": [{"oldText": "two", "newText": "2"}, {"oldText": 'say "hi"', "newText": "bye"}]}),
    ("edit", {"path": "e.txt", "edits": [{"oldText": "purple", "newText": "x"}]}),
    ("edit", {"path": "e.txt", "edits": [{"oldText": "red", "newText": "x"}]}),
    ("edit", {"path": "e.txt", "edits": [{"oldText": "red green", "newText": "x"}, {"oldText": "green blue", "newText": "y"}]}),
    ("edit", {"path": "e.txt", "edits": [{"oldText": "blue", "newText": "blue"}]}),
    ("edit", {"path": "e.txt", "edits": []}),
    ("edit", {"path": "e.txt", "oldText": "blue", "newText": "teal"}),
    ("bash", {"command": "echo out; sleep 0.2; echo err >&2; sleep 0.2; echo out2"}),
    ("bash", {"command": "true"}),
    ("bash", {"command": "echo no; exit 3"}),
    ("bash", {"command": "echo start; sleep 5", "timeout": 0.5}),
    ("bash", {"command": "seq 1 5000"}),
    ("bash", {"command": "python3 -c \"print('q'*70000)\""}),
    ("bash", {"command": "echo $PI_CODING_AGENT $AI_AGENT ${PI_SESSION_ID:+id} [$PI_SESSION_FILE] $PI_REASONING_LEVEL ${PI_MODEL:+model}"}),
    ("grep", {"pattern": "needle"}),
    ("grep", {"pattern": "NEEDLE", "ignoreCase": True, "glob": "*.ts"}),
    ("grep", {"pattern": "needle", "path": "src/y.ts", "context": 1}),
    ("grep", {"pattern": "needle", "limit": 1, "path": "src"}),
    ("grep", {"pattern": "nothing-here"}),
    ("grep", {"pattern": "a.b", "literal": True}),
    ("find", {"pattern": "*.ts"}),
    ("find", {"pattern": "src/**/*.ts"}),
    ("find", {"pattern": "*.log"}),
    ("find", {"pattern": "deep", "path": "src"}),
    ("find", {"pattern": "*.nothing"}),
    ("ls", {}),
    ("ls", {"limit": 2}),
    ("ls", {"path": "a.txt"}),
    ("ls", {"path": "nope"}),
]

# Line order from a parallel directory walk is not fixed.
UNORDERED = {"grep", "find"}


def tool_results(stub, env, pi):
    """Run every call one at a time and return the text the model got for each."""
    stub.bodies.clear()
    stub.turn = calls_then_done(*[[c] for c in CALLS])
    extra = [] if pi else ["--approval", "allow", "--max-turns", "100"]
    env.run("--no-session", "--tools", "read,write,edit,bash,grep,find,ls", *extra, "-p", "go", pi=pi)
    out = []
    for text in stub.results():
        text = text.replace(env.tmp, "$TMP")
        out.append(re.sub(r"Full output: [^\]]*", "Full output: $FILE", text))
    assert len(out) == len(CALLS), (len(out), out[-3:])
    return out


def images_sent(stub):
    return [c["image_url"]["url"] for m in stub.bodies[-1]["messages"] if isinstance(m.get("content"), list)
            for c in m["content"] if c.get("type") == "image_url"]


def pictures(stub, env, pi):
    stub.bodies.clear()
    stub.turn = calls_then_done([("read", {"path": "small.png"})], [("read", {"path": "big.png"})])
    env.run("--no-session", *([] if pi else ["--approval", "allow"]), "-p", "go", pi=pi)
    urls = images_sent(stub)
    assert len(urls) == 2, urls[:1]
    sizes = [struct.unpack(">II", base64.b64decode(u.split(",")[1])[16:24]) for u in urls]
    return stub.results(), sizes, base64.b64decode(urls[0].split(",")[1]) == png(4, 3)


SELECTIONS = [
    ([], None), (["--tools", "read,grep"], None), (["--tools", "+grep,+ls,-write"], None),
    (["--exclude-tools", "bash,w*"], None), (["--no-tools"], None), (["--no-builtin-tools"], None),
    (["--no-tools", "--tools", "read"], None), (["--no-builtin-tools", "--tools", "+ls"], None),
    ([], ["+ls", "-bash"]), ([], ["grep", "find"]), ([], []), (["--tools", "+write"], ["read"]),
]


def selections(stub, env, pi):
    out = []
    for args, setting in SELECTIONS:
        path = env.agent + "/settings.json"
        if setting is None:
            if os.path.exists(path):
                os.remove(path)
        else:
            write(path, json.dumps({"defaultTools": setting}))
        stub.bodies.clear()
        stub.turn = lambda body: "done"
        env.run("--no-session", *args, "-p", "go", pi=pi)
        out.append(sorted(stub.offered()))
        if setting is None and not args:
            out.append({t["function"]["name"]: t["function"] for t in stub.bodies[-1]["tools"]})
    if os.path.exists(env.agent + "/settings.json"):
        os.remove(env.agent + "/settings.json")
    return out


def shell_settings(pi):
    stub = Stub()
    env = Env(stub)
    write(env.tmp + "/myshell", "#!/bin/sh\nMY_SHELL=used exec /bin/bash \"$@\"\n")
    os.chmod(env.tmp + "/myshell", 0o755)
    write(env.agent + "/settings.json", json.dumps({"shellPath": "~/myshell", "shellCommandPrefix": "GREETING=hello"}))
    stub.turn = calls_then_done([("bash", {"command": "echo $GREETING $MY_SHELL $PI_PROVIDER-$PI_MODEL; echo ${PI_SESSION_FILE##*/}"})])
    env.run(*([] if pi else ["--approval", "allow"]), "--mode", "json", "-p", "go", pi=pi)
    first = stub.results()[0].split("\n")
    write(env.agent + "/settings.json", json.dumps({"shellPath": "/nope/sh"}))
    env.run("--no-session", *([] if pi else ["--approval", "allow"]), "-p", "go", pi=pi)
    missing = stub.results()[0]
    shutil.rmtree(env.tmp)
    assert first[0].startswith("hello used "), (pi, first)
    return first[1].endswith(".jsonl"), missing


def shape(schema):
    return sorted(schema["properties"]), sorted(schema.get("required", []))


FD = os.path.expanduser("~/.pi/agent/bin/fd")


def run(pi, fd):
    stub = Stub()
    env = Env(stub)
    fixtures(env.work)
    if fd:
        os.makedirs(env.agent + "/bin")
        os.symlink(FD, env.agent + "/bin/fd")
    res = tool_results(stub, env, pi)
    with open(env.work + "/crlf.txt", "rb") as f:
        crlf = f.read()
    with open(env.work + "/e.txt") as f:
        etxt = f.read()
    got = {"results": res, "crlf": crlf, "e": etxt, "pictures": pictures(stub, env, pi),
           "select": selections(stub, env, pi)}
    shutil.rmtree(env.tmp)
    return got


def main():
    # Without fd on hand, find lists files through ripgrep.
    mine = run(False, False)
    r = mine["results"]
    assert r[0] == "alpha\nbeta\ngamma\n", r[0]
    assert r[1] == "beta\n\n[2 more lines in file. Use offset=3 to continue.]", r[1]
    assert r[3].endswith("[Showing lines 1-2000 of 3001. Use offset=2001 to continue.]"), r[3][-200:]
    assert mine["crlf"] == b"one\r\n2\r\nbye\r\nkeep  \r\n", mine["crlf"]
    assert r[18].endswith("Command timed out after 0.5 seconds"), r[18]
    assert "Full output: $FILE" in r[19]
    print("PASS tool results")
    assert mine["pictures"][1] == [(4, 3), (2000, 8)] and mine["pictures"][2], mine["pictures"]
    print("PASS read sends pictures, resized to pi's limit")
    sel = [s for s in mine["select"] if isinstance(s, list)]
    assert sel[0] == ["bash", "edit", "read", "write"] and sel[3] == ["edit", "read"], sel
    print("PASS tool selection flags and defaultTools")

    shell = shell_settings(False)
    assert shell == (True, "Custom shell path not found: /nope/sh"), shell
    print("PASS shellPath, shellCommandPrefix and PI_SESSION_FILE")

    if not have_pi():
        print("SKIP side by side: pi is not installed")
        return
    if not os.path.exists(FD):
        print("SKIP side by side: pi's fd is not installed")
        return
    theirs = run(True, True)
    with_fd = run(False, True)
    bad = []
    for (name, args), a, b in zip(CALLS, with_fd["results"], theirs["results"]):
        if name == "find" and sorted(a.split("\n")) != sorted(b.split("\n")):
            bad.append("find with fd %s: %r != %r" % (args, a, b))
    for i, ((name, args), a, b) in enumerate(zip(CALLS, mine["results"], theirs["results"])):
        if name in UNORDERED:
            a, b = sorted(a.split("\n")), sorted(b.split("\n"))
        # pi prints the wrong length for one huge line, and calls a model without reasoning "off".
        a, b = (re.sub(r"line is [\d.]+K?B", "line is N", x) if isinstance(x, str) else x for x in (a, b))
        if isinstance(b, str):
            b = b.replace("[] off model", "[] medium model")
        if a != b:
            bad.append("call %d %s %s\n  blood-pi: %r\n  pi:       %r" % (i, name, args, str(a)[-300:], str(b)[-300:]))
    for key in ("crlf", "e"):
        if mine[key] != theirs[key]:
            bad.append("%s: %r != %r" % (key, mine[key], theirs[key]))
    if mine["pictures"][:2] != theirs["pictures"][:2]:
        bad.append("pictures: %r != %r" % (mine["pictures"][:2], theirs["pictures"][:2]))
    if shell_settings(True) != shell:
        bad.append("shell settings: %r != %r" % (shell, shell_settings(True)))
    a, b = mine["select"], theirs["select"]
    for name, fn in b[1].items():
        if name not in a[1]:
            bad.append("missing tool " + name)
        elif shape(a[1][name]["parameters"]) != shape(fn["parameters"]):
            bad.append("schema of %s: %r != %r" % (name, shape(a[1][name]["parameters"]), shape(fn["parameters"])))
    for i, (x, y) in enumerate(zip([s for s in a if isinstance(s, list)], [s for s in b if isinstance(s, list)])):
        if x != y:
            bad.append("selection %r: blood-pi %r, pi %r" % (SELECTIONS[i], x, y))
    assert not bad, "\n".join(bad)
    print("PASS same results, pictures, schemas and selections as pi %d calls" % len(CALLS))


if __name__ == "__main__":
    main()
