# blood-cc

An independent terminal frontend written in **Blood (`0.0.30`)** using `pkg/tui` and `pkg/http`, compatible with the official Claude Code CLI (`2.1.358`) and the Anthropic Messages API.

## Compliance & Authentication

- **Print mode and subcommands (subscription path)**: `-p` and `claude` subcommands (`mcp`, `auth`, `plugin`, `agents`, …) run your `claude` with the arguments unchanged (only `--backend` is removed). Flags, output, stdin and exit codes are Claude Code's own. `blood-cc` does not record these sessions in its local resume list. The HTTP path keeps its own print mode.
- **Subscription path (default)**: Invokes your unmodified installed `claude` executable in headless streaming JSON mode (`claude -p --output-format stream-json --verbose --include-partial-messages`, plus `--model`, `--permission-mode`, `--system-prompt`, `--append-system-prompt`, `--effort`, `--autocompact`, `--add-dir`, `--fork-session` when resuming, and `--resume <session_id>`). Sign-in happens directly through Anthropic's own flow (`claude auth login`). `blood-cc` never extracts, stores, or intermediates Claude.ai credentials or OAuth tokens.
- **Tool approvals (TUI, subscription path)**: when Claude asks to use a tool, `blood-cc` shows the request: `y` allows once, `a` allows that tool until you quit, `n`/`Esc` denies. Your Claude settings and `--permission-mode` still decide what needs asking. `AskUserQuestion` boxes are not shown; Claude is told to ask in plain text.
- **Direct API path (optional)**: Separate path activated with an explicit `ANTHROPIC_API_KEY` (and optional `ANTHROPIC_BASE_URL`, defaulting to `https://api.anthropic.com`). Streams `/v1/messages` using Blood's unbuffered `http.HttpStream` transport with normal platform TLS verification (`http.tls.Live`). Plain HTTP and private IPs are permitted only for loopback test endpoints (`127.0.0.1`, `localhost`, `::1`).
- See Anthropic's legal and compliance documentation: <https://code.claude.com/docs/en/legal-and-compliance>.

## Usage

```bash
./claude_code_blood [OPTIONS] [PROMPT]
```

Options:
- `-p, --print` — One-shot non-interactive output (subscription path: handled entirely by `claude`)
- `-c, --continue` — Resume the most recent session in this directory (`.blood-claude-session`)
- `-r, --resume <id>` — Resume a specific session ID (takes precedence over `-c`/`--continue`)
- `--model <name>` — Set model (overrides `CLAUDE_MODEL`; default: your Claude setting, or `claude-sonnet-5-6` on the HTTP path)
- `--fallback-model <list>` — Comma-separated fallback models on CLI backend only (forwarded as `--fallback-model`)
- `--allowedTools, --allowed-tools <tools>` — Tool allowlist on CLI backend only (repeatable; forwarded as `--allowedTools`)
- `--disallowedTools, --disallowed-tools <tools>` — Tool denylist on CLI backend only (repeatable; forwarded as `--disallowedTools`)
- `--add-dir <dir>` — Additional accessible directory on CLI backend only (repeatable; forwarded as `--add-dir`)
- `--settings <file-or-json>` — Settings file or JSON string on CLI backend only (forwarded as `--settings`)
- `--setting-sources <sources>` — Comma-separated setting sources (`user,project,local`) on CLI backend only (forwarded as `--setting-sources`)
- `--effort <level>` — Reasoning effort on CLI backend only (`low|medium|high|xhigh|max`)
- `--autocompact <auto|tokens>` — Auto-compact window on CLI backend only
- `-n, --name <name>` — Session display name on CLI backend only
- `--session-id <uuid>` — Specific session UUID on CLI backend only (cannot combine with `--resume`/`--continue`)
- `--no-session-persistence` — Do not persist session to disk (CLI backend only)
- `--mcp-config <file|json>` — MCP config file or JSON on CLI backend only (repeatable)
- `--strict-mcp-config` — Only use `--mcp-config` servers (CLI backend only)
- `--agent <name>` — Default agent name on CLI backend only
- `--agents <json|file>` — Inline/file agent definitions on CLI backend only
- `--plugin-dir <dir>` — Extra plugin directory on CLI backend only (repeatable)
- `--max-budget-usd <amount>` — Max spend in USD on CLI backend only (`--print`)
- `--output-format <text|json|stream-json>` — Output format on CLI backend only
- `--input-format <text|stream-json>` — Input format on CLI backend only
- `--json-schema <schema>` — JSON schema for structured output on CLI backend only
- `--verbose`, `--bare`, `--restricted`, `--safe-mode`, `--disable-slash-commands`, `--brief` — Execution flags forwarded on CLI backend only
- `-w, --worktree [name]`, `--tmux[=classic]` — Git worktree and tmux session flags on CLI backend only (`--tmux` requires `--worktree`)
- `--from-pr [value]` — Resume session linked to a PR on CLI backend only
- `--chrome`, `--no-chrome` — Toggle Claude in Chrome on CLI backend only (mutually exclusive)
- `--permission-mode <m>` — `default` | `acceptEdits` | `auto` | `manual` | `dontAsk` | `plan` | `bypassPermissions`
- `--max-turns <n>` — Max agentic tool turns in HTTP mode (default: `20`); with `-p` on the subscription path it goes to `claude` as is
- `--system-prompt <text>` — Replace the default system prompt for the session (forwarded as `--system-prompt` to `claude`; replaces base prompt and `CLAUDE.md` in HTTP mode)
- `--append-system-prompt <text>` — Append text to the end of the default system prompt (forwarded as `--append-system-prompt` to `claude`; appended after base/`CLAUDE.md` or `--system-prompt` in HTTP mode)
- `--backend <cli|http>` — Force official `claude` CLI or direct HTTP/TLS API
- `-v, --version`, `-h, --help`

Configuration precedence:
- Backend: `--backend` > `CLAUDE_CODE_BLOOD_BACKEND` > `ANTHROPIC_API_KEY` presence (`http`) > default (`cli`). Explicit `http` without `ANTHROPIC_API_KEY`, or an invalid `CLAUDE_CODE_BLOOD_BACKEND` value, exits with an error instead of falling back silently.
- Model: `--model` > `CLAUDE_MODEL` > your Claude setting (HTTP path: `claude-sonnet-5-6`).
- System prompt: omitted preserves defaults (official CLI default prompt, or `blood-cc` base + `CLAUDE.md` in HTTP mode). `--system-prompt` replaces; `--append-system-prompt` appends (and combines with `/output-style` when set).
- Session resume: `-r`/`--resume <id>` > `-c`/`--continue` (`.blood-claude-session`) > new session. `--fork-session` (`/branch`) is only passed when an active session ID is present.
- Permission modes: CLI (`--backend cli`) supports `default` (omits `--permission-mode`) plus all 6 official `2.1.358` values (`acceptEdits`, `auto`, `manual`, `dontAsk`, `plan`, `bypassPermissions`) forwarded verbatim. Direct HTTP (`--backend http`) supports `default`, `manual`, and `plan` (all gate `Write`/`Edit`/`Bash`), `acceptEdits` (auto-allows `Write`/`Edit`), and `bypassPermissions` (allows all), and explicitly rejects `auto` and `dontAsk` (both at startup and via `/permissions` or `/backend http`) because it cannot emulate Anthropic's classifier or allowlist policy engine.
- CLI-only startup flags: `--allowedTools`/`--allowed-tools`, `--disallowedTools`/`--disallowed-tools`, `--add-dir`, `--settings`, `--setting-sources`, and `--fallback-model` are forwarded verbatim on `--backend cli` and explicitly rejected on `--backend http` (and block switching via `/backend http` when active) rather than claiming enforcement without support.

Keybindings:
- `Enter` send or queue (while streaming) · `Tab` complete slash command · `Up`/`Down` menu / scroll / recall queued prompts (on empty input) · `PageUp`/`PageDown` scroll · `Ctrl+P`/`Ctrl+N` prompt history · `Ctrl+L` clear · `Esc`/`Ctrl+C` quit (in Vim INSERT mode, `Esc` enters NORMAL mode)
- Permission dialog: `y`/`Enter` allow once · `a` always allow this session · `n`/`Esc` deny
- Local `/resume` picker: `↑`/`↓` select · `Enter` switch · `o` official `claude --resume <id>` handoff · `Esc` close

## Pinned 70-Command Parity Matrix (Claude Code `2.1.358`)

Command inventory pinned against installed `/opt/homebrew/bin/claude 2.1.358` and the official interactive command reference (`https://code.claude.com/docs/en/commands` / `https://code.claude.com/docs/en/interactive-mode`).

### In-App (`local` — 34 commands)

| Command | Behavior in `blood-cc` |
| --- | --- |
| `/help` (`/h`) | Lists commands derived from `slash_command_registry()` and keybindings |
| `/model [name]` | Shows or sets active model (`--model`) |
| `/effort [level]` | Shows or sets reasoning effort (`--effort`: `low\|medium\|high\|xhigh\|max`) |
| `/permissions [mode]` (`/mode`, `/allowed-tools`) | Shows or sets permission policy (`default\|acceptEdits\|auto\|manual\|dontAsk\|plan\|bypassPermissions`; `auto`/`dontAsk` rejected on HTTP) |
| `/plan` | Switches to `--permission-mode plan` |
| `/theme [dark\|light]` | Switches live `blood-cc` theme (dark / light) |
| `/color [accent\|green\|amber\|rose\|blue\|muted\|open]` | Sets independent `blood-cc` accent color for header/borders/prompt (or `open` handoff) |
| `/focus [on\|off\|toggle\|open]` | Toggles distraction-free focus view (hides hints bar, tightens chrome, shows `[FOCUS]`) |
| `/copy [N\|open]` | Copies latest (or Nth-recent) assistant reply to macOS clipboard via `pbcopy` |
| `/recap [open]` | Shows deterministic local session recap from active state (or `open` for official AI recap) |
| `/vim [on\|off\|open]` | Toggles local Vim modal prompt editing (`INSERT`/`NORMAL`) with `[VIM:I]`/`[VIM:N]` |
| `/keybindings [open]` | Read-only inspection of project/user `.claude/keybindings.json` + active `blood-cc` keys |
| `/resume [id]` (`/continue`) | Opens keyboard-navigable local session picker from `.blood-claude-sessions` or switches to `<id>` |
| `/branch [name]` (`/fork`) | Forks the session on the next turn via `--fork-session` |
| `/add-dir <path>` | Appends extra working directory (`--add-dir`) |
| `/cd <path>` | Validates and switches active session working directory |
| `/clear` (`/reset`, `/new`) | Clears transcript and resets active session |
| `/autocompact [auto\|tokens]` | Sets official CLI `--autocompact` threshold |
| `/trim-view` | Trims older visible transcript entries (explicitly view-only) |
| `/context` | Shows active transcript size, `CLAUDE.md` bytes, session, and `cwd` |
| `/memory [open]` | Read-only preview of workspace `CLAUDE.md` (`open` hands off with active session/CLI flags) |
| `/skills [open]` | Read-only inventory of project/user `.claude/skills` and `.claude/commands` (`open` hands off) |
| `/reload-skills` | Re-scans project and user skill/command directories |
| `/hooks [open]` | Read-only inspection of `hooks` in `.claude/settings*.json` and `~/.claude/settings.json` (`open` hands off) |
| `/init` | Creates or overwrites starter `CLAUDE.md` with explicit `[y/n]` confirmation |
| `/cost` (`/usage`) | Shows cumulative token usage and last reported cost |
| `/diff [stat\|patch\|staged\|head\|status]` | Runs `git diff` / `git status --short` review views on the workspace |
| `/export [filename]` | Exports transcript as plain text under `cwd` (refuses to overwrite existing file) |
| `/backend [cli\|http]` | Switches between unmodified official `claude` CLI and direct API backend |
| `/config [open]` (`/settings`) | Read-only inspection of runtime state, active CLI flags, and `.claude/settings*.json` / `~/.claude/settings.json` (`open` hands off) |
| `/code-review [stat\|patch\|staged\|head\|status\|open]` (`/review`) | Local `git` diff/status review views on the active workspace (`open` hands off) |
| `/output-style [default\|concise\|explanatory\|detailed\|open]` | Sets response style instruction forwarded via `--append-system-prompt` (CLI) or system prompt (HTTP) |
| `/notifications [on\|off\|toggle\|open]` | Toggles local terminal bell on turn done / permission request (`[on]`/`[off]`) |
| `/exit` (`/quit`, `/q`) | Exits `blood-cc` cleanly |

### Official CLI Subcommand (`cli-sub` — 14 commands)

| Command | Underlying Official CLI Invocation |
| --- | --- |
| `/auth` | `claude auth status --text` |
| `/status` | Local session/backend/flags summary + `claude auth status --text` |
| `/rename <name>` | Records label in `.blood-claude-sessions` and forwards `/rename <name>` in `-p` mode |
| `/mcp [subcmd]` | `claude mcp <subcmd>` (`list`, `get`, `add`, `add-json`, `remove`, `reset-project-choices`, `serve`; `login`/`logout`/`open` hand off) |
| `/plugin [subcmd]` (`/plugins`) | `claude plugin <subcmd>` (`list`, `details`, `configure`, `enable`, `disable`, `install`, `uninstall`, `update`, `validate`, `marketplace`, `prune`, `eval`, `init`, `test`, `tag`) |
| `/agents [--all\|open]` | `claude agents --json` (or `open` handoff) |
| `/list-agents [--all\|open]` (`/peers`) | `claude agents --json` (or `open` handoff) |
| `/tasks` | `claude agents --json` |
| `/logs <id>` | `claude logs <id>` |
| `/stop <id>` (`/kill`) | `claude stop <id>` |
| `/rm <id>` | `claude rm <id>` |
| `/doctor` | `claude doctor` |
| `/btw <question>\|open` | Ephemeral side question via `claude -p --output-format text [--resume <id> --fork-session] [--model] [--effort] [--permission-mode] [--add-dir]` without mutating active session |
| `/background [open]` (`/bg`) | Starts or continues session in background via `claude --bg` (preserving active session & CLI flags) |

### Functional Official Handoff (`cli-handoff` — 12 commands)

Suspends `blood-cc`, restores the terminal, prints an explicit handoff banner (`→ Launching <label> in <cwd>…`), invokes the unmodified official `claude` executable (passing `--resume <session_id>` plus active session and CLI flags in the active `cwd` where session continuity applies), then restores the `blood-cc` TUI. For interactive-only slash commands (such as `/compact [focus]`, `/reload-plugins`, `/rewind`, and the 10 `official-tui` rows below), **you must invoke the requested slash command yourself inside the official Claude Code session** after the handoff — `blood-cc` does not auto-execute or fake them.

> **Verification note (real CLI handoff)**: The prior automated handoff check against installed `/opt/homebrew/bin/claude` `v2.1.358` ran with an empty temporary `HOME` and offline network (returning `ENOTFOUND` on `api.anthropic.com`). It is **launch and terminal-restoration evidence only** (banner, cwd, welcome screen, clean exit back to `blood-cc`), **not** proof of authenticated session resume.

| Command | Underlying Official CLI Flow |
| --- | --- |
| `/login [claudeai\|console\|sso]` | Checks `claude auth status --text` first, then runs `claude auth login` |
| `/logout` | Runs `claude auth logout` |
| `/compact [focus]` | Launches `claude --resume <id>` (with active flags) so semantic `/compact` runs interactively (not faked via `-p`) |
| `/reload-plugins [open]` | Launches `claude --resume <id>` (with active flags) to reload plugins (no headless `plugin reload` in `2.1.358`; `plugin list` only inspects) |
| `/rewind [local\|open]` | Launches `claude --resume <id>` (with active flags) for checkpoint rewind (`local` pops last view entries only) |
| `/attach <id>` | Runs `claude attach <id>` |
| `/update` (`/upgrade`) | Runs `claude update` |
| `/ide [open]` | Runs `claude --ide` (preserving active session & CLI flags) |
| `/debug [filter\|open]` | Runs `claude --debug [filter]` (preserving active session & CLI flags) |
| `/desktop [open]` (`/app`) | Runs `claude --desktop` (preserving active session & CLI flags) |
| `/teleport [session\|open]` | Runs `claude --teleport [session]` |
| `/handoff` | Launches `claude --resume <id>` (with active flags) |

### Official TUI Only — Direct Session-Preserving Handoff (`official-tui` — 10 commands)

Running any row below bare (or with `open`) immediately launches a clearly labeled session-preserving handoff to the unmodified `claude` binary (`--resume <id>`). Pass `<cmd> info` to view the gate notice without launching.

| Command | Concrete External / API Gate |
| --- | --- |
| `/security-review` | Native security review workflow without a documented `-p` API |
| `/batch` | Interactive parallel git-worktree orchestration not exposed in headless `-p` |
| `/remote-control` (`/rc`) | Anthropic remote-control session service / encrypted channel |
| `/fast` | Interactive fast-mode toggle tied to official session/billing state |
| `/changelog` (`/release-notes`) | Bundled official release-notes browser with no CLI dump flag |
| `/feedback` (`/bug`, `/share`) | Anthropic telemetry / feedback submission endpoint |
| `/insights` | Official session-insights HTML report generator |
| `/goal` | Native multi-turn goal tracker state private to the official TUI |
| `/privacy-settings` | Account-level privacy dialog (Anthropic web/account service) |
| `/rate-limit-options` | Interactive rate-limit wait/overage menu tied to Anthropic billing |

## Build & Test

```bash
BLOOD=/Users/you/Projects/ruddir-blood/lab/toolchains/blood-0.0.30/blood
cd /opt/blood/cc

$BLOOD check --all-errors --offline
$BLOOD test --offline
$BLOOD lint
$BLOOD build --offline
python3 tests/e2e.py
```

On machines with `/opt/homebrew/bin/claude` installed and signed in separately, `blood-cc` uses it directly by default (or via `--backend cli`).
