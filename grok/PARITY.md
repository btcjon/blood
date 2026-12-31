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
