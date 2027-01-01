#!/usr/bin/env python3
"""Release discovery, verified toolchains, and isolated conversion checks."""

import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = Path(
    os.environ.get("BLOOD_MAINT_HOME", Path.home() / ".local/share/blood-maintenance")
)
MAC = platform.system() == "Darwin"
TARGET = "macos-arm64" if MAC else "linux-x86_64"
LAB = Path(os.environ.get("BLOOD_LAB", HOME / "toolchains"))
API = "https://api.github.com/repos/"
PROJECTS = {
    "agy": ["."],
    "cc": ["."],
    "codex": ["."],
    "codex/engine": ["."],
    "pi": ["."],
    "grok": ["."],
    "pi-durable": ["."],
    "rea-craft": ["cli.main", "desktop.main"],
    "t3": ["t3_tui.main", "t3_http.main", "server.main", "t3_desktop.main"],
}


def save(file, data):
    file.parent.mkdir(parents=True, exist_ok=True)
    tmp = file.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    tmp.replace(file)


def run(*cmd, cwd=None, timeout=1200):
    print("+", *cmd, flush=True)
    subprocess.run(cmd, cwd=cwd, timeout=timeout, check=True)


def fetch(url):
    return json.loads(
        subprocess.check_output(
            ["curl", "-fsSL", "--max-time", "90", "--retry", "2", url], timeout=300
        )
    )


def latest():
    release = fetch(API + "anomalyco/blood/releases/latest")
    if (
        not re.fullmatch(r"v\d+\.\d+\.\d+", release["tag_name"])
        or release["prerelease"]
        or release["draft"]
    ):
        raise ValueError("Unexpected release")
    return release


def version(root):
    f = root / "workspace.blood"
    if not f.exists():
        f = root / "package.blood"
    if not f.exists():
        return None
    m = re.search(r'toolchain:\s*"([0-9.]+)"', f.read_text())
    return m[1] if m else "unversioned"


def install(release):
    ver = release["tag_name"][1:]
    if not re.fullmatch(r"\d+\.\d+\.\d+", ver):
        raise ValueError(ver)
    folder = LAB / ("blood-" + ver)
    compiler = folder / "blood"
    cache = LAB / "dl" / ver
    cache.mkdir(parents=True, exist_ok=True)
    archive = "blood-" + ver + "-" + TARGET + ".tar.gz"
    assets = {x["name"]: x for x in release["assets"]}
    for name in [archive, "UPGRADE.md", "api-diff.txt"]:
        if name not in assets and name != archive:
            continue
        asset = assets[name]
        digest = asset["digest"]
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
            raise ValueError(name)
        file = cache / name

        def valid(p):
            if not p.is_file():
                return False
            with p.open("rb") as f:
                return (
                    "sha256:" + hashlib.file_digest(f, "sha256").hexdigest() == digest
                )

        if not valid(file):
            tmp = file.with_suffix(".partial")
            run(
                "curl",
                "--proto",
                "=https",
                "--retry",
                "3",
                "-fsSL",
                "--max-time",
                "600",
                "-o",
                tmp,
                asset["browser_download_url"],
            )
            if not valid(tmp):
                raise ValueError("Bad digest for " + name)
            tmp.replace(file)
    if not compiler.exists():
        with tempfile.TemporaryDirectory(dir=LAB) as temp:
            dest = Path(temp) / "unpacked"
            with tarfile.open(cache / archive) as tar:
                tar.extractall(dest, filter="data")
            dest.rename(folder)
    os.environ.update(
        BLOOD_TOOLCHAIN="local", REA_BLOOD=str(compiler), BLOOD=str(compiler)
    )
    actual = subprocess.check_output([compiler, "--version"], text=True)
    if not actual.startswith("blood " + ver + " "):
        raise ValueError(actual)
    for topic in ("std", "language"):
        (cache / (topic + ".txt")).write_bytes(
            subprocess.check_output([compiler, "guide", topic])
        )
    return compiler


def check(root, project, compiler, output):
    here = root / project
    output.mkdir(exist_ok=True, parents=True)
    if project == "rea-craft":
        run(
            "npm",
            "ci",
            "--prefix",
            "tools/port",
            "--ignore-scripts",
            "--no-audit",
            "--no-fund",
            cwd=here,
        )
        os.environ["REA_CRAFT_HOME"] = str(here)
    run(compiler, "check", "--all-errors", cwd=here)
    run(compiler, "test", cwd=here)
    for entry in PROJECTS[project]:
        name = project.replace("/", "-") + "-" + entry
        run(compiler, "build", entry, "-o", output / name, cwd=here)
    if project == "rea-craft" and MAC:
        os.environ["REA_CLI"] = str(output / "rea-craft-cli.main")
        run("node", "--test", "tools/port/review.test.mjs", cwd=here)
        run("bash", "apps/macos-helper/tests/run_tests.sh", cwd=here)


def migrate(root, project, compiler, ver):
    here = root / project
    old = version(here)
    if old == ver:
        return
    if (
        old
        and old != "unversioned"
        and tuple(map(int, old.split("."))) > tuple(map(int, ver.split(".")))
    ):
        raise ValueError("Never automatically downgrade " + project)
    if not old or old == "unversioned":
        raise ValueError("Missing version in " + project)
    run(compiler, "pkg", "update", cwd=here)
    run(
        compiler,
        "rewrite",
        "--to",
        ver,
        "--from",
        old,
        "--apply",
        "--allow-dirty",
        cwd=here,
    )
    if version(here) != ver:
        raise ValueError("Manifest needs migration")
    if project in ("cc", "codex", "t3") and (here / "README.md").exists():
        f = here / "README.md"
        f.write_text(f.read_text().replace(old, ver))
    if project == "rea-craft":
        for name in ("pkg/port/src/coach.blood", "scripts/install_app.sh", "README.md"):
            file = here / name
            file.write_text(file.read_text().replace(old, ver))


def linux():
    release = latest()
    ver = release["tag_name"][1:]
    source = "https://github.com/btcjon/blood.git"
    revision = subprocess.check_output(
        ["git", "ls-remote", source, "refs/heads/main"], text=True, timeout=90
    ).split()[0]
    state = HOME / "status.json"
    prev = json.loads(state.read_text()) if state.exists() else {}
    same = prev.get("version") == ver and prev.get("revision") == revision
    report = {
        "checked": int(time.time()),
        "version": ver,
        "revision": revision,
        "results": prev.get("results", {}) if same else {},
    }
    try:
        report["craft"] = fetch(API + "forgoneops/blood-craft-anything/commits/HEAD")[
            "sha"
        ]
    except Exception:
        report["craft"] = "unavailable"
    if same and "reused" in prev:
        report["reused"] = prev["reused"]
    save(state, report)
    if (
        same
        and prev.get("complete")
        and (
            "needs review" not in report["results"].values()
            or int(time.time()) - prev.get("built", 0) < 86400
        )
    ):
        report["built"] = prev.get("built", 0)
        report["complete"] = True
        save(state, report)
        return
    install(release)
    with tempfile.TemporaryDirectory(dir=HOME) as temp:
        src = Path(temp) / "src"
        run("git", "clone", "--depth", "1", "--branch", "main", source, src)
        if (
            subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=src, text=True
            ).strip()
            != revision
        ):
            raise RuntimeError("Source changed during clone")
        old = prev.get("revision", "")
        changes = None
        if (
            prev.get("version") == ver
            and old != revision
            and re.fullmatch("[0-9a-f]{40}", old)
        ):
            try:
                run("git", "fetch", "--depth", "1", "origin", old, cwd=src)
                changes = subprocess.check_output(
                    ["git", "diff", "--name-only", old, revision], cwd=src, text=True
                ).splitlines()
            except subprocess.CalledProcessError:
                pass
        for p in PROJECTS:
            if changes is not None and prev.get("results", {}).get(p) == "passed":
                touched = any(
                    path.startswith(p + "/")
                    and not (p == "codex" and path.startswith("codex/engine/"))
                    for path in changes
                )
                if not touched:
                    report["results"][p] = "passed"
                    report.setdefault("reused", []).append(p)
                    continue
            if version(src / p) is None:
                report["results"][p] = "no published manifest"
                continue
            if p in ("t3", "rea-craft"):
                report["results"][p] = "macOS workspace"
                continue
            if report["results"].get(p) == "passed":
                continue
            with (HOME / (p.replace("/", "-") + ".log")).open("w") as log:
                result = subprocess.run(
                    [
                        sys.executable,
                        __file__,
                        "candidate",
                        str(src),
                        p,
                        ver,
                        str(Path(temp) / "bin"),
                    ],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                )
            report["results"][p] = (
                "passed" if result.returncode == 0 else "needs review"
            )
            save(state, report)
    report["built"] = int(time.time())
    report["complete"] = True
    save(state, report)


if __name__ == "__main__":
    HOME.mkdir(parents=True, exist_ok=True)
    action, *args = sys.argv[1:]
    if action == "linux":
        linux()
    elif action == "candidate":
        src, p, ver, out = args
        compiler = LAB / ("blood-" + ver) / "blood"
        migrate(Path(src), p, compiler, ver)
        check(Path(src), p, compiler, Path(out))
    elif action == "install":
        print(install(latest()))
    else:
        raise SystemExit("Expected linux, candidate or install")
