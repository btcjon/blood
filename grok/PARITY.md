# Parity plan: blood-grok vs Grok Build 2.0.15

Audited 2026-12-31 from the installed program (`grok --help`, `grok help <command>`,
`grok inspect`, `~/.grok/docs/user-guide`).

Goal: everything Grok Build does **on this Mac** works in blood-grok with an xAI sign-in.

## Excluded, with the reason

| Feature | Reason |
|---|---|
| Cloud agents, `cloud`, `env`, `worker`, `automations`, `team`, `dashboard`, `persist`, agent-host, relay/`serve`/`leader` | Run on Grok Build's (Cursor's) servers; an xAI sign-in cannot reach them |
| `clone` (Grove file system), Grove worktree commands, `bedrock`, `trace`, `feedback`, telemetry, `update`, `setup` | Belong to their service or installer |
| `login`/`logout` of Grok Build, `--oauth`, `--restore-code` | blood-grok signs in with `pi auth login xai` |
| Voice, `/imagine-video` | Proprietary services |
| Grok Build's name, logo and changelog card | Its branding; blood-grok shows its own name |

## Status

Checked 2026-12-31. "Done" means built and covered by a test in `tests/`.

### Done

- Rules, skills, commands, agents, plugins (Grok, Claude, Cursor, project), folder trust
- MCP servers from every config file; large tool sets are searched on demand; tool lists cached;
  a local server stays running for the session; browser sign-in (`mcp login`, `mcp logout`)
- Hooks: all of Grok's events, from JSON and TOML, including "ask" prompting
- Allow, ask and deny rules from flags, Grok config and Claude settings; "always allow" saved per
  project; "auto" mode, where the model reviews calls that are not routine
- Tools: read, write, edit, shell, grep, find, ls, web_search, x_search, web_fetch, image_gen,
  subagents (background, resumable, worktree), todo list, ask user, background commands, memory,
  lsp (off unless switched on, as in Grok)
- Workflows (JavaScript modules, `/deep-research`), language-server diagnostics after edits
- Memory: per-turn capture, `/dream`, ranked search (off unless switched on, as in Grok)
- `/goal`, `/loop` (results come back into the chat), `/btw`, status line, Shift+Tab modes
- Headless flags and output formats, the listed subcommands, ACP, sandbox profiles, worktrees

Node.js is needed for workflows, and `/usr/bin/python3` for sign-in, kept MCP servers and LSP.

- Screen laid out like Grok Build's (compared with captures of 2.0.15): location and context row,
  folding tool-call summaries, turn times and "Worked for", boxed prompt with model and mode,
  key hint row, welcome box
- Conversation focus (Tab): select, fold, copy, quote, turn jumps, full-screen view; command
  palette, key list, find, timeline, task and background panes
- Mouse: click to select and fold, click in the prompt and in windows, drag to copy lines, hover
  mark, wheel, scrollbar; the current prompt stays pinned at the top
- Syntax highlighting, Markdown styles and tables, numbered and tinted edit diffs
- Grok's theme colors (truecolor, or the nearest of 256), `[ui] theme` and auto light/dark,
  `pager.toml` (margins, bullet, output and thinking lines, scrollbar, sticky header)
- Settings window (`/settings`, F2), permission card, `@` file picker, image paste (Ctrl+V),
  draft stash, Esc Esc, prompt history, queued prompts shown and editable, send now (Ctrl+O)
- Vim: Normal and Visual modes, counts, operators with motions, registers, undo, redo, repeat
- Ctrl+B moves a running shell command to the background; Ctrl+C stops it
- `keybindings.toml` (Ctrl, Alt and F keys; off by default, as in Grok)
- Vim text objects; drag selection by column; `r` raw Markdown, `Y` copy command
- `!command` runs in the shell and `#note` saves a memory (when memory is on); Esc never cancels
  a turn, Ctrl+C does
- Edit diffs with two line-number columns (`dual_line_numbers`)
- Workflow modules have `host.agent`, `host.run` and `host.mcp`; `.rhai` scripts are converted by
  the model (`/migrate-workflow`)
- MCP credentials from `bearer_token_file`, `bearer_token_env_var`, `headers_helper`, and
  pre-registered `oauth` clients
- Keys and sign-in tokens go to `curl` on stdin, not on its command line
- Prompt suggestions: after each turn a short background call proposes the next prompt, shown as
  ghost text in the empty prompt; Tab or Right takes it, typing or Esc dismisses it;
  `[ui] prompt_suggestions`, `GROK_PROMPT_SUGGESTIONS`, `[prompt_suggestions]` token limit and
  temperature

### Accepted differences

| Difference | Effect and why it stays |
|---|---|
| Permission card | The "always allow" pattern is saved as shown and cannot be widened or edited on the card; `/permissions` rules cover wider grants |
| Model questions | `ask_user_question` asks one question at a prompt line with numbered choices, not a multi-question card with multi-select and free text |
| `pager.toml` look | Animation, block padding, scrollbar gaps and colors, selection buttons, fold dimming and `alt_screen` are ignored; layout and the other keys are honored |
| `keybindings.toml` | Dashboard and queue-pane actions have no counterpart here, so their entries are ignored |
| `/context-window`, `/usage`, `/marketplace`, `/privacy` | Short local answers; plan limits and the marketplace live on xAI's site |
| The `lsp` and memory features are off until switched on | Same default as Grok |
| `/workflow pause` and `save` | Grok's daemon route dropped them too |

## Side by side

Results are in `SIDE_BY_SIDE.md`.

## Pick up here (2026-12-31)

State: prompt suggestions are done (`d34f7e8`), side-by-side results are on `d34f7e8`
(`SIDE_BY_SIDE.md`), and the saved-login reader is broader (`b4016ce`). All tests pass on
`b4016ce`: blood 58/58, `parity_test.py` 111/111, `screen_test.py` 19/19, `screen_more_test.py`
43/43, `grok_plan_test.py` 1/1.

Open items:

1. `--provider grok` with a Grok Build 2.0.15 login does not work. `~/.grok/auth.json` holds one
   entry, `cursor::session` (`auth_mode: oidc`, `oidc_issuer: https://cursor.com`, expires
   2027-03-01). Sent to `cli-chat-proxy.grok.com` it is refused:
   `Invalid or expired credentials (auth_kind=bearer, x_xai_token_auth=xai-grok-cli,
   upstream=PermissionDenied, reason=no auth context)`. Five client identifiers
   (`blood-grok`, `grok-shell`, `cli-chat-proxy`, `grok-cli`, `cursor`, `grok-build`) gave the same
   answer. Grok Build 2.0.15 routes model calls through Cursor's stack (`api2.cursor.sh`, Cursor
   model settings), so this login needs a Cursor-API route, not a parser change. `provider.blood`
   still reads the old `https://auth.x.ai::` entries and any `access_token` record, but does not
   accept `cursor::session`. The default `xai` provider (`pi auth login xai`) works and is what
   the side-by-side uses.
2. Real-endpoint check of prompt suggestions. The ghost-text path is tested against the local
   stand-in server in `screen_more_test.py` (6 checks), not against api.x.ai: the live terminal
   run was blocked by the permission classifier.
3. The Ultra plan hit its monthly usage limit on 2026-12-31 (100%, resets 2027-01-11 18:56 UTC,
   13:56 ET), so `grok` and the Grok Build app cannot run until then. The usage went to Grok
   Build sessions in the Cursor desktop app's Agents window on Dec 29-30 (model grok-4.7; 4,315
   calls, 638M input tokens in `~/.grok/agent-host-daemon/daemon.log*`). Our side-by-side runs
   go to api.x.ai directly and did not use this allowance.

To resume:

    cd ~/Projects/blood-grok
    blood test
    python3 tests/parity_test.py && python3 tests/screen_test.py && python3 tests/screen_more_test.py && python3 tests/grok_plan_test.py
    SBS_DIR=$HOME/.cache/blood-grok-sbs python3 tests/side_by_side.py   # real grok-4.7, after the reset
    ./blood_grok --provider grok -p "Reply with exactly: OK"           # login test, after the reset

The shared copy lives at `~/Projects/blood/grok` (pushed to github.com/btcjon/blood main).
