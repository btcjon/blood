#!/usr/bin/env python3
"""Minimal local MCP Streamable HTTP JSON-RPC 2.0 fixture server for Blood T3 verification."""
import argparse
import json
import os
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


TOOLS = [
    {
        "name": "echo",
        "description": "Returns the provided text prefixed with 'echo: '.",
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
    },
    {
        "name": "sse_echo",
        "description": "Returns the provided text as a text/event-stream SSE message.",
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
    },
    {
        "name": "workspace_info",
        "description": "Returns the server working directory and entry count.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def make_handler(required_token: str, workspace_dir: str):
    lock = threading.Lock()
    active_sessions = set()
    closed_sessions = set()

    class McpHttpHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            # Keep stdout reserved for READY <port>; send request logs to stderr only if debug.
            if os.environ.get("MCP_HTTP_DEBUG"):
                sys.stderr.write(f"[mcp-http] {fmt % args}\n")
                sys.stderr.flush()

        def _check_auth(self) -> bool:
            if not required_token:
                return True
            auth = self.headers.get("Authorization", "")
            if auth == f"Bearer {required_token}":
                return True
            self._send_json(401, {"error": "unauthorized"})
            return False

        def _send_bytes(self, status: int, content_type: str, data: bytes, extra_headers=None):
            self.send_response(status)
            if content_type:
                self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            if data:
                self.wfile.write(data)

        def _send_json(self, status: int, obj, extra_headers=None):
            body = (json.dumps(obj, separators=(",", ":")) + "\n").encode("utf-8")
            self._send_bytes(status, "application/json", body, extra_headers)

        def _send_sse(self, status: int, obj, extra_headers=None):
            payload = json.dumps(obj, separators=(",", ":"))
            body = f"event: message\ndata: {payload}\n\n".encode("utf-8")
            self._send_bytes(status, "text/event-stream", body, extra_headers)

        def do_DELETE(self):
            if self.path != "/mcp":
                self._send_json(404, {"error": "not found"})
                return
            if not self._check_auth():
                return
            sid = self.headers.get("Mcp-Session-Id", "").strip()
            if not sid:
                self._send_json(400, {"error": "missing Mcp-Session-Id"})
                return
            with lock:
                if sid not in active_sessions:
                    self._send_json(404, {"error": "session not found"})
                    return
                active_sessions.remove(sid)
                closed_sessions.add(sid)
            self._send_bytes(204, "", b"")

        def do_POST(self):
            if self.path != "/mcp":
                self._send_json(404, {"error": "not found"})
                return
            if not self._check_auth():
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send_json(400, {"error": "invalid content-length"})
                return
            raw = self.rfile.read(length) if length > 0 else b""
            try:
                msg = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                self._send_json(400, {"error": f"malformed json: {exc}"})
                return

            if not isinstance(msg, dict):
                self._send_json(400, {"error": "expected json object"})
                return

            method = msg.get("method")
            msg_id = msg.get("id")
            params = msg.get("params") or {}
            sid = self.headers.get("Mcp-Session-Id", "").strip()

            if method == "initialize":
                new_sid = f"sess-{uuid.uuid4().hex[:12]}"
                with lock:
                    active_sessions.add(new_sid)
                self._send_json(
                    200,
                    {
                        "jsonrpc": "2.0",
                        "id": msg_id,
                        "result": {
                            "protocolVersion": "2024-11-05",
                            "capabilities": {"tools": {}},
                            "serverInfo": {
                                "name": "blood-t3-mcp-http-fixture",
                                "version": "1.0.0",
                            },
                        },
                    },
                    extra_headers={"Mcp-Session-Id": new_sid},
                )
                return

            if sid:
                with lock:
                    if sid in closed_sessions or sid not in active_sessions:
                        self._send_json(404, {"error": "session not found"})
                        return

            if method == "notifications/initialized":
                self._send_bytes(202, "", b"")
                return

            if method == "tools/list":
                self._send_json(
                    200,
                    {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}},
                )
                return

            if method == "tools/call":
                name = params.get("name", "")
                arguments = params.get("arguments") or {}
                if name == "echo":
                    text = str(arguments.get("text", ""))
                    self._send_json(
                        200,
                        {
                            "jsonrpc": "2.0",
                            "id": msg_id,
                            "result": {
                                "content": [{"type": "text", "text": f"echo: {text}"}],
                                "isError": False,
                            },
                        },
                    )
                    return
                if name == "sse_echo":
                    text = str(arguments.get("text", ""))
                    self._send_sse(
                        200,
                        {
                            "jsonrpc": "2.0",
                            "id": msg_id,
                            "result": {
                                "content": [{"type": "text", "text": f"sse: {text}"}],
                                "isError": False,
                            },
                        },
                    )
                    return
                if name == "workspace_info":
                    target = workspace_dir or os.getcwd()
                    try:
                        count = len(os.listdir(target))
                    except OSError:
                        count = -1
                    self._send_json(
                        200,
                        {
                            "jsonrpc": "2.0",
                            "id": msg_id,
                            "result": {
                                "content": [
                                    {"type": "text", "text": f"cwd={target} entries={count}"}
                                ],
                                "isError": False,
                            },
                        },
                    )
                    return
                self._send_json(
                    200,
                    {
                        "jsonrpc": "2.0",
                        "id": msg_id,
                        "error": {"code": -32601, "message": f"unknown tool: {name}"},
                    },
                )
                return

            if msg_id is not None:
                self._send_json(
                    200,
                    {
                        "jsonrpc": "2.0",
                        "id": msg_id,
                        "error": {"code": -32601, "message": f"unsupported method: {method}"},
                    },
                )
                return

            self._send_bytes(202, "", b"")

    return McpHttpHandler


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--token", default="")
    parser.add_argument("--workspace", default="")
    args = parser.parse_args()

    handler = make_handler(args.token, args.workspace)
    server = ThreadingHTTPServer((args.host, args.port), handler)
    port = server.server_address[1]
    sys.stdout.write(f"READY {port}\n")
    sys.stdout.flush()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
