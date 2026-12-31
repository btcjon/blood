"""Shared loopback provider stub for the wire tests. Not a test by itself.

Each test runs blood-pi against this stub with a temporary HOME and
PI_CODING_AGENT_DIR. When official pi is installed, the same case can be run
with pi so the two requests are compared field by field.
"""
import json
import os
import shutil
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.join(ROOT, "blood-pi")
PI = shutil.which("pi")


def sse(events):
    out = []
    for data in events:
        if not isinstance(data, str):
            if "type" in data:
                out.append("event: %s\n" % data["type"])
            data = json.dumps(data)
        out.append("data: %s\n\n" % data)
    return "".join(out)


def anthropic(text="OK", thinking=None, tool=None, usage=None):
    """One Anthropic Messages stream. thinking=(text, signature), tool=(id, name, args)."""
    usage = usage or {"input_tokens": 3, "output_tokens": 2}
    events = [{"type": "message_start", "message": {"id": "m", "usage": usage}}]
    blocks = []
    if thinking:
        blocks.append(({"type": "thinking", "thinking": "", "signature": ""},
                       [{"type": "thinking_delta", "thinking": thinking[0]}, {"type": "signature_delta", "signature": thinking[1]}]))
    if tool:
        blocks.append(({"type": "tool_use", "id": tool[0], "name": tool[1], "input": {}},
                       [{"type": "input_json_delta", "partial_json": json.dumps(tool[2])}]))
    else:
        blocks.append(({"type": "text", "text": ""}, [{"type": "text_delta", "text": text}]))
    for i, (start, deltas) in enumerate(blocks):
        events.append({"type": "content_block_start", "index": i, "content_block": start})
        events += [{"type": "content_block_delta", "index": i, "delta": d} for d in deltas]
        events.append({"type": "content_block_stop", "index": i})
    events.append({"type": "message_delta", "delta": {"stop_reason": "tool_use" if tool else "end_turn"}, "usage": {"output_tokens": usage.get("output_tokens", 2)}})
    events.append({"type": "message_stop"})
    return sse(events)


def completions(text="OK", usage=None, tool=None, reasoning=None):
    events = []
    if reasoning:
        events.append({"choices": [{"index": 0, "delta": {"reasoning": reasoning}}]})
    if tool:
        call = {"index": 0, "id": tool[0], "type": "function", "function": {"name": tool[1], "arguments": json.dumps(tool[2])}}
        events.append({"choices": [{"index": 0, "delta": {"tool_calls": [call]}, "finish_reason": "tool_calls"}]})
    else:
        events.append({"choices": [{"index": 0, "delta": {"content": text}, "finish_reason": "stop"}]})
    if usage:
        events.append({"choices": [], "usage": usage})
    events.append("[DONE]")
    return sse(events)


def responses(text="OK", reasoning=None, tool=None, usage=None):
    """reasoning=(id, encrypted), tool=(call_id, item_id, name, args)."""
    events = []
    index = 0
    if reasoning:
        item = {"type": "reasoning", "id": reasoning[0], "encrypted_content": reasoning[1], "summary": []}
        events.append({"type": "response.output_item.added", "output_index": index, "item": item})
        events.append({"type": "response.output_item.done", "output_index": index, "item": item})
        index += 1
    if tool:
        item = {"type": "function_call", "id": tool[1], "call_id": tool[0], "name": tool[2], "arguments": "", "status": "in_progress"}
        args = json.dumps(tool[3])
        events.append({"type": "response.output_item.added", "output_index": index, "item": item})
        events.append({"type": "response.function_call_arguments.delta", "output_index": index, "delta": args})
        events.append({"type": "response.output_item.done", "output_index": index, "item": dict(item, arguments=args, status="completed")})
    else:
        item = {"type": "message", "id": "msg_1", "role": "assistant", "status": "completed", "content": [{"type": "output_text", "text": text, "annotations": []}]}
        events.append({"type": "response.output_item.added", "output_index": index, "item": dict(item, content=[])})
        events.append({"type": "response.content_part.added", "output_index": index, "content_index": 0, "part": {"type": "output_text", "text": ""}})
        events.append({"type": "response.output_text.delta", "output_index": index, "content_index": 0, "delta": text})
        events.append({"type": "response.output_item.done", "output_index": index, "item": item})
    usage = usage or {"input_tokens": 3, "output_tokens": 2, "total_tokens": 5}
    events.append({"type": "response.completed", "response": {"status": "completed", "usage": usage}})
    return sse(events)


def google(text="OK", usage=None):
    body = {"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}]}
    if usage:
        body["usageMetadata"] = usage
    return sse([body])


def default_reply(path, body, count):
    if "streamGenerateContent" in path:
        return google()
    if "/messages" in path:
        return anthropic()
    if "/responses" in path:
        return responses()
    return completions()


class Stub:
    def __init__(self, reply=default_reply):
        self.seen = []
        self.reply = reply
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                self.send_response(404)
                self.end_headers()

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                headers = {k.lower(): v for k, v in self.headers.items()}
                stub.seen.append((self.path, headers, body))
                out = stub.reply(self.path, body, len(stub.seen)).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = "http://127.0.0.1:%d" % self.server.server_address[1]

    def run(self, args, binary=BIN, env=None, models=None, auth=None, settings=None, files=None,
            prompt="hi", session=False, ok=True, timeout=60, cwd=None):
        """Run one print-mode turn. BASE in config files is replaced by the stub URL."""
        self.seen.clear()
        with tempfile.TemporaryDirectory() as tmp:
            agent = os.path.join(tmp, "agent")
            os.makedirs(agent)
            for name, value in (("models.json", models), ("auth.json", auth), ("settings.json", settings)):
                if value is not None:
                    text = value if isinstance(value, str) else json.dumps(value)
                    with open(os.path.join(agent, name), "w") as f:
                        f.write(text.replace("BASE", self.base))
            for name, text in (files or {}).items():
                with open(os.path.join(tmp, name), "w") as f:
                    f.write(text)
            full = {"PATH": os.environ["PATH"], "HOME": tmp, "PI_CODING_AGENT_DIR": agent}
            full.update({k: v.replace("BASE", self.base) for k, v in (env or {}).items()})
            cmd = [binary, *[a.replace("BASE", self.base) for a in args]]
            if not session:
                cmd.append("--no-session")
            cmd += ["-p", prompt]
            done = subprocess.run(cmd, cwd=cwd or tmp, env=full, capture_output=True, text=True,
                                  timeout=timeout, stdin=subprocess.DEVNULL)
            done.sessions = []
            for root, _, names in os.walk(os.path.join(agent, "sessions")):
                for name in names:
                    with open(os.path.join(root, name)) as f:
                        done.sessions.append([json.loads(line) for line in f if line.strip()])
            done.tmp = tmp
        if ok:
            assert done.returncode == 0, (done.returncode, done.stdout, done.stderr)
        return done

    def close(self):
        self.server.shutdown()


def pi_request(stub, args, **kwargs):
    """The requests official pi sends for the same case, or None without pi."""
    if not PI:
        return None
    stub.run(args, binary=PI, **kwargs)
    return list(stub.seen)
