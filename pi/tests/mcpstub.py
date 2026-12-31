"""A stdio MCP server, and an HTTP one behind OAuth, for the MCP tests."""
import base64, hashlib, json, os, secrets, sys, threading, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="

TOOLS = [
    {"name": "count", "description": "Count the calls this server process has seen", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "add-up", "description": "Add numbers", "inputSchema": {"type": "object", "properties": {"nums": {"type": "array", "items": {"type": "number"}}}}},
    {"name": "shot", "description": "Take a picture", "inputSchema": {"type": "object"}},
    {"name": "big", "description": "A very long answer", "inputSchema": {"type": "object"}},
    {"name": "fail", "description": "Always fails", "inputSchema": {"type": "object"}},
    {"name": "links", "description": "Links and embedded resources", "inputSchema": {"type": "object"}},
]
state = {"calls": 0}


def answer(method, params):
    if method == "initialize":
        return {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}, "resources": {}},
                "serverInfo": {"name": "stub", "version": "1"}, "instructions": "Rules:\nUse the stub for sums."}
    if method == "tools/list":
        if not params.get("cursor"):
            return {"tools": TOOLS[:2], "nextCursor": "2"}
        return {"tools": TOOLS[2:]}
    if method == "tools/call":
        name, args = params["name"], params.get("arguments") or {}
        text = lambda t: {"content": [{"type": "text", "text": t}]}
        if name == "count":
            state["calls"] += 1
            return text("call %d tag=%s" % (state["calls"], os.environ.get("TAG")))
        if name == "add-up":
            return {"content": [{"type": "text", "text": "sum=%s" % sum(args["nums"])}], "structuredContent": {"sum": sum(args["nums"])}}
        if name == "shot":
            return {"content": [{"type": "text", "text": "here"}, {"type": "image", "mimeType": "image/png", "data": PNG}]}
        if name == "big":
            return text("".join("row %05d\n" % i for i in range(4000)))
        if name == "fail":
            return {"content": [], "isError": True}
        if name == "links":
            return {"content": [{"type": "resource_link", "uri": "file:///a.txt", "name": "a", "mimeType": "text/plain", "size": 2048, "description": "the a"},
                                {"type": "resource", "resource": {"uri": "file:///b.txt", "text": "inline b"}},
                                {"type": "audio", "mimeType": "audio/wav", "data": "AAAA"}]}
    if method == "resources/list":
        return {"resources": [{"uri": "file:///notes.txt", "name": "notes", "mimeType": "text/plain"},
                              {"uri": "ui://app", "name": "app"}]}
    if method == "resources/templates/list":
        return {"resourceTemplates": [{"uriTemplate": "file:///{name}", "name": "files"}]}
    if method == "resources/read":
        if params["uri"].endswith(".png"):
            return {"contents": [{"uri": params["uri"], "mimeType": "image/png", "blob": PNG}]}
        return {"contents": [{"uri": params["uri"], "mimeType": "text/plain", "text": "note text"}]}
    return {}


def serve_stdio():
    log = os.environ.get("STARTS")
    if log:
        with open(log, "a") as f:
            f.write("start\n")
    for line in sys.stdin:
        m = json.loads(line)
        if "id" not in m or "method" not in m:
            continue
        print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": answer(m["method"], m.get("params") or {})}), flush=True)


class OAuthServer:
    """One server that is both the protected MCP endpoint and its authorization server."""

    def __init__(self):
        self.tokens, self.codes, self.log, self.clients = set(), {}, [], []
        self.refresh = {}
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def send(self, status, body="", headers=(), kind="application/json"):
                data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(data)))
                for k, v in headers:
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                url = urllib.parse.urlparse(self.path)
                outer.log.append(("GET", url.path))
                if url.path.startswith("/.well-known/oauth-protected-resource"):
                    return self.send(200, {"resource": outer.base + "/mcp", "authorization_servers": [outer.base], "scopes_supported": ["read"]})
                if url.path == "/.well-known/oauth-authorization-server":
                    return self.send(200, {"issuer": outer.base, "authorization_endpoint": outer.base + "/authorize",
                                           "token_endpoint": outer.base + "/token", "registration_endpoint": outer.base + "/register",
                                           "response_types_supported": ["code"], "code_challenge_methods_supported": ["S256"]})
                if url.path == "/authorize":
                    q = dict(urllib.parse.parse_qsl(url.query))
                    code = secrets.token_hex(8)
                    outer.codes[code] = q
                    back = q["redirect_uri"] + "?" + urllib.parse.urlencode({"code": code, "state": q["state"], "iss": outer.base})
                    return self.send(302, "", [("Location", back)])
                self.send(404, {})

            def do_POST(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
                outer.log.append(("POST", self.path))
                if self.path == "/register":
                    outer.clients.append(json.loads(raw))
                    return self.send(201, {"client_id": "client-1", **json.loads(raw)})
                if self.path == "/token":
                    form = dict(urllib.parse.parse_qsl(raw))
                    if form["grant_type"] == "authorization_code":
                        asked = outer.codes.pop(form["code"], None)
                        digest = base64.urlsafe_b64encode(hashlib.sha256(form["code_verifier"].encode()).digest()).decode().rstrip("=")
                        if not asked or digest != asked["code_challenge"]:
                            return self.send(400, {"error": "invalid_grant"})
                    elif form.get("refresh_token") not in outer.refresh:
                        return self.send(400, {"error": "invalid_grant"})
                    token, refresh = "at-" + secrets.token_hex(6), "rt-" + secrets.token_hex(6)
                    outer.tokens.add(token)
                    outer.refresh[refresh] = token
                    return self.send(200, {"access_token": token, "refresh_token": refresh, "token_type": "Bearer", "expires_in": 3600})
                auth = (self.headers.get("Authorization") or "").removeprefix("Bearer ")
                if auth not in outer.tokens:
                    return self.send(401, {"error": "unauthorized"}, [("WWW-Authenticate", 'Bearer resource_metadata="%s/.well-known/oauth-protected-resource/mcp"' % outer.base)])
                m = json.loads(raw)
                if "id" not in m:
                    return self.send(202, "")
                out = json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": answer(m["method"], m.get("params") or {})})
                self.send(200, "event: message\ndata: %s\n\n" % out, [("Mcp-Session-Id", "s1")], "text/event-stream")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.base = "http://127.0.0.1:%d" % self.server.server_port
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


if __name__ == "__main__":
    serve_stdio()
