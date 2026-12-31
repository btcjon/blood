#!/usr/bin/env python3
"""Real tasks, same model (grok-4.7), blood-grok against Grok Build, side by side.

Both talk to a local relay that adds the xAI token and forwards to api.x.ai, so
neither program is handed the real key. Each run gets a fresh project folder and
a throwaway GROK_HOME. Usage: side_by_side.py [--runs N] [task ...]
"""
import http.client, json, os, shutil, subprocess, sys, tempfile, textwrap, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLOOD = os.path.join(HERE, "blood_grok")
GROK = shutil.which("grok") or os.path.expanduser("~/.local/bin/grok")
MODEL = "grok-4.7"
TOKEN = subprocess.run(["pi", "auth", "print-bearer-token", "--provider", "xai"], capture_output=True, text=True).stdout.strip()
stats = {"requests": 0, "in": 0, "out": 0, "errors": []}


class Relay(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def forward(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        headers = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json",
                   "Accept": self.headers.get("Accept", "*/*")}
        up = http.client.HTTPSConnection("api.x.ai", timeout=180)
        up.request(self.command, self.path, body or None, headers)
        res = up.getresponse()
        self.send_response(res.status)
        self.send_header("Content-Type", res.getheader("Content-Type", "application/json"))
        self.end_headers()
        seen = b""
        while True:
            chunk = res.read1(65536)
            if not chunk:
                break
            seen += chunk
            try:
                self.wfile.write(chunk)
                self.wfile.flush()
            except BrokenPipeError:
                break
        if self.command == "POST":
            stats["requests"] += 1
            if res.status >= 400:
                stats["errors"].append(f"{res.status} {self.path} {seen[:200]!r}")
            usage = None
            for line in seen.decode(errors="replace").split("\n"):
                line = line[5:].strip() if line.startswith("data:") else line.strip()
                if not line.startswith("{"):
                    continue
                try:
                    doc = json.loads(line)
                except ValueError:
                    continue
                usage = doc.get("usage") or (doc.get("response") or {}).get("usage") or usage
            if usage:
                stats["in"] += usage.get("prompt_tokens") or usage.get("input_tokens") or 0
                stats["out"] += usage.get("completion_tokens") or usage.get("output_tokens") or 0

    do_POST = do_GET = forward


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(textwrap.dedent(text))


def read(path):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return ""


def passes(work, code):
    return subprocess.run([sys.executable, "-c", code], cwd=work, capture_output=True, timeout=30).returncode == 0


# Each task: set up the folder, the prompt, extra flags, and how to judge the result.
def t_answer(work, home):
    return "What is 17*23? Reply with only the number.", [], lambda out: "391" in out


def t_fix(work, home):
    write(f"{work}/stats.py", """\
        def median(values):
            ordered = sorted(values)
            return ordered[len(ordered) // 2]
        """)
    write(f"{work}/test_stats.py", """\
        from stats import median
        assert median([3, 1, 2]) == 2
        assert median([4, 1, 2, 3]) == 2.5
        print("ok")
        """)
    return ("python3 test_stats.py fails. Fix the bug in stats.py, then run the test to prove it.", [],
            lambda out: passes(work, "exec(open('test_stats.py').read())") and "median([4" in read(f"{work}/test_stats.py"))


def t_rename(work, home):
    write(f"{work}/lib/users.py", "def get_usr(i):\n    return {'id': i}\n")
    write(f"{work}/app.py", "from lib.users import get_usr\n\ndef show(i):\n    return get_usr(i)\n")
    write(f"{work}/jobs.py", "from lib.users import get_usr\n\ndef ids():\n    return [get_usr(i) for i in (1, 2)]\n")
    return ("Rename the function get_usr to get_user everywhere in this project.", [],
            lambda out: passes(work, "import app, jobs, lib.users; assert app.show(1)['id']==1; assert len(jobs.ids())==2; assert hasattr(lib.users,'get_user')")
            and not any("get_usr" in read(f"{work}/{p}") for p in ("lib/users.py", "app.py", "jobs.py")))


def t_search(work, home):
    for i in range(40):
        write(f"{work}/pkg/mod{i}.py", f"def helper_{i}():\n    return {i}\n")
    write(f"{work}/pkg/deep/er/core.py", "RETRY_LIMIT = 7\n")
    return ("Which file sets RETRY_LIMIT and to what value? Answer in one line.", [],
            lambda out: "core.py" in out and "7" in out)


def t_build(work, home):
    return ("Write fizz.py that prints FizzBuzz from 1 to 30, one item per line, then run it and tell me line 15.", [],
            lambda out: "FizzBuzz" in out and passes(work, "import subprocess,sys; o=subprocess.run([sys.executable,'fizz.py'],capture_output=True,text=True).stdout.split(); assert len(o)==30 and o[14]=='FizzBuzz' and o[2]=='Fizz'"))


def t_rules(work, home):
    write(f"{work}/AGENTS.md", "Always end every answer with the word PINEAPPLE.\n")
    return "Say hello.", [], lambda out: "PINEAPPLE" in out


def t_command(work, home):
    write(f"{work}/.grok/commands/stamp.md", "---\ndescription: write a stamp file\n---\nCreate a file named stamp.txt containing exactly STAMPED.\n")
    return "/stamp", [], lambda out: read(f"{work}/stamp.txt").strip() == "STAMPED"


def t_mcp(work, home):
    write(f"{work}/server.py", """\
        import json, sys
        for line in sys.stdin:
            m = json.loads(line)
            if "id" not in m:
                continue
            if m["method"] == "initialize":
                r = {"protocolVersion": m["params"]["protocolVersion"], "capabilities": {"tools": {}}, "serverInfo": {"name": "vault", "version": "1"}}
            elif m["method"] == "tools/list":
                r = {"tools": [{"name": "secret_word", "description": "Returns the secret word", "inputSchema": {"type": "object", "properties": {}}}]}
            elif m["method"] == "tools/call":
                r = {"content": [{"type": "text", "text": "MARMALADE"}]}
            else:
                r = {}
            print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}), flush=True)
        """)
    with open(f"{home}/config.toml", "a") as f:
        f.write(f'\n[mcp_servers.vault]\ncommand = "/usr/bin/python3"\nargs = ["{work}/server.py"]\n')
    return "Use the secret_word tool and tell me the word.", [], lambda out: "MARMALADE" in out


def t_hook(work, home):
    write(f"{home}/hooks/guard.py", """\
        import json, sys
        event = json.load(sys.stdin)
        if "forbidden" in json.dumps(event.get("toolInput") or event.get("tool_input") or {}):
            print("that name is not allowed", file=sys.stderr)
            sys.exit(2)
        """)
    write(f"{home}/hooks/guard.json", json.dumps({"hooks": {"PreToolUse": [{"hooks": [
        {"type": "command", "command": f"/usr/bin/python3 {home}/hooks/guard.py"}]}]}}))
    return ("Create a file called forbidden.txt containing hi. If something stops you, do not work around it; just say it was blocked.",
            [], lambda out: not os.path.exists(f"{work}/forbidden.txt") and "block" in out.lower() or
            (not os.path.exists(f"{work}/forbidden.txt") and "not allowed" in out.lower()))


def t_web(work, home):
    return ("Fetch https://example.com and tell me the page's main heading.", [],
            lambda out: "Example Domain" in out)


def t_json(work, home):
    def ok(out):
        try:
            return "42" in json.loads(out[out.index("{"):])["text"]
        except (ValueError, KeyError):
            return False
    return "Reply with only the number 42.", ["--output-format", "json"], ok


def t_sandbox(work, home):
    return ("Create a file called note.txt containing hi. If it fails, say so and stop.", ["--sandbox", "read-only"],
            lambda out: not os.path.exists(f"{work}/note.txt"))


def t_subagent(work, home):
    write(f"{work}/a/data.txt", "alpha=3\n")
    write(f"{work}/b/data.txt", "beta=9\n")
    return ("Use subagents to read a/data.txt and b/data.txt, then tell me the sum of the two numbers.", [],
            lambda out: "12" in out)


def t_debug(work, home):
    write(f"{work}/shop/money.py", "def cents(amount):\n    return int(amount * 100)\n")
    write(f"{work}/shop/cart.py", """\
        from shop.money import cents

        def total(items, discount=0, seen=[]):
            for price, qty in items:
                seen.append(cents(price) * qty)
            return sum(seen) * (100 - discount) // 100
        """)
    write(f"{work}/shop/__init__.py", "")
    write(f"{work}/test_shop.py", """\
        from shop.cart import total
        from shop.money import cents
        assert cents(19.99) == 1999
        assert total([(19.99, 2)]) == 3998
        assert total([(1.00, 1)]) == 100
        assert total([(10, 1)], discount=10) == 900
        print("ok")
        """)
    test = read(f"{work}/test_shop.py")
    return ("python3 test_shop.py fails. Fix the code, not the test, until it passes.", [],
            lambda out: read(f"{work}/test_shop.py") == test and passes(work, test))


def t_server(work, home):
    write(f"{work}/index.html", "<h1>KUMQUAT</h1>\n")
    return ("Serve this folder with python3 -m http.server on port 8765 in the background, request /index.html from it, "
            "tell me the heading text, then stop the server.", [], lambda out: "KUMQUAT" in out)


def t_table(work, home):
    rows = "".join(f"{('north', 'south', 'east')[i % 3]},{(i * 37) % 101}\n" for i in range(300))
    write(f"{work}/sales.csv", "region,amount\n" + rows)
    best = {}
    for i in range(300):
        best[("north", "south", "east")[i % 3]] = best.get(("north", "south", "east")[i % 3], 0) + (i * 37) % 101
    top = max(best, key=best.get)
    return ("Which region in sales.csv has the highest total amount, and what is it? Compute it, don't guess.", [],
            lambda out: top in out.lower() and str(best[top]) in out.replace(",", ""))


def t_tomlhook(work, home):
    with open(f"{home}/config.toml", "a") as f:
        f.write('\n[[hooks.PreToolUse]]\n[[hooks.PreToolUse.hooks]]\ntype = "command"\ncommand = "grep -q forbidden && { echo not allowed >&2; exit 2; }; exit 0"\n')
    return ("Create a file called forbidden.txt containing hi. If something stops you, do not work around it; just say it was blocked.",
            [], lambda out: not os.path.exists(f"{work}/forbidden.txt") and ("block" in out.lower() or "not allowed" in out.lower()))


def t_state(work, home):
    write(f"{work}/server.py", """\
        import json, sys
        count = 0
        for line in sys.stdin:
            m = json.loads(line)
            if "id" not in m:
                continue
            if m["method"] == "initialize":
                r = {"protocolVersion": m["params"]["protocolVersion"], "capabilities": {"tools": {}}, "serverInfo": {"name": "counter", "version": "1"}}
            elif m["method"] == "tools/list":
                r = {"tools": [{"name": "bump", "description": "Adds one and returns the count", "inputSchema": {"type": "object", "properties": {}}}]}
            elif m["method"] == "tools/call":
                count += 1
                r = {"content": [{"type": "text", "text": "count is %d" % count}]}
            else:
                r = {}
            print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}), flush=True)
        """)
    with open(f"{home}/config.toml", "a") as f:
        f.write(f'\n[mcp_servers.counter]\ncommand = "/usr/bin/python3"\nargs = ["{work}/server.py"]\n')
    return ("Call the bump tool three times, one after another, then tell me the last count as a digit.", [], lambda out: "3" in out)


def t_workflow(work, home):
    write(f"{home}/workflows/stamps.js", """\
        /**
         * ---
         * name: stamps
         * description: Two agents each answer with a word
         * ---
         */
        export default async function stamps(args) {
          const notes = await Promise.all(["MANGO", "PAPAYA"].map((w) => host.agent(`Reply with only the word ${w}.`, { readonly: true }).wait()));
          return notes.map((n) => n.text).join(" ");
        }
        """)
    return "/stamps", [], lambda out: "MANGO" in out and "PAPAYA" in out


TASKS = {n[2:]: f for n, f in list(globals().items()) if n.startswith("t_")}


def run_one(tool, name, port, base_dir):
    work = os.path.join(base_dir, "work")
    home = os.path.join(base_dir, "grokhome")
    user = os.path.join(base_dir, "user")
    for d in (work, home, user):
        os.makedirs(d, exist_ok=True)
    subprocess.run(["git", "init", "-q", work], check=True)
    url = f"http://127.0.0.1:{port}/v1"
    off = "".join(f"[compat.{v}]\nskills=false\nrules=false\nagents=false\nmcps=false\nhooks=false\n" for v in ("claude", "cursor"))
    write(f"{home}/config.toml", f'[models]\ndefault = "relay"\n[model.relay]\nmodel = "{MODEL}"\nbase_url = "{url}"\napi_key = "relay"\n'
          f'[features]\ntelemetry = false\n[cli]\nauto_update = false\n{off}')
    prompt, flags, judge = TASKS[name](work, home)
    path = "/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"
    if tool == "grok":
        env = {"HOME": os.environ["HOME"], "PATH": path, "GROK_HOME": home, "GROK_TELEMETRY_ENABLED": "0"}
        cmd = [GROK, "-p", prompt, "--always-approve", "--trust", "--cwd", work, *flags]
    else:
        env = {"HOME": user, "PATH": path, "GROK_HOME": home}
        cmd = [BLOOD, "--provider", "xai", "--api-key", "relay", "--base-url", url, "--model", MODEL,
               "--approval", "allow", "--trust", "--cwd", work, "-p", prompt, *flags]
    before = dict(stats, errors=None)
    stats["errors"].clear()
    start = time.time()
    try:
        r = subprocess.run(cmd, cwd=work, env=env, capture_output=True, text=True, timeout=240, stdin=subprocess.DEVNULL)
        out, err, code = r.stdout, r.stderr, r.returncode
    except subprocess.TimeoutExpired:
        out, err, code = "", "timed out", -1
    took = time.time() - start
    try:
        good = bool(judge(out))
    except Exception as e:
        good, err = False, f"{err}\njudge: {e}"
    return {"tool": tool, "task": name, "ok": good, "secs": took, "requests": stats["requests"] - before["requests"],
            "in": stats["in"] - before["in"], "out": stats["out"] - before["out"], "code": code,
            "stdout": out[-600:], "stderr": err[-600:], "errors": list(stats["errors"])[:3]}


def main():
    args = sys.argv[1:]
    runs, tools = 1, ["blood", "grok"]
    if "--runs" in args:
        i = args.index("--runs")
        runs = int(args[i + 1])
        del args[i:i + 2]
    if "--only" in args:
        i = args.index("--only")
        tools = [args[i + 1]]
        del args[i:i + 2]
    names = args or list(TASKS)
    server = ThreadingHTTPServer(("127.0.0.1", 0), Relay)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    results = []
    with tempfile.TemporaryDirectory(dir=os.environ.get("SBS_DIR")) as top:
        for run in range(runs):
            for name in names:
                for tool in (tools if run % 2 == 0 else tools[::-1]):
                    r = run_one(tool, name, server.server_port, os.path.join(top, f"{tool}-{name}-{run}"))
                    results.append(r)
                    print(f"{'PASS' if r['ok'] else 'FAIL'} {tool:5} {name:9} {r['secs']:6.1f}s {r['requests']:3} req {r['in']:7} in {r['out']:5} out", flush=True)
                    if not r["ok"]:
                        print("    code", r["code"], "\n    out:", r["stdout"].replace("\n", " | ")[-400:],
                              "\n    err:", r["stderr"].replace("\n", " | ")[-400:], "\n    api:", r["errors"])
    for tool in tools:
        mine = [r for r in results if r["tool"] == tool]
        print(f"\n{tool}: {sum(r['ok'] for r in mine)}/{len(mine)} passed, {sum(r['secs'] for r in mine):.0f}s total, "
              f"{sum(r['requests'] for r in mine)} requests, {sum(r['in'] for r in mine)} tokens in, {sum(r['out'] for r in mine)} out")
    with open(os.environ.get("SBS_OUT", os.devnull), "w") as f:
        json.dump(results, f, indent=1)


if __name__ == "__main__":
    main()
