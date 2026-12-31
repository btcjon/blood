#!/usr/bin/env python3
"""apply_patch.blood against the installed official `codex`, with no OpenAI usage.

The same patches run through real `codex exec` (a fake Responses API on localhost, temporary
HOME and CODEX_HOME) and through a throwaway Blood runner holding a copy of apply_patch.blood.
Resulting files and the tool output text must be identical; only wall times and the temporary
folder names are normalised. Skips when `codex` or the Blood toolchain is missing.
"""

from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import random
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading

ROOT = Path(__file__).resolve().parent.parent
CODEX = os.environ.get("BLOOD_CODEX_TEST_CODEX") or shutil.which("codex")
BLOOD = os.environ.get("BLOOD_BIN") or os.path.expanduser(
    "~/Projects/ruddir-blood/lab/toolchains/blood-0.0.26/blood")

RUNNER = r'''
@derive(std.Json)
struct Case { mode: str, cwd: str, text: str }

@derive(std.Json)
struct Change { path: str, kind: str, move_to: str, diff: str, item: str }

@derive(std.Json)
struct Answer { found: bool, workdir: str, ok: bool, output: str, files: Vec<Change> }

priv fn answer(case: Case) -> Answer needs { std.sys.Fs } {
    let patch = case.text.clone()
    let cwd = case.cwd.clone()
    let found = true
    let workdir = ""
    if case.mode == "exec" {
        let command = patch_from_command(case.text)
        found = command.found
        workdir = command.workdir.clone()
        patch = command.patch.clone()
        if !workdir.is_empty() {
            cwd = if workdir.starts_with("/") { workdir.clone() } else { "$cwd/$workdir" }
        }
    }
    if !found { return Answer { found: false, workdir: "", ok: false, output: "", files: [] } }
    let result = if case.mode == "preview" { patch_preview(cwd, patch) } else { patch_apply(cwd, patch) }
    let changes: Vec<Change> = []
    for f in result.files {
        changes.push(Change { path: f.path.clone(), kind: f.kind.clone(), move_to: f.move_to.clone(), diff: f.diff.clone(), item: patch_item_diff(cwd, f) })
    }
    let output = if case.mode == "exec" { patch_exec_output(result) } else { result.output.clone() }
    Answer { found: true, workdir: workdir, ok: result.ok, output: output, files: changes }
}

pub fn main() fails { std.sys.IoError, std.Malformed, std.json.Bad } {
    provide { std.sys.Host } {
        let args = std.os.args()
        let case = std.json.decode<Case>(std.sys.Fs.read_text(args[0u64])?)?
        let text = std.json.encode<Answer>(answer(case))
        std.sys.Stdio.write_out(std.bytes.of_str(text).view_of())?
    }
}
'''

PACKAGE = '''Package {
    name: "patch_runner"
    version: "0.1.0"
    entry: "main"
    toolchain: "0.0.26"
}
'''


# --------------------------------------------------------------------------- cases

def wrap(body):
    return "*** Begin Patch\n" + body + "\n*** End Patch"


def heredoc(patch, head="apply_patch <<'EOF'", tail="EOF\n"):
    return f"{head}\n{patch}\n{tail}"


ADD = wrap("*** Add File: q\n+1")
ABC = {"a.txt": "a\nb\nc\n"}
U = "*** Update File: a.txt\n"

# (patch body or raw patch, files[, options])
CASES = []


def case(body, files=None, *, raw=False, **options):
    CASES.append(dict(patch=body if raw else wrap(body), files=files or {}, **options))


case("*** Add File: a.txt\n+hi\n+there")
case("*** Add File: a.txt\n+new", ABC)
case("*** Add File: s/t/a.txt\n+new")
case("*** Add File: e")
case("*** Add File: big\n+é\U0001F600")
case("*** Add File: ./p\n+1\n*** Add File: q/../r\n+1")
case("*** Add File: k   \n+1\n*** Add File:    l\n+1")
case("*** Add File: tr/\n+1")
case("  *** Add File: ind\n+x")
case("*** Add File: m\n+1\n  *** Add File: n\n+2\n\t*** Delete File: a.txt  ", ABC)
case("*** Add File: z\n+1\n*** Delete File: d\n*** Update File: sub/u\n*** Move to: n/m\n@@\n-x\n+y",
     {"d": "1\n", "sub/u": "x\n"})
case("*** Delete File: a.txt", ABC)
case("*** Delete File: a.txt/", ABC)

# update: basics and positioning
for body in [
    "@@\n-b\n+B", "-b\n+B", " b\n+B", "@@\n+end", "@@ b\n+B", "@@ \n-b\n+B", "@@   a  \n-b\n+B",
    "@@ b\n-b\n+B", "@@ c\n-b\n+B", "@@ nothere\n-b\n+y", "@@ -1,3 +1,3 @@\n-b\n+B", "@@\t\n-b\n+B",
    "@@\n-zz\n+y\n-q", "@@\n-zz  \n-  q\n+n", "@@\n-b\n+b", "@@\n-a\n+A\n*** End of File",
    "@@\n-c\n+C\n*** End of File", "@@\n-c\n+C\n*** End of File ", "@@\n-c\n+C\n  *** End of File",
    "*** End of File\n-a", "@@\n-b\n+B\n@@\n-a\n+A", "@@\n-b\n+B\n@@\n+tail\n@@\n-c\n+C",
    "@@\n+t1\n@@\n+t2", "@@\n-c\n-\n+C", "@@\n c\n \n+d", "@@\n-c\n-\n+C\n+", "@@\n-b\n+B\n\n\n",
    "@@\n-c\n+C\n*** End of File\n@@\n-a\n+A", "@@\n-c\n+C\n*** End of File\n\n@@\n+q",
    "@@\n-c\n+C\n*** End of File\n\n*** Add File: z\n+1", "@@\n-a\n+A\n*** Add File: z  \n+1",
    "\n@@\n-a\n+A", "\n\n-a\n+A", "\nfoo", " a\n\n+x", "@@\n\n@@\n-c\n+D",
    "*** Move to: b.txt\n@@\n-b\n+B", "*** Move to: a.txt\n@@\n-b\n+B", "*** Move to: m  \n@@\n-b\n+B",
]:
    case(U + body, ABC)

# update: every parse error
for body in [
    "", "*** Move to: b.txt", "*** End of File", "*** End Patch", "*** Frob", "*** Add File: z\n+1",
    "@@", "@@\n*** Add File: z\n+1", "@@\n@@\n-b", "@@ a\n@@\n-b", "@@\n*** End of File", "@@a\n-b\n+B",
    "foo", "@@\nfoo", "@@\nbad  ", "@@\n-b\nbad", "@@\n-a\n+A\nbad  ", "@@\n-b\n+B\n***bad",
    "@@\n-b\n+B\n*** Frob", "@@\n-b\n+B\n***", "@@\n-b\n+B\n*** Add File:",
    "@@\n-b\n+B\n*** Environment ID: q", "@@\n-b\n+B\n*** Move to: z", "*** Move to: \n@@\n-b\n+B",
    "*** Move to: m\n*** Move to: n\n@@\n-a\n+A", "*** Move to: m\n*** Add File: z\n+1",
    "@@\n-b\n+B\n*** End of File\n-x", "@@\n-c\n+C\n*** End of File\nfoo", "@@\n-c\n+C\n*** End of File\n c",
    "@@\n-c\n+C\n*** End of File\n*** End of File", "@@\n-c\n+C\n*** End of File\n@@ a",
    "@@\n-a\n+A\n*** Update File: a.txt", "@@\n-x\n+y\n *** End Patch", "@@\n-b\n+B\n  *** Add File: m\n+1",
    "@@\n-a\n+A\n*** End Patch\n@@\n-d", "@@\n-b\n+B\n*** End Patch\nzzz",
]:
    case(U + body, ABC)

for body in [
    "*** Frob File: x", "*** Add File: \n+1", "*** Delete File: ", "*** Update File:a.txt\n@@\n-b",
    "*** Add File: x\n+1\nnoplus", "*** Delete File: a.txt\nxx", "*** Delete File: a.txt\n+x",
    "*** Add File: m\n +1", "*** Add File: z\n+1\n\n*** Add File: y\n+1", "*** Add File: z\n+1\n\n",
    "*** Delete File: a.txt\n\n*** Add File: y\n+1", "*** Add File: m\n+1\n*** End of File",
    "*** Add File: m\n+1\n*** End Patch", "*** Add File: m\n+1\n*** End Patch\n\n",
    "*** Add File: m\n+1\n*** End Patch\n*** Add File: n", "*** Add File: m\n+1\n*** Environment ID: z",
    "*** Add File: m\n*** Delete File: a.txt\njunk", "*** Update File: nope\n*** Delete File: a.txt",
]:
    case(body, ABC)

# whole-patch shapes
for patch in [
    "", "*** Begin Patch\n*** End Patch", "garbage", "*** Begin Patch\n", "x\n*** End Patch",
    "*** Begin Patch\nx\n*** End Patch", "*** Begin Patch\n*** Add File: q\n+1",
    "*** Begin Patch\nbad\n", "*** Begin Patch x\n*** Add File: w\n+1\n*** End Patch",
    "\n  *** Begin Patch  \n*** Add File: w\n+1\n*** End Patch  \n\n",
    "<<'EOF'\n" + ADD + "\nEOF", "<<EOF\n" + ADD + "\nEOF", '<<"EOF"\n' + ADD + "\nEOF",
    wrap("*** Begin Patch\n*** Add File: m\n+1"),
    "*** Begin Patch\n\n*** Add File: w\n+1\n*** End Patch",
    "*** Begin Patch\n*** Environment ID: foo\n*** Add File: w\n+1\n*** End Patch",
    "*** Begin Patch\n  *** Environment ID:foo  \n*** End Patch",
    "*** Begin Patch\n*** Environment ID: \n*** Add File: w\n+1\n*** End Patch",
]:
    case(patch, ABC, raw=True)

# line endings
for content, body in [
    ("a\r\nb\r\nc\r\n", "@@\n-b\n+B"), ("a\r\nb\r\nc\r\n", "@@\n a\n-b\n+B\n+B2\n c"),
    ("a\r\nb\nc\n", "@@\n-b\n+B\n+B2"), ("a\nb\r\nc\n", "@@\n-b\n+B\n+B2"), ("a\r\nb\nc\r\n", "@@\n b\n+B"),
    ("a\r\nb\n", "@@\n+z"), ("a\nb\r\n", "@@\n+z"), ("a\r\nb", "@@\n-a\n+A"), ("a\r\nb", "@@\n-b\n+B"),
    ("a\r\nb\nc\n", "@@\n-a\n-b\n+X\n+Y\n+Z"), ("a\nb\r\nc\n", "@@\n-a\n+X\n+Y\n b\n+W"),
    ("a\rb\nb\n", "@@\n-b\n+B"), ("a\nb\r\r\n", "@@\n-b\n+B"), ("a\nb\n", "@@\n-b\n+B\rq"),
    ("a\nb\r\n", "@@\n-b\n+b"), ("a\nb   \nc", "@@\n-b\n+B"), ("a\n\tb\nc\r\n", "@@\n-b\n+B"),
    ("", "@@\n+first"), ("x", "@@\n x"), ("x\n\n", "@@\n+first"), ("x\n\n", "@@\n-x\n-"), ("x\n", "@@\n-x"),
    ("\ufeffb\n", "@@\n-b\n+B"),
]:
    case(U + body, {"a.txt": content})
case(wrap("*** Update File: a.txt\n@@\n-b\n+B").replace("\n", "\r\n") + "\r\n", ABC, raw=True)
case("*** Add File: c\r\n+1\r\n+2\r")

# fuzzy matching
for content, body in [
    ("say \u201cx\u201d \u2014 \u2018y\u2019...\n", '@@\n-say "x" - \'y\'...\n+B'),
    ("  a\n b\nc  \n", "@@\n a \n-b\n+B\n c"), (" a\n b\n\u00a0c\n", "@@\n-b\n+B\n c"),
    (" b\nb \nb\n", "@@\n-b\n+B"), ("x-\n", "@@\n-x\u2014\n+ok"), ("  x\u2014\nz\n", "@@ x-\n+ok"),
]:
    case(U + body, {"a.txt": content})
for ch in "\u2010\u2012\u2015\u2212\u2043\uff0d":
    case(U + "@@\n-x-\n+ok", {"a.txt": "x" + ch + "\n"})
for ch in "\u2018\u201b\u2032":
    case(U + "@@\n-x'\n+ok", {"a.txt": "x" + ch + "\n"})
for ch in "\u201c\u201f\u2033":
    case(U + "@@\n-x\"\n+ok", {"a.txt": "x" + ch + "\n"})
for ch in "\u00a0\u1680\u2000\u2002\u200a\u200b\u2028\u202f\u205f\u3000\t\x0c\x85":
    case(U + "@@\n-x y\n+ok", {"a.txt": "x" + ch + "y\n"})
    case(U + "@@\n-y\n+ok", {"a.txt": ch + "y" + ch + "\n"})

# file system failures and several hunks
case("*** Update File: nope\n@@\n-x\n+y")
case("*** Delete File: nope")
case("*** Delete File: .")
case("*** Delete File: d", {"d/a": ""})
case("*** Update File: d\n@@\n-1\n+2", {"d/a": ""})
case("*** Update File: f/x\n@@\n-a", {"f": "file"})
case("*** Delete File: f/x", {"f": "file"})
case(U + "@@\n-\x00", {"a.txt": b"\xff\xfe\n"})
case("*** Delete File: a.txt", {"a.txt": b"\xff\xfe\n"})
case("*** Delete File: a.txt", {"a.txt": b"ab\xc3"})
case("*** Delete File: a.txt", {"a.txt": b"ab\xe2\x28\xa1"})
case("*** Add File: ok\n+1\n*** Update File: a.txt\n@@\n-zz\n+y", ABC)
case("*** Add File: ok\n+1\n*** Delete File: nope", ABC)
case("*** Delete File: a.txt\n*** Add File: a.txt\n+z", ABC)
case(U + "@@\n-a\n+A\n" + U + "@@\n-b\n+B", ABC)
case(U + "@@\n-a\n+A\n" + U + "@@\n-zz", ABC)
case("*** Add File: n\n+1\n*** Update File: n\n@@\n-1\n+2")
case("*** Add File: s\n+1\n*** Add File: ./s\n+2")
case("*** Add File: ok\n+1\n*** Update File: nope\n@@\n-x\n*** Add File: ok\n+2")
case("*** Add File: ok\n+1\n*** Add File: ok\n+2\n*** Update File: nope\n@@\n-x")
case(U + "*** Move to: c\n@@\n-b\n+B", {**ABC, "c": "old\n"})
case(U + "*** Move to: c\n@@\n-b\n+B\n*** Add File: c\n+1", ABC)
case("*** Add File: c\n+n\n" + U + "*** Move to: c\n@@\n-a\n+A", ABC)
case(U + "*** Move to: c\n@@\n-a\n+A\n*** Update File: c\n@@\n-q\n+Q", {"a.txt": "a\n", "c": "q\n"})
case("*** Add File: w\n+1", {"w/k": ""})
case("*** Add File: .\n+1")
case("*** Add File: ro\n+1", {"ro": "x\n"})
case("*** Add File: ok\n+1\n*** Add File: d\n+1", {"d/a": ""})
case("*** Add File: ok\n+1\n*** Add File: f/x\n+1", {"f": "file"})
case("*** Add File: f/y/x\n+1", {"f": "file"})
case("*** Add File: ok\n+1\n" + U + "*** Move to: d\n@@\n-a\n+A", {"a.txt": "a\n", "d/k": ""})
case("*** Add File: ok\n+1\n*** Delete File: a.txt\n*** Update File: b\n*** Move to: f/x\n@@\n-1\n+2",
     {"a.txt": "q\n", "b": "1\n", "f": "file"})
# read-only file or folder
case("*** Add File: d/n\n+1", {"d/a": "a\n"}, modes={"d": 0o555})
case("*** Update File: d/a\n@@\n-a\n+A", {"d/a": "a\n"}, modes={"d/a": 0o444})
case("*** Delete File: d/a", {"d/a": "a\n"}, modes={"d": 0o555})
case("*** Update File: d/a\n*** Move to: z\n@@\n-a\n+A", {"d/a": "a\n"}, modes={"d": 0o555})
case("*** Add File: d/new/n\n+1", {"d/a": "a\n"}, modes={"d": 0o555})
# permissions survive an update
case("*** Update File: run\n@@\n-a\n+A", {"run": "a\n"}, modes={"run": 0o755})


def random_cases(count, seed=7):
    """Random files with mixed endings and patches that mostly, but not always, apply."""
    rng = random.Random(seed)
    words = ["a", "b", "c", "", "  a", "b  ", "x\u2014y", "x-y", "\tc", "}", "{"]
    for _ in range(count):
        lines = [rng.choice(words) for _ in range(rng.randint(0, 12))]
        ends = rng.choice([["\n"], ["\r\n"], ["\n", "\r\n"], ["\n", "\r\n", "\r"]])
        content = "".join(line + rng.choice(ends) for line in lines)
        if content and rng.random() < 0.2:
            content = content.rstrip("\r\n")
        body, at = [], 0
        for _ in range(rng.randint(1, 3)):
            start = rng.randint(at, max(at, len(lines)))
            stop = min(len(lines), start + rng.randint(0, 4))
            header = "@@"
            if start and rng.random() < 0.25:
                header = "@@ " + lines[rng.randrange(start)]
            chunk = [header]
            for line in lines[start:stop]:
                seen = line.strip() if rng.random() < 0.15 else line
                roll = rng.random()
                if roll < 0.4:
                    chunk.append(" " + seen)
                elif roll < 0.75:
                    chunk.append("-" + seen)
                else:
                    chunk += ["-" + seen, "+" + rng.choice(words)]
                if rng.random() < 0.2:
                    chunk.append("+" + rng.choice(words))
            if len(chunk) == 1 or rng.random() < 0.2:
                chunk.append("+" + rng.choice(words))
            if rng.random() < 0.1:
                chunk.append("*** End of File")
            body += chunk
            at = stop
        case(U + "\n".join(body), {"a.txt": content})


random_cases(120)
case(U + "@@\n+b\n@@\n c\n+a\n*** End of File\n@@\n+c", {"a.txt": "a\nc"})
case(U + "@@\n+t\n@@\n-c\n+C", ABC)
case(U + "@@\n-a\n+X\n-b\n+Y\n@@\n+t", ABC)
case(U + "@@\n a\n b\n+t\n@@\n+u", {"a.txt": "a\nb"})
for patch in ["*** Begin Patch\n*** Add File:\n", "x\nbad", "*** Begin Patch\n*** End Patch\nx"]:
    case(patch, ABC, raw=True)

# Shell commands: what codex intercepts, refuses, or runs as a plain command.
D = {"d/k": ""}
COMMANDS = [heredoc(ADD, head) for head in [
    "apply_patch <<'EOF'", "apply_patch <<EOF", 'apply_patch <<"EOF"', "apply_patch <<\\EOF",
    "apply_patch<<'EOF'", "apply_patch <<'EOF'  ", "applypatch <<'EOF'", "A=1 apply_patch <<'EOF'",
    "cd d && apply_patch <<'EOF'", "cd d&&apply_patch<<'EOF'", "cd d &&\napply_patch <<'EOF'",
    "  cd   d   &&   apply_patch   <<   'EOF'", "cd d/ && apply_patch <<'EOF'", "cd 'd' && apply_patch <<'EOF'",
    'cd "d" && applypatch <<\'EOF\'', "\n\napply_patch <<'EOF'",
    "cd nope && apply_patch <<'EOF'", "cd k && apply_patch <<'EOF'", 'cd "d$" && apply_patch <<\'EOF\'',
    "cd ~ && apply_patch <<'EOF'", "cd ~/x && apply_patch <<'EOF'", "cd $PWD && apply_patch <<'EOF'",
    'cd "$PWD" && apply_patch <<\'EOF\'', "cd $(pwd) && apply_patch <<'EOF'", "cd d* && apply_patch <<'EOF'",
    "cd a\\ b && apply_patch <<'EOF'", "cd '' && apply_patch <<'EOF'", "cd 1 && apply_patch <<'EOF'",
    "cd -P && apply_patch <<'EOF'", "cd d && apply_patch foo <<'EOF'", "cd d && apply_patch -v <<'EOF'",
    # run by the shell
    "cd d; apply_patch <<'EOF'", "echo; apply_patch <<'EOF'", "cd d && cd . && apply_patch <<'EOF'",
    "cd -- d && apply_patch <<'EOF'", "apply_patch <<'EOF';", "# c\napply_patch <<'EOF'",
    "cd d && apply_patch <<'EOF' # c", "command apply_patch <<'EOF'", "'apply_patch' <<'EOF'",
    "apply_patch foo <<'EOF'",
]]
COMMANDS += [
    heredoc(ADD, "apply_patch <<'END PATCH'", "END PATCH"),
    heredoc(ADD, tail="EOF;"), heredoc(ADD, tail="EOF "), heredoc(ADD, tail="EOF\n\n  "),
    heredoc(ADD, "cd d && apply_patch <<'EOF'", "EOF\n# c"), heredoc(ADD, tail="EOF\necho hi"),
    heredoc(ADD, "apply_patch <<'EOF' && echo hi"), heredoc(ADD, "apply_patch <<EOF > out"),
    heredoc(ADD).replace("\n", "\r\n"), ADD, ADD + "\n",
    "apply_patch <<EOF\n" + wrap("*** Add File: q\n+$HOME `x` \\n") + "\nEOF",
    "apply_patch <<-'EOF'\n\t*** Begin Patch\n\t*** Add File: q\n\t+\t1\n\t*** End Patch\n\tEOF",
    heredoc("garbage"), heredoc(wrap("*** Update File: nope\n@@\n-x"), "cd d && apply_patch <<'EOF'"),
    heredoc("*** Begin Patch\n*** End Patch"), "apply_patch <<'EOF'\nEOF",
    heredoc("garbage", "cd nope && apply_patch <<'EOF'"),
    heredoc(wrap("*** Add File: k/x\n+1"), "cd d && apply_patch <<'EOF'"),
]


# --------------------------------------------------------------------------- harness

CALLS = {}
OUTPUTS = {}


class FakeResponses(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))) or b"{}")
        items = req.get("input", [])
        keys = [m.group(0) for item in items if item.get("role") == "user"
                for part in item.get("content", [])
                for m in [re.search(r"CASE-\d+$", part.get("text", ""))] if m]
        key = keys[-1]
        outputs = [i for i in items if i.get("type") in ("function_call_output", "custom_tool_call_output")]
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.end_headers()

        def event(kind, **fields):
            data = json.dumps(dict(type=kind, **fields))
            self.wfile.write(f"event: {kind}\ndata: {data}\n\n".encode())
            self.wfile.flush()

        event("response.created", response={"id": "r"})
        if outputs:
            OUTPUTS[key] = outputs[-1]["output"]
            item = {"type": "message", "role": "assistant", "id": "m",
                    "content": [{"type": "output_text", "text": "done"}]}
        else:
            route, text = CALLS[key]
            if route == "exec":
                item = {"type": "function_call", "name": "exec_command", "call_id": "c1",
                        "arguments": json.dumps({"cmd": text})}
            else:
                item = {"type": "custom_tool_call", "name": "apply_patch", "call_id": "c1", "input": text}
        event("response.output_item.done", item=item)
        event("response.completed", response={"id": "r", "usage": {
            "input_tokens": 1, "input_tokens_details": None, "output_tokens": 1,
            "output_tokens_details": None, "total_tokens": 2}})


def build_runner(root):
    package = root / "runner"
    package.mkdir()
    shutil.copy(ROOT / "apply_patch.blood", package / "apply_patch.blood")
    (package / "package.blood").write_text(PACKAGE)
    (package / "main.blood").write_text(RUNNER)
    built = subprocess.run([BLOOD, "build", ".", "-o", "runner"], cwd=package,
                           env=dict(os.environ, BLOOD_TOOLCHAIN="local"), capture_output=True, text=True)
    if built.returncode:
        raise SystemExit("runner did not build:\n" + built.stdout + built.stderr)
    return package / "runner"


def make_tree(work, spec):
    for name, content in spec["files"].items():
        path = work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
    for name, mode in spec.get("modes", {}).items():
        os.chmod(work / name, mode)


def snapshot(work, spec):
    for name in spec.get("modes", {}):
        if (work / name).is_dir():
            os.chmod(work / name, 0o755)
    return {str(p.relative_to(work)): (p.read_bytes(), stat.S_IMODE(p.stat().st_mode))
            for p in sorted(work.rglob("*")) if p.is_file()}


def normalise(text, work):
    text = text.replace(str(work), "$W")
    return re.sub(r"(?m)^Wall time: [0-9.]+ seconds$", "Wall time: N seconds", text)


def codex_env(root, port, model):
    home, codex_home = root / f"home-{model}", root / f"codex-home-{model}"
    home.mkdir()
    codex_home.mkdir()
    (codex_home / "config.toml").write_text(
        f'model = "{model}"\nmodel_provider = "fake"\n'
        '[model_providers.fake]\nname = "fake"\nwire_api = "responses"\n'
        f'base_url = "http://127.0.0.1:{port}/v1"\n'
        "request_max_retries = 0\nstream_max_retries = 0\n"
        "[features]\nplugins = false\n")
    env = {k: v for k, v in os.environ.items() if k not in ("OPENAI_API_KEY", "CODEX_API_KEY")}
    env.update(HOME=str(home), CODEX_HOME=str(codex_home))
    return env


def app_server_items(env, work, key):
    """The file change items real codex reports for one turn."""
    server = subprocess.Popen([CODEX, "app-server"], cwd=work, env=env, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    watchdog = threading.Timer(60, server.kill)
    watchdog.start()

    def send(message):
        server.stdin.write(json.dumps(message) + "\n")
        server.stdin.flush()

    changes = []
    try:
        send({"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "t", "version": "1"}}})
        send({"method": "initialized"})
        send({"id": 2, "method": "thread/start", "params": {
            "cwd": str(work), "approvalPolicy": "never", "sandbox": "danger-full-access"}})
        for line in server.stdout:
            message = json.loads(line)
            if message.get("id") == 2:
                send({"id": 3, "method": "turn/start", "params": {
                    "threadId": message["result"]["thread"]["id"],
                    "input": [{"type": "text", "text": key}]}})
            params = message.get("params", {})
            if message.get("method") == "item/completed" and params["item"]["type"] == "fileChange":
                changes = params["item"]["changes"]
            if message.get("method") == "turn/completed":
                break
    finally:
        watchdog.cancel()
        server.kill()
        server.wait()
    return changes


def main():
    if not CODEX:
        print("SKIP: official codex CLI not found")
        return 0
    if not os.path.exists(BLOOD):
        print("SKIP: Blood toolchain not found")
        return 0
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeResponses)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory(prefix="patch-parity-") as tmp:
        root = Path(tmp).resolve()
        runner = build_runner(root)
        # gpt-5.5 is offered the freeform apply_patch tool; the other route is the shell heredoc.
        envs = {"tool": codex_env(root, server.server_port, "gpt-5.5"),
                "exec": codex_env(root, server.server_port, "fake-model")}

        jobs = [("tool", spec["patch"], spec) for spec in CASES]
        jobs += [("exec", command, {"files": D}) for command in COMMANDS]
        # The ordinary patches again, as heredocs.
        jobs += [("exec", heredoc(spec["patch"]), spec) for spec in CASES[:40]]

        def ours(mode, work, text, key):
            request = root / f"{key}-{mode}.json"
            request.write_text(json.dumps({"mode": mode, "cwd": str(work), "text": text}))
            done = subprocess.run([runner, request], capture_output=True, text=True, timeout=30)
            if done.returncode:
                return {"crash": f"exit {done.returncode}: {done.stderr}"}
            return json.loads(done.stdout)

        def run(numbered):
            number, (route, text, spec) = numbered
            key = f"CASE-{number}"
            theirs, mine = root / f"c{number}", root / f"b{number}"
            for work in (theirs, mine):
                work.mkdir()
                make_tree(work, spec)
            CALLS[key] = (route, text)
            done = subprocess.run(
                [CODEX, "exec", "--skip-git-repo-check", "-s", "danger-full-access", key],
                cwd=theirs, env=envs[route], stdin=subprocess.DEVNULL, capture_output=True,
                text=True, timeout=90)
            if key not in OUTPUTS:
                return f"{key} {text!r}: codex returned no tool output\n{done.stderr[-2000:]}"
            expected = normalise(OUTPUTS[key], theirs)
            intercepted = not expected.startswith("Chunk ID:")

            preview = None
            if route == "tool":
                before = snapshot(mine, spec)
                preview = ours("preview", mine, text, key)
                if snapshot(mine, spec) != before:
                    return f"{key} {text!r}: preview changed files"
                for name, mode in spec.get("modes", {}).items():
                    os.chmod(mine / name, mode)
            answer = ours(route, mine, text, key)
            if "crash" in answer:
                return f"{key} {text!r}: {answer['crash']}"
            files_theirs, files_mine = snapshot(theirs, spec), snapshot(mine, spec)
            if not intercepted:
                if answer["found"]:
                    return f"{key} {text!r}: codex ran this in the shell, we intercepted it"
                return None
            if not answer["found"]:
                return f"{key} {text!r}: codex intercepted this, we did not\n  codex: {expected!r}"
            got = normalise(answer["output"], mine)
            if got != expected:
                return f"{key} {text!r} {spec['files']!r}\n  codex: {expected!r}\n  blood: {got!r}"
            if files_theirs != files_mine:
                return (f"{key} {text!r} {spec['files']!r}: files differ\n"
                        f"  codex: {files_theirs}\n  blood: {files_mine}")
            if preview and answer["ok"] and (preview["output"], preview["files"]) != (
                    answer["output"], answer["files"]):
                return f"{key} {text!r}: preview differs from apply\n  {preview}\n  {answer}"
            return None

        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(run, enumerate(jobs)))
        failures = [r for r in results if r]
        passed, total = len(results) - len(failures), len(results)

        # File change items: per-file kind, move target and diff.
        base = "".join(f"l{i}\n" for i in range(1, 13))
        item_cases = [
            ("*** Update File: a\n@@\n-l2\n+L2\n@@\n-l5\n+L5\n@@\n-l11\n+L11\n+more\n"
             "*** Add File: n\n+x\n+y\n*** Delete File: d", {"a": base, "d": "q\nr\n"}),
            ("*** Update File: a\n*** Move to: b\n@@\n-x\n+y", {"a": "x"}),
            ("*** Update File: a\n@@\n-x\n+x", {"a": "x\n"}),
            ("*** Update File: a\n@@\n-a\n+z", {"a": "a\na\nb\na\n"}),
            ("*** Update File: a\n@@\n a\n+a\n b", {"a": "x\na\nb\ny\n"}),
            ("*** Add File: a\n+new\n*** Add File: e", {"a": "old\n"}),
            ("*** Delete File: a\n*** Delete File: e", {"a": "no newline", "e": ""}),
            ("*** Update File: a\n@@\n-l3\n-l4\n@@\n-l7\n+x\n@@\n+end", {"a": base}),
            ("*** Update File: a\n@@\n-b\n+B\n+B2", {"a": "a\r\nb\r\nc\r\n"}),
        ]
        for index, (body, files) in enumerate(item_cases):
            number = len(jobs) + index
            key = f"CASE-{number}"
            theirs, mine = root / f"c{number}", root / f"b{number}"
            for work in (theirs, mine):
                work.mkdir()
                make_tree(work, {"files": files})
            CALLS[key] = ("tool", wrap(body))
            expected = {}
            for change in app_server_items(envs["tool"], theirs, key):
                expected[Path(change["path"]).name] = (
                    change["kind"]["type"], normalise(change["diff"], theirs))
            answer = ours("tool", mine, wrap(body), key)
            got = {f["path"]: (f["kind"], normalise(f["item"], mine)) for f in answer.get("files", [])}
            total += 1
            if expected and got == expected:
                passed += 1
            else:
                failures.append(f"{key} item diff {body!r}\n  codex: {expected}\n  blood: {got}")

        for directory in root.rglob("*"):
            if directory.is_dir() and not directory.is_symlink():
                os.chmod(directory, 0o755)
    server.shutdown()
    for failure in failures:
        print("FAIL", failure)
    print(f"{passed}/{total} passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
