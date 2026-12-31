#!/usr/bin/env python3
"""Command line behaviour matched against pi 1.12.0."""
import parity_stub as P


def main():
    stub = P.Stub()
    box = P.Box(stub)

    for flag in ("--bogus", "-zz"):
        r = box.run(flag, "-p", "x")
        assert r.returncode == 1 and "Unknown option: " + flag in r.stderr, (flag, r)
    r = box.run("--mode", "bogus", "-p", "x")
    assert r.returncode == 1 and 'Invalid mode "bogus". Valid values: text, json, rpc' in r.stderr, r
    r = box.run("--mode")
    assert r.returncode == 1 and "--mode requires text, json, or rpc" in r.stderr, r
    assert not stub.bodies
    print("PASS unknown options and bad modes exit 1")

    r = box.run("--thinking", "huge", "-p", "x")
    assert r.returncode == 0 and 'Invalid thinking level "huge"' in r.stderr and "reply to x" in r.stdout, r
    print("PASS bad thinking level warns and continues")

    for args, want in (
        (["--session-id", "a b"], "Session id must be non-empty"),
        (["--session-id", "abc", "--continue"], "--session-id cannot be combined with --continue"),
        (["--fork", "abc", "--no-session"], "--fork cannot be combined with --no-session"),
        (["--fork", "abc", "--session", "x", "-c"], "--fork cannot be combined with --session, --continue"),
        (["--session", "nope"], "No session found matching 'nope'"),
        (["--fork", "nope"], "No session found matching 'nope'"),
        (["--name", "  "], "--name requires a non-empty value"),
    ):
        r = box.run(*args, "-p", "x")
        assert r.returncode == 1 and want in r.stderr, (args, r)
    print("PASS session flag validation")

    stub.bodies.clear()
    r = box.run("--no-session", "-p", "one", "two")
    assert r.returncode == 0 and r.stdout == "reply to two\n", r
    assert len(stub.bodies) == 2 and stub.users() == ["one", "two"], stub.users()
    print("PASS each message is its own turn")

    r = box.run("--no-session", "arg", stdin="piped\n")
    assert r.returncode == 0 and stub.users() == ["pipedarg"], (r, stub.users())
    r = box.run("--no-session", "plain")
    assert r.returncode == 0 and r.stdout == "reply to plain\n", r
    r = box.run("--no-session", stdin="only piped")
    assert r.returncode == 0 and r.stdout == "reply to only piped\n", r
    print("PASS piped or redirected runs use print mode")

    r = box.run("--no-session", "-p", "FAIL400")
    assert r.returncode == 1 and "bad request here" in r.stderr, r
    r = box.run("--no-session", "--mode", "json", "FAIL400")
    assert r.returncode == 0, r
    r = box.run("--mode", "rpc", "@nothing")
    assert r.returncode == 1 and "@file arguments are not supported in RPC mode" in r.stderr, r
    print("PASS exit codes")


main()
