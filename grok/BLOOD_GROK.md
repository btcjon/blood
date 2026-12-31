# blood-grok

An unofficial Blood coding agent that uses your Grok plan. It is blood-pi (copied at bed04c0) with a
Grok plan provider. It is not a line-by-line port of Grok Build.

Source studied: https://github.com/xai-org/grok-build (Apache 2.0). No Grok code is copied; the
endpoint, header names and default model follow it.

## Use

    pi auth login xai               # sign in with your xAI account
    ./blood_grok                    # uses that sign-in
    ./blood_grok --approval allow   # also lets it write files and run commands
    ./blood_grok -p "question"

`grok login` (2.0.x) signs in through Cursor, which blood-grok does not use.

With the xAI sign-in, requests go to https://api.x.ai as for any blood-pi xAI user.

`--provider grok` instead uses an xAI login saved by the grok CLI:

- Requests go to https://cli-chat-proxy.grok.com/v1 and say `x-grok-client-identifier: blood-grok`.
- The client version sent is the installed grok's (`~/.grok/version.json`), because the proxy gates
  old versions.
- The login is read from `~/.grok/auth.json`, never written or printed. It is sent only to xAI's
  proxy or a local test server.
- blood-grok does not renew the login. When it expires, run `grok login` (or use `grok` once).
- Like other blood-pi providers it hands headers to `curl` on stdin, not on its command line.

xAI's terms say nothing either way about other clients on a plan. That is the owner's risk, accepted.

## Grok Build parity

See `PARITY.md` for what is done, what is not, and what is excluded.

- Reads your Grok, Claude and Cursor settings. It writes only under `~/.blood-grok` (and a
  project's `.grok/config.toml` for `mcp add --scope project`).
- `--allow`/`--deny` and file rules: a pattern never auto-allows a compound shell line or a path
  containing `..`. Deny rules match the command or path as written; use `--sandbox` to enforce.
- In the interactive screen, writes and commands ask first. In `-p` runs they are refused unless
  you pass `--approval allow` or an allow rule.

## Setup notes

- `blood-grok` finds its scripts in `helpers/` next to the program. Set `BLOOD_GROK_HELPERS` if you
  move the program alone.
- `blood-grok mcp login <name>` signs in to a remote MCP server in your browser.
- Memory: `GROK_MEMORY=1`, or `[memory] enabled = true` in `config.toml`.
- Prompt suggestions: after each turn a short call proposes the next prompt as ghost text in the
  empty prompt (`Tab` or `Right` takes it). `[ui] prompt_suggestions = false` or
  `GROK_PROMPT_SUGGESTIONS=0` turns it off; `[prompt_suggestions]` sets `max_output_tokens`
  (16-256, default 64) and `temperature` (default 0.2).

## Tests

    blood test                                      # unit tests
    python3 tests/parity_test.py                    # end to end, stand-in model server
    python3 tests/grok_plan_test.py                 # --provider grok
    python3 tests/side_by_side.py --runs 3          # real grok-4.7, blood-grok against grok

## Screen

Laid out like Grok Build's. `Tab` moves to the conversation, `Ctrl+P` opens the command palette,
`Ctrl+X` lists every key. The mouse selects, folds, scrolls and drags to copy. `/settings` opens
the settings window, `/vim-mode all` turns on vim editing, and `Ctrl+B` moves a running command to
the background. `tests/screen_test.py` and `tests/screen_more_test.py` drive it in a terminal.
