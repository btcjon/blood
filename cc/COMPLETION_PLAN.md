# blood-cc Official Claude Code Parity Completion Plan

Target official CLI: `/opt/homebrew/bin/claude` (`2.1.358 (Claude Code)`)  
Project root: `/opt/blood/cc`  
Installed symlink: `/Users/you/.local/bin/blood-cc -> /opt/blood/cc/claude_code_blood` (`blood-cc 0.2.0`)  
Blood toolchain: `/Users/you/Projects/ruddir-blood/lab/toolchains/blood-0.0.26/blood`  
Last updated: `2026-12-30`

## Scope & Compliance Boundaries

- **Compliant dual-backend architecture**: The default subscription path invokes the unmodified official `claude` executable without extracting, storing, or replaying OAuth credentials. The optional direct `AnthropicHttp` backend requires an explicit `ANTHROPIC_API_KEY` and only permits HTTPS to `https://api.anthropic.com` (loopback HTTP allowed strictly for `127.0.0.1`, `localhost`, and `::1`).
- **Authenticated resume vs. offline launch-only evidence**: The earlier real `/opt/homebrew/bin/claude 2.1.358` interactive handoff test ran with an empty temporary `HOME` and no network access, hitting `ENOTFOUND` on `api.anthropic.com`. That test is **launch and terminal-restoration evidence only** — it does **not** prove authenticated session resume. Full authenticated resume verification remains a separate live-account step.
- **Test isolation**: Automated tests use temporary workspaces, isolated `HOME` directories, and stubbed `pbcopy`/`claude` shims so they never touch live `~/.claude` sessions, account state, or the user's real Mac clipboard.

## Verified Completed Work

- **70-command parity matrix (`cli.blood`)**:
  - `local`: **34** commands
  - `cli-sub`: **14** commands
  - `cli-handoff`: **12** commands (including `/reload-plugins`, reclassified from `cli-sub` after verifying `claude 2.1.358 plugin --help` has no `reload` subcommand; `plugin list` only inspects and `plugin update` notes restart required)
  - `official-tui`: **10** commands (`/security-review`, `/batch`, `/remote-control`, `/fast`, `/changelog`, `/feedback`, `/insights`, `/goal`, `/privacy-settings`, `/rate-limit-options` — bare or `open` launches a labeled session-preserving official handoff with `--resume <id>`, while `info` prints the gate notice)
- **Notification bell & side-question/session workflows**: Implemented `/notifications` (local terminal bell `\u{0007}` on `TurnDone` and `PermissionRequest`), `/btw`, `/background` (`/bg`), `/list-agents` (`/peers`), `/copy` (`pbcopy`), `/color`, `/focus`, `/recap`, `/vim`, `/keybindings`, `/diff`, `/export`, `/cd`, `/tasks`, `/reload-skills`, `/ide`, `/debug`, `/desktop` (`/app`), `/teleport`, and tail auto-scrolling.
- **Audit Batch 1 (`--max-turns`, `--fork-session`, backend precedence)**: Removed unsupported `--max-turns` forwarding from `build_claude_cli_command`; guarded `--fork-session` with non-empty `session_id` (and `/branch` warning); added `validate_backend_config` so explicit `--backend http` or `CLAUDE_CODE_BLOOD_BACKEND=http` without `ANTHROPIC_API_KEY`, or invalid backend env values, fail loudly; documented precedence and offline handoff evidence boundary in `README.md`.
- **Audit Batch 2 (`--system-prompt` vs `--append-system-prompt`)**: Separated replacement (`--system-prompt`) from append (`--append-system-prompt`) across both CLI and HTTP backends; preserved defaults when omitted; rejected explicit `--max-turns` on resolved `ClaudeSub` mode.
- **Audit Batch 3 (Permission modes)**: Added `auto`, `manual`, and `dontAsk` alongside `default`, `plan`, `acceptEdits`, and `bypassPermissions`. Exact official `2.1.358` values forward on `ClaudeSub`; `default` omits `--permission-mode`. `AnthropicHttp` supports `default`, `manual`, `plan`, `acceptEdits`, and `bypassPermissions`, and explicitly rejects `auto` and `dontAsk` at startup, in `/permissions`, and on `/backend http`.
- **Audit Batch 4 (Common `ClaudeSub` startup flags)**: Implemented `--allowedTools`/`--allowed-tools` (repeatable), `--disallowedTools`/`--disallowed-tools` (repeatable), `--add-dir` (repeatable, seeded into `AppState.add_dirs` and forwarded in `run_print_mode`), `--settings`, `--setting-sources` (validated comma-separated `user,project,local`), and `--fallback-model`. All 6 are explicitly rejected on HTTP mode, block `/backend http` when active, and `/add-dir` refuses entries on HTTP mode.
- **Latest verified baseline evidence**:
  - `blood check --all-errors --offline` → `ok: check`
  - `blood test --offline` → `ok listed=0 picked=11 executed=9 passed=11 failed=0 skipped=0 refused=0 cached=2`
  - `blood lint` → exit `0` (3 pre-existing `swappable_str_params` advice notes in `stream.blood:411,434,463`)
  - `blood build --offline` → `ok: built claude_code_blood.main -> claude_code_blood` (`2489486` bytes, `blood-cc 0.2.0`)
  - `python3 -u tests/e2e.py` → **`E2E summary: 18/18 passed, 0 failed`**

## Remaining Genuine Backend & Platform Limits

- **Official TUI-only surfaces (`official-tui`, 10 commands)**: Full interactive rendering and backend actions for `/security-review`, `/batch`, `/remote-control`, `/fast`, `/changelog`, `/feedback`, `/insights`, `/goal`, `/privacy-settings`, and `/rate-limit-options` exist only inside the official interactive `claude` TUI. `blood-cc` provides direct, labeled session-preserving handoffs (`claude --resume <id>`).
- **Plugin hot-reload (`/reload-plugins`)**: Official `claude 2.1.358 plugin --help` has no `reload` subcommand. Reloading plugins requires an interactive restart/handoff.
- **No `--max-turns` on `claude 2.1.358`**: Only `--max-budget-usd` exists in the installed CLI.
- **AnthropicHttp semantic limits**: The direct HTTP backend cannot honor subscription-CLI-only flags (`--allowedTools`, `--disallowedTools`, `--add-dir`, `--settings`, `--setting-sources`, `--fallback-model`, `--effort`, `--autocompact`, `--session-id`, `--no-session-persistence`, `--name`, etc.) or server-managed permission modes (`auto`, `dontAsk`). Those must fail loudly rather than pretend to enforce.
- **Automated sandbox pasteboard limit**: Inside the tool sandbox, `/usr/bin/pbcopy` exits `1`; automated E2E tests stub `pbcopy` on `PATH`. Real Mac clipboard verification runs outside the sandbox.

## Prioritized Execution Checklist

- [x] **Step 1 (High) — Common session & behavior startup flags (`--effort`, `--autocompact`, `-n`/`--name`, `--session-id`, `--no-session-persistence`)**
  - *Dependencies*: Audit Batch 4 baseline (complete).
  - *Scope*: Verify exact official `claude 2.1.358 --help` definitions; add fields and parsing in `cli.blood`; validate values (e.g., `--effort`, `--autocompact`); reject HTTP mode in `validate_backend_config` and `/backend http` when active; forward flags in `build_claude_cli_command`; seed `effort`, `autocompact`, `session_name`, and `session_id` into `initial_state` in `main.blood`; update `README.md`.
  - *Acceptance criteria*: Unit + E2E tests confirm exact flag forwarding on `ClaudeSub`, missing-value & invalid-value errors, HTTP startup/switch rejection, and `blood check/test/build` pass.
  - *Evidence*: Verified `blood check --all-errors --offline` (`ok: check`), `blood test --offline` (`11 passed, 0 failed`), `blood build --offline` (`ok: built claude_code_blood.main -> claude_code_blood`), and standalone E2E `test_session_startup_flags_and_validation` (`PASS`). `README.md` sync scheduled in Step 4/6.

- [x] **Step 2 (High) — Config, extensibility, and budget startup flags (`--mcp-config`, `--strict-mcp-config`, `--agent`, `--agents`, `--plugin-dir`, `--max-budget-usd`)**
  - *Dependencies*: Step 1.
  - *Scope*: Verify exact official `claude 2.1.358 --help` definitions; wire repeatable `--mcp-config`, `--strict-mcp-config`, `--agent`, `--agents`, repeatable `--plugin-dir`, and `--max-budget-usd` through `cli.blood`, `backend.blood`, `main.blood`, and `README.md`; explicitly reject on HTTP mode.
  - *Acceptance criteria*: Focused unit + E2E tests confirm forwarding on `ClaudeSub`, validation of missing/bad values (including non-positive/invalid budget strings), and HTTP rejection.
  - *Evidence*: Verified `blood check --all-errors --offline` (`ok: check`), `blood test --offline` (`11 passed, 0 failed`), `blood build --offline` (`ok: built claude_code_blood.main -> claude_code_blood`), and standalone E2E `test_extensibility_budget_flags_and_validation` (`PASS`). `README.md` sync scheduled in Step 4/6.

- [x] **Step 3 (Medium) — Headless print-mode format & execution flags (`--output-format`, `--input-format`, `--json-schema`, `--verbose`, `--bare`, `--restricted`, `--safe-mode`, `--disable-slash-commands`, `--brief`)**
  - *Dependencies*: Step 2.
  - *Scope*: Verify exact official `claude 2.1.358 --help` definitions; add supported headless/CLI flags to `cli.blood` and `backend.blood` (forwarding faithfully in `build_claude_cli_command` and `run_print_mode` where applicable); reject unsupported HTTP combinations loudly.
  - *Acceptance criteria*: Focused unit + E2E tests verify exact flag forwarding, option validation, and HTTP rejection without altering default `stream-json` TUI behavior.
  - *Evidence*: Verified `blood check --all-errors --offline` (`ok: check`), `blood test --offline` (`11 passed, 0 failed`), `blood build --offline` (`ok: built claude_code_blood.main -> claude_code_blood`), and standalone E2E `test_headless_execution_flags_and_validation` (`PASS`). `README.md` sync scheduled in Step 4/6.

- [x] **Step 4 (Medium) — Interactive handoff & workflow flags (`--worktree`, `--tmux`, `--from-pr`, `--chrome`/`--no-chrome`) and `/rename` parity audit**
  - *Dependencies*: Step 3.
  - *Scope*: Check official `claude 2.1.358 --help` support for worktree, tmux, PR, and Chrome flags; wire faithful forwarding or clear handoff behavior; verify `/rename` semantics in headless `-p` vs local session metadata and document honestly.
  - *Acceptance criteria*: Focused tests cover forwarding/validation and accurate metadata/handoff behavior; `README.md` matches actual code.
  - *Evidence*: Verified exact definitions in `/opt/homebrew/bin/claude --help`. Wired `-w`/`--worktree [name]`, `--tmux`/`--tmux=classic` (validated to require `--worktree`), `--from-pr [value]`, and `--chrome`/`--no-chrome` (validated mutually exclusive) through `cli.blood`, `backend.blood`, `main.blood`, and synced `README.md`. Audited `/rename <name>`: updates `s.session_name`, persists in `.blood-claude-sessions`, and sends `/rename <name>` via `-p` only when on `ClaudeSub` with an active `session_id` (already documented in `README.md`). Verified `blood check/test/build` pass and `test_workflow_handoff_flags_and_validation` (`PASS`).

- [x] **Step 5 (Low) — Code cleanliness: `stream.blood` lint advice notes**
  - *Dependencies*: Step 4.
  - *Scope*: Inspect the 3 pre-existing `swappable_str_params` advice notes in `stream.blood:411,434,463`; fix only if low-risk and clean, otherwise document as non-blocking.
  - *Acceptance criteria*: `blood lint` exits `0` with either resolved notes or documented rationale.
  - *Evidence*: `blood lint` exits `0` with the 3 non-blocking `swappable_str_params` advice notes in `stream.blood:411,434,463` (`write_tool_schema`, `write_tool_schema_two`, `write_tool_schema_three`). Left unchanged to avoid unnecessary churn in stable schema helpers.

- [x] **Step 6 (Final Usability Verification) — Grouped pass & authenticated resume tracking**
  - *Dependencies*: Steps 1–5.
  - *Scope*: Run `blood check --all-errors --offline`, `blood test --offline`, `blood lint`, `blood build --offline`, and one clean grouped `python3 -u tests/e2e.py` pass. Verify `/Users/you/.local/bin/blood-cc --version` from `/tmp`.
  - *Acceptance criteria*: Clean grouped automated pass after any test fix; installed symlink runs cleanly from `/tmp`; authenticated resume status is reported truthfully without conflating it with the earlier offline empty-`HOME` launch test.
  - *Evidence*: First grouped run after Step 4 was **21/22** (not a clean 22/22 pass — `test_workflow_handoff_flags_and_validation` expected `"tmux"` when `--worktree` returned first for `['--worktree', '--tmux']`), followed by one corrected isolated rerun (`PASS`). After updating the test assertion, the full grouped suite was re-run cleanly: `python3 -u tests/e2e.py` → **`E2E summary: 22/22 passed, 0 failed`**. Also verified `blood check --all-errors --offline` (`ok: check`), `blood test --offline` (`11 passed, 0 failed`), `blood lint` (exit `0`, 3 non-blocking advice notes), `blood build --offline` (`ok: built claude_code_blood.main -> claude_code_blood`), and `/Users/you/.local/bin/blood-cc --version` from `/tmp` (`blood-cc 0.2.0`).

- [x] **Step 7 (High) — Command metadata & active-flag visibility gaps (`/permissions`, `/mcp`, `/plugin`, `/status`, `/config`)**
  - *Dependencies*: Step 6.
  - *Scope*: Update stale `/permissions` registry text to list all 7 modes; expose real `claude 2.1.358` subcommands in `/mcp` and `/plugin` registry help; add `format_active_cli_flags(s)` to surface all active Step 1–4 startup flags in `/status` and `/config`.
  - *Evidence*: Updated `cli.blood`, `main.blood`, and `README.md`; verified `blood check --all-errors --offline` (`ok: check`), `blood test --offline` (`11 passed, 0 failed`), `blood build --offline` (`ok: built claude_code_blood.main -> claude_code_blood`), and clean grouped `python3 -u tests/e2e.py` → **`E2E summary: 22/22 passed, 0 failed`**.

- [x] **Step 8 (High) — Preserve active session & CLI flags across interactive handoffs (`official_resume_args` in `main.blood`)**
  - *Dependencies*: Step 7.
  - *Scope*: Previously `official_resume_args(s)` only passed `["--resume", s.session_id]`, silently dropping active session/CLI flags across `/handoff`, `/compact`, `/reload-plugins`, `/rewind`, `/config open`, and official-TUI-only handoffs. Updated `official_resume_args(s)` to preserve `--resume`, non-default `--model` (omitted when `claude-sonnet-4-6`), `--effort`, `--autocompact`, non-default `--permission-mode`, `--add-dir`, `--allowedTools`, `--disallowedTools`, `--settings`, `--setting-sources`, `--fallback-model`, `--mcp-config`, `--strict-mcp-config`, `--agent`, `--agents`, `--plugin-dir`, `--bare`, `--restricted`, `--safe-mode`, `--disable-slash-commands`, `--brief`, `--worktree`, `--tmux`/`--tmux=classic`, `--from-pr`, and `--chrome`/`--no-chrome`.
  - *Evidence*: `blood check --all-errors --offline` (`ok: check`), `blood test --offline` (`11 passed, 0 failed`), `blood build --offline` (`ok: built claude_code_blood.main -> claude_code_blood`). First grouped `python3 -u tests/e2e.py` run after the edit was **21/22** (`test_tui_pty_handoff_and_semantic_compact` still asserted only `--effort` and `--add-dir`, while `official_resume_args` preserved all 4 active flags). Updated `expected_handoff` in `tests/e2e.py` to match `--effort high`, `--autocompact auto`, `--permission-mode plan`, and `--add-dir extra`, then re-ran the full grouped suite cleanly → **`E2E summary: 22/22 passed, 0 failed`**.

- [x] **Step 9 (Medium) — Preserve active session context flags in `/btw` side questions (`main.blood`)**
  - *Dependencies*: Step 8.
  - *Scope*: Previously `/btw` forwarded `-p --output-format text [--resume <id> --fork-session] [--model <model>] <question>`, dropping `--effort`, non-default `--permission-mode`, and `--add-dir`. Updated the `.Btw` handler to forward all three active session flags so ephemeral side questions match the active session context.
  - *Evidence*: Updated `main.blood` and added assertions in `test_tui_pty_session_sideq_batch` (`tests/e2e.py`). Verified `blood check --all-errors --offline` (`ok: check`), `blood test --offline` (`ok listed=0 picked=11 executed=6 passed=11 failed=0 skipped=0 refused=0 cached=5`), `blood build --offline` (`ok: built claude_code_blood.main -> claude_code_blood`), and clean grouped `python3 -u tests/e2e.py` → **`E2E summary: 22/22 passed, 0 failed`** (exit `0`).

- [x] **Step 10 (Medium) — Preserve active session & CLI flags across `/background`, `/ide`, `/debug`, and `/desktop` handoffs, plus `open` handoff parity for `/memory`, `/hooks`, and `/skills`**
  - *Dependencies*: Step 9.
  - *Scope*: `/background`, `/ide`, `/debug`, and `/desktop` previously appended only `--resume <id>` instead of `official_resume_args(s)`, silently dropping active `--model`, `--effort`, `--permission-mode`, `--add-dir`, and startup flags. Meanwhile `/memory`, `/hooks`, and `/skills` were read-only previews with no `open` handoff route to the official interactive editors (unlike `/config open`, `/keybindings open`, `/recap open`, `/code-review open`). Unified flag forwarding via `official_resume_args(s)` and added `open` handoff support for `/memory`, `/hooks`, and `/skills`.
  - *Acceptance criteria*: Unit + E2E tests verify flag preservation on `/background`, `/ide`, `/debug`, `/desktop` and `open` handoffs on `/memory`, `/hooks`, `/skills`; `blood check/test/build` and grouped `tests/e2e.py` pass cleanly.
  - *Evidence*: Updated `cli.blood`, `main.blood`, and `tests/e2e.py`. Verified `blood check --all-errors --offline` (`ok: check`), `blood test --offline` (`ok listed=0 picked=11 executed=8 passed=11 failed=0 skipped=0 refused=0 cached=3`), and `blood build --offline` (`ok: built claude_code_blood.main -> claude_code_blood`, `2539006` bytes). Grouped `tests/e2e.py` progression: run 1 was **19/22** (sequential handoff pacing race in `test_tui_pty_session_sideq_batch` + 2 transient PTY timings); after waiting for `blood-cc` restoration between handoffs in `test_tui_pty_session_sideq_batch`, run 2 was **21/22** (`test_tui_pty_settings_context_batch` timed out on `Esc` immediately after `/config open`); after adding `_ = wait_for("blood-cc", timeout=2.0)` after `/config open` in `test_tui_pty_settings_context_batch`, a `nohup` run hit **21/22** (`test_stub_cancellation_sigint` failed solely because POSIX `nohup` background `sh` sets `SIGINT=SIG_IGN`); re-running via `nohup` with default `SIGINT` (`SIG_DFL`) restored produced a clean grouped pass: **`E2E summary: 22/22 passed, 0 failed`** (`EXIT_CODE=0`). Also verified installed `/Users/you/.local/bin/blood-cc` resolves to `/opt/blood/cc/claude_code_blood` (`2539006` bytes, current Step 10 build) and works from a fresh empty temp directory (`entries_before: []`): `--version` → `0` (`blood-cc 0.2.0`), `--help` → `0` (includes `/memory [open]`), and `-p ping` (with isolated stub `CLAUDE_BIN`) → `0` (`EMPTY_DIR_OK`).

## Systematic Feature-by-Feature Gap Comparison (Remaining Official Claude Code 2.1.358 Workflows)

Handoff-only (`cli-handoff`, `official-tui`) and partial (`local` / `cli-sub` subsets) features are tracked explicitly as **gaps** — not completed in-app parity.

| Feature / Command | Classification | Current `blood-cc` Status | Remaining Gap vs. Official `claude 2.1.358` | Priority |
| --- | --- | --- | --- | --- |
| `/permissions` help & menu text | **Gap fixed (Step 7)** | Lists all 7 modes (`default\|acceptEdits\|auto\|manual\|dontAsk\|plan\|bypassPermissions`) | Official interactive permission editor/rule manager not built in-app | High (text fixed) |
| `/status` & `/config` flag visibility | **Gap fixed (Step 7)** | Surfaces all active Step 1–4 CLI flags via `format_active_cli_flags` | Interactive settings editor (`open` hands off) remains read-only in-app | High (read-only gap closed) |
| `/mcp` & `/plugin` subcommand discovery | **Gap fixed (Step 7)** | Registry args list real `2.1.358` subcommands (`add`, `add-json`, `serve`, `configure`, `validate`, `marketplace`, `prune`, `eval`, `init`, `test`, `tag`) | Interactive OAuth/login flows and plugin hot-reload remain handoffs | Medium (discovery fixed) |
| `/compact [focus]` | **Gap (`cli-handoff`)** | Restores terminal & runs `claude --resume <id>` (with active flags); user must invoke `/compact` inside | No headless `-p` semantic compact API in `2.1.358` | Blocked by CLI |
| `/reload-plugins` | **Gap (`cli-handoff`)** | Restores terminal & runs `claude --resume <id>` (with active flags); user must invoke `/reload-plugins` | No `claude plugin reload` subcommand in `2.1.358` (`plugin list` only inspects) | Blocked by CLI |
| `/rewind` | **Gap (partial + `cli-handoff`)** | `local` pops last 2 transcript entries view-only; default hands off | Real filesystem checkpoint rewind exists only in official interactive TUI | Blocked by CLI |
| `/login`, `/logout`, `/update`, `/attach <id>` | **Gap (`cli-handoff`)** | Restores terminal and runs official subcommand | Interactive auth/update/attach TTY flows intentionally delegated to official CLI | Intentional compliance |
| `/ide`, `/debug [filter]`, `/desktop`, `/teleport [session]`, `/handoff` | **Gap (`cli-handoff`)** | Restores terminal and runs official CLI flag (`--ide`, `--debug`, `--desktop`, `--teleport`, `--resume`, preserving active session/CLI flags as of Step 10) | Full IDE/desktop/cloud/debug UI lives in official CLI/Desktop | Blocked by CLI |
| `/security-review`, `/batch`, `/remote-control`, `/fast`, `/changelog`, `/feedback`, `/insights`, `/goal`, `/privacy-settings`, `/rate-limit-options` | **Gap (`official-tui`, 10 cmds)** | Bare or `open` hands off with `--resume <id>` (with active flags); `info` prints gate notice | Native official TUI surfaces, telemetry, billing, or private session state | Blocked by CLI/API |
| `/memory`, `/hooks`, `/skills`, `/keybindings` | **Gap (partial `local`)** | Read-only previews/inventories of workspace and user files; `open` hands off with active session/CLI flags (Step 10) | Interactive editing/creation UIs not yet built in-app | Low |
| `/code-review`, `/recap` | **Gap (partial `local`)** | Local deterministic `git` diff/status and session stats; `open` hands off | Official AI-powered review/recap requires official TUI (`open`) | Medium |
| `/btw <question>` | **Gap (partial `cli-sub`)** | Runs `claude -p --output-format text [--resume <id> --fork-session] [--model] [--effort] [--permission-mode] [--add-dir]` (Step 9) | No dedicated ephemeral side-pane widget | Low |
| `/rename <name>` | **Gap (partial `cli-sub`)** | Saves label in `.blood-claude-sessions` and sends `/rename <name>` in `-p` when on `ClaudeSub` with `session_id` | No standalone headless rename flag in `2.1.358` | Low |

## Independently Tracked Real-Mac Checks (Handled by Supervisor)

The supervisor handles these checks; no action is requested from Jon:

- [x] **Authenticated headless session resume**: a temporary session returned `READY`; resuming it with the installed `blood-cc` returned the remembered word `MAPLE`, both with exit code 0.
- [ ] **Authenticated interactive handoff and resume**: Not verified — blocked in this sandbox. A real-CLI probe with `CLAUDE_BIN=/opt/homebrew/bin/claude` failed on Step 1 (exit `1`, `duration_api_ms: 0`, `input_tokens: 0`). Checking `/opt/homebrew/bin/claude auth status --text` confirmed the exact root cause: the sandbox overrides `HOME` to `/Users/you/.gemini/users/user1`, returning exit `1` (`Not logged in. Run claude auth login to authenticate.`). Live `~/.claude` credentials were not read, copied, or replayed. The earlier offline empty-`HOME` test established launch and terminal restoration only — not authenticated resume.
- [x] **Real Mac clipboard (`/copy` → `pbpaste`) check**: Independent Mac check: installed `~/.local/bin/blood-cc` from `/tmp` produced a live assistant reply `LIVE_CC_COPY_OK`, then `/copy` ran, and `/usr/bin/pbpaste` returned exactly `LIVE_CC_COPY_OK`.

## Live testing 2026-12-30 (Claude Code session)
- Real runs: official `claude` CLI (Haiku) and the direct API path (OpenRouter free model).
- Fixed: piped text was dropped when a prompt was also given; no way to stop a running answer (Esc quit the app); Ctrl+C waited for the turn; a model-less `system` event replaced the model with "claude".
- Behaviour kept: Esc while idle still quits.
- Verified: blood test 11/11, tests/e2e.py 22/22 (needs Python 3.10+), tests/stop_pty.py.
