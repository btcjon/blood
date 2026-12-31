#!/usr/bin/env python3
"""End-to-end check of blood-engine against a local fake OpenAI (no network, no browser)."""
import base64, hashlib, json, os, stat, subprocess, sys, tempfile, threading, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ENGINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blood-engine")
CLIENT = "oaiapp_test123"
work = tempfile.mkdtemp()
key = os.path.join(work, "key.pem")
subprocess.run(["openssl", "genrsa", "-out", key, "2048"], check=True, capture_output=True)
modulus = subprocess.run(["openssl", "rsa", "-in", key, "-noout", "-modulus"], check=True,
                         capture_output=True, text=True).stdout.strip().split("=")[1]

def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

state = {"mode": "", "stream": "ok", "refreshes": 0, "log": [], "nonce": "", "challenge": ""}

def id_token(issuer):
    claims = {"iss": issuer, "aud": CLIENT, "sub": "user-1", "email": "tester@example.test",
              "exp": int(time.time()) + 3600, "nonce": state["nonce"]}
    if state["mode"] == "wrong_aud": claims["aud"] = "someone-else"
    if state["mode"] == "wrong_nonce": claims["nonce"] = "nope"
    if state["mode"] == "expired": claims["exp"] = int(time.time()) - 600
    if state["mode"] == "wrong_issuer": claims["iss"] = "https://evil.example"
    body = b64(json.dumps({"alg": "RS256", "kid": "k1"}).encode()) + "." + b64(json.dumps(claims).encode())
    sig = subprocess.run(["openssl", "dgst", "-sha256", "-sign", key], input=body.encode(),
                         check=True, capture_output=True).stdout
    if state["mode"] == "bad_signature":
        sig = sig[:-1] + bytes([sig[-1] ^ 1])
    return body + "." + b64(sig)

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    @property
    def issuer(self):
        return "http://127.0.0.1:%d" % self.server.server_port

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        query = dict(urllib.parse.parse_qsl(url.query))
        state["log"].append(("GET", url.path, query, self.headers.get("Authorization", "")))
        if url.path == "/api/accounts/authorize":
            state["nonce"], state["challenge"] = query["nonce"], query["code_challenge"]
            answer = {"code": "code-1", "state": query["state"], "client_id": CLIENT}
            if state["mode"] == "bad_state": answer["state"] = "forged"
            if state["mode"] == "denied": answer = {"error": "access_denied", "state": query["state"]}
            self.send_response(302)
            self.send_header("Location", query["redirect_uri"] + "?" + urllib.parse.urlencode(answer))
            self.end_headers()
        elif url.path == "/.well-known/jwks.json":
            self.send(200, {"keys": [{"kty": "RSA", "kid": "k1", "n": b64(bytes.fromhex(modulus)), "e": "AQAB"}]})
        elif url.path == "/v1/models":
            self.send(200, {"models": [{"slug": "hidden-model", "visibility": "hide"},
                                       {"slug": "model-a", "visibility": "list"},
                                       {"slug": "model-b", "visibility": "list"}]})
        else:
            self.send(404, {})

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
        form = dict(urllib.parse.parse_qsl(raw)) if not raw.startswith("{") else json.loads(raw)
        state["log"].append(("POST", self.path, form, self.headers.get("Authorization", "")))
        if self.path == "/api/accounts/oauth/token":
            if form["grant_type"] == "authorization_code":
                expected = b64(hashlib.sha256(form["code_verifier"].encode()).digest())
                if expected != state["challenge"] or form["client_id"] != CLIENT:
                    return self.send(400, {"error": "invalid_grant"})
                scope = "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"
                if state["mode"] == "no_plan": scope = "openid profile email"
                self.send(200, {"access_token": "AT-secret-1", "refresh_token": "RT-secret-1",
                                "id_token": id_token(self.issuer), "scope": scope,
                                "token_type": "Bearer", "expires_in": 3600})
            else:
                state["refreshes"] += 1
                n = state["refreshes"]
                if form["refresh_token"] != "RT-secret-%d" % n:
                    return self.send(400, {"error": "invalid_grant"})
                self.send(200, {"access_token": "AT-secret-%d" % (n + 1),
                                "refresh_token": "RT-secret-%d" % (n + 1), "expires_in": 3600})
        elif self.path == "/api/accounts/oauth/revoke":
            self.send(200, b"")
        elif self.path == "/v1/responses":
            if state["stream"] == "refused":
                return self.send(429, {"error": {"code": "rate_limited"}})
            events = [{"type": "response.created"},
                      {"type": "response.output_text.delta", "delta": "Hello "},
                      {"type": "response.output_text.delta", "delta": "from the fake \u00e9\u2713"}]
            if state["stream"] == "ok":
                events.append({"type": "response.completed",
                               "response": {"usage": {"input_tokens": 7, "output_tokens": 5}}})
            if state["stream"] == "failed":
                events.append({"type": "response.failed", "response": {"error": {
                    "code": "subscription_sharing_usage_limit_exceeded", "message": "limit reached"}}})
            body = "".join("event: %s\ndata: %s\n\n" % (e["type"], json.dumps(e, ensure_ascii=False))
                           for e in events).encode()
            self.send(200, body, "text/event-stream")
        else:
            self.send(404, {})

server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d" % server.server_port
browser = os.path.join(work, "browser")
with open(browser, "w") as f:
    f.write("#!%s\nimport sys, urllib.request\nurllib.request.urlopen(sys.argv[1]).read()\n" % sys.executable)
os.chmod(browser, 0o755)
home = os.path.join(work, "home")
env = {"HOME": home, "PATH": os.environ["PATH"], "BLOOD_ENGINE_HOME": home,
       "BLOOD_ENGINE_TEST_ISSUER": base, "BLOOD_ENGINE_TEST_API": base + "/v1",
       "BLOOD_ENGINE_BROWSER": browser, "no_proxy": "*"}
auth_file = os.path.join(home, "auth.json")
failures, passed = [], 0

def run(*args):
    p = subprocess.run([ENGINE, *args], env=env, capture_output=True, text=True, timeout=60)
    for secret in ("AT-secret", "RT-secret", "code-1"):
        check("no secret printed by %s" % args[0], secret not in p.stdout + p.stderr, quiet=True)
    return p

def check(name, ok, detail="", quiet=False):
    global passed
    if ok:
        passed += 0 if quiet else 1
    else:
        failures.append("%s %s" % (name, detail))

def saved():
    with open(auth_file) as f:
        return json.load(f)

def calls(path):
    return [c for c in state["log"] if c[1] == path]

p = run("status"); check("signed out at first", p.returncode == 1 and "Not signed in" in p.stdout, p)

for mode, word in [("bad_state", "state"), ("denied", "not approved"), ("bad_signature", "signature"),
                   ("wrong_aud", "another app"), ("wrong_nonce", "match"), ("expired", "expired"),
                   ("wrong_issuer", "issuer"), ("no_plan", "not granted")]:
    state["mode"] = mode
    p = run("login")
    check("rejects " + mode, p.returncode == 1 and word in p.stderr, p.stderr)
    check(mode + " saves nothing", not os.path.exists(auth_file))

state["mode"] = ""
state["log"] = []
p = run("login")
check("login", p.returncode == 0 and "tester@example.test" in p.stdout, p.stderr)
first = calls("/api/accounts/authorize")[0][2]
check("first registration", first["client_id"] == "dynamic_agent_client" and first["agent_name_hint"] == "Blood Engine")
check("host id", first["ext_agent_host_id"].startswith("urn:uuid:") and len(first["ext_agent_host_id"]) == 45, first["ext_agent_host_id"])
check("loopback redirect", first["redirect_uri"].startswith("http://127.0.0.1:") and first["redirect_uri"].endswith("/auth/callback"))
check("pkce and scope", first["code_challenge_method"] == "S256" and "chatgpt.tokens.use.direct" in first["scope"]
      and first["resource"] == "https://api.openai.com/v1")
check("file is owner only", stat.S_IMODE(os.stat(auth_file).st_mode) == 0o600, oct(os.stat(auth_file).st_mode))
check("saved fields", saved()["client_id"] == CLIENT and saved()["subject"] == "user-1")
host = saved()["ext_agent_host_id"]

p = run("models"); check("visible models only", p.stdout == "model-a\nmodel-b\n", p.stdout + p.stderr)

state["log"] = []
p = run("ask", "say", "\"hi\"\n")
check("streamed reply", p.returncode == 0 and p.stdout == "Hello from the fake \u00e9\u2713\n", repr(p.stdout) + p.stderr)
check("usage shown", "[model-a] in=7 out=5" in p.stderr, p.stderr)
sent = calls("/v1/responses")[0]
check("request shape", sent[2] == {"model": "model-a", "input": [{"role": "user", "content": "say \"hi\"\n"}],
                                   "store": False, "stream": True}, sent[2])
check("bearer token", sent[3] == "Bearer AT-secret-1")
check("fresh token is reused", state["refreshes"] == 0)

state["stream"] = "failed"; p = run("ask", "-m", "model-b", "x")
check("usage limit reported", p.returncode == 1 and "usage_limit_exceeded" in p.stderr, p.stderr)
state["stream"] = "cut"; p = run("ask", "-m", "model-b", "x")
check("cut stream is an error", p.returncode == 1 and "without response.completed" in p.stderr, p.stderr)
state["stream"] = "refused"; p = run("ask", "-m", "model-b", "x")
check("refusal reported", p.returncode == 1 and "429" in p.stderr, p.stderr)
state["stream"] = "ok"

def expire():
    doc = saved(); doc["expires_at"] = int(time.time()) + 60
    with open(auth_file, "w") as f:
        json.dump(doc, f)

for n in (1, 2):
    expire(); state["log"] = []
    p = run("ask", "-m", "model-a", "x")
    check("refresh %d" % n, p.returncode == 0 and state["refreshes"] == n
          and calls("/v1/responses")[0][3] == "Bearer AT-secret-%d" % (n + 1), p.stderr)
    check("rotated token saved %d" % n, saved()["refresh_token"] == "RT-secret-%d" % (n + 1))
check("still owner only after refresh", stat.S_IMODE(os.stat(auth_file).st_mode) == 0o600)

state["log"] = []
p = run("logout")
check("logout", p.returncode == 0 and "Signed out." in p.stdout, p.stdout + p.stderr)
check("revoked", calls("/api/accounts/oauth/revoke")[0][2]["token"] == "RT-secret-3")
check("tokens cleared, registration kept", saved()["refresh_token"] == "" and saved()["access_token"] == ""
      and saved()["client_id"] == CLIENT and saved()["ext_agent_host_id"] == host)

state["log"] = []
p = run("login")
again = calls("/api/accounts/authorize")[0][2]
check("returning sign-in reuses registration", p.returncode == 0 and again["client_id"] == CLIENT
      and "agent_name_hint" not in again and again["ext_agent_host_id"] == host, p.stderr)

p = run("logout", "--forget")
check("forget", saved()["client_id"] == "" and saved()["ext_agent_host_id"] == host)

real = dict(env, BLOOD_ENGINE_TEST_ISSUER="http://example.com", BLOOD_ENGINE_TEST_API="http://example.com")
state["log"] = []
p = subprocess.run([ENGINE, "models"], env=real, capture_output=True, text=True, timeout=60)
check("non-loopback override ignored", "not signed in" in p.stderr and not state["log"], p.stderr)

server.shutdown()
print("%d passed, %d failed" % (passed, len(failures)))
for f in failures:
    print("FAIL", f)
sys.exit(1 if failures else 0)
