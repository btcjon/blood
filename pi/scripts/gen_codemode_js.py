#!/usr/bin/env python3
"""Write codemode_js.blood from js/codemode.js."""
import os, sys

root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def generate():
    out = ["namespace blood_pi", "", "// Generated from js/codemode.js by scripts/gen_codemode_js.py. Do not edit.", "",
           "pub fn codemode_runner() -> str {", "    let l: Vec<str> = []"]
    for line in open(os.path.join(root, "js/codemode.js"), encoding="utf-8").read().rstrip("\n").split("\n"):
        esc = line.replace("\\", "\\\\").replace('"', '\\"').replace("$", "$$")
        out.append('    l.push("%s")' % esc)
    out += ['    "${std.text.join(l, "\\n")}\\n"', "}", ""]
    return "\n".join(out)


if __name__ == "__main__":
    with open(os.path.join(root, "codemode_js.blood"), "w", encoding="utf-8") as f:
        f.write(generate())
