#!/usr/bin/env python3
"""Session files, --continue, --resume and session flags, matched against pi 1.12.0."""
import os, pty, re, select, shutil, subprocess, time
import parity_stub as P

NAME = re.compile(r"^\d{4}-\d\d-\d\dT\d\d-\d\d-\d\d-\d{3}Z_(.+)\.jsonl$")
UUID7 = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[0-9a-f]{4}-[0-9a-f]{12}$")


def read_tty(fd, needle, limit=20):
    seen, end = b"", time.time() + limit
    while time.time() < end and needle not in seen:
        if select.select([fd], [], [], 0.1)[0]:
            try:
                got = os.read(fd, 4096)
            except OSError:
                break
            if not got:
                break
            seen += got
    assert needle in seen, seen[-600:]
    return seen


def main():
    stub = P.Stub()
    box = P.Box(stub)

    assert box.run("-p", "first").returncode == 0
    (first,) = box.sessions()
    m = NAME.match(os.path.basename(first))
    assert m and UUID7.match(m.group(1)), first
    entries = box.entries(first)
    assert entries[0]["type"] == "session" and entries[0]["id"] == m.group(1)
    kinds = [e["type"] for e in entries]
    assert kinds[1:4] == ["model_change", "thinking_level_change", "message"], kinds
    assert entries[1]["provider"] == "openai" and entries[1]["modelId"] == "gpt-5"
    assert entries[2]["parentId"] == entries[1]["id"] and entries[3]["parentId"] == entries[2]["id"]
    print("PASS pi file name, id and leading model/thinking entries")

    time.sleep(1.1)
    assert box.run("-p", "second").returncode == 0
    second = box.sessions()[-1]
    os.utime(first)  # the older name is now the most recently written
    r = box.run("-c", "-p", "third")
    assert r.returncode == 0 and stub.users() == ["first", "third"], (r, stub.users())
    assert len(box.sessions()) == 2 and box.sessions()[-1] == first
    print("PASS --continue takes the most recently written session")

    r = box.run("-c", "--model", "gpt-4.1", "--thinking", "high", "-p", "fourth")
    assert r.returncode == 0, r
    added = box.entries(first)
    changes = [e for e in added if e["type"] in ("model_change", "thinking_level_change")]
    assert changes[-2]["modelId"] == "gpt-4.1" and changes[-1]["thinkingLevel"] == "high", changes
    user = [e for e in added if e["type"] == "message" and e["message"]["role"] == "user"][-1]
    assert user["parentId"] == changes[-1]["id"], (user, changes)
    r = box.run("-c", "-p", "fifth")
    assert stub.users() == ["first", "third", "fourth", "fifth"], stub.users()
    print("PASS model and thinking changes are entries on the path")

    r = box.run("--session-id", "my.id", "-p", "x")
    assert r.returncode == 0 and "No project session found with id 'my.id'" in r.stderr, r
    assert NAME.match(os.path.basename(box.sessions()[-1])).group(1) == "my.id"
    r = box.run("--session-id", "my.id", "-p", "y")
    assert "No project session" not in r.stderr and stub.users() == ["x", "y"], (r, stub.users())
    r = box.run("--fork", "my.id", "--session-id", "my.id", "-p", "z")
    assert r.returncode == 1 and "Session already exists with id 'my.id'" in r.stderr, r
    source = [f for f in box.sessions() if f.endswith("_my.id.jsonl")][0]
    r = box.run("--fork", "my.id", "-p", "z")
    assert r.returncode == 0, r
    head = box.entries(box.sessions()[-1])[0]
    assert os.path.realpath(head.get("parentSession", "")) == os.path.realpath(source), head
    print("PASS --session-id and --fork")

    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(box.proj)
        os.execve(P.BIN, [P.BIN] + box.args + ["-r"], box.env)
    try:
        read_tty(fd, b"Resume Session")
        os.write(fd, b"\x1b")
        read_tty(fd, b"No session selected")
    finally:
        os.close(fd)
        os.waitpid(pid, 0)
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(box.proj)
        os.execve(P.BIN, [P.BIN] + box.args + ["-r"], box.env)
    try:
        read_tty(fd, b"Resume Session")
        os.write(fd, b"\r")
        read_tty(fd, b"reply to z")
    finally:
        os.write(fd, b"/quit\r")
        time.sleep(1)
        os.close(fd)
        os.waitpid(pid, 0)
    print("PASS --resume picker on a terminal")


main()
