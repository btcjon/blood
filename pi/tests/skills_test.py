#!/usr/bin/env python3
"""Skills and prompt templates: where they are found, how the system prompt
lists them and how /skill:name and /template expand, next to real pi."""
import json, os, re, shutil
from stublib import Env, Stub, have_pi, write


def skill(path, name, desc, extra="", body="Do it."):
    head = "---\n" + ("name: %s\n" % name if name else "") + ("description: %s\n" % desc if desc else "") + extra
    write(path, head + "---\n" + body + "\n")


ARGS_TEMPLATE = ("one=$1 two=$2 all=$@ ARGS=$ARGUMENTS def=${1:-none} third=${3:-fallback $1} "
                 "rest=${@:2} two-from=${@:2:2} zero=${@:0} empty=${@:-nothing} missing=[$9] lit=$ x$ ${nope}")

COMMANDS = [
    '/args a "b c" d\'e \'f "g"\' "x \\"y\\" \\z" ""',
    "/args",
    "/args 'open one two",
    "/plain extra words",
    "/listed",
    "/proj",
    "/skill:alpha go now",
    "/skill:folded",
    "/skill:nope x",
    "/skill:hidden",
]


def fixtures(env):
    a, w, home = env.agent, env.work, env.tmp
    skill(a + "/skills/alpha/SKILL.md", "alpha", "Alpha <does> & \"things\"", body="# Alpha\n\nRead refs/x.md.")
    skill(a + "/skills/loose.md", "loose", "A loose markdown skill")
    skill(a + "/skills/nodesc/SKILL.md", "nodesc", "")
    skill(a + "/skills/group/inner/deep/SKILL.md", None, "Deeply nested, named by folder")
    skill(a + "/skills/group/readme.md", "readme", "Ignored below the top")
    skill(a + "/skills/hidden/SKILL.md", "hidden", "Only by command", "disable-model-invocation: true\n")
    skill(a + "/skills/folded/SKILL.md", "folded", ">-\n  one\n  two", "metadata:\n  name: wrong\n")
    skill(a + "/skills/off/SKILL.md", "off", "Turned off in settings")
    skill(a + "/skills/skipped/SKILL.md", "skipped", "Listed in .gitignore")
    write(a + "/skills/.gitignore", "skipped/\n")
    skill(home + "/.agents/skills/shared/SKILL.md", "shared", "From ~/.agents")
    skill(home + "/.agents/skills/top.md", "top", "Ignored at the top of .agents")
    skill(home + "/.agents/skills/alpha/SKILL.md", "alpha", "Loses the name clash")
    skill(w + "/.agents/skills/near/SKILL.md", "near", "From the project .agents")
    skill(w + "/.pi/skills/proj/SKILL.md", "projskill", "From .pi")
    skill(home + "/elsewhere/extra/SKILL.md", "extra", "Named in settings")
    write(a + "/prompts/args.md", "---\ndescription: Show arguments\n---\n" + ARGS_TEMPLATE)
    write(a + "/prompts/plain.md", "Just this.\n")
    write(a + "/prompts/sub/nested.md", "Not found: folders are not searched.")
    write(home + "/more/deep/listed.md", "Listed in settings.")
    write(w + "/.pi/prompts/proj.md", "Project template.")
    write(a + "/settings.json", json.dumps({"skills": ["~/elsewhere", "!off"], "prompts": ["~/more"]}))


def section(text):
    m = re.search(r"<skills>\n(.*)\n</skills>", text, re.S)
    if not m:
        return None, []
    skills = re.findall(r"  <skill>\n.*?\n  </skill>", m.group(1), re.S)
    return re.sub(r"  <skill>.*</skill>\n", "", m.group(1), flags=re.S), sorted(skills)


def run(pi):
    stub = Stub()
    env = Env(stub)
    fixtures(env)
    stub.turn = lambda body: "done"
    base = ["--no-session", "--approve"]

    def clean(text):
        return text.replace(env.tmp, "$TMP")

    def ask(prompt, *args):
        stub.bodies.clear()
        env.run(*base, *args, "-p", prompt, pi=pi)
        return clean(stub.users()[-1]), section(clean(stub.system()))

    got = {"users": [], "prompt": ask("hi")[1]}
    for c in COMMANDS:
        got["users"].append(ask(c)[0])
    got["bash only"] = ask("hi", "--tools", "bash")[1][0]
    got["no reader"] = ask("hi", "--tools", "write")[1][0]
    got["no skills"] = ask("hi", "--no-skills", "--skill", env.tmp + "/elsewhere/extra")[1][1]
    got["untrusted"] = ask("hi", "--no-approve")[1][1]
    got["no templates"] = [c for c in env.commands("--approve", "--no-prompt-templates", pi=pi) if c.lstrip("/") == "plain"]
    # RPC names commands with or without the slash, depending on the build.
    got["commands"] = sorted(c.lstrip("/") for c in env.commands("--approve", pi=pi)
                             if c.lstrip("/").startswith(("skill:", "args", "plain", "nested", "listed", "proj")))
    shutil.rmtree(env.tmp)
    return got


def main():
    mine = run(False)
    intro, skills = mine["prompt"]
    names = sorted(re.search(r"<name>(.*)</name>", s).group(1) for s in skills)
    assert names == ["alpha", "deep", "extra", "folded", "loose", "near", "projskill", "shared"], names
    assert "Use the read tool" in intro and "Use bash to load" in mine["bash only"] and mine["no reader"] is None
    print("PASS skills from every location are listed in the system prompt")
    assert mine["users"][6].startswith('<skill name="alpha" location="$TMP/agent/skills/alpha/SKILL.md">\nReferences are relative to '), mine["users"][6]
    assert mine["users"][6].endswith("</skill>\n\ngo now")
    print("PASS /skill:name carries its location and the arguments")
    assert mine["users"][0].startswith("one=a two=b c all=a b c d'e f \"g\" x \"y\" \\z  "), mine["users"][0]
    assert mine["users"][4] == "Listed in settings.", mine["users"][4]
    print("PASS prompt template arguments and settings arrays")

    if not have_pi():
        print("SKIP side by side: pi is not installed")
        return
    theirs = run(True)
    bad = []
    for key in mine:
        if key == "users":
            for c, a, b in zip(COMMANDS, mine[key], theirs[key]):
                if a != b:
                    bad.append("%r\n  blood-pi: %r\n  pi:       %r" % (c, a, b))
        elif mine[key] != theirs[key]:
            bad.append("%s\n  blood-pi: %r\n  pi:       %r" % (key, mine[key], theirs[key]))
    assert not bad, "\n".join(bad)
    print("PASS same skills section and expansions as pi")


if __name__ == "__main__":
    main()
