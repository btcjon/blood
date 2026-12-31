#!/usr/bin/env python3
"""The codemode tool: a sandboxed script that calls the other tools."""
import json, os, shutil, subprocess, tempfile, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blood-pi")
bodies = []
script = [""]

CODE = """
const a = await tools.read({ path: 'data.txt' });
console.log('seen', a.trim().length);
await tools.write({ path: 'made.txt', content: a.toUpperCase() });
const out = [];
for (const probe of [() => Deno.readTextFileSync('data.txt'), () => Deno.env.get('HOME'), () => new Deno.Command('id').outputSync()]) {
  try { probe(); out.push('ESCAPED'); } catch (e) { out.push('blocked'); }
}
try { await fetch('http://127.0.0.1:9/'); out.push('ESCAPED'); } catch (e) { out.push(e.name); }
try { await import('https://example.com/x.js'); out.push('ESCAPED'); } catch (e) { out.push('blocked'); }
try { await tools.codemode({ code: '1' }); out.push('ESCAPED'); } catch (e) { out.push('no nesting'); }
try { await tools.read({ path: 'absent' }); } catch (e) { out.push('tool error caught'); }
return out;
"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        bodies.append(body)
        self.send_response(200)
        self.end_headers()
        if body["messages"][-1]["role"] == "tool" or not script[0]:
            msg = {"role": "assistant", "content": "done"}
        else:
            msg = {"role": "assistant", "content": "", "tool_calls": [{"index": 0, "id": "c1", "type": "function",
                   "function": {"name": "codemode", "arguments": json.dumps({"code": script[0]})}}]}
        data = {"choices": [{"index": 0, "delta": msg, "message": msg, "finish_reason": "stop"}]}
        self.wfile.write(("data: %s\n\ndata: [DONE]\n\n" % json.dumps(data) if body.get("stream") else json.dumps(data)).encode())


def main():
    if not shutil.which("deno"):
        print("SKIP: deno is not installed")
        return
    server = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as tmp:
        with open(tmp + "/data.txt", "w") as f:
            f.write("hello\n")
        env = {"PATH": os.environ["PATH"], "HOME": tmp, "PI_CODING_AGENT_DIR": tmp + "/agent", "OPENAI_API_KEY": "k",
               "DENO_DIR": tmp + "/deno"}

        def run(*args):
            bodies.clear()
            r = subprocess.run([BIN, "--no-session", "--provider", "openai", "--model", "gpt-4o", "--base-url",
                                "http://127.0.0.1:%d/v1" % server.server_port, *args], cwd=tmp, env=env, capture_output=True,
                               text=True, timeout=90)
            assert r.returncode == 0, (r.stdout, r.stderr)
            return [t["function"]["name"] for t in bodies[0]["tools"]], [m["content"] for m in bodies[-1]["messages"] if m["role"] == "tool"]

        names, _ = run("-p", "hi")
        assert "codemode" not in names, names
        print("PASS codemode is off by default")

        script[0] = CODE
        names, results = run("--tools", "+codemode", "--approval", "allow", "-p", "go")
        assert names == ["read", "bash", "edit", "write", "codemode"], names
        out = results[-1]
        assert "seen 5" in out and "ESCAPED" not in out and "no nesting" in out and "tool error caught" in out, out
        with open(tmp + "/made.txt") as f:
            assert f.read() == "HELLO\n"
        print("PASS a script calls tools and cannot reach the machine any other way")

        script[0] = "await tools.bash({ command: 'echo nope' }); return 'ran'"
        os.remove(tmp + "/made.txt")
        _, results = run("--tools", "+codemode", "--approval", "deny", "-p", "go")
        assert "ran" not in results[-1] and ("denied" in results[-1].lower() or "approv" in results[-1].lower()), results
        print("PASS codemode needs approval")

        os.makedirs(tmp + "/agent", exist_ok=True)
        with open(tmp + "/agent/settings.json", "w") as f:
            json.dump({"defaultTools": ["+codemode"]}, f)
        script[0] = "const r = await tools.bash({command: 'echo from-bash'}); text(r); exit();"
        names, results = run("--approval", "allow", "-p", "go")
        assert "codemode" in names and "from-bash" in results[-1], (names, results)
        print("PASS defaultTools turns it on")
    server.shutdown()
    print("CODEMODE_ALL_OK")


if __name__ == "__main__":
    main()
