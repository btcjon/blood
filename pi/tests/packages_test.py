#!/usr/bin/env python3
"""install / list / update / remove without official pi, using pi's layout."""
import json, os, subprocess, tempfile

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blood-pi")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = os.path.realpath(tmp)
        agent, work = tmp + "/agent", tmp + "/work"
        os.makedirs(work)
        write(agent + "/settings.json", json.dumps({"theme": "dark"}))
        env = {"PATH": os.environ["PATH"], "HOME": tmp, "PI_CODING_AGENT_DIR": agent,
               "npm_config_cache": tmp + "/npm-cache", "npm_config_offline": "true", "GIT_CONFIG_NOSYSTEM": "1",
               "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}

        def run(*args, ok=True, **kw):
            r = subprocess.run([BIN, *args], cwd=work, env=env, capture_output=True, text=True, timeout=120, **kw)
            assert (r.returncode == 0) == ok, (args, r.returncode, r.stdout, r.stderr)
            return r.stdout + r.stderr

        def settings():
            with open(agent + "/settings.json") as f:
                return json.load(f)

        def commands(*extra):
            return run(*extra, "--mode", "rpc", "--no-session", input=json.dumps({"type": "get_commands", "id": "1"}) + "\n")

        # local path
        write(tmp + "/local/skills/localskill/SKILL.md", "---\nname: localskill\ndescription: d\n---\nb\n")
        run("install", "../local")
        assert settings() == {"theme": "dark", "packages": [tmp + "/local"]}, settings()
        assert "localskill" in commands()
        print("PASS a local package is recorded and its skill loads")

        # git, served from a file:// repository
        repo = tmp + "/repo"
        write(repo + "/prompts/gitprompt.md", "one\n")

        def git(*a):
            subprocess.run(["git", "-C", repo, *a], check=True, env=env, capture_output=True)

        git("init", "-q")
        git("add", ".")
        git("commit", "-qm", "1")
        source = "git:file://" + repo
        run("install", source)
        clone = agent + "/git/file" + repo
        assert os.path.exists(clone + "/prompts/gitprompt.md"), os.listdir(agent + "/git")
        assert "gitprompt" in commands()
        write(repo + "/prompts/second.md", "two\n")
        git("add", ".")
        git("commit", "-qm", "2")
        run("update")
        assert os.path.exists(clone + "/prompts/second.md")
        print("PASS a git package installs, loads and updates")

        # npm, from a local tarball so no network is used
        write(tmp + "/npmpkg/package.json", json.dumps({"name": "bp-demo", "version": "1.0.0", "pi": {"skills": ["./res"]}}))
        write(tmp + "/npmpkg/res/npmskill/SKILL.md", "---\nname: npmskill\ndescription: d\n---\nb\n")
        subprocess.run(["npm", "pack", "--silent", "--pack-destination", tmp], cwd=tmp + "/npmpkg", check=True, env=env, capture_output=True)
        run("install", "npm:bp-demo@file:" + tmp + "/bp-demo-1.0.0.tgz")
        assert os.path.exists(agent + "/npm/node_modules/bp-demo/res/npmskill/SKILL.md")
        assert "npmskill" in commands()
        print("PASS an npm package installs under pi's directory and loads")

        listing = run("list")
        assert "User packages:" in listing and source in listing and "npm:bp-demo" in listing, listing
        data = settings()
        data["packages"] = [{"source": p, "skills": []} if p.startswith("npm:") else p for p in data["packages"]]
        write(agent + "/settings.json", json.dumps(data))
        assert "npmskill" not in commands() and "(filtered)" in run("list")
        print("PASS list shows packages and filters are honoured")

        run("remove", "npm:bp-demo")
        run("remove", source)
        run("remove", "../local")
        assert settings()["packages"] == [] and settings()["theme"] == "dark", settings()
        assert not os.path.exists(clone) and not os.path.exists(agent + "/npm/node_modules/bp-demo")
        assert os.path.exists(tmp + "/local/skills/localskill/SKILL.md")
        run("remove", "npm:nothing", ok=False)
        run("install", "git:github.com/a/../../x", ok=False)
        print("PASS remove cleans managed copies and keeps local folders")

        # project scope
        run("install", tmp + "/local", "-l")
        with open(work + "/.pi/settings.json") as f:
            assert json.load(f)["packages"] == [tmp + "/local"]
        assert "Project packages:" in run("list", "-a") and "localskill" in commands("-a")
        print("PASS -l records in the project")

        # auth without pi
        assert "not_ready" in run("auth", "check", "groq", ok=False)
        write(agent + "/auth.json", json.dumps({"groq": {"type": "api_key", "key": "k-123"}, "xai": {"type": "oauth"}}))
        assert run("auth", "check", "--provider", "groq").strip() == "ready"
        assert run("auth", "print-api-key", "--provider", "groq").strip() == "k-123"
        run("auth", "logout", "groq")
        with open(agent + "/auth.json") as f:
            assert json.load(f) == {"xai": {"type": "oauth"}}
        assert os.stat(agent + "/auth.json").st_mode & 0o077 == 0
        print("PASS auth check, print-api-key and logout work without pi")
    print("PACKAGES_ALL_OK")


if __name__ == "__main__":
    main()
