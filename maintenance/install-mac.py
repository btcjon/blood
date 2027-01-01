"""Install the local release publisher under the logged-in macOS account."""

import os
import plistlib
import shutil
import subprocess
from pathlib import Path

user = Path.home()
support = user / "Library/Application Support/BloodMaintenance"
support.mkdir(parents=True, exist_ok=True)
for f in ("blood.py", "mac.py", "deploy.py"):
    shutil.copy2(Path(__file__).with_name(f), support / f)
name = "org.blood-conversions.publisher"
plist = user / "Library/LaunchAgents" / (name + ".plist")
path = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
env = dict(
    HOME=str(user),
    PATH=path,
    LANG="en_US.UTF-8",
    BLOOD_MAINT_HOME=str(support),
    BLOOD_LAB=str(user / "Projects/ruddir-blood/lab/toolchains"),
    GIT_TERMINAL_PROMPT="0",
)
if os.environ.get("BLOOD_CHECK_HOST"):
    env["BLOOD_CHECK_HOST"] = os.environ["BLOOD_CHECK_HOST"]
config = dict(
    Label=name,
    ProgramArguments=[
        shutil.which("python3", path=path),
        "-B",
        str(support / "mac.py"),
    ],
    EnvironmentVariables=env,
    RunAtLoad=True,
    ProcessType="Background",
    Nice=10,
    StartCalendarInterval=[dict(Hour=h, Minute=40) for h in (0, 6, 12, 18)],
    StandardOutPath=str(support / "publisher.log"),
    StandardErrorPath=str(support / "errors.log"),
)
plist.write_bytes(plistlib.dumps(config))
domain = "gui/" + str(os.getuid())
subprocess.run(["launchctl", "bootout", domain + "/" + name], capture_output=True)
subprocess.run(["launchctl", "bootstrap", domain, plist], check=True)
