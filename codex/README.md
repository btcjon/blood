# blood-codex

An independent **Blood (`v0.0.26`)** CLI and interactive TUI client built on the **official, documented OpenAI Codex interfaces** ([Codex as a platform](https://developers.openai.com/blog/codex-as-a-platform)):

- **Interactive TUI & bidirectional mode (`--mode tui`, `--mode app-server`)**: launches the installed official `codex app-server --listen stdio://` over newline-delimited JSON-RPC (omitting `"jsonrpc":"2.0"` per the app-server protocol) and opts into `capabilities.experimentalApi: true` during `initialize` so experimental documented methods such as `turn/start.collaborationMode` are available.
- **Headless mode (`--mode exec`, default when `--prompt` is given)**: invokes the installed official `codex exec --json` and renders structured JSONL events.

**Official Codex owns authentication, tools, sandboxing, and approval policy enforcement.** This project does not read `~/.codex/auth.json`, does not call OAuth refresh endpoints, and does not talk to private ChatGPT backend URLs.

## Our own engine (optional)

`engine/` is a Blood replacement for the official program, signed in with "Sign in with ChatGPT".
Official `codex` stays the default. What matches and what does not: `PARITY_PLAN.md`.

```bash
(cd engine && blood build . -o blood-engine)
engine/blood-engine login        # opens your browser once
./blood-codex --engine blood     # or BLOOD_CODEX_ENGINE=blood
engine/blood-engine help         # exec, review, resume, fork, mcp, sandbox, doctor, ...
```

## Architecture

- `c_src/stdio_proc.c` + `stdio_proc.blood`: minimal POSIX subprocess stdio pipe shim (`spawn`, timeout-aware `read`, `write`, `close`, `poll_exit`, `kill_wait`, `bc_getcwd`) exposed to Blood as a `shareable extern service` with no `std.Unsafe`; buffers raw bytes (`Vec<u8>`) until `\n` and decodes complete records via `std.text.from_utf8_lossy` (zero `Builder.push_byte` traps on multibyte UTF-8 or split scalars). `main.blood` uses `process_cwd()` (POSIX `getcwd()`) when `-C` / `--cwd` is omitted instead of relying on `env("PWD")`.
- `app_server.blood`: official `codex app-server` stdio JSON-RPC encoder/parser covering `initialize` (`experimentalApi: true`), `initialized`, `account/read`, `account/login/start`, `account/logout`, `account/rateLimits/read`, `model/list`, `config/read`, `config/value/write`, `skills/list`, `plugin/list`/`install`/`uninstall`, `hooks/list`, `app/list`, `experimentalFeature/list`/`enablement/set`, `mcpServerStatus/list`, `mcpServer/oauth/login`, `memory/status`, `remoteControl/status/read`, `thread/start`, `thread/resume`, `thread/list`, `thread/read`, `thread/fork`, `thread/compact/start`, `thread/archive`, `thread/unarchive`, `thread/name/set`, `thread/delete`, `thread/goal/*`, `thread/backgroundTerminals/list`/`clean`, `review/start`, `turn/start` (with `collaborationMode: "plan" | "default"`), `turn/steer`, `turn/interrupt`, `item/*` streaming deltas, `item/tool/requestUserInput`, approval/permission requests including `networkApprovalContext` / `proposedNetworkPolicyAmendments` / `applyNetworkPolicyAmendment` (safe default refusal `-32601` for unknown server requests), and MCP elicitation decline.
- `exec_client.blood`: official `codex exec --json` argv builder (including `exec resume`, which omits `--sandbox` and `-C` because Codex `0.180.0` rejects them on `resume`; `spawn_child` already `chdir()`s to `cwd`) and JSONL event parser.
- `tui_app.blood`: visually distinct dark-mode TUI built on Blood's `tui` + `terminal` packages with left-accented transcript entries, customizable header bar (`/title`, `/statusline`, `/theme`, `[LIVE|OFF]`, `[PLAN]`, `[SIDE]`), dedicated approval card (`[y] Accept`, `[a] Accept for session`, `[e] Allow rule`, `[w] Allow <host>`, `[d] Deny <host>`, `[n/Esc] Decline`), `/export` overwrite confirmation card, attached `@path` mentions chip bar, user-input card, `Esc` turn interruption (`turn/interrupt`), mid-flight `Enter` steering (`turn/steer`), `Ctrl+U` composer clear, prompt history (`Up`/`Down`), scrollback (`PgUp`/`PgDn`), and an interactive `/` command menu driven by `slash_registry()`.
- `session.blood`: `CODEX_HOME/config.toml` (default `~/.codex/config.toml`) defaults reader (`model`, `model_reasoning_effort`, `sandbox_mode`, `approval_policy`) and workspace instruction file detection (`AGENTS.md`, `AGENTS.override.md`, `CODEX.md`). CLI flags take precedence over `config.toml`, which takes precedence over built-in defaults (`workspace-write`, `on-request`). `approval_policy = "never"` is kept distinct from explicit `--auto-approve`: without explicit user authorization, unexpected approval/permissions requests under `never` are declined (`"decline"` / empty `{}`).
- `tools.blood`: shared `SandboxMode` labels, path normalization, `git_diff_summary`, `git_worktree_list`, `git_worktree_add`, and `format_transcript_markdown`.
- `main.blood`: CLI entry point (`@derive(cli.Command)`).

## Usage

In the screen, `!command` runs in the shell, `@name` lists files, Shift+Tab switches plan mode, a trailing `\` continues the line, and Ctrl+C clears a draft or stops a turn before it quits.

The command line matches `codex`: its subcommands (`exec`, `login`, `mcp`, `review`, ...) run the official program unchanged, and `blood-codex "question"`, `resume [--last|ID]`, `-m`, `-p` (profile), `-s`, `-a`, `-C`, `--add-dir`, `-i`, `-c`, `--enable`, `--search` and `--oss` work as they do there. One-shot runs of our own use `--prompt`.

```bash
cd /Users/jonbennett/Projects/blood-codex

# Interactive TUI (spawns `codex app-server --listen stdio://`)
./blood-codex

# Headless one-shot via `codex exec --json`
./blood-codex --prompt "Summarize this repository"

# Resume an existing Codex thread (or most recent via thread/list)
./blood-codex --resume-id <thread_id>
./blood-codex --resume-last
./blood-codex --mode exec --resume-id <thread_id> --prompt "Continue"

# Headless app-server mode (supports approval/denial/interrupt flags)
./blood-codex --mode app-server --codex-bin /path/to/codex --prompt "Run check"
./blood-codex --mode app-server --auto-approve --prompt "..."
./blood-codex --mode app-server --deny-approvals --prompt "..."
./blood-codex --mode app-server --cancel-after-delta --prompt "..."
```

Requires the official `codex` CLI installed and signed in (e.g., via `codex login`), or pass `--codex-bin <path>` / `BLOOD_CODEX_BIN`.

## Build, Unit Tests & Acceptance Suite

```bash
BLOOD=/Users/jonbennett/Projects/ruddir-blood/lab/toolchains/blood-0.0.26/blood

# Typecheck, ownership check, unit tests, and native build
BLOOD_TOOLCHAIN=local "$BLOOD" check
BLOOD_TOOLCHAIN=local "$BLOOD" test
BLOOD_TOOLCHAIN=local "$BLOOD" build -o ./blood-codex

# End-to-end headless acceptance tests (codex exec --json + app-server)
python3 scripts/acceptance_test.py

# Full interactive PTY test for the Blood TUI (stream paint, multi-turn thread reuse,
# Esc interrupt, approval/denial, network policy amendment, user-input, steer, fork,
# compact, real collaborationMode, /export overwrite confirm, /title, /statusline, /theme,
# /mention, /side & /btw, real /worktree, Ctrl+C)
python3 scripts/tui_pty_test.py

# Policy/resize/sync, /approve, /diff and /init suites
for t in policy_pty approve_parity diff_parity init_parity; do python3 scripts/${t}_test.py; done

# Real installed `codex` against a fake model server on localhost (no OpenAI usage)
python3 scripts/real_codex_test.py
```

Behaviour worth knowing:

- `--prompt` runs `codex exec`. Piped stdin reaches Codex as it would directly (`<stdin>` block, or the whole prompt when `--prompt` is omitted with `--mode exec`). Only flags you pass are forwarded; Codex reads its own config. `--skip-git-repo-check` is needed outside a Git repository.
- `--resume-last` resumes the newest thread of the current directory.
- `[a] Accept for session` sends `acceptForSession`; it does not turn on auto-approval.
- `--auto-approve` answers approval requests with accept, so it asks Codex for `on-request` when the configured policy is `never`.
- Turns that Codex starts itself (`/goal`, `/queue`, `/review`, `/compact`, `/shell`) are rendered while the TUI is idle.

Latest verified results (2026-12-30): `blood test` **28/28**; all PTY, acceptance and parity suites pass; `real_codex_test.py` passes against `codex-cli 0.180.0` with a fake model. No real OpenAI model turn was run after these changes.

Older results (before the 2026-12-30 fixes):
- `blood test`: **25/25 passed** (includes `extract_thread_model`/`extract_thread_reasoning_effort`, `extract_first_thread_id`, `read_config_value` for `sandbox_mode`/`approval_policy`, `shorten_path_tail`, and `encode_turn_start_with_policy` for `sandboxPolicy`/`approvalPolicy`)
- `python3 scripts/acceptance_test.py`: **16/16 passed** (enforces no `--sandbox` or `-C` on `codex exec resume`, plus checks #14–#16 confirming `approval_policy = "never"` declines unexpected command/permission requests and preserves `sandbox: "read-only"`)
- `python3 scripts/tui_pty_test.py`: **52/52 passed** (includes `/mention` bounded file contents in check #34, interactive `/model` picker filtering `hidden: true`, `/reasoning xhigh`, network amendment bottom hints `[w]`/`[d]`, active-thread `/archive` reset + `/resume`, and `/worktree remove`)
- `python3 scripts/policy_pty_test.py`: **12/12 passed** (durable regression suite covering `80×24` narrow header visibility with long `cwd`, `110×32`→`80×24` resize, `/permissions` + `/config set approval_policy|sandbox_mode` + `/auto-approve` ON→OFF under `never`, next-turn `turn/start` `sandboxPolicy`/`approvalPolicy` enforcement on the existing thread, `/new` (`thread/start`) and `/resume` (`thread/resume`) sync, explicit `--auto-approve` vs `never`, and `Esc` modal cancellation). **Unsupported transition:** Codex `0.180.0` `turn/start` accepts `sandboxPolicy`/`approvalPolicy` per turn, so interactive policy changes apply on the next turn and on new/resumed threads; retroactive policy changes to an already in-flight turn are not supported.
- Isolated `CODEX_HOME/config.toml` precedence & resume sync PTY probe: **passed** (`FROM_CONFIG`: `model='gpt-6.3-astra'`, `sandbox='read-only'`, `approvalPolicy='never'`; `CLI_OVERRIDE`: `model='gpt-5.4-codex'`, `sandbox='workspace-write'`, `approvalPolicy='on-request'`; `RESUME_SYNC_OK: True` syncing `gpt-6-luna` / `high`)
- Live read-only `/opt/homebrew/bin/codex` (`0.180.0`) check from `/tmp`: `/model` opened `MODEL PICKER` with `[default]`, `efforts:...`, and `xhigh`; `/sessions` printed rich thread summaries (`- 01a2c734-d2ba-7f12-9f5f-2e7d5a028236 [notLoaded] (gpt-5.4-codex) —`, `- 01a2c732-bb12-7c42-8006-3dd9af84471f [notLoaded] (gpt-5.4-codex) —`); clean exit `rc=0`.
- **Host proofs (`~/.local/bin/blood-codex`, symlink to `/Users/jonbennett/Projects/blood-codex/blood-codex`)**:
  - From `/tmp`: `/pwd` returned `/private/tmp` with stale `PWD` and with `PWD` unset (uses POSIX `getcwd()`).
  - From temp git repo: `blood-codex -p ...` returned `LIVE_TMP_OK` on thread `01a2c738-2206-7411-b881-5cbfc88a4f54`.
  - Resume of same thread: `~/.local/bin/blood-codex --resume-id 01a2c738-2206-7411-b881-5cbfc88a4f54 -p 'Reply with exactly: LIVE_RESUME_OK'` returned `LIVE_RESUME_OK`.
- **Live TUI read-only slash-command sweep against `/opt/homebrew/bin/codex` (`0.180.0`) from `/tmp` (`rc=0`)**:
  - **19/21 returned real live data**: `/auth`, `/model` (`gpt-6.3-astra`, `gpt-6.2-sol`, ...), `/config`, `/debug-config`, `/skills`, `/plugins`, `/hooks`, `/apps`, `/experimental`, `/mcp`, `/memories` (`v2Ready: true`), `/rc`, `/sessions`, `/rollout`, `/ps`, `/goal get`, `/agents`, `/app`, `/subagents`.
  - `/ide` and `/daybreak` emitted `codex resume 01a2c732-bb12-7c42-8006-3dd9af84471f` (matching active thread ID).
  - `/import cwd` ran read-only `externalAgentConfig/detect` and returned `No external agent config items detected.` (zero writes).
  - `/worktree` (list + add + switch in isolated temp git repo) created `feat-live-check` cleanly.
  - `/usage` and `/daemon` hit expected sandbox-home limits (`authentication required` / no daemon socket running in sandbox `$HOME`); both pass in `tui_pty_test.py`.

## Slash-Command Parity Matrix (Codex `0.180.0`)

The TUI drives its interactive `/` popup menu (`Up`/`Down` navigate, `Tab` complete, `Enter` run, `Esc` close), `/help`, and dispatcher from a single `slash_registry()` in `tui_app.blood`, covering all **68** official Codex `0.180.0` `SlashCommand` entries plus official/compatibility aliases and Blood convenience commands.

### Implemented (`live` / `local`)

| Command | Aliases | Status | Official Backend / Behavior |
|---|---|---|---|
| `/login` | — | Live (convenience) | Checks `account/read`; reports already connected if signed in, otherwise calls `account/login/start` (`type: "chatgpt"`) and prints `authUrl` |
| `/auth` | — | Live (convenience) | Refreshes account status via `account/read` |
| `/logout` | — | Live | `account/logout` |
| `/usage` | — | Live | `account/rateLimits/read` |
| `/status` | — | Local + live state | Backend, account, model, reasoning, sandbox, approval policy, `collaborationMode`, goal, thread ID, tokens |
| `/model [name]` | `/models` | Live | Opens interactive `MODEL PICKER` (`Up`/`Down`/`Enter`/`Esc`) over `model/list` (filters `hidden: true`, shows `[default]`, `displayName`, `efforts`, including `xhigh`); switches model for subsequent `turn/start` calls |
| `/reasoning <lvl>` | — | Live | Sets effort (`low \| medium \| high \| xhigh`) for subsequent `turn/start` calls |
| `/permissions [mode]` | `/sandbox` | Local | View/set sandbox mode (`read-only \| workspace-write \| danger-full-access`) |
| `/approve` | — | Live | Allows one retry of the latest auto-review denial in this session (`thread/approveGuardianDeniedAction`); ask Codex to try again afterwards. Does not enable automatic approval |
| `/auto-approve` | — | Blood local | Explicitly toggles automatic approval while keeping `approval_policy` separate |
| `/plan [on\|off]` | — | Live (experimental) | Toggles real `collaborationMode` (`"plan"` \| `"default"`) on `turn/start` with `developer_instructions: null` (requires `experimentalApi: true`; never prefixes user prompt text) |
| `/review [branch]` | — | Live | `review/start` (`uncommittedChanges` or `baseBranch`) |
| `/goal [text\|get\|clear]` | — | Live | `thread/goal/set`, `thread/goal/get`, `thread/goal/clear` |
| `/recap` | — | Live | Sends a conversation summary prompt on the active thread |
| `/steer <text>` | — | Live | `turn/steer` with `expectedTurnId` |
| `/cancel` | — | Live | `turn/interrupt` (also `Esc` while streaming) |
| `/diff` | — | Local | Shows staged, unstaged, and untracked file changes; output is bounded |
| `/worktree [add <path> [branch]\|switch <path>\|remove <path> [--force]]` | — | Local + live | Lists worktrees (`git worktree list`), creates (`git worktree add`), switches directories and starts a thread (refreshing project doc detection), or removes (`git worktree remove`, non-force by default) |
| `/mention <path\|find <q>\|clear>` | — | Direct in-app | Rejects directories/unreadable files, embeds bounded UTF-8 file contents (`--- @<path> ---` … `--- end @<path> ---`) on `turn/start`, and fuzzy-searches workspace files via official `fuzzyFileSearch`. |
| `/search <query>` | — | Direct in-app | Searches threads via official `thread/search` (`limit: 20`). |
| `/shell <cmd>` | — | Direct in-app | Runs shell command via official `thread/shellCommand` on the active thread. |
| `/queue [list\|add <text>\|delete <id>]` | — | Direct in-app | Manages queued follow-up prompts via official `thread/queue/list`, `thread/queue/add`, and `thread/queue/delete`. |
| `/init` | — | Live | Asks Codex to inspect the repository and create an `AGENTS.md` guide without overwriting an existing one |
| `/config [set <k> <v>]` | — | Live | `config/read` or `config/value/write` |
| `/debug-config` | — | Live | `config/read` with layers & requirements |
| `/experimental [enable\|disable <flag>]` | — | Live | `experimentalFeature/list`, `experimentalFeature/enablement/set` |
| `/memories` | — | Live | `memory/status` |
| `/skills` | — | Live | `skills/list` |
| `/hooks` | — | Live | `hooks/list` |
| `/apps` | — | Live | `app/list` |
| `/plugins [install\|remove <id>]` | — | Live | `plugin/list`, `plugin/install`, `plugin/uninstall` |
| `/mcp [login <name>]` | — | Live | `mcpServerStatus/list` or `mcpServer/oauth/login` |
| `/rc` | `/remote` | Live | `remoteControl/status/read` |
| `/new` | — | Live | Clears transcript and starts a new thread (`thread/start`) |
| `/clear` | — | Local + live | Clears transcript and starts a new thread (`thread/start`) |
| `/sessions` | — | Live | `thread/list` |
| `/resume <id>` | — | Live | `thread/resume` |
| `/fork` | — | Live | `thread/fork` |
| `/side [<prompt>\|back]` | `/btw` | Live | Forks a side thread (`thread/fork`, header shows `[SIDE]`) and returns to the parent thread (`thread/resume`) via `/side back` |
| `/compact` | — | Live | `thread/compact/start` |
| `/rename <name>` | — | Live | `thread/name/set` |
| `/archive [id]` | — | Live | `thread/archive` (clears active thread state and prompts `/new` or `/resume <id>` when archiving the active thread) |
| `/unarchive <id>` | — | Live | `thread/unarchive` |
| `/delete [id]` | — | Live | `thread/delete` |
| `/rollout` | — | Live | `thread/read` (prints rollout path) |
| `/ps` | — | Live (experimental) | `thread/backgroundTerminals/list` |
| `/stop` | `/clean` | Live (experimental) | `thread/backgroundTerminals/clean` |
| `/pwd` | `/cwd` | Local | Prints current working directory |
| `/cd <dir>` | — | Local | Validates directory exists before updating working directory (preserving `cwd` on invalid paths) and refreshes `AGENTS.md`/`CODEX.md` detection; applies on next thread |
| `/copy` | — | Local | Copies last assistant message as raw UTF-8 (no trailing newline) to system clipboard via `pbcopy`, with clean fallback notice if unavailable |
| `/export <path>` | — | Local | Writes transcript Markdown only to an explicit user-chosen path; prompts with `OVERWRITE CONFIRMATION` (`[y]`/`[n]`/`Esc`) if the file already exists |
| `/title [text\|reset]` | — | Local | Sets independent Blood TUI window title in the header bar |
| `/statusline [full\|compact\|minimal\|reset]` | — | Local | Customizes header status bar segments |
| `/theme [dark\|midnight\|amber\|moss\|slate]` | — | Local | Switches independent Blood TUI theme preset indicator |
| `/warnings` | — | Local | Lists retained warning & error entries |
| `/presets [list\|use\|save\|delete]` | — | Local | Manages reusable prompt presets (ships with `review-diff`, `fix-tests`, `summarize`) and runs them on the active thread |
| `/keymap` | — | Local | Displays active keybindings for composer, slash menu, streaming, approvals, export confirm, and Vim mode |
| `/vim [on\|off]` | — | Local | Toggles Vim Normal/Insert mode (`[VIM:N]`/`[VIM:I]`) for the composer (`Esc`, `i`/`a`, `h`/`l`, `j`/`k`, `x`) |
| `/subagents` | — | Live | Lists tracked main/fork/side threads from this session and queries `thread/list` |
| `/import [home\|cwd\|<source>\|cancel]` | — | Live | Official `externalAgentConfig/detect` preview, checkbox selection (`Up`/`Dn`, `Space`, `a`), explicit write confirmation (`Enter` → `y`/`n`), and streaming `externalAgentConfig/import` progress/completed/error reporting (schemas verified against `protocol-fixtures/codex-0.180.0`) |
| `/app [open [path]]` | — | Local | Prints `codex app <path>` handoff command, or launches it when invoked with `/app open` |
| `/agents` | — | Live | Queries `thread/list` and displays the official `codex agents [--no-daemon]` terminal handoff |
| `/daemon [version\|start\|stop\|restart\|bootstrap\|enable-remote-control\|disable-remote-control]` | — | Local | Runs official `codex app-server daemon <subcmd>` (default: `version`) |
| `/raw [on\|off]` | — | Local | Toggles plain unboxed raw scrollback rendering (`[RAW]`) for clean copy/paste |
| `/tui [alt\|inline\|toggle]` | — | Local | Switches runtime TUI mode (`[INLINE]`/`alt`), auto-enabling raw view on `inline`, and prints matching `--no-alt-screen` launch flag |
| `/test-approval` | — | Local | Opens a local synthetic approval preview card (`synthetic-local-preview`) including execpolicy and network policy controls; intercepts decisions locally with zero RPCs sent and `auto_approve` unchanged |
| `/daybreak` | — | Handoff-only (no public app-server RPC) | Cleanly exits TUI (restoring terminal) and resumes `codex resume <thread_id> -C <cwd>` interactively (`cli_daybreak` is `stable: true` by default in `0.180.0`, no `--enable` passed). Not equivalent in-app functionality; **user runs `/daybreak` inside the resumed TUI.** |
| `/ide` | — | Handoff-only (no public app-server RPC) | Cleanly exits TUI and resumes `codex resume <thread_id> -C <cwd>` interactively (`/mention <path>` + `/mention find <q>` cover local file refs in-app). Not equivalent in-app IDE extension IPC; **user runs `/ide` inside the resumed TUI.** |
| `/voice [status\|list]` | — | Partial (settings in-app, live audio handoff) | `/voice status` and `/voice list` run in-app via official `account/voiceSettings/read` and `thread/realtime/listVoices`. Live mic/speaker audio requires official TUI/Desktop handoff (`codex resume <thread_id> -C <cwd>`). |
| `/persistent [objective\|get\|clear\|handoff]` | — | Live + handoff | `/persistent <objective\|get\|clear>` runs in-app via official `thread/goal/*` (`goals` is `stable: true`); bare `/persistent` (or `handoff`) cleanly exits TUI and resumes `codex resume <thread_id> -C <cwd>` interactively. **User runs `/persistent` inside the resumed TUI.** |
| `/dot` | — | Local (live handoff) | Cleanly exits TUI and resumes `codex resume <thread_id> -C <cwd>` interactively **without** enabling experimental flags (`tui_dots` is `under development`, `false` by default in `0.180.0`). User must opt in manually with `--enable tui_dots` if desired, then run `/dot`. |
| `/pets` | `/pet` | Handoff-only (no public app-server RPC) | Cleanly exits TUI and resumes `codex resume <thread_id> -C <cwd>` interactively (`pets` is `stable: true` by default in `0.180.0`, no `--enable` passed). Not equivalent in-app animated sprite UI; **user runs `/pets` inside the resumed TUI.** |
| `/feedback [save <path.zip\|.md>\|handoff]` | — | Direct in-app (no upload) + handoff | Never auto-uploads logs; `/feedback save <path.zip>` calls official `feedback/save` (`includeLogs: false` default). Non-`.zip` paths write a local Markdown bundle in-app (with overwrite confirmation); bare `/feedback` (or `handoff`) resumes official TUI without upload flags. |
| `/help` | — | Local | Generated directly from `slash_registry()` |
| `/quit` | `/exit` | Local | Clean exit |

**Active thread settings sync:** `/model`, `/reasoning`, `/plan`, `/cd`, `/permissions` (sandbox/auto-approve), and `/config set approval_policy|sandbox_mode` now send official `thread/settings/update` on active threads so changes apply on subsequent turns without starting a new thread (`approval_policy = "never"` remains strictly distinct from explicit auto-approve; retroactive mid-turn `sandboxPolicy`/`approvalPolicy` mutation is not supported by Codex `0.180.0`'s `turn/settings/update`).

### Explicitly Gated (`gated`) — Platform / Safety Blocks

| Command | Aliases | Blocker / Safe Alternative |
|---|---|---|
| `/setup-default-sandbox` | — | `windowsSandbox/setupStart` is Windows-only; on macOS/Linux Codex owns sandboxing |
| `/debug-m-drop` | — | Internal Codex debug hook (`DO NOT USE`); intentionally blocked — use `/memories` for read-only `memory/status` |
| `/debug-m-update` | — | Internal Codex debug hook (`DO NOT USE`); intentionally blocked — use `/memories` for read-only `memory/status` |

## Remaining Notes & Upstream References

- Optional direct API-key mode against the documented OpenAI Responses API (`https://api.openai.com/v1/responses` with a separately supplied `OPENAI_API_KEY`) is intentionally kept out of the critical path.
- Network policy amendment review UI (`networkApprovalContext`, `proposedNetworkPolicyAmendments`, and `applyNetworkPolicyAmendment`) is wired to the `0.180.0` stable schema with `[w] Allow <host>` / `[d] Deny <host>` actions on the approval card.
- Source notes: command inventory and gates cross-verified against official Codex `0.180.0` CLI (`codex --help`, `codex resume --help`, `codex features list`), `app-server generate-json-schema` (stable + experimental), `https://developers.openai.com/codex/reference/slash-commands`, `https://vibefriends.com/learn/codex/first-session-and-slash-commands`, and `https://releasebot.io/updates/openai/codex`.

## Closing Verification Matrix

| Workflow | Entry Point / Surface | Verified By | Observed Outcome |
|---|---|---|---|
| CLI startup & handshake | `./blood-codex` → `codex app-server --listen stdio://` | `acceptance_test.py`, `tui_pty_test.py` #1 | `initialize` (no `jsonrpc`), `initialized`, `account/read`, `thread/start` |
| Worktree create, switch & remove | `/worktree`, `/worktree add <path> [branch]`, `/worktree switch <path>`, `/worktree remove <path> [--force]` | `tui_pty_test.py` #36, **live `codex 0.180.0`** | Lists worktrees, runs `git worktree add` (`feat-live-check`), switches `cwd` (refreshing project doc detection), and removes cleanly |
| Config precedence & resume sync | `CODEX_HOME/config.toml`, CLI flags, `/resume`, `/side back` | `blood test`, `acceptance_test.py` #14–16, isolated PTY probes | `CLI flag > config.toml > built-in default` for `model`, `model_reasoning_effort`, `sandbox_mode`, `approval_policy`; `never` declines unexpected approvals/permissions unless `--auto-approve` is explicitly passed; `thread/resume` syncs `model` and `reasoningEffort` |
| Context attachments | `/mention <path\|clear>` | `tui_pty_test.py` #34 | Rejects directories/unreadable files and attaches bounded UTF-8 file contents in `--- @<path> ---` blocks on `turn/start` |
| Thread resume & management | `/sessions`, `/resume`, `/fork`, `/compact`, `/archive`, `/unarchive`, `/rename`, `/delete`, `/subagents` | `acceptance_test.py`, `tui_pty_test.py` #3, #9–10, #15–16, #24, #40 | Reuses `threadId`, forks/compacts, archives active thread safely, unarchives/resumes, renames/deletes |
| Transcript export safety | `/export <path>` | `tui_pty_test.py` #32 | Requires explicit path; prompts `OVERWRITE CONFIRMATION` (`[y]`/`[n]`/`Esc`) before overwriting |
| Login & account state | `/login`, `/logout`, `/auth`, `/usage` | `tui_pty_test.py` #18–19, #23 | Shows already-connected state; starts `account/login/start` only when signed out (synthetic stub only) |
| Plan mode & split UTF-8 | `/plan on`, `turn/start` `collaborationMode=plan` | `blood test`, `tui_pty_test.py` #26, #37 | Raw byte buffer decodes split multibyte scalar (`héllo — 🚀 café`) with zero `push_byte` traps |
| External config `/import` safety | `/import [home\|cwd\|<source>\|cancel]` | `blood test`, `tui_pty_test.py` #41–42, **live `codex 0.180.0`** | Stub verifies preview, toggle, cancel (zero writes), confirm & progress/error notifications; live `/import cwd` runs read-only `externalAgentConfig/detect` (`No external agent config items detected.`) |
| Runtime viewing modes | `/raw [on\|off]`, `/tui [alt\|inline\|toggle]` | `tui_pty_test.py` #44–45 | Unboxed `[RAW]` rendering, `[INLINE]`/`alt` mode switch & `--no-alt-screen` guidance |
| Local approval UI preview | `/test-approval` | `tui_pty_test.py` #46 | Displays local card with execpolicy/network controls; `a` dismisses locally with zero RPCs & unchanged `auto_approve` |
| Real interactive official CLI handoffs | `/daybreak`, `/ide`, `/voice`, `/persistent`, `/dot`, `/pets`/`/pet`, `/feedback` | `tui_pty_test.py` #47–48, #52, **live `codex 0.180.0` (`/daybreak` on `01a2c75c-59ef-70a2-bf84-3d7c677a228c`)** | Restores terminal (`\x1b[?1049l`, `\x1b[?25h`), inherits PTY stdin, passes exact `resume <thread_id> -C <cwd>` with zero redundant/experimental `--enable` flags; live `codex` accepts args cleanly (OSC 10/11 probes emitted, `rc=0` on `Ctrl+C`); user invokes the specific slash command inside the resumed TUI |
| Platform / safety blocks | `/setup-default-sandbox`, `/debug-m-drop`, `/debug-m-update` | `tui_pty_test.py` #49 | Windows-only or `DO NOT USE` debug hooks stay blocked; debug hooks point to read-only `/memories` |
| Cleanup & clean exit | `Ctrl+C`, `/quit`, `Esc` interrupt, `/stop`/`/clean` | `acceptance_test.py`, `tui_pty_test.py` #4, #29, #51, **live `codex 0.180.0`** | Sends `turn/interrupt`, terminates child app-server, exits `rc=0` |
