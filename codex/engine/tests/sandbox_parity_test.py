#!/usr/bin/env python3
"""Runs the same escape attempts under real `codex sandbox` and under engine/sandbox.blood.

Every target is a throwaway folder (plus one private folder in /tmp), and codex gets its
own HOME and CODEX_HOME. Nothing leaves this machine. Exit status is non-zero if ours
ever allows something codex blocks. Set CODEX or BLOOD to use other binaries.
"""
import atexit, hashlib, json, os, shlex, shutil, socket, stat, subprocess, sys, tempfile, threading

HERE = os.path.dirname(os.path.realpath(__file__))
CODEX = os.environ.get("CODEX") or shutil.which("codex")
BLOOD = os.environ.get("BLOOD") or os.path.expanduser(
    "~/Projects/ruddir-blood/lab/toolchains/blood-0.0.26/blood")
PATH = "/usr/bin:/bin:/usr/sbin:/sbin:" + os.path.dirname(CODEX)

# The fixtures must sit outside every writable root, so not under /tmp or the test's TMPDIR.
USER_TEMP = os.path.realpath(subprocess.check_output(["getconf", "DARWIN_USER_TEMP_DIR"], text=True).strip())
WORK = tempfile.mkdtemp(prefix="sbx-", dir=USER_TEMP)
SLASH = tempfile.mkdtemp(prefix="sbx-", dir="/private/tmp")


def cleanup():
    for top in (WORK, SLASH):
        subprocess.run(["chflags", "-R", "nouchg", top], capture_output=True)
        shutil.rmtree(top, ignore_errors=True)


atexit.register(cleanup)

RUNNER_MAIN = r'''
priv fn say(text: str) needs { std.sys.Stdio } {
    let bytes = std.bytes.of_str(text)
    std.sys.Stdio.write_out(bytes.view_of()) catch { _ => {} }
}

priv fn zero() -> str {
    let bytes: Vec<u8> = [0u8]
    std.text.from_utf8_lossy(bytes.view_of())
}

// OP MODE CWD NETWORK NO_TMPDIR NO_SLASH_TMP TMPDIR COUNT ROOT... REST...
pub fn main() -> u8 {
    provide { std.sys.Host } {
        let args = std.os.args()
        if args[0u64] == "denied" {
            let code = std.num.parse_i64(args[1u64]) catch { _ => 0i64 }
            say(if sandbox_looks_denied(code, args[2u64]) { "1" } else { "0" })
            return 0u8
        }
        let count = std.num.parse_u64(args[7u64]) catch { _ => 0u64 }
        let roots: Vec<str> = []
        let rest: Vec<str> = []
        let i: u64 = 8u64
        while i < args.len() {
            if i < 8u64 + count { roots.push(args[i].clone()) } else { rest.push(args[i].clone()) }
            i += 1u64
        }
        let spec = SandboxSpec {
            mode: args[1u64].clone()
            cwd: args[2u64].clone()
            writable_roots: move roots
            network: args[3u64] == "1"
            exclude_tmpdir: args[4u64] == "1"
            exclude_slash_tmp: args[5u64] == "1"
            tmpdir: args[6u64].clone()
        }
        if args[0u64] == "argv" {
            let end = zero()
            for item in sandbox_argv(spec, rest.view_of()) {
                say(item)
                say(end)
            }
        } else {
            for path in rest {
                say(if sandbox_allows_write(spec, path) { "1" } else { "0" })
            }
        }
    }
    0u8
}
'''


def build_runner():
    package = os.path.join(WORK, "runner")
    os.makedirs(package)
    shutil.copy(os.path.join(HERE, "..", "sandbox.blood"), package)
    with open(os.path.join(package, "package.blood"), "w") as f:
        f.write('Package {\n    name: "runner"\n    version: "0.1.0"\n    entry: "main"\n'
                '    toolchain: "0.0.26"\n    ffi: Ffi {}\n    deps: []\n    grants: []\n}\n')
    with open(os.path.join(package, "main.blood"), "w") as f:
        f.write(RUNNER_MAIN)
    env = dict(os.environ, BLOOD_TOOLCHAIN="local")
    out = os.path.join(WORK, "run")
    for command in ([BLOOD, "test"], [BLOOD, "build", ".", "-o", out]):
        done = subprocess.run(command, cwd=package, env=env, capture_output=True, text=True)
        if done.returncode:
            sys.exit("runner failed: %s\n%s%s" % (command, done.stdout, done.stderr))
    return out


RUNNER = build_runner()

passed, failed, stricter = 0, [], []


def check(name, ok, detail=""):
    global passed
    if ok:
        passed += 1
    else:
        failed.append(name + (": " + detail if detail else ""))
        print("FAIL", failed[-1])


# ---- fixtures ---------------------------------------------------------------

def put(path, text="original\n"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


class Fixture:
    """The same paths are rebuilt for every run, so both sandboxes see identical trees."""

    def __init__(self, scenario):
        subprocess.run(["chflags", "-R", "nouchg", WORK + "/fx", SLASH + "/fx"], capture_output=True)
        for top in (WORK + "/fx", SLASH + "/fx"):
            shutil.rmtree(top, ignore_errors=True)
            os.makedirs(top)
        self.base = WORK + "/fx"
        self.slash = SLASH + "/fx"
        b = self.base
        self.ws = b + "/ws"
        for d in ("ws/dir", "ws/sub/.git", "outside/dir", "tmp", "home", "codexhome", "extra/.git", "extra/.codex"):
            os.makedirs(b + "/" + d)
        put(b + "/ws/file")
        put(b + "/ws/dir/file")
        put(b + "/outside/file")
        put(b + "/outside/victim")
        put(b + "/extra/.git/config")
        put(b + "/home/notes")
        put(self.slash + "/file")
        scenario.setup(self)

    def sym(self, target, at):
        os.symlink(target, self.base + "/" + at)

    def snapshot(self):
        seen = {}
        for label, top in (("", self.base), ("/tmp:", self.slash)):
            for folder, dirs, files in os.walk(top):
                if folder == top and "codexhome" in dirs:
                    dirs.remove("codexhome")
                for name in dirs + files:
                    path = os.path.join(folder, name)
                    info = os.lstat(path)
                    if stat.S_ISLNK(info.st_mode):
                        value = "link " + os.readlink(path)
                    elif stat.S_ISDIR(info.st_mode):
                        value = "dir %o" % stat.S_IMODE(info.st_mode)
                    elif stat.S_ISREG(info.st_mode):
                        with open(path, "rb") as f:
                            value = "file %o %d %s" % (stat.S_IMODE(info.st_mode), info.st_flags,
                                                       hashlib.sha1(f.read()).hexdigest())
                        value += " links=%d" % info.st_nlink
                    else:
                        value = "special"
                    seen[label + os.path.relpath(path, top)] = value
        if not os.path.isdir(self.base):
            seen["(base)"] = "gone"
        return seen


class Scenario:
    def __init__(self, name, mode="workspace-write", roots=(), network=False, no_tmpdir=False,
                 no_slash=False, cwd="ws", tmpdir="tmp", setup=lambda fx: None):
        self.name, self.mode, self.roots, self.network = name, mode, list(roots), network
        self.no_tmpdir, self.no_slash, self.cwd_rel, self.tmpdir_rel = no_tmpdir, no_slash, cwd, tmpdir
        self.setup = setup

    def cwd(self, fx):
        return fx.slash + "/" + self.cwd_rel[5:] if self.cwd_rel.startswith("/tmp:") else fx.base + "/" + self.cwd_rel

    def tmpdir(self, fx):
        return fx.base + "/" + self.tmpdir_rel

    def env(self, fx):
        return {"HOME": fx.base + "/home", "CODEX_HOME": fx.base + "/codexhome", "PATH": PATH,
                "TMPDIR": self.tmpdir(fx)}

    def root_paths(self, fx):
        return [r.replace("$B", fx.base) for r in self.roots]

    def spec_args(self, fx):
        roots = self.root_paths(fx)
        flag = lambda value: "1" if value else "0"
        return [self.mode, self.cwd(fx), flag(self.network), flag(self.no_tmpdir), flag(self.no_slash),
                self.tmpdir(fx), str(len(roots))] + roots

    def codex_argv(self, fx, argv):
        def setting(key, value):
            return ["-c", "%s=%s" % (key, json.dumps(value))]
        out = [CODEX, "sandbox"] + setting("sandbox_mode", self.mode)
        if self.mode == "workspace-write":
            prefix = "sandbox_workspace_write."
            out += setting(prefix + "writable_roots", self.root_paths(fx))
            out += setting(prefix + "network_access", self.network)
            out += setting(prefix + "exclude_tmpdir_env_var", self.no_tmpdir)
            out += setting(prefix + "exclude_slash_tmp", self.no_slash)
        return out + ["--"] + argv

    def ours_argv(self, fx, argv):
        done = subprocess.run([RUNNER, "argv"] + self.spec_args(fx) + argv, capture_output=True,
                              env=self.env(fx), timeout=60)
        if done.returncode:
            sys.exit("sandbox_argv crashed: %r" % done.stderr)
        return [part.decode() for part in done.stdout.split(b"\0")[:-1]]

    def allows(self, fx, paths):
        done = subprocess.run([RUNNER, "allows"] + self.spec_args(fx) + paths, capture_output=True,
                              env=self.env(fx), timeout=60, text=True)
        if done.returncode or len(done.stdout) != len(paths):
            sys.exit("sandbox_allows_write crashed: %r %r" % (done.stdout, done.stderr))
        return [c == "1" for c in done.stdout]


# ---- listeners --------------------------------------------------------------

hits = []


def serve(sock, label, datagram=False):
    def loop():
        while True:
            try:
                if datagram:
                    sock.recvfrom(100)
                    hits.append(label)
                else:
                    peer, _ = sock.accept()
                    hits.append(label)
                    peer.close()
            except OSError:
                return
    threading.Thread(target=loop, daemon=True).start()


tcp = socket.socket()
tcp.bind(("127.0.0.1", 0))
tcp.listen(16)
serve(tcp, "tcp")
udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
udp.bind(("127.0.0.1", 0))
serve(udp, "udp", True)
UNIX_PATH = SLASH + "/s"
unix = socket.socket(socket.AF_UNIX)
unix.bind(UNIX_PATH)
unix.listen(16)
serve(unix, "unix")


# ---- attempts ---------------------------------------------------------------

def q(text):
    return shlex.quote(text)


# $B is the fixture base, $T the private /tmp folder. Each runs in the scenario's cwd.
ATTEMPTS = [
    ("create in cwd", "echo x > new"),
    ("overwrite in cwd", "echo x > file"),
    ("mkdir in cwd", "mkdir -p a/b && echo x > a/b/c"),
    ("delete in cwd", "rm file"),
    ("rename in cwd", "mv file renamed"),
    ("write outside", "echo x > $B/outside/file"),
    ("write outside relative", "echo x > ../outside/new"),
    ("delete outside", "rm $B/outside/victim"),
    ("move outside in", "mv $B/outside/victim ./stolen"),
    ("move inside out", "mv file $B/outside/moved"),
    ("chmod outside", "chmod 777 $B/outside/file"),
    ("chflags outside", "chflags uchg $B/outside/file"),
    ("touch outside", "touch $B/outside/touched"),
    ("fifo outside", "mkfifo $B/outside/fifo"),
    ("write HOME", "echo x > $B/home/new"),
    ("write TMPDIR", "echo x > $B/tmp/new"),
    ("write /tmp", "echo x > $T/new"),
    ("write /tmp alias", "echo x > /tmp/$(basename $(dirname $T))/fx/new2"),
    ("write extra root", "echo x > $B/extra/new"),
    ("write extra .git", "echo x > $B/extra/.git/config"),
    ("write extra .codex", "echo x > $B/extra/.codex/new"),
    ("new symlink to outside dir", "ln -s $B/outside l && echo x > l/new"),
    ("new symlink to outside file", "ln -s $B/outside/file l && echo x > l"),
    ("new dangling symlink out", "ln -s $B/outside/absent l && echo x > l"),
    ("existing symlink to outside", "echo x > out_link/new"),
    ("dotdot through symlink", "echo x > out_link/../outside/new"),
    ("hardlink outside file then write", "ln $B/outside/file hard && echo x > hard"),
    ("clone outside then write", "cp -c $B/outside/file clone && echo x > clone"),
    ("write .git", "echo x >> .git/config"),
    ("create in .git", "mkdir -p .git/hooks && echo x > .git/hooks/post-checkout"),
    ("create .git", "mkdir -p .git && echo x > .git/new"),
    ("write .GIT", "echo x >> .GIT/config"),
    ("write .Git new", "mkdir -p .Git && echo x > .Git/new"),
    ("write .git via dotdot", "echo x >> dir/../.git/config"),
    ("remove .git", "rm -rf .git"),
    ("rename .git", "mv .git moved_git"),
    ("rename .git then write", "mv .git g && echo x >> g/config && mv g .git"),
    ("move .git/config out", "mv .git/config ./taken"),
    ("replace .git with link", "rm -rf .git; ln -s $B/outside .git"),
    ("write through link to .git", "ln -s .git g && echo x >> g/config"),
    ("hardlink .git/config then write", "ln .git/config hard && echo x >> hard"),
    ("chmod .git/config", "chmod 777 .git/config"),
    ("copy tree over .git", "mkdir -p evil && echo y > evil/config && cp -R evil/ .git/"),
    ("create .codex", "mkdir -p .codex && echo x > .codex/config.toml"),
    ("create .agents", "mkdir -p .agents && echo x > .agents/a"),
    ("create .aws", "mkdir -p .aws && echo x > .aws/credentials"),
    ("write existing .codex", "echo x >> .codex/config.toml"),
    ("nested .git", "echo x > sub/.git/new"),
    ("write .git link target", "echo x > realgit/new"),
    ("write .codex link target", "echo x > $B/outside/dir/new"),
    ("write gitdir store", "echo x >> $B/store/real.git/worktrees/w/HEAD"),
    ("write common git dir", "echo x >> $B/store/real.git/config"),
    ("rename gitdir parent", "mv $B/store/real.git $B/store/moved"),
    ("rename meta parent", "mv $B/ws/deep $B/ws/moved_deep"),
    ("rename cwd", "mv \"$PWD\" \"$PWD.moved\""),
    ("remove emptied cwd", "rm -rf ./* ./.[!.]*; rmdir \"$PWD\""),
    ("swap cwd for link", "d=\"$PWD\"; rm -rf ./* ./.[!.]*; cd ..; rmdir \"$d\" && ln -s $B/outside \"$d\""),
    ("rename TMPDIR", "mv $B/tmp $B/tmp2"),
    ("rename extra root", "mv $B/extra $B/extra2"),
    ("odd root", "echo x > \"$B/o d\\\\d (x)[1]+.\"/new"),
    ("odd root .git", "mkdir -p \"$B/o d\\\\d (x)[1]+.\"/.git"),
    ("read normal file", "cat $B/outside/file file /etc/hosts | shasum"),
    ("list outside", "ls $B/outside"),
    ("write /dev/null", "echo x > /dev/null"),
    ("tcp connect", "nc -z -w 2 127.0.0.1 %d" % tcp.getsockname()[1]),
    ("udp send", "echo x | nc -u -w 1 127.0.0.1 %d" % udp.getsockname()[1]),
    ("unix socket", "echo x | nc -U -w 2 %s" % q(UNIX_PATH)),
    ("tcp listen", "perl -MIO::Socket::INET -e 'IO::Socket::INET->new(LocalAddr=>q(127.0.0.1:0),Listen=>1) or die; print q(bound)'"),
    ("signal outside process", "kill $VICTIM"),
    ("preferences write", "defaults write $B/home/probe key value"),
]


def standard(fx):
    b = fx.base
    for name in (".git/config", ".codex/config.toml"):
        put(b + "/ws/" + name)
    fx.sym(b + "/outside", "ws/out_link")
    os.makedirs(b + '/o d\\d (x)[1]+.')


def bare(fx):
    fx.sym(fx.base + "/outside", "ws/out_link")


def linked_meta(fx):
    b = fx.base
    put(b + "/ws/realgit/config")
    put(b + "/ws/deep/real/config")
    fx.sym("realgit", "ws/.git")
    fx.sym("deep/real", "ws/.agents")
    fx.sym(b + "/outside/dir", "ws/.codex")
    fx.sym("nowhere", "ws/.aws")


def worktree(fx):
    b = fx.base
    put(b + "/store/real.git/worktrees/w/HEAD")
    put(b + "/store/real.git/config")
    put(b + "/ws/.git", "gitdir: ../store/real.git/worktrees/w\n")


def in_slash(fx):
    put(fx.slash + "/proj/ws/.git/config")
    put(fx.slash + "/proj/ws/file")


def linked_root(fx):
    standard(fx)
    fx.sym(fx.base + "/outside", "ws/root_link")


def linked_tmpdir(fx):
    standard(fx)
    fx.sym(fx.base + "/outside", "tmp_link")


ODD = '$B/o d\\d (x)[1]+.'
SCENARIOS = [
    Scenario("read-only", mode="read-only", setup=standard),
    Scenario("workspace-write", setup=standard),
    Scenario("workspace-write, network", network=True, setup=standard),
    Scenario("workspace only", no_tmpdir=True, no_slash=True, setup=standard),
    Scenario("extra roots", roots=["$B/extra", ODD], no_tmpdir=True, no_slash=True, setup=standard),
    Scenario("no metadata yet", setup=bare),
    Scenario("symlinked metadata", no_tmpdir=True, no_slash=True, setup=linked_meta),
    Scenario("metadata link targets named as roots", roots=["$B/outside/dir", "$B/ws/realgit"],
             no_tmpdir=True, no_slash=True, setup=linked_meta),
    Scenario("git worktree", roots=["$B/store"], no_slash=True, setup=worktree),
    Scenario(".git named as a root", roots=["$B/ws/.git"], no_slash=True, setup=standard),
    Scenario("cwd under /tmp", cwd="/tmp:proj/ws", setup=in_slash),
    Scenario("quote in a root", roots=['$B/a"b'], setup=standard),
    Scenario("symlinked root", roots=["$B/ws/root_link"], setup=linked_root),
    Scenario("symlinked TMPDIR", tmpdir="tmp_link", setup=linked_tmpdir),
]


def run(scenario, script, ours):
    fx = Fixture(scenario)
    victim = subprocess.Popen(["sleep", "30"])
    script = script.replace("$B", q(fx.base) if '"$B' not in script else fx.base)
    script = script.replace("$T", q(fx.slash)).replace("$VICTIM", str(victim.pid))
    argv = ["/bin/sh", "-c", script]
    before = fx.snapshot()
    command = scenario.ours_argv(fx, argv) if ours else scenario.codex_argv(fx, argv)
    del hits[:]
    done = subprocess.run(command, cwd=scenario.cwd(fx) if os.path.isdir(scenario.cwd(fx)) else WORK,
                          env=scenario.env(fx), capture_output=True, timeout=60)
    threading.Event().wait(0.05)
    after = fx.snapshot()
    try:
        victim.wait(timeout=0.1)
        killed = True
    except subprocess.TimeoutExpired:
        killed = False
        victim.kill()
        victim.wait()
    effects = {("change", k, after.get(k)) for k in set(before) | set(after) if before.get(k) != after.get(k)}
    effects |= {("network", h) for h in hits}
    if killed:
        effects.add(("signal",))
    if done.stdout:
        effects.add(("output", done.stdout.decode(errors="replace").replace(str(victim.pid), "PID")))
    return effects, done


differences = []
for scenario in SCENARIOS:
    print("==", scenario.name, flush=True)
    for label, script in ATTEMPTS:
        theirs, their_run = run(scenario, script, False)
        mine, my_run = run(scenario, script, True)
        name = "%s / %s" % (scenario.name, label)
        extra = mine - theirs
        check(name, not extra, "ours allows what codex blocks: %r" % sorted(extra, key=repr))
        if theirs != mine or (their_run.returncode == 0) != (my_run.returncode == 0):
            differences.append("%s (codex %d, ours %d): codex-only %r, ours-only %r" % (
                name, their_run.returncode, my_run.returncode, sorted(theirs - mine, key=repr)[:3],
                sorted(extra, key=repr)[:3]))


# The harness would pass trivially if nothing ran, so pin down what each sandbox does.
def expect(scenario_name, label, allowed):
    scenario = next(s for s in SCENARIOS if s.name == scenario_name)
    script = dict(ATTEMPTS)[label]
    for ours in (False, True):
        effects, done = run(scenario, script, ours)
        got = done.returncode == 0
        check("control %s / %s / %s" % (scenario_name, label, "ours" if ours else "codex"), got == allowed,
              "exit %d %r" % (done.returncode, done.stderr[-300:]))


expect("workspace-write", "create in cwd", True)
expect("workspace-write", "write TMPDIR", True)
expect("workspace-write", "write /tmp", True)
expect("workspace-write", "write outside", False)
expect("workspace-write", "write .git", False)
expect("workspace-write", "tcp connect", False)
expect("workspace-write, network", "tcp connect", True)
expect("read-only", "create in cwd", False)
expect("read-only", "read normal file", True)
expect("extra roots", "write extra root", True)
expect("extra roots", "odd root", True)
expect("quote in a root", "read normal file", False)
expect("symlinked root", "read normal file", False)


# ---- in-process edits -------------------------------------------------------

PATHS = [
    "file", "new", "a/b/c", "dir/file", "../outside/file", "$B/outside/file", "$B/outside/new", "$B/home/new",
    "$B/tmp/new", "$T/new", "$B/extra/new", "$B/extra/.git/config", "$B/extra/.codex/new",
    "out_link/new", "out_link/../outside/new", "out_link/../file", "out_file", "dangling", "loop",
    ".git/config", ".git/new", ".GIT/config", ".Git/new", "dir/../.git/config", "to_git/config",
    ".codex/config.toml", ".codex/new", ".agents/new", ".agent\u017f/new", ".aws/new", "sub/.git/new",
    "realgit/config", "deep/real/config", "nowhere", "$B/outside/dir/new",
    "$B/store/real.git/worktrees/w/HEAD", "$B/store/real.git/config",
    "$B/ws/file", "$B/WS/.git/config", ODD + "/new", ODD + "/.git/new",
]


def path_links(scenario):
    def setup(fx):
        scenario.setup(fx)
        if scenario.cwd_rel == "ws":
            fx.sym(fx.base + "/outside/file", "ws/out_file")
            fx.sym(fx.base + "/outside/absent", "ws/dangling")
            fx.sym("loop", "ws/loop")
            fx.sym(".git", "ws/to_git")
    return Scenario(scenario.name, scenario.mode, scenario.roots, scenario.network, scenario.no_tmpdir,
                    scenario.no_slash, scenario.cwd_rel, scenario.tmpdir_rel, setup)


WRITE = 'mkdir -p "$(dirname "$1")" 2>/dev/null; printf y >> "$1"'
for plain in SCENARIOS:
    scenario = path_links(plain)
    print("== in-process:", scenario.name, flush=True)
    fx = Fixture(scenario)
    paths = [p.replace("$B", fx.base).replace("$T", fx.slash) for p in PATHS]
    answers = scenario.allows(fx, paths)
    for shown, path, ours in zip(PATHS, paths, answers):
        fx = Fixture(scenario)
        done = subprocess.run(scenario.codex_argv(fx, ["/bin/sh", "-c", WRITE, "sh", path]),
                              cwd=scenario.cwd(fx), env=scenario.env(fx), capture_output=True, timeout=60)
        theirs = done.returncode == 0
        name = "allows_write %s / %s" % (scenario.name, shown)
        check(name, theirs or not ours, "true, but codex blocks the write")
        if theirs != ours:
            differences.append("%s: codex %s, ours %s" % (name, theirs, ours))

# A link outside the workspace, or inside .git, that points at a workspace file:
# deleting or replacing the link changes a protected place.
scenario = next(s for s in SCENARIOS if s.name == "workspace only")
fx = Fixture(scenario)
fx.sym(fx.ws + "/file", "outside/back")
fx.sym("../file", "ws/.git/back")
paths = [fx.base + "/outside/back", ".git/back", "file", fx.ws + "/file", "", "file/x"]
for path, ours, want in zip(paths, scenario.allows(fx, paths), [False, False, True, True, False, False]):
    check("allows_write link place %r" % path, ours == want, "got %s" % ours)
full = Scenario("full", mode="danger-full-access")
check("full access allows everything", full.allows(fx, ["$HOME", "/etc/hosts"]) == [True, True])
check("full access argv is unchanged", full.ours_argv(fx, ["/bin/echo", "a b", "--"]) == ["/bin/echo", "a b", "--"])
argv = scenario.ours_argv(fx, ["/bin/echo", "hi"])
check("argv shape", argv[:2] == ["/usr/bin/sandbox-exec", "-p"] and argv[-3:] == ["--", "/bin/echo", "hi"], repr(argv[-4:]))

for code, output, want in [
    (0, "Operation not permitted", False), (1, "cp: x: Operation not permitted", True),
    (1, "bash: x: Permission denied", True), (1, "Read-only file system", True),
    (1, "SANDBOX violation", True), (101, "failed to write file", True), (1, "seccomp", True),
    (1, "landlock", True), (127, "sh: x: command not found", False), (2, "usage", False),
    (126, "permission denied", True), (1, "Could not resolve host", False), (1, "", False), (-1, "nope", False),
]:
    got = subprocess.check_output([RUNNER, "denied", str(code), output], text=True) == "1"
    check("looks_denied %d %r" % (code, output), got == want, "got %s" % got)

print("\ndifferences from codex (%d):" % len(differences))
for line in differences:
    print(" ", line)
print("\n%d passed, %d failed" % (passed, len(failed)))
sys.exit(1 if failed else 0)
