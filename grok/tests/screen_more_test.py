#!/usr/bin/env python3
"""Mouse, colors, diffs, settings, the permission card, @ files and the extra keys."""
import os, subprocess, sys, tempfile, threading
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vt
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "screen_test.py")).read().split("def main():")[0].replace("import vt\n", ""))


def row_of(screen, word):
    for i, line in enumerate(screen.split("\n")):
        if word in line:
            return i + 1
    return 0


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Stub)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as home:
        home = os.path.realpath(home)
        work = f"{home}/work"
        os.makedirs(work)
        subprocess.run(["git", "init", "-q", work], check=True)
        with open(f"{work}/code.py", "w") as f:
            f.write("def f():\n    return 1\n")
        with open(f"{work}/zebra.txt", "w") as f:
            f.write("z\n")
        os.makedirs(f"{home}/.blood-grok")
        with open(f"{home}/.blood-grok/pager.toml", "w") as f:
            f.write("[scrollback.blocks.edit]\ndual_line_numbers = true\n")
        os.makedirs(f"{home}/bin")
        with open(f"{home}/bin/pbcopy", "w") as f:
            f.write(f"#!/bin/sh\ncat > {home}/clipboard\n")
        os.chmod(f"{home}/bin/pbcopy", 0o755)
        argv = [BIN, "--provider", "xai", "--api-key", "k", "--base-url", f"http://127.0.0.1:{server.server_port}/v1"]
        env = {"HOME": home, "PATH": f"{home}/bin:/usr/bin:/bin", "TERM": "xterm-256color", "COLORTERM": "truecolor"}
        t = vt.Term(argv, env, work)
        raw = []
        feed = t.screen.feed
        t.screen.feed = lambda d: (raw.append(d), feed(d))

        def see(keys, secs=1.0):
            t.send(keys, secs)
            return t.screen.text()

        def click(x, y, secs=.8):
            return see(f"\x1b[<0;{x};{y}M\x1b[<0;{x};{y}m", secs)

        t.pump(3)
        check("theme colors are Grok's own values", "48;2;20;20;20" in "".join(raw))

        # permission card
        replies[:] = [("edit", {"path": "code.py", "old_text": "return 1", "new_text": "return 2"}),
                      "# Title\n\nUse `thing` and **this**.\n\n```python\ndef g():\n    return \"x\"  # why\n```\n\n| a | b |\n|---|---|\n| 1 | 2 |\n"]
        see("change it", .3)
        s = see("\r", 5)
        check("the permission card lists the choices", all(w in s for w in ("Permission needed: edit", "1. [y] Allow once", "3. [n] Deny", "Always allow")), s)
        s = see("\r", 5)
        check("Enter takes the first choice", open(f"{work}/code.py").read() == "def f():\n    return 2\n", s)
        check("an edit draws as a diff with two number columns", "2      -     return 1" in s and "     2 +     return 2" in s, s)
        data = "".join(raw)
        check("code is highlighted", "38;2;187;154;247mdef" in data and "38;2;158;206;106m\"x\"" in data and "38;2;81;89;125m# why" in data, "")
        check("Markdown headings, marks and tables are styled", "Title" in s and "# Title" not in s and "**" not in s and "a │ b" in s and "─┼─" in s, s)

        # mouse
        y = row_of(s, "Title")
        s = click(10, y)
        check("a click selects an entry", "┌──" in s and "Space:prompt" in s, s)
        s = click(20, row_of(s, "Build anything"))
        check("a click on the prompt returns to it", "Space:prompt" not in s, s)
        y = row_of(s, "Title")
        s = see(f"\x1b[<0;6;{y}M\x1b[<32;40;{y + 2}M\x1b[<0;40;{y + 2}m", 1.2)
        check("dragging copies lines", "copied" in s.lower(), s)

        # settings window
        s = see("/settings\r", 1.5)
        check("/settings opens a window", "Settings  (Enter" in s and "Sticky prompt header" in s, s)
        see("\x1b[B", .4)
        s = see("\r", .8)
        check("Enter changes the selected setting", "Compact mode                  on" in s, s)
        s = click(20, row_of(s, "Timestamps"))
        check("a click changes a setting", "Timestamps                    off" in s, s)
        see("\x1b", .6)

        # @ files, stash, Esc Esc, history
        see("look at @", 1.5)
        s = see("zeb", .7)
        check("@ offers project files", "Files: @zeb" in s and "zebra.txt" in s, s)
        s = see("\r", .8)
        check("choosing one puts it in the prompt", "look at @zebra.txt" in s, s)
        s = see("\x13", .7)
        check("Ctrl+S stashes the draft", "Build anything" in s, s)
        s = see("\x13", .7)
        check("and brings it back", "look at @zebra.txt" in s, s)
        see("\x1b", .3)
        s = see("\x1b", .7)
        check("Esc twice clears the draft", "Build anything" in s, s)
        s = see("/history\r", 1.5)
        check("/history lists prompts", "Prompt history" in s and "change it" in s, s)
        see("\x1b", .6)
        s = see("?", .7)
        check("? opens the palette", "Commands  search" in s, s)
        see("\x1b", .6)
        see("/vim-mode all\r", 1.2)
        see("alpha beta", .5)
        see("\x1b", .5)
        see("0", .3)
        s = see("dw", .8)
        check("vim operators work in the prompt", "❯ beta" in s, s)
        see("\x03", .5)
        see("i", .3)
        for name in ("usage", "privacy", "tutorial", "config-agents", "context-window 200k", "release-notes", "import-claude", "marketplace", "docs"):
            s = see(f"/{name}\r", 1.0)
            check(f"/{name} answers", "Unknown" not in s, s)
        s = t.screen.text()
        check("/context-window changes the shown size", "/ 200k" in s, s)
        # Ctrl+B leaves a running command in the background
        replies[:] = [("bash", {"command": "echo first; sleep 30; echo last"}), "moved on"]
        see("/always-approve\r", 1.2)
        see("run it\r", 1.5)
        s = see("\x02", 4)
        check("Ctrl+B moves a running command to the background", "moved on" in s, s)
        s = see("/tasks\r", 1.5)
        check("and it is listed as a task", "sleep 30" in s or "first" in s or "running" in s, s)
        see("\x1b", .6)
        replies[:] = [("bash", {"command": "sleep 40"}), "stopped it"]
        see("again\r", 1.5)
        s = see("\x03", 4)
        check("Ctrl+C stops a running command", "stopped it" in s or "cancel" in s.lower(), s)
        # ! runs a shell command without the model
        s = see("!echo shell-$((6*7))\r", 3)
        check("! runs a command in the shell", "shell-42" in s, s)
        # drag part of a line
        y = row_of(s, "shell-42")
        x = s.split("\n")[y - 1].index("shell-42") + 1
        s = see(f"\x1b[<0;{x};{y}M\x1b[<32;{x + 4};{y}M\x1b[<0;{x + 4};{y}m", 1.2)
        check("a drag within a line copies", "copied" in s.lower(), s)
        check("and copies only the dragged part", open(f"{home}/clipboard").read() == "shell", s)
        # Esc does not cancel a turn
        replies[:] = [("bash", {"command": "sleep 3; echo slept"}), "finished anyway"]
        see("wait\r", .5)
        s = see("\x1b", 6)
        check("Esc does not cancel a turn", "finished anyway" in s, s)
        # prompt suggestions: ghost text after a turn, Tab or Right takes it
        see("/vim-mode off\r", 1.2)
        suggest_replies[:] = ['"run the tests again"']
        replies[:] = ["All set."]
        see("say hi\r", 4)
        s = see("", 1.5)
        check("a next-prompt suggestion shows as ghost text", "run the tests again" in s and "Build anything" not in s, s)
        s = see("\t", .8)
        check("Tab takes the suggestion into the prompt", "❯ run the tests again" in s, s)
        see("\x15", .5)
        suggest_replies[:] = ["check the diff"]
        replies[:] = ["Done."]
        see("say hi again\r", 4)
        s = see("", 1.5)
        check("a new suggestion replaces the old one", "check the diff" in s, s)
        s = see("\x1b[C", .8)
        check("Right takes the suggestion too", "❯ check the diff" in s, s)
        see("\x15", .5)
        suggest_replies[:] = ["try the server"]
        replies[:] = ["Okay."]
        see("one more\r", 4)
        s = see("", 1.5)
        check("a third suggestion shows", "try the server" in s, s)
        s = see("x", .6)
        check("typing dismisses the suggestion", "try the server" not in s and "❯ x" in s, s)
        see("\x15", .5)
        see("/quit\r", 1.5)
        t.close()
    print(f"{len(failed)} failed")
    return 1 if failed else 0


sys.exit(main())
