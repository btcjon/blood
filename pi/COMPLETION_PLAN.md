# Blood Pi Completion Plan (Pi 1.11.0 Parity & OpenAI Subscription Experience)

- **Target reference**: `@earendil-works/pi-coding-agent` `1.11.0` (`PI_1_11_UPSTREAM_HELP.txt`)
- **Current build**: `blood-pi` `0.2.0-blood` (pure Blood `0.0.26`, official `codex app-server --listen stdio://` via `c_src/stdio_proc.c`)
- **Last updated**: `2026-12-30`
- **Standing guardrails**:
  - Do not read `~/.codex/auth.json` or subscription token files; never call private endpoints.
  - Do not modify global Pi `1.11.0`, do not run global `pi update`, and do not touch any running interactive `blood-pi` session.
  - Keep external `/share` (`gh gist create`) unverified/untested until an explicit user-requested share.
  - Use isolated temporary directories (`PI_CODING_AGENT_DIR`, `--session-dir`, `CODEX_HOME`) for all tests.
  - Bare `./blood-pi` omits `model`, `effort`, `baseInstructions`, and `developerInstructions` on Codex RPC.

---

## 1. Status Legend & Support Classification

- **Native**: Implemented directly inside Blood Pi (no external runtime needed).
- **Handoff**: Intentionally delegates to the official unmodified Pi `1.11.0` runtime (`pi_host_passthrough` or `--mode rpc`) or official `codex app-server`.
- **Unverified (externally gated)**: Implemented or stub-verified, awaiting live host/user execution.
- **Limit (backend/platform)**: Verified real interface or platform restriction; fails fast with a clear error rather than silently ignoring or faking support.

---

## 2. Verified Completed Work

### Native Blood Pi Support
- **CLI & modes**: Bare interactive alt-screen TUI (`Dark`/`Light`/`Nord`, resize, `Ctrl-J` multiline, history, live slash popup), `-p/--print`, `--mode text|json|rpc|print`, structured RPC (`get_commands`, `get_state`, `set_model`, `prompt`, `fork`, `compact`, `quit`), piped interactive, `--`, `--offline` / `PI_OFFLINE`, `--api-key`, `--base-url`, `--stream-cmd`, `--max-turns`, `--no-session`, `--verbose`, `--tui-mode`.
- **Settings & Blood Pi default**: `<agent_dir>/settings.json` + `<cwd>/.pi/settings.json` precedence, plus dedicated `<agent_dir>/blood-pi.json` (`defaultProvider`, optional `defaultModel`) with in-app `/settings default <provider|provider/model|clear>` that overrides generic Pi `xai` settings from any directory without modifying `settings.json` or storing credentials (`tests/blood_default_acceptance.py` → `BLOOD_DEFAULT_ALL_OK`).
- **Session persistence & branching**: `--continue`, `--resume` / interactive TUI session picker, `--session <path|id>`, `--session-id <id>`, `--fork [path|id]` (fixed `--fork <src> --session-id <new-id>` precedence), `--session-dir`, `--agent-dir`, `-n/--name`, `--export` (`.html`/`.md`/`.jsonl`), `/import`, `/clone`, `/tree`, `/fork`, `/undo`, `/compact`, `/clear`.
- **Context, skills, prompts & attachments**: `AGENTS.md`/`CLAUDE.md` discovery (`--no-context-files`), skills & prompt templates (`--skill`, `--no-skills`, `--prompt-template`, `--no-prompt-templates`), `@file` expansion (fails nonzero on missing/unreadable file), repeatable `--append-system-prompt` (file-path contents or literal fallback), `/reload`.
- **Local/API backend**: Anthropic, OpenAI-compat, and Gemini HTTP SSE streaming; core tools (`read`, `write`, `edit`, `bash`) + helpers (`ls`, `find`, `grep`); `--tools` allowlist and `+name`/`-name` delta mode; `--exclude-tools` glob denylist; `--no-tools`; `--no-builtin-tools`; interactive `[y/s/n]` and automated `ask`/`allow`/`deny` approval policies.
- **Process, UTF-8 & PTY robustness**: POSIX `bc_getcwd` (ignores stale `PWD`), raw-byte line-boundary UTF-8 buffering (`stdio_proc.blood`), real EOF/hangup detection (`bc_read_fd`), `tests/pty_cleanup.py` verified child reaping and termios restoration.

### Official Handoffs Verified
- **Codex app-server (`stdio://`) — live Mac verified**:
  - Bare default subscription routing + UTF-8 output (`BLOOD_PI_UTF8_OK — café ☕`).
  - Provider-aware model selection: conflicting `xai` settings with `--provider codex` (no `--model`) returned `PROVIDER_OK`.
  - Earlier `--effort` + display-toggle check (before the toggle was renamed to `/show-thinking`): `effort low` print returned `42` (`rc=0`), `effort medium` TUI returned `57` with Codex thread ID and `Thinking blocks hidden.` / `Thinking blocks visible.` (`rc=0`, zero fallback).
  - Live parent/fork non-mutation: `parent-live` → `PARENT_OK` (`rc=0`), `child-live` fork → `PINEAPPLE, CEDAR` (`rc=0`), resuming `parent-live` → `PINEAPPLE` only (`rc=0`), resuming `child-live` → `PINEAPPLE, CEDAR` (`rc=0`).
  - Approval semantics (`codex-cli 0.180.0`): `.AllowAll` (`"never"`) declines unexpected `requestApproval` RPCs instead of auto-accepting; mid-session `/approval` forwards `approvalPolicy` on `turn/start`.
  - Instruction forwarding: `--system-prompt` → `baseInstructions`, `--append-system-prompt` → `developerInstructions` on both `thread/start` and `thread/resume` (omitted on bare launch).
- **Official Pi `1.11.0` host — live Mac verified**:
  - `install`, `blood-pi list`, official `pi list`, non-TTY `config` (read-only summary), `--print -e /bpiping`, and interactive TUI `-e /bpiping` → `BLOOD_PI_REAL_EXT_OK` (`tests/real_pi_host_check.py`; global Pi stayed `1.11.0`).
  - `-e` forwarding in `--print`, `--mode json`, `--mode rpc`, piped interactive, and TTY (`tests/cross_backend_audit_acceptance.py`), forwarding explicit flags including `--session-id` and `--no-context-files` without duplicating `AGENTS.md` or `--append-system-prompt`; `-ne`/`--no-extensions` disables forwarding.
- **Official Pi `1.11.0` host — isolated stub verified only**:
  - `auth` delegation (exit code `23` propagation, missing-host failure).
  - `config -l` interactive TTY delegation (`ICANON | ECHO | ISIG` restored, `rc=0`).
  - `update` delegation (`update_calls: 3`, exit code `17` forwarded; global Pi not updated).
  - `/share` via synthetic `gh` shim (default `https://pi.dev/session/` and custom `PI_SHARE_VIEWER_URL`, honest error on failure).

### Test Suite Baseline
- `blood check && blood test` → `31/31` passed.
- Grouped acceptance pass (`7/7` suites, `ALL_7_SUITES_PASSED`): `blood_default_acceptance.py`, `cross_backend_audit_acceptance.py`, `codex_approval_fork_cleanup_acceptance.py`, `pty_acceptance.py`, `codex_pty_acceptance.py`, `rpc_and_features_acceptance.py`, `interop_and_wave3_acceptance.py`.

---

## 3. Real Backend & Platform Limits (Non-Bugs)

- **Codex `app-server 0.180.0` tool/MCP flags (`--no-mcp`, `--tools`, `--exclude-tools`, `--no-tools`, `--no-builtin-tools`)**: Empirically verified in isolated `CODEX_HOME` that `thread/start` `config: {"mcp_servers": {"<name>": {"enabled": false}}}` does not disable configured MCP servers (`marker_exists: True` even after `thread/start`), and neither `ThreadStartParams` nor `TurnStartParams` exposes a per-tool allowlist/denylist or built-in-tool disable field (`sandbox` only offers `read-only`/`workspace-write`/`danger-full-access`). All five therefore fail fast with an explicit error on Codex turns.
- **Global `pi update`**: Intentionally excluded from live runs to keep official Pi pinned at `1.11.0`.
- **Non-TTY `blood-pi config`**: Prints read-only merged `settings.json` summary with a TTY note instead of launching the interactive TUI.
- **Platform-only built-in tool**: `powershell` is absent on Unix/macOS (`bash` only).
- **External `/share`**: Live authenticated `gh gist create` upload remains untested until explicitly requested by the user.

---

## 4. Remaining User-Facing Gaps & Ordered Completion Steps

- [x] **Step 1 — Sync `PI_1_11_PARITY_MATRIX.md` with `<agent_dir>/blood-pi.json` evidence** *(deps: none)*
  - **Gap**: `PI_1_11_PARITY_MATRIX.md` predates the `<agent_dir>/blood-pi.json` default provider config and `/settings default` command.
  - **Acceptance criteria**: Matrix documents `blood-pi.json` precedence, `/settings default <provider|provider/model|clear>`, non-modification of official Pi `settings.json`, and `tests/blood_default_acceptance.py` (`BLOOD_DEFAULT_ALL_OK`).
  - **Evidence**: `PI_1_11_PARITY_MATRIX.md` documents `<agent_dir>/blood-pi.json`, `/settings default`, `DEFAULT_OK` live proof, and `BLOOD_DEFAULT_ALL_OK`.

- [x] **Step 2 — Support `--model [provider/]id:<thinking>` shorthand** *(deps: none)*
  - **Evidence**: Added `split_model_thinking_suffix` (`provider.blood`), wired into `main.blood`, `/model`, and `/settings model` (`tui.blood`). Unit tests + `tests/blood_default_acceptance.py` verified `codex/gpt-6.2-sol:high` (`model=gpt-6.2-sol`, `effort=high`), `--model gpt-6.2-sol:low --effort medium` (`effort=medium` wins), and `ollama/qwen3-coder:7b` preserved.
  - **Gap**: `PI_1_11_UPSTREAM_HELP.txt` documents `--model openai/gpt-4o` and `--model sonnet:high` (thinking-level suffix after `:`). Blood Pi does not currently split `:<thinking>` from `--model` or `/model`, so passing `--model codex/gpt-6.2-sol:high` sends a literal `:high` model name.
  - **Acceptance criteria**:
    - Helper extracts valid thinking levels (`off`, `minimal`, `low`, `medium`, `high`, `xhigh`, `max`) from trailing `:<level>` on `--model` (and `/model`) without clobbering an explicit `--effort`/`--thinking` flag or unknown colon suffixes (e.g. Ollama tags like `qwen3-coder:7b`).
    - Focused unit test in `blood_pi_tests.blood` + acceptance check covering `codex/gpt-6.2-sol:high`, `gpt-6.2-sol:low` with explicit `--effort medium` winning, and `ollama/qwen3-coder:7b` staying intact.

- [x] **Step 3 — Handle Pi 1.11.0 `--approve` / `-a` and `--no-approve` / `-na` flags** *(deps: none)*
  - **Evidence**: Added `approve_project`/`no_approve_project` (`types.blood`), `load_merged_settings_scoped` (`settings.blood`), `--no-approve` scoping (`main.blood`), and Pi host forwarding (`interop.blood`). Unit tests + `tests/blood_default_acceptance.py` verified `-na` ignores project `.pi/settings.json`.
  - **Gap**: `types.blood` already treats `-a`/`-na` as flag tokens inside `--tools`, and `PI_1_11_UPSTREAM_HELP.txt` documents them as trust/ignore project-local files, yet `parse_cli_args` rejects them as `unknown_flag`.
  - **Acceptance criteria**:
    - `--approve` / `-a` sets project-local trust enabled (loads `.pi/settings.json`, `.pi/skills`, `.pi/prompts`, context files as today).
    - `--no-approve` / `-na` skips project-local `.pi/settings.json` (and project-local resource overrides) cleanly without error, while still honoring `<agent_dir>/blood-pi.json` and `<agent_dir>/settings.json` and CLI flags.
    - Also document `-a`/`-na` in `usage_text()` and forward them to `-e` Pi host when explicitly passed.
    - Focused unit + acceptance test verifying `--no-approve` ignores a project `.pi/settings.json` setting `defaultProvider: xai`.

- [x] **Step 4 — Check & report `/settings default` in `blood-pi --help` and `PI_1_11_PARITY_MATRIX.md`** *(deps: Steps 1–3)*
  - **Evidence**: Added `-a`/`--approve`, `-na`/`--no-approve`, and the `/settings default codex` tip to `usage_text()` (`main.blood`) and synced `PI_1_11_PARITY_MATRIX.md`.
  - **Gap**: First-time users checking `--help` don't see how to configure the Blood Pi-specific default provider (`<agent_dir>/blood-pi.json`) without touching official Pi `settings.json`.
  - **Acceptance criteria**:
    - `usage_text()` includes a concise one-line note pointing to `/settings default codex` and `<agent_dir>/blood-pi.json`.
    - `PI_1_11_PARITY_MATRIX.md` reflects Steps 2–4 accurately.

- [x] **Step 5 — Grouped rebuild & full regression pass (all unit + acceptance suites)** *(deps: Steps 1–4)*
  - **Evidence**: `blood check && blood test && blood build blood_pi.main -o ./blood-pi` → `ok: check`, `32/32` passed, `ok: built blood_pi.main -> ./blood-pi`. Grouped acceptance pass → `ALL_7_SUITES_PASSED` (`exit_code=0`).
  - **Acceptance criteria**:
    - `blood check && blood test && blood build blood_pi.main -o ./blood-pi` passes with zero failures.
    - One grouped run of all acceptance suites passes (`blood_default_acceptance.py`, `cross_backend_audit_acceptance.py`, `codex_approval_fork_cleanup_acceptance.py`, `pty_acceptance.py`, `codex_pty_acceptance.py`, `rpc_and_features_acceptance.py`, `interop_and_wave3_acceptance.py`).

- [x] **Step 5b — Close remaining minor parity gaps (`mcp --help`, RPC `set_model :<thinking>`, `-na` skills/prompts)** *(deps: Step 5)*
  - **Evidence**: `blood-pi mcp --help` now exits `0` with stdout usage; RPC `set_model` parses `:<thinking>` via `split_model_thinking_suffix`; `--no-approve` (`-na`) also skips project-local `.pi/skills`, `.pi/prompts`, and `/reload` project context files (`32/32` unit tests, `ALL_7_SUITES_PASSED`).

- [x] **Step 5c — Close `filter_models :<thinking>` and `<subcommand> --help` parity gaps** *(deps: Step 5b)*
  - **Evidence**: `filter_models` (`settings.blood`) strips valid `:<thinking>` suffixes via `split_model_thinking_suffix` so `--list-models sonnet:high` / `--models sonnet:high,haiku:low` match catalog entries without breaking non-thinking colon tags; `config --help`, `list --help`, and fallback `install`/`remove`/`uninstall`/`update`/`auth --help` (`main.blood`) return usage cleanly with exit `0`.

- [x] **Step 5d — Forward remaining Pi 1.11.0 flags to `-e` host & handle `--theme` honestly** *(deps: Step 5c)*
  - **Evidence**: Added `theme_path` and `no_themes` to `AppState` (`types.blood`, `main.blood`). Updated `pi_host_build_argv` (`interop.blood`) to forward `--skill`, `--prompt-template`, `--theme` (when `!no_themes`), `--no-themes`, `--name`, `--models`, `--offline`, `--verbose`, and `--tui-mode`. Locally, `--theme <dark|light|nord>` applies the built-in theme and custom `--theme <file>` emits a clear stderr notice instead of silently doing nothing.

- [ ] **Remaining audited Pi 1.11.0 gaps (documented honestly, not yet implemented natively)**
  - ~~**Native `-ne` + explicit `-e` semantics**~~ *(Implemented in Step 5e: `interop.blood` forwards `--no-extensions` alongside explicit `-e` paths; `main.blood` & `tui.blood` route explicit `-e` to Pi host even when `-ne` is passed; bare `-ne` without `-e` stays local.)*
  - ~~**Common OpenAI-compatible provider auto-detection**~~ *(Implemented in Step 5f: `provider.blood` natively detects and streams `xai`, `openrouter`, `deepseek`, `groq`, `mistral`, `together`, `fireworks`, and `cerebras` via env vars or `auth.json`, preserving `codex` as bare subscription default; AWS Bedrock, Azure OpenAI, and Cloudflare were added 2026-12-30, see the Progress Log.)*
  - ~~**Native custom JSON `--theme <file>` rendering**~~ *(Implemented in Step 5f: `ansi.blood`, `types.blood`, `main.blood`, `tui.blood` parse `#RRGGBB`, 256-color, and raw ANSI colors plus Pi `colors` + `vars` objects with clear errors on missing/invalid files.)*
  - **Host-inherited env vars**: `PI_PACKAGE_DIR` and `PI_SELF_UPDATE_COMMAND` are inherited by `pi_host_passthrough` when delegating to official Pi rather than consumed natively.

- [/] **Step 6 — Final live Mac usability checks (user-run or signed-in host)** *(deps: Step 5b)*
  - **Status**: Unverified in sandbox / awaiting signed-in Mac host where live account access is required.
  - **Checklist**:
    - [x] Enable Blood Pi default: `blood-pi --no-session --print "/settings default codex"` — **live Mac verified** (command reported official Pi settings unchanged).
    - [x] Bare no-extra-flags launch from a temp directory with conflicting `xai` settings — **live Mac verified**: returned `DEFAULT_OK` through the signed-in OpenAI subscription (`rc=0`).
    - [x] Earlier independent Mac live Codex effort turns: low-effort print turn returned `42` and medium-effort interactive turn returned `57` (`rc=0`). *(Note: verifies explicit effort routing only; does **not** claim the exact `--model <id>:<thinking>` suffix route was tested live.)*
    - [x] Live `--model gpt-6.2-sol:low` suffix route — **live Mac verified**: returned `SUFFIX_OK` (`rc=0`).
    - [x] Live `/approval` + Ctrl-C cancel + `/quit` in interactive TUI exits cleanly with restored terminal. *(Verified in isolated temp-dir PTY against `./blood-pi --no-session --provider codex` with `codex-cli 0.180.0`: `ALT_SCREEN_ON: True`, `APPROVAL_SENT_OK: True` (`Set approval policy to ApprovalPolicy.DenyMutating.`), `SAW_CANCEL: True`, `ALT_SCREEN_OFF: True`, `EXIT_CODE: 0`. Note: the prompt-wait predicate `SAW_WORK_OR_ERROR: True` matched `"tcp"` inside the echoed prompt rather than a separate streaming token, so mid-stream token arrival was not independently asserted by that run; durable regression `early_quit_during_codex_cancel` in `tests/codex_pty_acceptance.py` also passed with `exited_cleanly=true`, `alt_screen_off=true`, `elapsed_s=0.044`, `interrupts=1`, `rc=0`.)*
    - [ ] *(Only when explicitly requested by Jon)* Live authenticated `/share` via `gh gist create`.

---

## Source-Verified Gaps (Supervisor, 2026-12-30)

Compared against the official `earendil-works/pi` v1.11.0 source at commit `968e93846beaa5c881d32ed95dd8b7be072e323f`, particularly `packages/coding-agent/src/core/slash-commands.ts` and `packages/coding-agent/src/modes/interactive/interactive-mode.ts`:

- [x] **`/thinking` semantics**: official Pi opens a thinking-level selector and accepts a level/search term. Blood Pi now supports provider-specific level sets (`codex`: `low|medium|high|xhigh`; `anthropic`: `off|minimal|low|medium|high|max`; `openai`: `off|minimal|low|medium|high|xhigh`; others: `off|minimal|low|medium|high`), per-model-ID level overrides (`tui.blood`), direct `/thinking <level>`, partial-match `/thinking <query>` opening the filtered selector, live type-to-filter + Backspace + `↑`/`↓` + `Enter` + `Esc`, and wire-level reasoning-effort forwarding for non-Codex API providers (`provider.blood`: `anthropic_thinking_budget`, `gemini_thinking_budget`, `build_anthropic_payload`, `build_openai_payload`, `build_gemini_payload`; `tui.blood`: copies `worker_state.reasoning_effort`). Verified by `blood check` (`ok: check`), `blood test` (`42/42 passed`, including `non-Codex provider payloads forward reasoning_effort on the wire`), rebuilt `./blood-pi`, `tests/provider_reasoning_wire_test.py` (`PROVIDER_REASONING_WIRE_ALL_OK`), `tests/thinking_parity_acceptance.py` (`PASS: /thinking picker selects high for the next Codex turn`), and `tests/fork_tree_parity_acceptance.py` (`FORK_TREE_PTY_ALL_OK`). Display visibility remains `/show-thinking`. *(Note: non-Codex API wire forwarding is verified against local loopback HTTP stubs, not live paid API keys.)*
- [x] **`/fork` and `/tree` semantics**: Implemented the bare `/fork` user-message selector (creates a new session, preserves parent session file unchanged, places selected prompt text in the editor, and forwards `beforeTurnId` on Codex `thread/fork`; older Codex messages lacking a saved `codex_turn_id` fail explicitly instead of silently forking latest backend state) and the bare `/tree` (alias `/history`) navigable preorder session-tree selector (`↑`/`↓`, `Enter` moves `branch_head`, `Esc` cancels). Verified by:
  - `blood check` (`ok: check`), `blood test` (`39/39 passed`, including `fork_session_from_user_message` and `tree_preorder_entries`), and rebuilt `./blood-pi` (`0.2.0-blood`, `1.4M`).
  - `python3 tests/fork_tree_parity_acceptance.py` → `FORK_TREE_PTY_ALL_OK` (`fork_selector_and_before_turn_id`: `beforeTurnId=turn_1`, `parent_unchanged=true`, `alt_screen_off=true`, `rc=0`; `fork_older_missing_turn_id_error`: `explicit_error=true`, `no_thread_fork_sent=true`, `rc=0`; `tree_selector_navigate_and_switch`: `switched_head_to=2`, `alt_screen_off=true`, `rc=0`).
  - *Note*: Stub-verified for Codex `thread/fork` `beforeTurnId`; live authenticated interactive `/fork` selector test on the signed-in Mac backend remains optional/unrun.

## 5. Progress Log

- `2026-12-30` (Claude Code took over blood-pi): Fixed `--list-models` printing nothing when `settings.json` `enabledModels` matched no built-in model (official pi ignores that setting when listing). `main.blood`, regression added in `tests/rpc_and_features_acceptance.py`. Verified: `blood check` ok, `blood test` 42/42, rebuilt `./blood-pi`, all non-live acceptance suites and `tests/real_pi_host_check.py` pass, installed `~/.local/bin/blood-pi --list-models` from an empty dir prints 20 models. Not run: paid live Codex checks (no OpenAI usage).
- `2026-12-30`: Wired non-Codex reasoning effort forwarding (`provider.blood`, `tui.blood`, `blood_pi_tests.blood`, `tests/provider_reasoning_wire_test.py`). Verified `blood check` (`ok: check`), `blood test` (`42/42 passed`), rebuilt `./blood-pi`, and `python3 tests/provider_reasoning_wire_test.py` (`PROVIDER_REASONING_WIRE_ALL_OK`: Anthropic `high`→`budget_tokens=8192, max_tokens=12288` & `off`→omitted, `max_tokens=4096`; OpenAI `xhigh`→`reasoning_effort="xhigh"` & `off`→omitted; Gemini `medium`→`thinkingBudget=4096` & `off`→`0`). Ran isolated live PTY `/approval deny` + `Ctrl-C` cancel + `/quit` retest against `./blood-pi --no-session --provider codex` (`codex-cli 0.180.0`): `ALT_SCREEN_ON: True`, `APPROVAL_SENT_OK: True` (`DenyMutating`), `SAW_CANCEL: True`, `ALT_SCREEN_OFF: True`, `EXIT_CODE: 0` (noting `SAW_WORK_OR_ERROR` matched `"tcp"` in the echoed prompt).
- `2026-12-30`: Added per-model-ID thinking level overrides (`tui.blood`, `blood_pi_tests.blood`) and durable `early_quit_during_codex_cancel` PTY regression (`tests/codex_pty_acceptance.py`). Verified `blood check` (`ok: check`), `blood test` (`41/41 passed`), rebuilt `./blood-pi`, `ALL CODEX PTY ACCEPTANCE CHECKS PASSED` (`early_quit_during_codex_cancel` exited in `0.044s`, `alt_screen_off=true`, `rc=0`), and `tests/thinking_parity_acceptance.py` (`PASS`).
- `2026-12-30`: Completed `/fork` user-message selector and `/tree` navigable session-tree selector (`tui.blood`, `types.blood`, `codex_client.blood`, `blood_pi_tests.blood`, `tests/fork_tree_parity_acceptance.py`). Verified `blood check` (`ok: check`), `blood test` (`39/39 passed`), rebuilt `./blood-pi`, and `FORK_TREE_PTY_ALL_OK`.
- `2026-12-30`: Initial `COMPLETION_PLAN.md` created from `PI_1_11_PARITY_MATRIX.md`, `PI_1_11_UPSTREAM_HELP.txt`, live Mac parent/fork proof, `codex-cli 0.180.0` probes, and `blood-pi.json` (`ALL_7_SUITES_PASSED`). Completed Steps 1–5 (`32/32` unit tests, `ALL_7_SUITES_PASSED`). Remaining: Step 6 (final live signed-in Mac usability checks).

### 2026-12-30 (Claude Code): native cloud providers
- Added `cloud.blood`: `azure-openai-responses` (alias `azure`), `cloudflare-workers-ai`, `cloudflare-ai-gateway`, `amazon-bedrock`, in print and interactive modes; added to the model list and `--help`.
- Verified: `blood check` ok; `blood test` 43 passed 0 failed; build ok; all `tests/*acceptance.py`, codex_turn_id_persistence, provider_reasoning_wire_test, real_pi_host_check and the new `tests/cloud_wire_test.py` pass. codex_pty_acceptance timed out once under load average ~400, then passed 3/3.
- UNVERIFIED: no live Azure, Cloudflare or AWS call was made (loopback stubs only). Live Codex checks not run.
- Limits vs official pi 1.11.0: Azure uses Chat Completions, not the Responses API. Bedrock is non-streaming Converse, max 8192 output tokens, no reasoning-effort mapping; auth is bearer token, env keys or the shared credentials file (no SSO, assume-role or `~/.aws/config`).
- `PI_PACKAGE_DIR` and `PI_SELF_UPDATE_COMMAND` stay inherited by the host pi passthrough only: blood-pi has no npm package directory or self-update to override.

## Parity backlog picked by Jon (2026-12-30), in build order
- [x] Compaction: model-written summary and automatic compaction (2026-12-30; tests/compaction_wire_test.py, all non-live suites pass; no live model call. Compact-and-retry on context overflow added 2026-12-31 (print, TUI, RPC; Esc also cancels a TUI retry wait); per-model context windows are estimates; Codex compacts its own thread)
- [x] Auto retry on rate limits and server errors (2026-12-30; tests/retry_wire_test.py; settings retry.enabled/maxRetries/baseDelayMs; classified by error text, no server retry-after; Ctrl-C is not read during the wait)
- [x] Image input (2026-12-30): @image files on the command line and @path typed in a prompt; png, jpg, gif, webp up to 5 MB; openai-compatible, anthropic, gemini, bedrock, codex. tests/image_wire_test.py; codex format checked against its schema only; no live model call. Not done: resizing, clipboard paste, read tool returning images, -e host
- [x] Keys and commands (2026-12-30; tests/keys_pty_test.py): Ctrl+P, Shift+Tab, Ctrl+T, Ctrl+G, /copy /hotkeys /changelog /bug /trust /logout. Limits: keys.json remaps only model, editor and thinking-toggle to Ctrl+letter; /bug writes a local file; /logout points to `blood-pi auth logout`; /trust uses its own file, not pi trust.json
- [x] Steering and follow-up (2026-12-30; tests/steer_pty_test.py, codex_pty steering with fake app server): Enter steers, Alt+Enter follows up, Esc cancels and restores queued text. Limits: one message per delivery; commands typed mid-reply stay in the editor; no queue editing (Alt+Up); not tried with a real model.
- [x] Official pi session files (2026-12-30; tests/pi_session_interop_test.py uses official pi 1.11.0 SessionManager both ways): new sessions use pi format and folder; saving only appends; old blood-pi files still load. Limits: context_edit entries ignored; pi labels and system entries kept but not used; sessions folder ignores PI_CODING_AGENT_DIR.
- [x] Full RPC command set (2026-12-30; tests/rpc_full_test.py): pi 1.11.0 commands, response ids, run events, steer/follow-up/abort while streaming. Limits: codex and -e runs are not streamed or abortable; bash commands cannot be aborted; no extension UI records; event shapes not compared against a live official client.
- [x] MCP tools for API-key models (2026-12-30; tests/mcp_tools_test.py): stdio and streamable HTTP servers from mcp.json, tools named mcp__server__tool, approval required. Limits: one server process per request (server state is not kept); discovery happens before the first prompt, up to 10s per server; no OAuth, resources, exposure settings or /mcp screen.
- [x] Subscription logins (2026-12-30; tests/login_pty_test.py with a fake pi): /login <provider> and /logout run official pi on the terminal; xai and openai OAuth tokens are used directly; codex uses its own CLI. Limits: Claude plan sign-in not used (Anthropic limits it to approved clients); Copilot, Kimi, Meta, Google AI Ultra not wired; no real sign-in was tried.
- [x] Built-in config screen (2026-12-30; tests/config_pty_test.py): `blood-pi config` toggles skills and prompt templates, global or project, saved as pi records them (+path / -path). Limits: extensions and package resources are not listed (use official `pi config`).
- [x] Native install, update, config and auth commands (2026-12-30; tests/packages_test.py): npm, git and local packages in pi's layout, with their skills and prompts loaded; auth api-key login, logout, check, print-api-key. Used only when official pi is absent (else pi handles them). Limits: no package extensions or themes without pi; no blood-pi self-update; hidden-key `auth login` was not run by a test.
- [x] Code mode (2026-12-30; tests/codemode_test.py): `codemode` tool, off unless --tools +codemode or defaultTools; scripts run in Deno with no permissions and reach the machine only through tools; approval per script. Limits: needs Deno; no store/load, searchTools, models or images; tool calls run one at a time; MCP results come back as text.
- [x] Native extensions without official pi (2026-12-30; tests/extensions_test.py, using pi's hello and permission-gate examples): tools, slash commands and tool_call gates from `-e`, ~/.pi/agent/extensions, trusted .pi/extensions and packages, run in Deno with full access as in pi. Limits: needs Deno; other events, custom UI, providers, shortcuts and flags are not supported (a warning names them); no state kept between calls; few pi/typebox imports; not used with the default codex provider.
- Not picked: more providers, custom models (models.json, virtual models, llama.cpp), Azure Responses API, remaining settings/theme folders, offline behavior, Bedrock.
- Not offered in the picker, undecided: /tree branch summaries, SDK, Windows support.

## Live testing 2026-12-30
- Real models used: OpenRouter free models (chat, tool loop, sessions, pi interop, JSON and RPC modes, MCP with `claude mcp serve`, codemode, files, pipes, AGENTS.md). Cerebras needs payment, Z.ai has no balance, Codex is at its usage limit, xAI sign-in is invalid.
- Fixed: every new run shared session `session-001`; API errors exited 0 or showed nothing; no `zai`; unknown providers answered with canned text; base URLs ending /v4 broke; PI_CODING_AGENT_DIR ignored for sessions; `--mode json` was not pi's event stream; tool arguments missing from events; 5xx not retried.
- Open: 36 of pi's 70 example extensions do not load natively (custom UI and built-in tool helpers), and a failed one turns all tools off.
