"""Install already tested binaries, keeping a restorable copy at each destination."""

import subprocess
import shutil
import tempfile
from pathlib import Path
from blood import HOME, run

NAMES = {
    "agy": "blood-agy",
    "cc": "blood-claude-code",
    "pi": "blood-pi",
    "codex": "blood-codex",
    "grok": "blood-grok",
    "rea-craft": "blood-rea-craft",
    "t3": "blood-t3",
    "pi-durable": "blood-pi-durable",
}
OUTPUTS = {
    "agy": {"agy-.": "blood_agy"},
    "cc": {"cc-.": "claude_code_blood"},
    "pi": {"pi-.": "blood-pi"},
    "codex": {"codex-.": "blood-codex", "codex-engine-.": "engine/blood-engine"},
    "grok": {"grok-.": "blood_grok"},
    "rea-craft": {"rea-craft-cli.main": "dist/blood-rea-craft-cli"},
    "t3": {
        "t3-server.main": "dist/blood-t3",
        "t3-t3_http.main": "dist/blood-t3-http",
        "t3-t3_tui.main": "dist/blood-t3-tui",
        "t3-t3_desktop.main": "dist/blood-t3-desktop",
    },
    "pi-durable": {},
}


def swap(new, old):
    previous = HOME / "rollback" / old.relative_to("/")
    previous.parent.mkdir(parents=True, exist_ok=True)
    if previous.exists():
        if previous.is_dir():
            shutil.rmtree(previous)
        else:
            previous.unlink()
    if old.exists():
        old.rename(previous)
    try:
        new.rename(old)
    except Exception:
        if previous.exists():
            previous.rename(old)
        raise


def sign(app, binary, helper, watch):
    resources = app / "Contents/Resources"
    shutil.copy2(binary, app / "Contents/MacOS/blood-rea-craft")
    shutil.copy2(helper, resources / "blood-rea-craft-upstream-helper")
    shutil.copy2(watch, resources / "upstream-watch.json")
    import re

    ids = subprocess.check_output(
        ["security", "find-identity", "-v", "-p", "codesigning"], text=True
    )
    identity = next(iter(re.findall(r'"(Developer ID Application:[^"]+)"', ids)), "-")
    for target in (resources / "blood-rea-craft-upstream-helper", app):
        run("codesign", "--force", "--sign", identity, target)
    run("codesign", "--verify", "--deep", "--strict", app)


def install_group(group, src, out):
    local = Path.home() / "Projects" / NAMES[group]
    if group == "rea-craft":
        helper = out / "upstream-helper"
        run(
            "clang",
            "-fobjc-arc",
            "-framework",
            "AppKit",
            "-framework",
            "Foundation",
            "-framework",
            "WebKit",
            src / "apps/macos-helper/upstream-helper.m",
            "-o",
            helper,
        )
        targets = [
            local / "dist/blood-rea-craft.app",
            Path("/Applications/Blood REA Craft.app"),
        ]
        for target in targets:
            if not target.exists():
                continue
            with tempfile.TemporaryDirectory(dir=target.parent) as td:
                app = Path(td) / target.name
                shutil.copytree(target, app, symlinks=True)
                sign(
                    app,
                    out / "rea-craft-desktop.main",
                    helper,
                    src / "upstream-watch.json",
                )
                swap(app, target)
    for key, rel in OUTPUTS[group].items():
        target = local / rel
        if not target.is_file() or target.is_symlink():
            continue
        tmp = target.with_name("." + target.name + ".candidate")
        shutil.copy2(out / key, tmp)
        swap(tmp, target)
