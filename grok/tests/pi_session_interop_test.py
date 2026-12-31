#!/usr/bin/env python3
"""Official pi reads blood-pi sessions, and blood-pi continues sessions official pi wrote."""
import glob, json, os, subprocess, tempfile, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blood-pi")
LIB = os.path.expanduser("~/.local/lib/node_modules/@earendil-works/pi-coding-agent/dist/index.js")
bodies = []


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        bodies.append(body)
        msg = {"role": "assistant", "content": "reply-%d" % len(bodies)}
        finish = "stop"
        if len(bodies) == 1:
            msg["tool_calls"] = [{"index": 0, "id": "call_1", "type": "function",
                                  "function": {"name": "read", "arguments": json.dumps({"path": "note.txt"})}}]
            finish = "tool_calls"
        self.send_response(200)
        if body.get("stream"):
            self.end_headers()
            out = "data: %s\n\ndata: [DONE]\n\n" % json.dumps({"choices": [{"index": 0, "delta": msg, "finish_reason": finish}]})
        else:
            self.end_headers()
            out = json.dumps({"choices": [{"message": msg, "finish_reason": finish}]})
        self.wfile.write(out.encode())


def node(script, *args):
    code = "import {SessionManager} from %s;\n%s" % (json.dumps(LIB), script)
    out = subprocess.run(["node", "--input-type=module", "-e", code, *args], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr[-1500:]
    return json.loads(out.stdout.strip().splitlines()[-1])


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = os.path.realpath(tmp)
        env = {"PATH": os.environ["PATH"], "HOME": tmp, "PI_CODING_AGENT_DIR": os.path.join(tmp, ".pi/agent"),
               "OPENAI_API_KEY": "x", "PI_OFFLINE": "0"}
        with open(os.path.join(tmp, "note.txt"), "w") as f:
            f.write("secret word: otter\n")
        base = [BIN, "--provider", "openai", "--model", "gpt-4o", "--approval", "allow",
                "--base-url", "http://127.0.0.1:%d/v1" % server.server_port]

        def blood(*extra):
            r = subprocess.run(base + list(extra), cwd=tmp, env=env, capture_output=True, text=True, timeout=60)
            assert r.returncode == 0, (r.stdout, r.stderr)

        blood("-p", "read the note")
        folder = os.path.join(tmp, ".pi/agent/sessions", "--%s--" % tmp.lstrip("/").replace("/", "-"))
        files = glob.glob(folder + "/*.jsonl")
        assert len(files) == 1, (folder, glob.glob(tmp + "/.pi/agent/sessions/*/*"))
        path = files[0]

        read = "const m = SessionManager.open(process.argv[1]); console.log(JSON.stringify(m.buildSessionContext().messages))"
        got = node(read, path)
        assert [m["role"] for m in got] == ["user", "assistant", "toolResult", "assistant"], got
        assert got[1]["content"][-1]["name"] == "read" and got[2]["toolCallId"] == "call_1", got
        assert "otter" in got[2]["content"][0]["text"]
        print("PASS official pi loads a blood-pi session")

        node("""const m = SessionManager.open(process.argv[1]);
m.appendMessage({role:'user',content:'added by official pi',timestamp:Date.now()});
m.appendCustomEntry('other-extension',{keep:true});
console.log('1')""", path)
        before = open(path).read()
        blood("--session", path, "-p", "continue here")
        sent = [m.get("content") for m in bodies[-1]["messages"] if m["role"] == "user"]
        assert "added by official pi" in sent and sent[-1] == "continue here", sent
        after = open(path).read()
        assert after.startswith(before), "blood-pi rewrote existing entries"
        got = node(read, path)
        texts = json.dumps(got)
        assert "added by official pi" in texts and "continue here" in texts and got[-1]["role"] == "assistant", got
        print("PASS blood-pi continues a pi session without dropping entries")
    server.shutdown()
    print("PI_SESSION_INTEROP_ALL_OK")


if __name__ == "__main__":
    main()
