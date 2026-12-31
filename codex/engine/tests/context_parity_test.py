#!/usr/bin/env python3
"""Compares config.blood and context.blood with what the installed `codex` sends a model.

Each case builds a temporary HOME, CODEX_HOME and repository, runs `codex exec` against a
fake Responses API on 127.0.0.1, then runs a throwaway Blood package over the same folders.
Nothing outside the temporary folder is read from or written to the user's Codex setup.

    python3 -I context_parity_test.py [-k SUBSTRING]

BLOOD overrides the compiler path.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ENGINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLOOD = os.environ.get("BLOOD") or os.path.expanduser(
    "~/Projects/ruddir-blood/lab/toolchains/blood-0.0.26/blood")

RUNNER = r'''
priv fn strings(items: [str]) -> str {
    let parts: Vec<str> = []
    for item in items { parts.push(quote(item)) }
    let inner = std.text.join(parts, ",")
    "[$inner]"
}

priv fn say(text: str) needs { std.sys.Stdio } {
    let bytes = std.bytes.of_str(text)
    std.sys.Stdio.write_out(bytes.view_of()) catch { _ => {} }
}

priv fn run(args: [str]) needs { ExecSys, std.sys.Fs, std.sys.Process, std.sys.Stdio } {
    let mode = args[0u64].clone()
    if mode == "write" {
        say(cfg_write_value(args[1u64], args[2u64]))
        return
    }
    let cwd = args[1u64].clone()
    let profile = args[2u64].clone()
    let overrides: Vec<str> = []
    let i: u64 = 3u64
    while i < args.len() {
        overrides.push(args[i].clone())
        i += 1u64
    }
    let c = cfg_load(cwd, profile, overrides.view_of())
    let fields: Vec<str> = []
    let error = quote(cfg_check(cwd, profile, overrides.view_of()))
    fields.push("\"error\":$error")
    let model = quote(c.model)
    fields.push("\"model\":$model")
    let effort = quote(c.effort)
    fields.push("\"effort\":$effort")
    let summary = quote(c.reasoning_summary)
    fields.push("\"summary\":$summary")
    let verbosity = quote(c.verbosity)
    fields.push("\"verbosity\":$verbosity")
    let search = quote(c.web_search)
    fields.push("\"web_search\":$search")
    let base = quote(ctx_base_instructions(c))
    fields.push("\"base\":$base")
    let developer = strings(ctx_developer_texts(c, cwd).view_of())
    fields.push("\"developer\":$developer")
    let user = strings(ctx_user_texts(c, cwd).view_of())
    fields.push("\"user\":$user")
    let skills: Vec<str> = []
    for skill in ctx_skills(cwd) {
        let name = quote(skill.name)
        let description = quote(skill.description)
        let scope = quote(skill.scope)
        let enabled = skill.enabled
        skills.push("{\"name\":$name,\"description\":$description,\"scope\":$scope,\"enabled\":$enabled}")
    }
    let skill_list = std.text.join(skills, ",")
    fields.push("\"skills\":[$skill_list]")
    let mcp = c.mcp_servers_json.clone()
    fields.push("\"mcp\":$mcp")
    let hooks = c.hooks_json.clone()
    fields.push("\"hooks\":$hooks")
    let raw = c.raw_json.clone()
    fields.push("\"raw\":$raw")
    let body = std.text.join(fields, ",")
    say("{$body}")
}

pub fn main() {
    provide { std.sys.Host, ExecSys } {
        let args = std.os.args()
        run(args.view_of())
    }
}
'''

PACKAGE = '''Package {
    name: "runner"
    entry: "main"
    toolchain: "0.0.26"
    ffi: Ffi { symbols: ["bx_*"], common: Link { c_sources: ["c_src/exec.c"] } }
    deps: [Dep { name: "toml", source: .Blood }]
}
'''

REQUESTS = []


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        length = int(self.headers.get("content-length", 0))
        REQUESTS.append(json.loads(self.rfile.read(length)))
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.end_headers()
        usage = {"input_tokens": 1, "input_tokens_details": None, "output_tokens": 1,
                 "output_tokens_details": None, "total_tokens": 2}
        for event in (
                {"type": "response.created", "response": {"id": "r"}},
                {"type": "response.output_item.done", "item": {
                    "type": "message", "role": "assistant", "id": "m",
                    "content": [{"type": "output_text", "text": "ok"}]}},
                {"type": "response.completed", "response": {"id": "r", "usage": usage}}):
            self.wfile.write(("data: %s\n\n" % json.dumps(event)).encode())


def build(root):
    package = os.path.join(root, "runner")
    os.makedirs(package)
    for name in ("config.blood", "context.blood", "util.blood", "exec.blood", "json.blood"):
        shutil.copy(os.path.join(ENGINE, name), package)
    os.makedirs(os.path.join(package, "c_src"))
    shutil.copy(os.path.join(ENGINE, "c_src", "exec.c"), os.path.join(package, "c_src"))
    files = {"package.blood": PACKAGE, "main.blood": RUNNER,
             "stub.blood": "pub enum AuthError { Bad { message: str } }\n"}
    for name, text in files.items():
        with open(os.path.join(package, name), "w") as out:
            out.write(text)
    env = dict(os.environ, BLOOD_TOOLCHAIN="local")
    binary = os.path.join(root, "runner.bin")
    for command in (["pkg", "lock"], ["check"], ["build", "main", "-o", binary]):
        done = subprocess.run([BLOOD, *command], cwd=package, env=env, capture_output=True, text=True)
        if done.returncode:
            sys.exit("blood %s failed:\n%s%s" % (command[0], done.stdout, done.stderr))
    return binary


class Case:
    """One temporary setup. `@T` in file text, config and overrides is the case folder."""

    def __init__(self, root, port, binary, name, config="", files=None, overrides=(), profile="",
                 cwd="w", model="fake-model", env=None, git=True):
        self.name, self.binary, self.profile = name, binary, profile
        self.top = os.path.realpath(tempfile.mkdtemp(dir=root))
        for folder in ("w", "home", "ch"):
            os.makedirs(os.path.join(self.top, folder))
        if git:
            subprocess.run(["git", "init", "-q", os.path.join(self.top, "w")], check=True)
        self.cwd = os.path.join(self.top, cwd)
        os.makedirs(self.cwd, exist_ok=True)
        for path, text in (files or {}).items():
            self.put(path, text)
        head = 'model_provider="fake"\n' + ('model="%s"\n' % model if model else "")
        tail = ('\n[model_providers.fake]\nname="fake"\nwire_api="responses"\n'
                'base_url="http://127.0.0.1:%d/v1"\nrequest_max_retries=0\nstream_max_retries=0\n'
                '[features]\nplugins=false\n' % port)
        self.put("ch/config.toml", head + config + tail)
        self.overrides = [self.fill(item) for item in overrides]
        self.env = {"HOME": self.top + "/home", "CODEX_HOME": self.top + "/ch",
                    "PATH": os.environ["PATH"], "TERM": "xterm-256color", "SHELL": "/bin/zsh"}
        self.env.update(env or {})

    def fill(self, text):
        return text.replace("@T", self.top)

    def put(self, path, text):
        full = os.path.join(self.top, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as out:
            out.write(self.fill(text))

    def codex(self):
        command = ["codex", "exec", "--skip-git-repo-check"]
        if self.profile:
            command += ["-p", self.profile]
        for item in self.overrides:
            command += ["-c", item]
        before = len(REQUESTS)
        done = subprocess.run(command + ["hello"], cwd=self.cwd, env=self.env, capture_output=True,
                              text=True, timeout=90, stdin=subprocess.DEVNULL)
        if len(REQUESTS) == before:
            raise AssertionError("codex sent nothing:\n" + done.stderr[-1500:])
        return REQUESTS[before]

    def ours(self):
        done = subprocess.run([self.binary, "load", self.cwd, self.profile, *self.overrides],
                              env=self.env, capture_output=True, text=True, timeout=30)
        if done.returncode:
            raise AssertionError("runner failed (%d): %s" % (done.returncode, done.stderr[-1500:]))
        return json.loads(done.stdout)

    def write(self, key, value):
        done = subprocess.run([self.binary, "write", key, json.dumps(value)],
                              env=self.env, capture_output=True, text=True, timeout=30)
        if done.returncode:
            raise AssertionError("runner failed (%d): %s" % (done.returncode, done.stderr[-1500:]))
        return done.stdout


def texts(request, role):
    return [part["text"] for item in request["input"] if item.get("role") == role
            for part in item.get("content", []) if "text" in part]


def same(label, codex, ours):
    if codex != ours:
        at = 0
        if isinstance(codex, str) and isinstance(ours, str):
            while at < min(len(codex), len(ours)) and codex[at] == ours[at]:
                at += 1
            codex, ours = codex[max(0, at - 120):at + 200], ours[max(0, at - 120):at + 200]
        raise AssertionError("%s differs at %d\n  codex: %r\n  ours:  %r" % (label, at, codex, ours))


def compare(case, expect_instructions=False):
    request, ours = case.codex(), case.ours()
    same("error", "", ours["error"])
    same("model", request["model"], ours["model"])
    reasoning = request.get("reasoning") or {}
    same("effort", reasoning.get("effort", ""), ours["effort"])
    same("summary", reasoning.get("summary", "none"), ours["summary"])
    same("verbosity", (request.get("text") or {}).get("verbosity", ""), ours["verbosity"])
    searches = [tool for tool in request.get("tools", []) if tool.get("type") == "web_search"]
    if request["model"] == "fake-model":
        codex_search = "disabled" if not searches else (
            "live" if searches[0]["external_web_access"] else "cached")
        same("web_search", codex_search, ours["web_search"])

    developer = texts(request, "developer")
    # The base instructions are `instructions`, or for some models the first developer message.
    base = request.get("instructions") or next(
        (text for i, text in enumerate(developer)
         if text.startswith("You are ") or (expect_instructions and i == 0)), "")
    if expect_instructions:
        same("base instructions", base, ours["base"])
    else:
        assert ours["base"].startswith("You are Blood Engine"), ours["base"][:80]
        assert "Codex" not in ours["base"], "base instructions mention Codex"
    # Messages about tools this engine does not have are left out.
    wanted = [text for text in developer
              if text != base and not text.startswith(("<tools>", "<multi_agent", "<model_switch>"))]
    wanted = ["\n".join(line for line in text.split("\n") if not line.startswith("- imagegen: "))
              if text.startswith("<skills_instructions>") else text for text in wanted]
    same("developer message count", len(wanted), len(ours["developer"]))
    for codex_text, our_text in zip(wanted, ours["developer"]):
        same("developer text %s" % codex_text[:30].split("\n")[0], codex_text, our_text)
    user = [text for text in texts(request, "user") if text != "hello"]
    same("user message count", len(user), len(ours["user"]))
    for codex_text, our_text in zip(user, ours["user"]):
        same("user text %s" % codex_text[:25], codex_text, our_text)
    return ours


def skill(name, description="Does a thing."):
    return "---\nname: %s\ndescription: %s\n---\nbody\n" % (name, description)


def trust(level="trusted"):
    return '[projects."@T/w"]\ntrust_level="%s"\n' % level


WW = 'sandbox_mode="workspace-write"\n'
RULES = ('prefix_rule(\n    pattern = ["git", "push"],\n    decision = "allow",\n'
         '    justification = "why, (really)",\n)\n'
         '# prefix_rule(pattern=["commented"])\n'
         'prefix_rule(pattern=["make"])\n'
         'prefix_rule(pattern=["zz", ["x", "y"]], decision="allow")\n'
         'prefix_rule(pattern=["ask"], decision="prompt")\n'
         'prefix_rule(pattern=["rm"], decision="forbidden")\n'
         'prefix_rule(pattern=["q\\"uote"])\n')
PROJECT_CONFIG = ('model="project-model"\nmodel_provider="not-there"\n'
                  'developer_instructions="FROM PROJECT"\nsandbox_mode="danger-full-access"\n'
                  'model_instructions_file="base.md"\n')

CASES = {
    "defaults": {},
    "AGENTS in the repository": {"files": {"w/AGENTS.md": "PROJECT-RULE-ONE\n"}},
    "read-only never": {"overrides": ['approval_policy="never"']},
    "workspace-write on-request": {"config": WW},
    "workspace-write never": {"config": WW + 'approval_policy="never"\n'},
    "full access on-request": {"config": 'sandbox_mode="danger-full-access"\n'},
    "full access never": {"overrides": ['sandbox_mode="danger-full-access"', "approval_policy=never"]},
    "network, roots, no temp": {"config": WW + '[sandbox_workspace_write]\nnetwork_access=true\n'
                                'writable_roots=["@T/extra", "/usr/local/zz", "rel", "~/h", "/var/zz/"]\n'
                                'exclude_tmpdir_env_var=true\nexclude_slash_tmp=true\n'},
    "TMPDIR root": {"config": WW, "env": {"TMPDIR": "/private/tmp/context-parity-tmp/"}},
    "single root": {"config": WW + "[sandbox_workspace_write]\nexclude_slash_tmp=true\n"},
    "escaping in paths": {"config": WW, "cwd": "w/a&b<c>"},
    "trusted project default": {"config": trust()},
    "untrusted project": {"config": trust("untrusted")},
    "trust from a subfolder": {"config": trust(), "cwd": "w/a/b",
                               "files": {"w/.codex/config.toml": 'developer_instructions="ROOT"\n',
                                         "w/a/.codex/config.toml": 'developer_instructions="SUB"\n'}},
    "project config ignored when untrusted": {
        "files": {"w/.codex/config.toml": PROJECT_CONFIG, "w/.codex/base.md": "BASE\n"}},
    "auto reviewer": {"config": 'approvals_reviewer="auto_review"\n', "files": {"ch/rules/a.rules": RULES}},
    "approved prefixes": {"files": {"ch/rules/default.rules": RULES}},
    "approved prefixes, writable": {
        "config": WW + trust(), "files": {"ch/rules/a.rules": RULES,
                                          "w/.codex/rules/b.rules": 'prefix_rule(pattern=["gh"])\n'}},
    "granular approvals": {"overrides": [
        "approval_policy={granular={sandbox_approval=true,rules=false,mcp_elicitations=true}}"],
        "files": {"ch/rules/a.rules": RULES}},
    "on-failure": {"overrides": ['approval_policy="on-failure"']},
    "developer instructions": {"overrides": ['developer_instructions="DEV ONE"']},
    "unquoted override": {"overrides": ["developer_instructions=plain words here"]},
    "AGENTS layers": {"cwd": "w/a/b", "config": 'project_doc_fallback_filenames=["CLAUDE.md"]\n',
                      "files": {"ch/AGENTS.md": "GLOBAL\n\n", "w/AGENTS.md": "ROOT\n",
                                "w/a/AGENTS.md": "A-LEVEL", "w/a/AGENTS.override.md": "A-OVERRIDE\n",
                                "w/a/b/CLAUDE.md": "FALLBACK\n"}},
    "global AGENTS only": {"files": {"ch/AGENTS.md": "GLOBAL\n"}},
    "global override": {"files": {"ch/AGENTS.md": "GLOBAL\n", "ch/AGENTS.override.md": "OVER\n",
                                  "w/AGENTS.md": "  \n"}},
    "empty project override": {"files": {"w/AGENTS.override.md": "", "w/AGENTS.md": "MAIN\n"}},
    "AGENTS byte limit": {"cwd": "w/a/b", "overrides": ["project_doc_max_bytes=15"],
                          "files": {"ch/AGENTS.md": "GLOBALGLOBAL\n", "w/AGENTS.md": "ROOT567890\n",
                                    "w/a/AGENTS.md": "SUBSUBSUB\n", "w/a/b/AGENTS.md": "DEEP\n"}},
    "AGENTS limit zero": {"overrides": ["project_doc_max_bytes=0"],
                          "files": {"ch/AGENTS.md": "GLOBAL\n", "w/AGENTS.md": "ROOT\n"}},
    "no repository": {"git": False, "cwd": "w/a",
                      "files": {"w/AGENTS.md": "ROOT\n", "w/a/AGENTS.md": "SUB\n"}},
    "custom root marker": {"git": False, "cwd": "w/a", "config": 'project_root_markers=[".hg"]\n',
                           "files": {"w/.hg": "", "w/AGENTS.md": "ROOT\n", "w/a/AGENTS.md": "SUB\n"}},
    "other time zone": {"env": {"TZ": "Pacific/Kiritimati"}},
    "sections turned off": {"config": "include_permissions_instructions=false\n"
                            "include_environment_context=false\n[skills]\ninclude_instructions=false\n"},
    "skills": {"cwd": "w/a/b", "files": {
        "ch/skills/zeta/SKILL.md": skill("zeta"),
        "ch/skills/nest/deep/er/SKILL.md": skill("nested", '"Quoted: nested"'),
        "ch/skills/folded/SKILL.md": "---\nname: folded\ndescription: >\n  one\n  two\n---\n",
        "ch/skills/noname/SKILL.md": "---\ndescription: No name\n---\n",
        "ch/skills/nodesc/SKILL.md": "---\nname: nodesc\n---\n",
        "ch/skills/nofront/SKILL.md": "hello\n",
        "ch/skills/.hidden/h/SKILL.md": skill("hidden"),
        "ch/skills/dup/SKILL.md": skill("dup"),
        "home/.agents/skills/dup/SKILL.md": skill("dup"),
        "w/.agents/skills/one/SKILL.md": skill("repo-agents"),
        "w/.codex/skills/two/SKILL.md": skill("repo-codex"),
        "w/a/.codex/skills/three/SKILL.md": skill("mid-codex"),
        "w/a/b/.agents/skills/four/SKILL.md": skill("leaf-agents")}},
    "skills disabled": {"config": '[[skills.config]]\npath="@T/ch/skills/zeta/SKILL.md"\nenabled=false\n'
                        '[[skills.config]]\nname="yy"\nenabled=false\n',
                        "files": {"ch/skills/%s/SKILL.md" % n: skill(n) for n in ("zeta", "yy", "xx")}},
    "bundled skills off": {"config": "[skills.bundled]\nenabled=false\n",
                           "files": {"ch/skills/zeta/SKILL.md": skill("zeta")}},
    "web search live": {"config": 'web_search="live"\n'},
    "web search off": {"config": 'web_search="disabled"\n'},
    "cached search, full access": {"config": 'web_search="cached"\nsandbox_mode="danger-full-access"\n'},
    "reasoning knobs": {"model": "gpt-6.1-sol", "config": 'model_reasoning_effort="high"\n'
                        'model_reasoning_summary="detailed"\nmodel_verbosity="high"\n'},
    "reasoning knobs, unknown model": {"config": 'model_reasoning_effort="high"\n'
                                       'model_reasoning_summary="none"\nmodel_verbosity="high"\n'},
    "no model set": {"model": ""},
    "gpt-6.1-sol defaults": {"model": "gpt-6.1-sol"},
    "gpt-5.6-terra defaults": {"model": "gpt-5.6-terra"},
    "profile and override": {"profile": "p1", "overrides": ["model_reasoning_effort=medium"],
                             "config": 'developer_instructions="USER"\n' + WW,
                             "files": {"ch/p1.config.toml": 'model="profile-model"\n'
                                       'model_reasoning_effort="low"\nsandbox_mode="read-only"\n'
                                       'developer_instructions="PROFILE"\n'}},
    "project over profile, override over project": {
        "profile": "p1", "config": trust(), "overrides": ['developer_instructions="FLAG"'],
        "files": {"ch/p1.config.toml": 'model="profile-model"\ndeveloper_instructions="PROFILE"\n',
                  "w/.codex/config.toml": 'model="project-model"\ndeveloper_instructions="PROJECT"\n'}},
}

# Cases whose base instructions come from a file, so they must match codex's exactly.
INSTRUCTION_CASES = {
    "trusted project config": {"config": trust(), "files": {
        "w/.codex/config.toml": PROJECT_CONFIG, "w/.codex/base.md": "BASE FROM PROJECT\n"}},
    "instructions file override": {"overrides": ['model_instructions_file="@T/i.md"'],
                                   "files": {"i.md": "\nFROM A FLAG\n\n"}},
}


def extras(make):
    """Behaviour codex cannot show in a request."""

    def write_keeps_comments():
        case = make("write")
        path = case.top + "/ch/config.toml"
        case.put("ch/config.toml", '# top note\nmodel = "a" # keep me\n\n[tui]\n# about theme\ntheme = "x"\n')
        for key, value in (("model", "b"), ("model_reasoning_effort", "high"), ("tui.theme", None),
                           ('projects."/a/b.c".trust_level', "trusted"),
                           ("mcp_servers.demo", {"command": "run", "args": ["-v"], "env": {"K": "v"}}),
                           ("notify", ["say", "done"])):
            same("write %s" % key, "", case.write(key, value))
        same("replace table", "", case.write("mcp_servers.demo", {"url": "http://x"}))
        with open(path) as handle:
            text = handle.read()
        for comment in ("# top note", "# keep me", "# about theme"):
            assert comment in text, "lost %r in\n%s" % (comment, text)
        same("written config", {
            "model": "b", "model_reasoning_effort": "high", "tui": {},
            "projects": {"/a/b.c": {"trust_level": "trusted"}},
            "mcp_servers": {"demo": {"url": "http://x"}}, "notify": ["say", "done"],
        }, case.ours()["raw"])
        assert case.write("model", "c\n[x]") == "", "a string with a newline must be quoted"
        same("newline value", "c\n[x]", case.ours()["raw"]["model"])
        assert case.write("", 1), "an empty key path must be refused"
        case.put("ch/config.toml", "not toml [")
        assert case.write("model", "z"), "a broken file must not be rewritten"
        with open(path) as handle:
            same("broken file untouched", "not toml [", handle.read())

    def tables_and_errors():
        case = make("tables", config=trust() + '[mcp_servers.u]\ncommand="u"\n'
                    '[[hooks.Stop]]\n[[hooks.Stop.hooks]]\ntype="command"\ncommand="user"\n',
                    files={"w/.codex/config.toml": '[mcp_servers.p]\ncommand="p"\n',
                           "w/.codex/hooks.json": json.dumps({"hooks": {"Stop": [
                               {"hooks": [{"type": "command", "command": "project"}]}]}})})
        ours = case.ours()
        same("mcp servers", {"u": {"command": "u"}, "p": {"command": "p"}}, ours["mcp"])
        same("hooks", ["user", "project"], [g["hooks"][0]["command"] for g in ours["hooks"]["Stop"]])
        same("raw model", "fake-model", ours["raw"]["model"])
        assert "imagegen" not in [s["name"] for s in ours["skills"] if s["enabled"]]
        case.put("ch/config.toml", "model = [")
        assert "cannot parse" in case.ours()["error"]
        case.profile = "missing"
        case.put("ch/config.toml", "")
        assert "not found" in case.ours()["error"]

    return {"cfg_write_value": write_keeps_comments, "mcp, hooks, errors": tables_and_errors}


def main():
    only = sys.argv[sys.argv.index("-k") + 1] if "-k" in sys.argv else ""
    server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as root:
        root = os.path.realpath(root)
        binary = build(root)

        def make(name, **options):
            return Case(root, server.server_address[1], binary, name, **options)

        tests = {}
        for name, options in CASES.items():
            tests[name] = lambda name=name, options=options: compare(make(name, **options))
        for name, options in INSTRUCTION_CASES.items():
            tests[name] = lambda name=name, options=options: compare(make(name, **options), True)
        tests.update(extras(make))
        tests = {name: test for name, test in tests.items() if only in name}
        passed = 0
        for name, test in tests.items():
            try:
                test()
                passed += 1
                print("ok    %s" % name, flush=True)
            except AssertionError as error:
                print("FAIL  %s\n      %s" % (name, error), flush=True)
        server.shutdown()
        print("%d/%d passed" % (passed, len(tests)))
        sys.exit(0 if tests and passed == len(tests) else 1)


if __name__ == "__main__":
    main()
