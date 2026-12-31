#!/usr/bin/env python3
"""Drives the full-screen view in a PTY against a stand-in model and reads what is drawn."""
import json, os, subprocess, sys, tempfile, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vt

BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "blood_grok")
replies, failed, suggest_replies = [], [], []


class Stub(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if b"You suggest the next prompt" in body:
            # The prompt suggestion call: a plain JSON reply, not a stream.
            text = suggest_replies.pop(0) if suggest_replies else ""
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            doc = {"id": "s", "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}]}
            self.wfile.write(json.dumps(doc).encode())
            return
        reply = replies.pop(0) if replies else "ok"
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()

        def send(delta, finish=None):
            d = {"id": "x", "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}
            self.wfile.write(f"data: {json.dumps(d)}\n\n".encode())

        if isinstance(reply, tuple):
            send({"tool_calls": [{"index": 0, "id": f"c{len(replies)}", "type": "function",
                                  "function": {"name": reply[0], "arguments": json.dumps(reply[1])}}]})
            send({}, "tool_calls")
        else:
            send({"content": reply})
            send({}, "stop")
        self.wfile.write(b"data: [DONE]\n\n")


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok:
        failed.append(name)
        print(detail)


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Stub)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as home:
        home = os.path.realpath(home)
        work = f"{home}/work"
        os.makedirs(work)
        subprocess.run(["git", "init", "-q", work], check=True)
        os.makedirs(f"{home}/.grok")
        with open(f"{home}/.grok/pager.toml", "w") as f:
            f.write('[scrollback.blocks.tool]\nbullet = "circle"\n')
        os.makedirs(f"{home}/bin")
        with open(f"{home}/bin/pbcopy", "w") as f:
            f.write("#!/bin/sh\ncat >/dev/null\n")
        os.chmod(f"{home}/bin/pbcopy", 0o755)
        argv = [BIN, "--provider", "xai", "--api-key", "k", "--base-url", f"http://127.0.0.1:{server.server_port}/v1", "--approval", "allow"]
        env = {"HOME": home, "PATH": f"{home}/bin:/usr/bin:/bin", "TERM": "xterm-256color"}
        t = vt.Term(argv, env, work)

        def see(keys, secs=1.0):
            t.send(keys, secs)
            return t.screen.text()

        t.pump(3)
        s = t.screen.text()
        check("welcome box, prompt box and hints", all(w in s for w in ("blood-grok", "Build anything", "╭", "Ctrl+x:shortcuts", "grok-4.7 · always-approve")), s)
        replies[:] = [("bash", {"command": "seq 1 8"}), ("write", {"path": "n.txt", "content": "x\n"}), "All **done**."]
        see("go", .3)
        s = see("\r", 6)
        check("tool calls fold into one summary row", "◈ Created n.txt, ran 1 command" in s and "All done." in s and "Worked for" in s, s)
        see("\t")
        see("\x1b[A", .5)
        s = see("\x1b[A")
        check("Tab and arrows select an entry", "┌──" in s and "Space:prompt" in s, s)
        s = see("\x1b[C")
        check("Right unfolds it, with pager.toml's bullet", "● Ran seq 1 8" in s and "3 more lines" in s and "● Created n.txt" in s, s)
        s = see("\r")
        check("Enter opens the full view", "View  (" in s and "│ 4" in s, s)
        see("\x1b")
        see("\x1b[D", .5)
        s = see("e")
        check("e toggles the fold", "● Ran seq 1 8" in s, s)
        s = see("\x0c")
        check("Ctrl+L quotes into the prompt", "> Created n.txt" in s, s)
        see("\x05\x15", .5)
        for _ in range(8):
            see("\x15\x7f", .1)
        s = see("\x14")
        check("Ctrl+T shows the task pane", "┌─ Tasks" in s, s)
        see("\x14", .5)
        s = see("\x10")
        check("Ctrl+P opens the command palette", "Commands  search" in s and "/compact-mode" in s, s)
        see("compact mode", .5)
        s = see("\r", 1.5)
        check("the palette runs compact mode", "Compact mode: On" in s and "\n ╭" in s, s)
        s = see("\x18")
        check("Ctrl+X lists the keys", "Keyboard Shortcuts" in s, s)
        see("\x1b")
        see("\x06", .5)
        s = see("done")
        check("Ctrl+F finds an entry", "Find: done" in s and "text: All" in s, s)
        s = see("\r")
        check("choosing a match selects it", "┌──" in s, s)
        see(" ", .5)
        s = see("/jump\r", 1.5)
        check("/jump lists the turns", "Timeline" in s and "user: go" in s, s)
        see("\x1b")
        see("\x1b", .5)
        s = see("/settings\r", 1.5)
        check("/settings shows the screen settings", "Vim keys" in s and "Timestamps" in s and "Theme" in s, s)
        see("\x1b", .6)
        see("/timestamps off\r", 1.5)
        see("/vim-mode all\r", 1.5)
        see("hello", .5)
        s = see("\x1b", .7)
        check("vim Normal mode in the prompt", "NORMAL" in s, s)
        s = see("0x", .7)
        check("vim motions edit the draft", "❯ ello" in s, s)
        see("dd", .5)
        see("i", .5)
        s = see("\x1b[<64;5;5M", .7)
        check("a mouse wheel report does not type into the prompt", "Build anything" in s, s)
        see("/theme grokday\r", 1.5)
        see("/quit\r", 1.5)
        t.close()
        saved = open(f"{home}/.blood-grok/config.toml").read()
        check("theme and compact mode are remembered", 'theme = "grokday"' in saved and "compact_mode = true" in saved, saved)
    print(f"{len(failed)} failed")
    return 1 if failed else 0


sys.exit(main())
