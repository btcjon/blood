"""Drive any `app-server` (official codex or blood-engine) against one scripted model.

The model is a local Responses API. Its behaviour is chosen by words in the user's
message, so both engines receive the same script. Nothing leaves this machine.
"""
import json, os, queue, shutil, subprocess, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CODEX = os.environ.get("BLOOD_CODEX_TEST_CODEX") or shutil.which("codex")
ENGINE = str(ROOT / "engine" / "blood-engine")


def call(name, args, n):
    return {"type": "function_call", "name": name, "call_id": "call_%d" % n, "arguments": json.dumps(args)}


class Model:
    """script: list of steps; each step is a list of output items (or a dict {"fail": msg})."""

    def __init__(self):
        self.requests, self.script = [], []
        model = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path.startswith("/v1/models"):
                    body = json.dumps({"models": [{"slug": "fake-model", "display_name": "Fake", "visibility": "list"}]}).encode()
                    self.send_response(200)
                    self.send_header("content-type", "application/json")
                    self.send_header("content-length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_response(404)
                    self.end_headers()

            def do_POST(self):
                req = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))) or b"{}")
                model.requests.append(req)
                number = len(model.requests)
                step = model.script.pop(0) if model.script else [{"say": "DONE"}]
                self.send_response(200)
                self.send_header("content-type", "text/event-stream")
                self.end_headers()

                def event(kind, **fields):
                    data = json.dumps(dict(type=kind, **fields))
                    self.wfile.write(("event: %s\ndata: %s\n\n" % (kind, data)).encode())
                    self.wfile.flush()

                rid = "resp_%d" % number
                try:
                    event("response.created", response={"id": rid})
                    for index, item in enumerate(step):
                        if "fail" in item:
                            event("response.failed", response={"id": rid, "error": {"code": "invalid_prompt", "message": item["fail"]}})
                            return
                        if "sleep" in item:
                            time.sleep(item["sleep"])
                            continue
                        if "say" in item:
                            mid = "msg_%d_%d" % (number, index)
                            msg = {"type": "message", "role": "assistant", "id": mid, "content": [{"type": "output_text", "text": item["say"]}]}
                            event("response.output_item.added", output_index=index, item=dict(msg, content=[]))
                            event("response.output_text.delta", delta=item["say"], item_id=mid, output_index=index, content_index=0)
                            event("response.output_item.done", output_index=index, item=msg)
                        elif "think" in item:
                            rs = "rs_%d_%d" % (number, index)
                            event("response.output_item.added", output_index=index, item={"type": "reasoning", "id": rs, "summary": []})
                            event("response.reasoning_summary_part.added", item_id=rs, output_index=index, summary_index=0, part={"type": "summary_text", "text": ""})
                            event("response.reasoning_summary_text.delta", item_id=rs, output_index=index, summary_index=0, delta=item["think"])
                            event("response.output_item.done", output_index=index, item={"type": "reasoning", "id": rs, "encrypted_content": "ENC-" + rs, "summary": [{"type": "summary_text", "text": item["think"]}]})
                        else:
                            event("response.output_item.done", output_index=index, item=item)
                    event("response.completed", response={"id": rid, "usage": {"input_tokens": 100, "input_tokens_details": {"cached_tokens": 10}, "output_tokens": 20, "output_tokens_details": {"reasoning_tokens": 5}, "total_tokens": 120}})
                except OSError:
                    return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = "http://127.0.0.1:%d" % self.server.server_address[1]


class Env:
    def __init__(self, model, extra_config="", files=None):
        self.tmp = tempfile.TemporaryDirectory(prefix="parity-")
        root = Path(self.tmp.name).resolve()
        self.root, self.work, self.home, self.codex_home, self.engine_home = (
            root, root / "work", root / "home", root / "codex-home", root / "engine-home")
        for d in (self.work, self.home, self.codex_home, self.engine_home):
            d.mkdir()
        subprocess.run(["git", "init", "-q", str(self.work)], check=True, stdin=subprocess.DEVNULL)
        for name, text in (files or {}).items():
            path = self.work / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        (self.codex_home / "config.toml").write_text(
            'model = "fake-model"\nmodel_provider = "fake"\n' + extra_config +
            '\n[model_providers.fake]\nname = "fake"\nwire_api = "responses"\nbase_url = "%s/v1"\n'
            "request_max_retries = 0\nstream_max_retries = 0\n[features]\nplugins = false\n" % model.url)
        account = {"client_id": "oaiapp_test", "ext_agent_host_id": "urn:uuid:00000000-0000-4000-8000-000000000000",
                   "access_token": "test-token", "refresh_token": "test-refresh", "expires_at": 99999999999}
        (self.engine_home / "auth.json").write_text(json.dumps(account))
        self.vars = {"HOME": str(self.home), "CODEX_HOME": str(self.codex_home), "PATH": os.environ["PATH"],
                     "TERM": "xterm-256color", "SHELL": "/bin/zsh", "TMPDIR": os.environ.get("TMPDIR", "/tmp"),
                     "BLOOD_ENGINE_HOME": str(self.engine_home), "BLOOD_ENGINE_TEST_API": model.url + "/v1",
                     "BLOOD_ENGINE_TEST_ISSUER": model.url}


class Server:
    """One app-server child. `log` holds every message it sent, in order."""

    def __init__(self, which, env, answers=None):
        argv = [CODEX, "app-server"] if which == "codex" else [ENGINE, "app-server"]
        self.p = subprocess.Popen(argv, cwd=env.work, env=env.vars, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=open(env.root / (which + ".stderr"), "w"), text=True)
        self.which, self.env, self.log, self.answers, self.next_id = which, env, [], answers or {}, 0
        self.inbox = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()
        self.request("initialize", {"clientInfo": {"name": "parity", "title": "Parity", "version": "1"},
                                    "capabilities": {"experimentalApi": True}})
        self.send({"method": "initialized"})

    def _read(self):
        for line in self.p.stdout:
            try:
                self.inbox.put(json.loads(line))
            except ValueError:
                self.inbox.put({"garbage": line})
        self.inbox.put(None)

    def send(self, message):
        self.p.stdin.write(json.dumps(message) + "\n")
        self.p.stdin.flush()

    def _next(self, timeout):
        message = self.inbox.get(timeout=timeout)
        if message is None:
            raise RuntimeError("%s app-server exited: %s" % (self.which, (self.env.root / (self.which + ".stderr")).read_text()[-2000:]))
        self.log.append(message)
        if "method" in message and "id" in message:
            answer = self.answers.get(message["method"])
            answer = answer(message) if callable(answer) else answer
            if answer is None:
                answer = {"decision": "decline"}
            self.send({"id": message["id"], "result": answer})
        return message

    def request(self, method, params=None, timeout=30, may_fail=False):
        self.next_id += 1
        wanted = self.next_id
        self.send({"id": wanted, "method": method, "params": params or {}})
        while True:
            message = self._next(timeout)
            if message.get("id") == wanted and "method" not in message:
                if "error" in message and not may_fail:
                    raise RuntimeError("%s %s: %s" % (self.which, method, message["error"]))
                return message.get("result", message.get("error"))

    def wait(self, method, timeout=30):
        while True:
            message = self._next(timeout)
            if message.get("method") == method:
                return message["params"]

    def start(self, **params):
        base = {"cwd": str(self.env.work)}
        base.update(params)
        return self.request("thread/start", base)

    def turn(self, thread_id, text, timeout=60, **params):
        base = {"threadId": thread_id, "input": [{"type": "text", "text": text}]}
        base.update(params)
        self.request("turn/start", base)
        return self.wait("turn/completed", timeout)

    def close(self):
        try:
            self.p.stdin.close()
            self.p.wait(timeout=5)
        except Exception:
            self.p.kill()
