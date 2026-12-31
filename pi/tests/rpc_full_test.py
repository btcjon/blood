#!/usr/bin/env python3
"""Drive blood-pi --mode rpc like a pi client: events, mid-run commands and session commands."""
import json, os, queue, subprocess, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blood-pi")
bodies = []
gate = threading.Event()


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        bodies.append(body)
        n = len(bodies)
        last = [m for m in body["messages"] if m["role"] == "user"][-1]["content"]
        msg, finish = {"role": "assistant", "content": "reply-%d" % n}, "stop"
        if last == "use a tool" and not any(m["role"] == "tool" for m in body["messages"]):
            gate.wait(20)
            msg["tool_calls"] = [{"index": 0, "id": "c1", "type": "function",
                                  "function": {"name": "read", "arguments": json.dumps({"path": "a.txt"})}}]
            finish = "tool_calls"
        if last == "hang":
            time.sleep(4)
        if last == "overflow" and not any(b is not body and b["messages"][-1]["content"] == "overflow" for b in bodies):
            self.send_response(400)
            self.end_headers()
            self.wfile.write(json.dumps({"error": {"message": "prompt is too long"}}).encode())
            return
        self.send_response(200)
        self.end_headers()
        if body.get("stream"):
            out = "data: %s\n\ndata: [DONE]\n\n" % json.dumps({"choices": [{"index": 0, "delta": msg, "finish_reason": finish}]})
        else:
            out = json.dumps({"choices": [{"message": msg, "finish_reason": finish}]})
        try:
            self.wfile.write(out.encode())
        except OSError:
            pass


class Client:
    def __init__(self, args, cwd, env):
        self.p = subprocess.Popen(args, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True, bufsize=1)
        self.q = queue.Queue()
        self.seen = []
        threading.Thread(target=self._read, daemon=True).start()
        self.n = 0

    def _read(self):
        for line in self.p.stdout:
            self.q.put(json.loads(line))

    def until(self, pred, limit=30):
        end = time.time() + limit
        while time.time() < end:
            try:
                o = self.q.get(timeout=0.2)
            except queue.Empty:
                continue
            self.seen.append(o)
            if pred(o):
                return o
        raise AssertionError(("timeout", self.seen[-6:]))

    def send(self, type_, **kw):
        self.n += 1
        rid = "r%d" % self.n
        self.p.stdin.write(json.dumps({"id": rid, "type": type_, **kw}) + "\n")
        self.p.stdin.flush()
        return rid

    def call(self, type_, **kw):
        rid = self.send(type_, **kw)
        return self.until(lambda o: o.get("type") == "response" and o.get("id") == rid)

    def ok(self, type_, **kw):
        r = self.call(type_, **kw)
        assert r["success"], r
        return r.get("data")

    def settled(self):
        self.until(lambda o: o["type"] == "agent_settled")


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = os.path.realpath(tmp)
        with open(os.path.join(tmp, "a.txt"), "w") as f:
            f.write("alpha\n")
        os.makedirs(os.path.join(tmp, ".pi/agent"))
        with open(os.path.join(tmp, ".pi/agent/settings.json"), "w") as f:
            f.write('{"compaction": {"keepRecentTokens": 1}}')
        env = {"PATH": os.environ["PATH"], "HOME": tmp, "PI_CODING_AGENT_DIR": os.path.join(tmp, ".pi/agent"), "OPENAI_API_KEY": "x"}
        c = Client([BIN, "--mode", "rpc", "--provider", "openai", "--model", "gpt-4o",
                    "--base-url", "http://127.0.0.1:%d/v1" % server.server_port], tmp, env)
        try:
            state = c.ok("get_state")
            assert state["model"]["id"] == "gpt-4o" and state["isStreaming"] is False

            c.ok("prompt", message="use a tool")
            c.until(lambda o: o["type"] == "message_start" and o["message"]["role"] == "assistant")
            assert c.ok("get_state")["isStreaming"] is True
            r = c.call("prompt", message="too early")
            assert not r["success"] and "streamingBehavior" in r["error"], r
            c.ok("steer", message="STEERED")
            c.ok("follow_up", message="FOLLOWED")
            assert c.ok("get_state")["pendingMessageCount"] == 2
            gate.set()
            c.settled()
            kinds = [o["type"] for o in c.seen]
            for k in ("agent_start", "turn_start", "message_update", "tool_execution_start", "tool_execution_end", "turn_end", "agent_end"):
                assert k in kinds, (k, kinds)
            users = [m["content"] for m in bodies[-1]["messages"] if m["role"] == "user"]
            assert users[-2:] == ["STEERED", "FOLLOWED"], users
            print("PASS events, tool run, steer and follow-up mid-run")

            c.send("prompt", message="hang")
            c.until(lambda o: o["type"] == "message_start" and o["message"]["role"] == "assistant")
            t = time.time()
            c.ok("abort")
            c.settled()
            assert time.time() - t < 3, "abort did not stop the run"
            print("PASS abort stops a streaming reply")

            msgs = c.ok("get_messages")["messages"]
            assert [m["role"] for m in msgs[:2]] == ["system", "user"] and any(m["role"] == "toolResult" for m in msgs), msgs
            assert c.ok("get_last_assistant_text")["text"]
            stats = c.ok("get_session_stats")
            assert stats["userMessages"] >= 4 and stats["toolResults"] == 1 and stats["contextUsage"]["contextWindow"] > 0
            entries = c.ok("get_entries")
            first = entries["entries"][0]["id"]
            assert len(c.ok("get_entries", since=first)["entries"]) == len(entries["entries"]) - 1
            assert c.ok("get_tree")["tree"][0]["children"]
            forks = c.ok("get_fork_messages")["messages"]
            assert forks[0]["text"] == "use a tool"
            c.ok("set_session_name", name="mine")
            old_file = c.ok("get_state")["sessionFile"]
            assert c.ok("fork", entryId=forks[1]["entryId"])["text"] == forks[1]["text"]
            assert c.ok("get_state")["sessionFile"] != old_file and len(c.ok("get_messages")["messages"]) < len(msgs)
            c.ok("switch_session", sessionPath=old_file)
            assert c.ok("get_state")["sessionName"] == "mine"
            c.ok("clone")
            before = len(bodies)
            c.ok("prompt", message="overflow")
            c.settled()
            assert len(bodies) == before + 3 and c.ok("get_last_assistant_text")["text"].startswith("reply-"), bodies[before:]
            print("PASS a too-long RPC prompt is compacted and sent again")
            c.ok("new_session")
            assert c.ok("get_messages")["messages"] == []
            print("PASS entries, tree, fork, switch, clone, new session, stats")

            assert c.ok("set_model", provider="openai", modelId="gpt-4o")["id"] == "gpt-4o"
            assert c.ok("get_available_models")["models"]
            c.ok("cycle_model")
            levels = c.ok("get_available_thinking_levels")["levels"]
            c.ok("set_thinking_level", level=levels[-1])
            c.ok("cycle_thinking_level")
            c.ok("set_steering_mode", mode="all")
            c.ok("set_auto_retry", enabled=False)
            c.ok("abort_retry")
            c.ok("set_auto_compaction", enabled=False)
            b = c.ok("bash", command="echo from-bash")
            assert b["output"].strip().endswith("from-bash") and b["exitCode"] == 0, b
            assert "from-bash" in json.dumps(c.ok("get_messages"))
            path = c.ok("export_html", outputPath=os.path.join(tmp, "out.html"))["path"]
            assert os.path.getsize(path) > 0
            assert not c.call("nonsense")["success"]
            print("PASS model, thinking, mode, bash and export commands")
            c.p.stdin.close()
            assert c.p.wait(timeout=10) == 0
        finally:
            c.p.kill()
            server.shutdown()
    print("RPC_FULL_ALL_OK")


if __name__ == "__main__":
    main()
