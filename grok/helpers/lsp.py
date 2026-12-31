#!/usr/bin/env python3
"""Ask a language server about a file.

lsp.py <owner-pid> <root> <lsp.json>...   (request JSON on stdin)
Later config files replace earlier ones by server name.
"""
import json, os, select, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import mcp_keeper  # noqa: E402

METHODS = {"goToDefinition": "textDocument/definition", "findReferences": "textDocument/references",
           "hover": "textDocument/hover", "goToImplementation": "textDocument/implementation",
           "documentSymbol": "textDocument/documentSymbol", "workspaceSymbol": "workspace/symbol"}


def uri(path):
    return "file://" + path.replace("%", "%25").replace(" ", "%20").replace("#", "%23")


class Language:
    def __init__(self, cwd, argv):
        env = {k: v for k, v in os.environ.items() if k not in ("XAI_API_KEY", "GROK_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY")}
        self.cwd = cwd
        self.proc = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.buf = b""
        self.next = 0
        self.open = {}
        self.diagnostics = {}

    def send(self, msg):
        body = json.dumps({"jsonrpc": "2.0", **msg}).encode()
        self.proc.stdin.write(b"Content-Length: %d\r\n\r\n" % len(body) + body)
        self.proc.stdin.flush()

    def read(self, end):
        """The next message, or None at the deadline."""
        while True:
            head = self.buf.find(b"\r\n\r\n")
            if head >= 0:
                size = next(int(h.split(b":")[1]) for h in self.buf[:head].split(b"\r\n") if h.lower().startswith(b"content-length"))
                if len(self.buf) >= head + 4 + size:
                    body, self.buf = self.buf[head + 4:head + 4 + size], self.buf[head + 4 + size:]
                    msg = json.loads(body)
                    if msg.get("method") == "textDocument/publishDiagnostics":
                        self.diagnostics[msg["params"]["uri"]] = msg["params"]["diagnostics"]
                    elif "method" in msg and "id" in msg:
                        self.send({"id": msg["id"], "result": [None] if msg["method"] == "workspace/configuration" else None})
                    return msg
            left = end - time.time()
            if left <= 0 or not select.select([self.proc.stdout], [], [], left)[0]:
                return None
            chunk = os.read(self.proc.stdout.fileno(), 65536)
            if not chunk:
                raise EOFError("the language server stopped")
            self.buf += chunk

    def call(self, method, params, timeout):
        self.next += 1
        self.send({"id": self.next, "method": method, "params": params})
        end = time.time() + timeout
        while True:
            msg = self.read(end)
            if msg is None:
                raise TimeoutError("the language server did not answer in time")
            if msg.get("id") == self.next and "method" not in msg:
                if "error" in msg:
                    raise RuntimeError(msg["error"].get("message", "language server error"))
                return msg.get("result")

    def start(self, timeout):
        root = uri(self.cwd)
        self.call("initialize", {"processId": os.getpid(), "rootUri": root, "capabilities": {"textDocument": {"publishDiagnostics": {}}},
                                 "workspaceFolders": [{"uri": root, "name": os.path.basename(self.cwd)}]}, timeout)
        self.send({"method": "initialized", "params": {}})

    def sync(self, path, language):
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
        key = uri(path)
        version, old = self.open.get(key, (0, None))
        if old == text:
            return key, False
        self.diagnostics.pop(key, None)
        if version == 0:
            self.send({"method": "textDocument/didOpen", "params": {"textDocument": {"uri": key, "languageId": language, "version": 1, "text": text}}})
        else:
            self.send({"method": "textDocument/didChange", "params": {"textDocument": {"uri": key, "version": version + 1}, "contentChanges": [{"text": text}]}})
            self.send({"method": "textDocument/didSave", "params": {"textDocument": {"uri": key}}})
        self.open[key] = (version + 1, text)
        return key, True

    def request(self, _method, q, timeout):
        op, path = q["operation"], q.get("file", "")
        key = self.sync(path, q["language"])[0] if path else None
        if op == "diagnostics":
            end = time.time() + q.get("wait", 10)
            while key not in self.diagnostics and self.read(end) is not None:
                pass
            # A first report is often empty; give the server a moment to add to it.
            settle = time.time() + 1.5
            while self.read(settle) is not None:
                pass
            return {"result": self.diagnostics.get(key, [])}
        method = METHODS[op]
        if op == "workspaceSymbol":
            params = {"query": q.get("query", "")}
        else:
            params = {"textDocument": {"uri": key}}
            if op != "documentSymbol":
                params["position"] = {"line": max(int(q.get("line", 1)) - 1, 0), "character": max(int(q.get("character", 1)) - 1, 0)}
            if op == "findReferences":
                params["context"] = {"includeDeclaration": True}
        return {"result": self.call(method, params, timeout)}


def servers(files):
    found = {}
    for name in files:
        try:
            with open(name) as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        found.update(data.get("lspServers", data))
    return found


def place(loc):
    r = loc.get("range") or loc.get("targetSelectionRange") or {}
    target = loc.get("uri") or loc.get("targetUri", "")
    start = r.get("start", {})
    return f"{target.replace('file://', '')}:{start.get('line', 0) + 1}:{start.get('character', 0) + 1}"


def show(op, result):
    if op == "diagnostics":
        kinds = {1: "error", 2: "warning", 3: "info", 4: "hint"}
        return "\n".join(f"{kinds.get(d.get('severity', 1))} line {d['range']['start']['line'] + 1}: {d['message']}" for d in result[:30])
    if not result:
        return "nothing found"
    if op == "hover":
        c = result.get("contents", "")
        parts = c if isinstance(c, list) else [c]
        return "\n".join(p if isinstance(p, str) else p.get("value", "") for p in parts)
    if op in ("documentSymbol", "workspaceSymbol"):
        lines = []

        def walk(items, depth):
            for s in items:
                where = place(s["location"]) if "location" in s else str(s["range"]["start"]["line"] + 1)
                lines.append("  " * depth + f"{s['name']}  {where}")
                walk(s.get("children", []), depth + 1)

        walk(result, 0)
        return "\n".join(lines[:200])
    return "\n".join(place(x) for x in (result if isinstance(result, list) else [result])[:100])


def main():
    owner, root, files = sys.argv[1], sys.argv[2], sys.argv[3:]
    q = json.loads(sys.stdin.read())
    path = q.get("file", "")
    if path:
        path = q["file"] = os.path.realpath(os.path.join(root, path))
    ext = os.path.splitext(path)[1]
    for name, spec in servers(files).items():
        languages = spec.get("extensionToLanguage", {})
        if ext in languages or (not path and q["operation"] == "workspaceSymbol"):
            q["language"] = languages.get(ext, next(iter(languages.values()), ""))
            argv = [spec["command"], *spec.get("args", [])]
            os.environ.update(spec.get("env", {}))
            reply = mcp_keeper.ask(owner, root, argv, {"method": "lsp", "params": q}, float(q.get("timeout", 60)), Language)
            if "keeper_error" in reply:
                raise SystemExit(f"{name}: {reply['keeper_error']}")
            print(show(q["operation"], reply.get("result")))
            return
    if q["operation"] != "diagnostics":
        raise SystemExit(f"no language server is configured for '{ext or 'this request'}'; add one to ~/.grok/lsp.json")


if __name__ == "__main__":
    main()
