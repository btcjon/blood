"""A stand-in HTTP server on 127.0.0.1. Usage: routes.json requests.jsonl port-file"""
import json, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

routes = json.load(open(sys.argv[1]))
log, port_file = sys.argv[2], sys.argv[3]


class Handler(BaseHTTPRequestHandler):
    def answer(self):
        size = int(self.headers.get("content-length") or 0)
        body = self.rfile.read(size).decode("utf-8", "replace")
        try:
            body = json.dumps(json.loads(body), sort_keys=True)
        except ValueError:
            pass
        with open(log, "a") as out:
            out.write(json.dumps({"method": self.command, "path": self.path, "body": body}) + "\n")
        for r in routes:
            if r["method"] == self.command and self.path.split("?")[0] == r["path"]:
                status, data, kind = r["status"], r["body"].encode(), r["content_type"]
                break
        else:
            status, data, kind = 404, b'{"error":"no route"}', "application/json"
        self.send_response(status)
        self.send_header("content-type", kind)
        self.send_header("content-length", str(len(data)))
        self.send_header("connection", "close")
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = answer

    def log_message(self, *args):
        pass


server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
with open(port_file, "w") as out:
    out.write(str(server.server_address[1]))
server.serve_forever()
