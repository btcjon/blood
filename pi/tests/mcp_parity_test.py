#!/usr/bin/env python3
"""MCP as pi has it: exposure, one server process per session, resources, images,
long output, the mcp.json commands and an OAuth sign-in against a local stub."""
import json, os, re, shutil, stat, sys, time
from mcpstub import OAuthServer
from stublib import Env, Stub, calls_then_done, have_pi, text_of, write

SERVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mcpstub.py")


def config(env, **extra):
    entry = {"command": sys.executable, "args": [SERVER], "env": {"TAG": "${MY_TAG}", "STARTS": env.tmp + "/starts"}}
    entry.update(extra)
    write(env.agent + "/mcp.json", json.dumps({"mcpServers": {"stub-one": entry}}))


def session(pi, calls, extra=(), **cfg):
    stub = Stub()
    env = Env(stub)
    env.env["MY_TAG"] = "blue"
    config(env, **cfg)
    stub.turn = calls_then_done(*[[c] for c in calls]) if calls else (lambda body: "done")
    env.run("--no-session", *([] if pi else ["--approval", "allow", "--max-turns", "50"]), *extra, "-p", "go", pi=pi)
    offered = [stub.offered()] if stub.bodies else []
    results = [re.sub(r"\S*pi-mcp\S*?\.txt", "$FILE", r.replace(env.tmp, "$TMP")) for r in stub.results()]
    first = stub.bodies[0]
    system = text_of(first["messages"][0]["content"])
    section = re.search(r"<mcp_servers>\n.*?\n</mcp_servers>", system, re.S)
    images = [c["image_url"]["url"] for m in stub.bodies[-1]["messages"] if isinstance(m.get("content"), list)
              for c in m["content"] if c.get("type") == "image_url"]
    starts = open(env.tmp + "/starts").read().count("start") if os.path.exists(env.tmp + "/starts") else 0
    out = {"first": sorted(t["function"]["name"] for t in first.get("tools", [])),
           "last": sorted(stub.offered()), "results": results, "section": section and section.group(0),
           "images": images, "starts": starts,
           "tools": {t["function"]["name"]: t["function"] for t in first.get("tools", [])}}
    shutil.rmtree(env.tmp)
    return out


P = "mcp__stub_one__"
DIRECT = [(P + "count", {}), (P + "count", {}), (P + "add_up", {"nums": [2, 3]}), (P + "shot", {}),
          (P + "big", {}), (P + "fail", {}), (P + "links", {}),
          ("list_mcp_resources", {}), ("list_mcp_resources", {"server": "stub-one"}),
          ("list_mcp_resource_templates", {}), ("read_mcp_resource", {"server": "stub-one", "uri": "file:///notes.txt"}),
          ("read_mcp_resource", {"server": "stub-one", "uri": "file:///p.png"}),
          ("read_mcp_resource", {"server": "nope", "uri": "x"})]


def cli(pi):
    stub = Stub()
    env = Env(stub)
    env.env["MY_TAG"] = "blue"

    def mcp(*args, ok=True):
        r = env.run("mcp", *args, pi=pi, model=False, ok=ok)
        out = (r.stdout + r.stderr).replace(env.tmp, "$TMP").replace("blood-pi", "pi")
        return r.returncode, re.sub(r"\x1b\[[0-9;]*m", "", out).strip()

    got = []
    got.append(mcp("list"))
    got.append(mcp("add", "stub", "--env", "TAG=x", "--description", "Sums", "--", sys.executable, SERVER))
    got.append(mcp("add", "web", "--url", "http://127.0.0.1:1/mcp", "--bearer-token-env-var", "MY_TAG", "--exposure", "direct"))
    got.append(mcp("add", "web", "--url", "http://127.0.0.1:1/mcp", "--header", "Authorization=Bearer k"))
    got.append(mcp("add", "bad name", "--", "x", ok=False))
    got.append(mcp("add", "s", "--url", "http://x", "--env", "A=1", ok=False))
    with open(env.agent + "/mcp.json") as f:
        got.append(json.load(f))
    code, listing = mcp("list", ok=False)
    got.append((code, listing.split("\nweb:")[0]))
    got.append(mcp("remove", "web"))
    got.append(mcp("remove", "web", ok=False))
    got.append(mcp("list"))
    code, out = mcp("list", "--json")
    got.append((code, json.loads(out)))
    got.append(mcp("login", "stub", ok=False))
    got.append(mcp("login", "nobody", ok=False))
    got.append(mcp("add", "-l", "proj", "--", sys.executable, SERVER))
    got = json.loads(json.dumps(got).replace(sys.executable, "PYTHON").replace(SERVER, "SERVER"))
    shutil.rmtree(env.tmp)
    return got


def oauth(pi):
    server = OAuthServer()
    stub = Stub()
    env = Env(stub)
    write(env.agent + "/mcp.json", json.dumps({"mcpServers": {"web": {"url": server.base + "/mcp", "exposure": "direct"}}}))
    browser = env.tmp + "/browser"
    write(browser, "#!/bin/sh\ncurl -sSL \"$1\" >/dev/null\n")
    os.chmod(browser, 0o755)
    env.env["BROWSER"] = browser
    r = env.run("mcp", "list", model=False, ok=False)
    assert r.returncode == 1 and "needs sign-in" in r.stdout, (r.stdout, r.stderr)
    r = env.run("mcp", "login", "web", "--timeout", "30", model=False)
    assert 'Signed in to MCP server "web" (6 tools).' in r.stdout, (r.stdout, r.stderr)
    path = env.agent + "/mcp-auth.json"
    saved = json.load(open(path))["mcp__web|%s/mcp" % server.base]["tokens"]
    assert saved["access_token"] in server.tokens and stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert server.clients[0]["redirect_uris"][0].startswith("http://127.0.0.1:")
    # An expired access token is refreshed without asking.
    server.tokens.clear()
    stub.turn = calls_then_done([("mcp__web__add_up", {"nums": [4, 4]})])
    env.run("--no-session", "--approval", "allow", "-p", "go")
    assert stub.results() == ["sum=8"], stub.results()
    r = env.run("mcp", "logout", "web", model=False)
    assert "Signed out" in r.stdout and json.load(open(path)) == {}, r.stdout
    shutil.rmtree(env.tmp)


def main():
    mine = session(False, DIRECT, exposure="direct")
    res = mine["results"]
    assert res[:3] == ["call 1 tag=blue", "call 2 tag=blue", "sum=5"], res[:3]
    assert mine["starts"] == 1, mine["starts"]
    print("PASS one server process serves the whole session")
    assert len(mine["images"]) == 2 and "chars truncated" in res[4] and res[5] == "MCP tool stub-one/fail returned an error", (len(mine["images"]), res[4][:200], res[5])
    print("PASS images, long output and errors")
    assert '"uri":"file:///notes.txt"' in res[7] and "ui://" not in res[7] and res[10] == "note text", res[7:12]
    print("PASS resources are listed and read")

    deferred = session(False, [("tool_search", {"query": "add numbers"}), (P + "add_up", {"nums": [1, 1]})], exposure="deferred", description="Sums")
    assert P + "add_up" not in deferred["first"] and "tool_search" in deferred["first"] and P + "add_up" in deferred["last"], deferred
    assert deferred["results"][1] == "sum=2" and "(tool_search)" in deferred["section"], deferred
    print("PASS deferred tools are declared after tool_search")
    mixed = session(False, [], toolExposure={"count": "direct", "sh*": "hidden"})
    assert P + "count" in mixed["first"] and P + "add_up" not in mixed["first"], mixed["first"]
    print("PASS toolExposure picks single tools")

    stub = Stub()
    env = Env(stub)
    env.env["MY_TAG"] = "blue"
    config(env)
    status = env.run("--no-session", "-p", "/mcp").stdout.strip()
    assert status == "stub-one: connected, 6 tools (codemode)" and not stub.bodies, status
    status = env.run("--no-session", "-p", "/mcp reconnect stub-one").stdout.strip()
    assert status == 'Reconnected to MCP server "stub-one".', status
    shutil.rmtree(env.tmp)
    print("PASS /mcp shows status and reconnects")

    mine_cli = cli(False)
    oauth(False)
    print("PASS OAuth sign-in, refresh and sign-out")

    if not have_pi():
        print("SKIP side by side: pi is not installed")
        return
    bad = []
    theirs = session(True, DIRECT, exposure="direct")
    for (name, args), a, b in zip(DIRECT, mine["results"], theirs["results"]):
        if name.startswith("list_"):
            a, b = json.loads(a), json.loads(b)
        if a != b:
            bad.append("%s %s\n  blood-pi: %r\n  pi:       %r" % (name, args, str(a)[:300], str(b)[:300]))
    for key in ("images", "starts"):
        if mine[key] != theirs[key]:
            bad.append("%s: %r != %r" % (key, str(mine[key])[:200], str(theirs[key])[:200]))
    mcp_names = lambda names: [n for n in names if "mcp" in n or n == "tool_search"]
    for label, a, b in (("direct", mine, theirs),
                        ("deferred", deferred, session(True, [("tool_search", {"query": "add numbers"}), (P + "add_up", {"nums": [1, 1]})], exposure="deferred", description="Sums")),
                        ("mixed", mixed, session(True, [], toolExposure={"count": "direct", "sh*": "hidden"}))):
        for key in ("first", "last"):
            if mcp_names(a[key]) != mcp_names(b[key]):
                bad.append("%s %s tools: blood-pi %r, pi %r" % (label, key, mcp_names(a[key]), mcp_names(b[key])))
        if label == "deferred" and a["section"] != b["section"]:
            bad.append("section: %r != %r" % (a["section"], b["section"]))
    theirs_cli = cli(True)
    for i, (a, b) in enumerate(zip(mine_cli, theirs_cli)):
        if a != b:
            bad.append("cli step %d\n  blood-pi: %r\n  pi:       %r" % (i, a, b))
    assert not bad, "\n".join(bad)
    print("PASS same results, declared tools and mcp commands as pi")


if __name__ == "__main__":
    main()
