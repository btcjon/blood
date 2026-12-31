#!/usr/bin/env python3
"""pi extensions run without official pi: tools, commands and tool_call gates."""
import json, os, shutil, subprocess, tempfile, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blood-pi")
EXAMPLES = os.path.expanduser("~/.local/lib/node_modules/@earendil-works/pi-coding-agent/examples/extensions")
bodies = []
call = [None]


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        bodies.append(body)
        self.send_response(200)
        self.end_headers()
        if body["messages"][-1]["role"] == "tool" or not call[0]:
            msg = {"role": "assistant", "content": "done"}
        else:
            msg = {"role": "assistant", "content": "", "tool_calls": [{"index": 0, "id": "c1", "type": "function",
                   "function": {"name": call[0][0], "arguments": json.dumps(call[0][1])}}]}
        data = {"choices": [{"index": 0, "delta": msg, "message": msg, "finish_reason": "stop"}]}
        self.wfile.write(("data: %s\n\ndata: [DONE]\n\n" % json.dumps(data) if body.get("stream") else json.dumps(data)).encode())


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


def main():
    if not shutil.which("deno"):
        print("SKIP: deno is not installed")
        return
    server = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = os.path.realpath(tmp)
        agent, work = tmp + "/agent", tmp + "/work"
        os.makedirs(work)
        for name in ("hello.ts", "permission-gate.ts"):
            write(agent + "/extensions/" + name, open(os.path.join(EXAMPLES, name)).read())
        write(agent + "/extensions/greet/index.ts", """
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
export default function (pi: ExtensionAPI) {
  pi.registerCommand("greet", { description: "g", handler: async (args, ctx) => ctx.ui.notify("greetings " + args) });
}
""")
        write(work + "/.pi/extensions/project.ts", """
export default function (pi) { pi.registerTool({ name: "from_project", description: "p", parameters: {type: "object", properties: {}}, execute: async () => ({content: []}) }); }
""")
        env = {"PATH": os.environ["PATH"], "HOME": tmp, "PI_CODING_AGENT_DIR": agent, "OPENAI_API_KEY": "k",
               "DENO_DIR": tmp + "/deno"}

        heavy = tmp + "/heavy"
        for name in ("hello.ts", "todo.ts", "preset.ts", "file-trigger.ts", "status-line.ts", "tool-override.ts"):
            write(heavy + "/extensions/" + name, open(os.path.join(EXAMPLES, name)).read())
        bodies.clear()
        r = subprocess.run([BIN, "--no-session", "--provider", "openai", "--model", "m", "--base-url",
                            "http://127.0.0.1:%d/v1" % server.server_address[1], "-p", "hi"],
                           cwd=work, env=dict(env, PI_CODING_AGENT_DIR=heavy), stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=90)
        names = [t["function"]["name"] for t in bodies[0].get("tools", [])]
        assert "hello" in names and "todo" in names and "read" in names, (names, r.stderr)
        print("PASS widget-style example extensions load and keep tools on")
        bodies.clear()
        def run(*args):
            bodies.clear()
            r = subprocess.run([BIN, "--no-session", "--provider", "openai", "--model", "gpt-4o", "--base-url",
                                "http://127.0.0.1:%d/v1" % server.server_port, *args], cwd=work, env=env,
                               capture_output=True, text=True, timeout=120)
            assert r.returncode == 0, (r.stdout, r.stderr)
            names = [t["function"]["name"] for t in bodies[0].get("tools", [])] if bodies else []
            results = [m["content"] for m in bodies[-1]["messages"] if m["role"] == "tool"] if bodies else []
            return names, results, r

        call[0] = ("hello", {"name": "Blood"})
        names, results, r = run("--approval", "allow", "-p", "go")
        assert "hello" in names and results[-1] == "Hello, Blood!", (names, results, r.stderr)
        assert "from_project" not in names, names
        print("PASS pi's hello extension adds and runs its tool")

        _, results, _ = run("--approval", "deny", "-p", "go")
        assert "Hello" not in results[-1], results
        print("PASS extension tools need approval")

        write(work + "/victim", "x")
        call[0] = ("bash", {"command": "rm -rf victim"})
        _, results, _ = run("--approval", "allow", "-p", "go")
        assert os.path.exists(work + "/victim") and "block" in results[-1].lower(), results
        call[0] = ("bash", {"command": "echo fine"})
        _, results, _ = run("--approval", "allow", "-p", "go")
        assert "fine" in results[-1], results
        print("PASS pi's permission gate blocks rm -rf and lets others run")

        call[0] = None
        _, _, r = run("--mode", "json", "-p", "/greet sir")
        assert "greetings sir" in r.stdout and not bodies, (r.stdout, r.stderr)
        print("PASS an extension command runs")

        names, _, _ = run("--no-extensions", "-p", "go")
        assert "hello" not in names, names
        write(agent + "/settings.json", json.dumps({"extensions": ["-extensions/hello.ts"]}))
        names, _, _ = run("-p", "go")
        assert "hello" not in names, names
        print("PASS --no-extensions and settings turn them off")

        write(agent + "/trust.json", json.dumps({work: True}))
        names, _, _ = run("-p", "go")
        assert "from_project" in names, names
        print("PASS project extensions load once the folder is trusted")

        write(agent + "/extensions/broken.ts", "import { nope } from 'no-such-module';\nexport default () => {};\n")
        call[0] = ("bash", {"command": "echo should-not-run"})
        _, results, r = run("--approval", "allow", "-p", "go")
        assert "failed to load" in r.stderr and "disabled" in results[-1], (r.stderr, results)
        print("PASS a broken extension turns tools off instead of skipping its checks")
    server.shutdown()
    print("EXTENSIONS_ALL_OK")


if __name__ == "__main__":
    main()
