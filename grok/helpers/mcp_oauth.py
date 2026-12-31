#!/usr/bin/env python3
"""OAuth sign-in for remote MCP servers (discovery, client registration, PKCE).

login <creds-file> <server-url>   opens the browser and saves the tokens
token <creds-file> <server-url>   prints a current access token, or nothing
logout <creds-file> <server-url>
"""
import base64, hashlib, http.server, json, os, secrets, subprocess, sys, time, urllib.error, urllib.parse, urllib.request


def fetch(url, data=None, headers=None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "blood-grok", "Accept": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as res:
        return json.loads(res.read())


def try_fetch(url):
    try:
        return fetch(url)
    except (urllib.error.URLError, ValueError):
        return None


def safe(url):
    u = urllib.parse.urlparse(url)
    if u.scheme != "https" and u.hostname not in ("127.0.0.1", "localhost", "::1"):
        raise SystemExit(f"refusing a sign-in address that is not https: {url}")
    return url


def well_known(base, name):
    u = urllib.parse.urlparse(base)
    root = f"{u.scheme}://{u.netloc}"
    path = u.path.rstrip("/")
    return [f"{root}/.well-known/{name}{path}", f"{root}/.well-known/{name}", f"{root}{path}/.well-known/{name}"]


def discover(url):
    resource = None
    for candidate in well_known(url, "oauth-protected-resource"):
        resource = try_fetch(candidate)
        if resource:
            break
    issuer = ((resource or {}).get("authorization_servers") or [url])[0]
    for name in ("oauth-authorization-server", "openid-configuration"):
        for candidate in well_known(issuer, name):
            meta = try_fetch(candidate)
            if meta and "authorization_endpoint" in meta:
                return resource or {}, meta
    raise SystemExit("this server does not say how to sign in")


def load(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd = os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f)
    os.replace(path + ".new", path)


def token_request(endpoint, fields):
    return fetch(safe(endpoint), urllib.parse.urlencode(fields).encode(), {"Content-Type": "application/x-www-form-urlencoded"})


def remember(creds, url, entry, tokens):
    entry["access_token"] = tokens["access_token"]
    entry["refresh_token"] = tokens.get("refresh_token", entry.get("refresh_token", ""))
    entry["expires_at"] = time.time() + tokens.get("expires_in", 3600) - 60
    creds[url] = entry


def login(path, url, pinned):
    resource, meta = discover(url)
    got = {}

    class Callback(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            query = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
            if "code" in query or "error" in query:
                got.update(query)
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"Sign-in received. You can close this tab.")

    host = pinned.get("redirectHost") or "127.0.0.1"
    if host not in ("127.0.0.1", "localhost"):
        raise SystemExit("redirectHost must be 127.0.0.1 or localhost")
    server = http.server.HTTPServer(("127.0.0.1", int(pinned.get("callbackPort") or 0)), Callback)
    redirect = f"http://{host}:{server.server_port}/callback"
    if not pinned.get("clientId") and "registration_endpoint" not in meta:
        raise SystemExit("this server does not allow new clients to register; set oauth.clientId")
    client = {"client_id": pinned["clientId"]} if pinned.get("clientId") else fetch(safe(meta["registration_endpoint"]), json.dumps({
        "client_name": "blood-grok", "redirect_uris": [redirect], "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"],
    }).encode(), {"Content-Type": "application/json"})
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).decode().rstrip("=")
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    state = secrets.token_urlsafe(24)
    params = {"response_type": "code", "client_id": client["client_id"], "redirect_uri": redirect, "state": state,
              "code_challenge": challenge, "code_challenge_method": "S256", "resource": resource.get("resource", url)}
    if resource.get("scopes_supported"):
        params["scope"] = " ".join(resource["scopes_supported"])
    address = safe(meta["authorization_endpoint"]) + ("&" if "?" in meta["authorization_endpoint"] else "?") + urllib.parse.urlencode(params)
    print(f"Sign in in your browser:\n{address}", file=sys.stderr, flush=True)
    opener = os.environ.get("BLOOD_GROK_BROWSER", "/usr/bin/open")
    subprocess.Popen([opener, address], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    server.timeout = 5
    end = time.time() + 300
    while not got and time.time() < end:
        server.handle_request()
    if "code" not in got or got.get("state") != state:
        raise SystemExit(f"sign-in did not finish: {got.get('error', 'no answer')}")
    entry = {"client_id": client["client_id"], "token_endpoint": meta["token_endpoint"]}
    tokens = token_request(meta["token_endpoint"], {
        "grant_type": "authorization_code", "code": got["code"], "redirect_uri": redirect,
        "client_id": client["client_id"], "code_verifier": verifier, "resource": resource.get("resource", url)})
    creds = load(path)
    remember(creds, url, entry, tokens)
    save(path, creds)
    print("signed in")


def token(path, url):
    creds = load(path)
    entry = creds.get(url)
    if not entry:
        return
    if time.time() >= entry["expires_at"] and entry.get("refresh_token"):
        try:
            tokens = token_request(entry["token_endpoint"], {
                "grant_type": "refresh_token", "refresh_token": entry["refresh_token"], "client_id": entry["client_id"]})
        except (urllib.error.URLError, ValueError):
            return
        remember(creds, url, entry, tokens)
        save(path, creds)
    if time.time() < entry["expires_at"]:
        print(entry["access_token"])


def main():
    command, path, url = sys.argv[1], sys.argv[2], sys.argv[3]
    if command == "login":
        login(path, safe(url), json.loads(sys.argv[4]) if len(sys.argv) > 4 else {})
    elif command == "token":
        token(path, url)
    elif command == "logout":
        creds = load(path)
        if creds.pop(url, None):
            save(path, creds)
        print("signed out")


if __name__ == "__main__":
    main()
