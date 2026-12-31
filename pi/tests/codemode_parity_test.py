#!/usr/bin/env python3
"""Code mode as pi has it: structured bash results, stored values, lookups,
images, options, MCP results and models, against local stubs."""
import json, os, re, shutil, subprocess, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from mcpstub import PNG
from stublib import Env, Stub, calls_then_done, have_pi, text_of, write

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
SERVER = os.path.join(HERE, "mcpstub.py")

SCRIPTS = [
    "const r = await tools.bash({command: 'echo out; exit 3'}); return {output: r.output, exit_code: r.exit_code, truncated: r.truncated}",
    "store('k', {n: 1}); store('gone', 2); text('a'); console.log('logged', {x: 1}); return 'b'",
    "store('gone', undefined); return [load('k'), load('gone') === undefined]",
    "store('k', 'lost'); throw new Error('boom')",
    "return [load('k'), load('gone') ?? null]",
    "image('data:image/png;base64,%s'); text('after')" % PNG,
    "const r = await tools.read({path: 'pic.png'}); return [r.type, r.mimeType]",
    "return await tools.read({path: 'long.txt'}).then((t) => t.length)",
    "// @options: {\"max_output_tokens\": 20}\nfor (let i = 0; i < 50; i++) text('line ' + i)",
    "// @options: {\"nope\": 1}\nreturn 1",
    "return 1\n// @options: {}",
    "const r = await tools.mcp__stub__add_up({nums: [2, 3]}); return r",
    "const r = await tools.mcp__stub__fail({}); return r.isError",
    "return (await searchTools('add numbers', {limit: 1})).map((t) => t.name)",
    "return [typeof await describeTool('mcp__stub__add_up'), await describeTool('nothing') ?? null]",
    "const n = await describeNamespace('stub'); return [n.name, n.tools]",
    "return ALL_TOOLS.map((t) => t.name).filter((n) => n.includes('mcp')).sort()",
    "exit(); return 'no'",
    "const all = await Promise.allSettled([tools.read({path: 'absent'}), tools.bash({command: 'echo ok'})]); return all.map((a) => a.status)",
]


def normal(text, env):
    text = text.replace(env.tmp, "$TMP")
    text = re.sub(r"Wall time [\d.]+ seconds", "Wall time N seconds", text)
    text = re.sub(r"(Image saved to|Full output:) [^ \]]+", r"\1 $FILE", text)
    return text


def session(pi, scripts, models=None):
    stub = Stub()
    env = Env(stub)
    write(env.agent + "/mcp.json", json.dumps({"mcpServers": {"stub": {"command": sys.executable, "args": [SERVER], "description": "Sums"}}}))
    write(env.agent + "/settings.json", json.dumps({"defaultTools": ["+codemode"]}))
    write(env.work + "/long.txt", "x\n" * 3000)
    write(env.work + "/pic.png", "")
    import base64
    with open(env.work + "/pic.png", "wb") as f:
        f.write(base64.b64decode(PNG))
    if models:
        path = env.agent + "/models.json"
        conf = json.load(open(path)) if os.path.exists(path) else {"providers": {}}
        conf["providers"].update({"openrouter": {"baseUrl": models}, "typesafe": {"baseUrl": models}})
        write(path, json.dumps(conf))
        env.env.update({"OPENROUTER_API_KEY": "or-key", "TYPESAFE_API_KEY": "ts-key"})
    stub.turn = calls_then_done(*[[("codemode", {"code": s})] for s in scripts])
    env.run(*([] if pi else ["--approval", "allow", "--max-turns", "60"]), "-p", "go", pi=pi)
    results = [normal(r, env) for r in stub.results()]
    first = stub.bodies[0]
    system = text_of(first["messages"][0]["content"])
    section = re.search(r"<codemode>\n.*?\n</codemode>", system, re.S)
    tools = {t["function"]["name"]: t["function"]["description"] for t in first["tools"]}
    images = sum(c.get("type") == "image_url" for m in stub.bodies[-1]["messages"] if isinstance(m.get("content"), list) for c in m["content"])
    shutil.rmtree(env.tmp)
    return {"results": results, "section": section and section.group(0), "tools": tools, "images": images}


def resumed(pi_first, pi_then):
    """A value stored in one run is loaded by the next, also across the two programs."""
    stub = Stub()
    env = Env(stub)
    write(env.agent + "/settings.json", json.dumps({"defaultTools": ["+codemode"]}))
    for pi, code in ((pi_first, "store('k', 'kept')"), (pi_then, "return load('k') ?? 'missing'")):
        stub.bodies.clear()
        stub.turn = lambda body, code=code: "done" if body["messages"][-1]["role"] == "tool" else [("codemode", {"code": code})]
        env.run("--continue", *([] if pi else ["--approval", "allow"]), "-p", "go", pi=pi)
    last = stub.results()[-1]
    shutil.rmtree(env.tmp)
    return last.split("Output:\n")[-1].strip()


class Models(BaseHTTPRequestHandler):
    seen = []

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Models.seen.append((self.path, self.headers.get("Authorization"), body))
        if self.path.endswith("/systemone"):
            answers = {}
            for k, q in body["questions"].items():
                if q["type"] == "noul":
                    answers[k] = {"type": "noul", "noul": 0.75}
                elif q["type"] == "choice":
                    answers[k] = {"type": "choice", "choice": "a", "probabilities": {"a": 1}, "confidence": 1}
                else:
                    answers[k] = {"type": "score", "score": 1, "confidence": 1}
            out = {"id": "r1", "answers": answers}
        else:
            out = {"choices": [{"finish_reason": "stop", "message": {"content": "painted", "images": [{"image_url": {"url": "data:image/png;base64," + PNG}}]}}]}
        data = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


MODEL_SCRIPTS = [
    "const m = await models.getModelOfType('classifier', 'typesafe', 'jev-latest'); const r = await models.classify(m, {state: {s: 'hi'}, questions: {q: {type: 'bool', instructions: 'ok?', criteria: {true: 'y', false: 'n'}}, c: {type: 'choice', instructions: 'which', criteria: {a: 'A'}}}}); return [r.stopReason, r.answers]",
    "const r = await models.generateImages({provider: 'openrouter', id: 'google/gemini-2.5-flash-image'}, {input: [{type: 'text', text: 'a fox'}]}, {aspectRatio: '1:1'}); for (const b of r.output) b.type === 'image' ? image(b) : text(b.text); return r.stopReason",
    "return (await models.getAvailableOfType('classifier', 'typesafe')).map((m) => m.id)",
]


def main():
    from gen_codemode_js import generate
    with open(os.path.join(HERE, "..", "codemode_js.blood"), encoding="utf-8") as f:
        assert f.read() == generate(), "run scripts/gen_codemode_js.py"
    if not shutil.which("deno"):
        print("SKIP: deno is not installed")
        return
    mine = session(False, SCRIPTS)
    res = mine["results"]
    body = lambda i: res[i].split("Output:\n", 1)[1].strip()
    assert json.loads(body(0)) == {"output": "out\n", "exit_code": 3, "truncated": False}, res[0]
    print("PASS bash resolves to a value with exit_code")
    assert body(2) == '[{"n":1},true]' and json.loads(body(4)) == [{"n": 1}, None], (res[2], res[4])
    print("PASS store and load keep values, and a failed script keeps none")
    assert "[Image saved to $FILE (image/png," in res[5] and mine["images"] >= 1 and '"image/png"' in res[6], res[5:7]
    assert "truncated output" in res[8] and "only supports" in res[9] and "must be the first line" in res[10], res[8:11]
    print("PASS image() and the options line")
    assert '"sum":5' in res[11] and body(12) == "true" and body(13) == '["mcp__stub__add_up"]' and "mcp__stub__add_up" in res[15], res[11:17]
    print("PASS MCP results, searchTools, describeTool and describeNamespace")
    assert "mcp__stub" in mine["section"] and "codemode" in mine["tools"] and "mcp__stub__add_up" not in mine["tools"], mine["section"]
    assert resumed(False, False) == "kept"
    print("PASS codemode turns on for MCP and stored values survive --continue")

    server = ThreadingHTTPServer(("127.0.0.1", 0), Models)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d/v1" % server.server_port
    got = session(False, MODEL_SCRIPTS, models=base)["results"]
    assert '"probability":0.75' in got[0] and "painted" in got[1] and '["jev-latest"]' in got[2], got
    mine_wire, Models.seen = Models.seen, []
    assert mine_wire[0][1] == "Bearer ts-key" and mine_wire[1][2]["image_config"] == {"aspect_ratio": "1:1"}, mine_wire
    print("PASS models.classify and models.generateImages")

    if not have_pi():
        print("SKIP side by side: pi is not installed")
        return
    bad = []
    theirs = session(True, SCRIPTS)
    for script, a, b in zip(SCRIPTS, mine["results"], theirs["results"]):
        # The error stack comes from the script engine, which differs.
        if "Script error" in a and "Script error" in b:
            a, b = a.split("Script error:")[0], b.split("Script error:")[0]
        if a != b:
            bad.append("%s\n  blood-pi: %r\n  pi:       %r" % (script[:80], a[:400], b[:400]))
    # pi sends its first request while MCP servers are still connecting.
    listed = lambda s: [re.sub(r" \(connecting[^)]*\)", "", line) for line in s.splitlines() if line.startswith("- ")]
    if listed(mine["section"]) != listed(theirs["section"]):
        bad.append("section\n  blood-pi: %r\n  pi:       %r" % (mine["section"], theirs["section"]))
    for name in ("read", "bash", "edit", "write"):
        a, b = mine["tools"].get(name), theirs["tools"].get(name)
        if a != b:
            bad.append("%s description\n  blood-pi: %r\n  pi:       %r" % (name, a, b))
    their_models = session(True, MODEL_SCRIPTS, models=base)["results"]
    for script, a, b in zip(MODEL_SCRIPTS, got, their_models):
        if a != b:
            bad.append("%s\n  blood-pi: %r\n  pi:       %r" % (script[:80], a[:400], b[:400]))
    if resumed(True, False) != "kept":
        bad.append("a value pi stored is not loaded by blood-pi")
    if resumed(False, True) != "kept":
        bad.append("a value blood-pi stored is not loaded by pi")
    server.shutdown()
    assert not bad, "\n".join(bad)
    print("PASS same script results as pi")


if __name__ == "__main__":
    main()
