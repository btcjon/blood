# blood-codex Completion Plan (Codex `0.180.0` Functional Parity)

Durable step-by-step plan grounded in the installed official `/opt/homebrew/bin/codex` (`codex-cli 0.180.0`), `README.md` parity matrix, and verified test/host evidence as of **2026-12-30**.

## Support Classification Legend

- **Direct (`live` / `local`)**: Implemented inside `blood-codex` over documented official interfaces (`codex app-server --listen stdio://`, `codex exec --json`, POSIX git/filesystem).
- **Handoff (`handoff`)**: Cleanly restores terminal state, preserves `cwd` and active `thread_id`, inherits the PTY, and executes `codex resume <thread_id> -C <cwd>` interactively (no experimental flags auto-enabled). The user invokes the specific slash command inside the resumed official TUI.
- **Gate (`gated`)**: Genuine OS/platform restriction or upstream `DO NOT USE` safety block.
- **Unverified (`unverified`)**: Code path exists or is planned, but not yet verified against a real stub/live test matching official `0.180.0` behavior.

---

## Verified Completed Baseline

All checks verified on `./blood-codex` (rebuilt via `BLOOD_TOOLCHAIN=local "$BLOOD" build -o ./blood-codex`):

- **Build & unit tests**: `blood check` (`ok: check`), `blood test` (**21/21 passed**).
- **Acceptance suite**: `python3 scripts/acceptance_test.py` (**16/16 passed** — covers `exec_stream`, `exec_resume` without `--sandbox`/`-C`, `exec_error`, `app_server_stream`, `resume`, `approval`, `denial`, `cancel`, `error`, `missing_binary`, `permissions_empty`, `mcp_decline`, `unknown_method_not_found`, and `never` declining unexpected cmd/perms + `read-only` config).
- **Interactive PTY suite**: `python3 scripts/tui_pty_test.py` (**52/52 passed** — covers launch/handshake, streaming, thread reuse, `Esc` interrupt, approval/denial/execpolicy/network amendments, permissions, user-input, steer, `/fork`, `/compact`, `/archive`, `/unarchive`, `/` popup menu, `/login`/`/logout`, `/plan` `collaborationMode`, `/model` picker filtering `hidden: true`, `/reasoning xhigh`, `/config`, `/skills`, `/plugins`, `/hooks`, `/apps`, `/experimental`, `/mcp`, `/rollout`, `/ps`, `/stop`, `/memories`, `/rc`, `/pwd`, `/warnings`, `/export` overwrite confirm, `/title`, `/statusline`, `/theme`, `/mention` bounded contents, `/btw`/`/side`, real `/worktree`, split UTF-8 decode, `/presets`, `/keymap`, `/vim`, `/subagents`, `/import` preview/toggle/cancel/confirm, `/app`/`/agents`/`/daemon`, `/raw`, `/tui`, `/test-approval`, `/persistent`, `/feedback save`, blocked debug hooks, `Ctrl+C`, and 8 handoffs).
- **Policy / resize / sync / cancel PTY suite**: `python3 scripts/policy_pty_test.py` (**12/12 passed** — covers `80×24` narrow header with long `cwd`, `110×32`→`80×24` resize, `/permissions read-only`, `/config set approval_policy|sandbox_mode`, `/approve` ON→OFF under `never`, existing-thread next-turn `turn/start` `sandboxPolicy`/`approvalPolicy`, `/new` + `/resume` sync, explicit `--auto-approve` vs `never`, and `Esc` modal decline).
- **Host / live `codex 0.180.0` proofs**:
  - `~/.local/bin/blood-codex` symlink from `/tmp` with stale/unset `PWD`: `/pwd` returned `/private/tmp` (POSIX `getcwd()`).
  - Live turn `LIVE_TMP_OK` & resume `LIVE_RESUME_OK` on thread `01a2c738-2206-7411-b881-5cbfc88a4f54`.
  - Live `/daybreak` handoff on `01a2c75c-59ef-70a2-bf84-3d7c677a228c` (`ALT_SCREEN_RESTORED: True`, `CURSOR_RESTORED: True`, `ARG_ERROR_PRESENT: False`, `RETURN_CODE: 0`).
  - Live read-only slash-command sweep (19/21 live data, `/import cwd` zero-write `No external agent config items detected.`, `/worktree` add/switch in temp git repo).
- **Explicit platform / safety gates (no action beyond preserving blocks)**:
  - `/setup-default-sandbox` (`gated`): Windows-only (`windowsSandbox/setupStart`); macOS/Linux sandboxing is owned by Codex.
  - `/debug-m-drop`, `/debug-m-update` (`gated`): Internal Codex `DO NOT USE` hooks; blocked and pointed to `/memories`.
  - Retroactive mid-turn policy mutation (`unsupported`): Codex `0.180.0` `turn/start` applies `sandboxPolicy`/`approvalPolicy` at turn start; changes via `/permissions` or `/config set` take effect on the **next** turn and on new/resumed threads.

---

## Prioritized Checklist of Remaining Work

### P0 — Core Parity & Spec Accuracy

- [x] **Step 1 — Reconcile `--approval-policy untrusted` & `/approve` docs** (`direct` + docs)
  - Gap: `main.blood` CLI help text only advertises `on-request | never` (omits `untrusted`, which official `AskForApproval` and `/config set approval_policy` already support). `README.md` `/approve` row still says `Toggles auto-approve (on-request vs never)` instead of keeping `auto_approve` separate from `approval_policy`.
  - Evidence (2026-12-30): Added `untrusted` to `main.blood` help text and fast-fail validation; updated `README.md` `/approve` row; rebuilt `./blood-codex` (`ok: built main -> ./blood-codex`); verified `--approval-policy bogus` exits `1` with clear message, `--help` lists `on-request | never | untrusted`, and `--mode app-server --approval-policy untrusted` sends `approvalPolicy: 'untrusted'` on `thread/start`.

- [x] **Step 2 — Real clipboard copy for `/copy`** (`direct`)
  - Gap: `/copy` currently only prints the last assistant response into the transcript instead of copying it to the system clipboard (on macOS, `pbcopy`).
  - Evidence (2026-12-30): Added `write_child_text` (raw UTF-8 without trailing `\n`) to `stdio_proc.blood` and `WorkerCmd.CopyToClipboard { text }` to `tui_app.blood` (spawning `pbcopy` via `try`/`catch` with fallback notice if clipboard is unavailable); rebuilt `./blood-codex`; verified via a `pbcopy` shim in `PATH` that `/copy` piped exact UTF-8 bytes (`18 bytes`, no trailing newline: `'COPY_ME_UTF8_café'`) and printed `Copied last assistant message`. `blood check` (`ok: check`) and `blood test` (`21/21 passed`) remained green.

- [x] **Step 3 — Complete `exec_client` & CLI flag parity check (`--full-auto`, `--no-alt-screen` already wired)** (`direct`)
  - Gap: Audit `main.blood` CLI flags against the high-value interactive/headless flags of `codex 0.180.0` (`-m`/`--model`, `-s`/`--sandbox`, `--approval-policy`, `-C`/`--cwd`, `--resume-id`, `--no-alt-screen`, `--full-auto` convenience if helpful, `--last` resume convenience via `thread/list` most-recent ID).
  - Evidence (2026-12-30): Added `extract_first_thread_id` in `app_server.blood`, `--resume-last` flag in `main.blood` (`CliArgs` + headless `run_app_server_mode`), and `resume_last` support in `tui_app.blood` (`thread/list` -> `thread/resume` of `result.data[0].id`, falling back to `thread/start` when empty). Verified by unit test (`extract_first_thread_id`), headless `--resume-last` probe (populated and empty `thread/list`), and TUI `--resume-last` probe. Omitted official subcommands (`completion`, `update`, `doctor`, `sandbox`, `debug`, `queue`, `migrate-rollouts`, `migrate-nfs-db`, `exec-server`, `features`, top-level `mcp`/`plugin`) remain delegated to official `codex` directly.

### P1 — Interactive Session & Workflow Polish

- [x] **Step 4 — Verify `/model` picker reasoning-effort default sync & `turn/start` effort parity** (`direct`)
  - Evidence (2026-12-30): Verified via PTY stub probe that `/model gpt-5.4-mini` updates `state.model`, `/reasoning bogus` is rejected with valid list (`low | medium | high | xhigh`), `/reasoning high` persists, and the subsequent `turn/start` carries `model: "gpt-5.4-mini"` and `effort: "high"`. Also covered by `tui_pty_test.py` #27 (interactive `/model` picker filtering `hidden: true`) and #50 (`/reasoning xhigh`).

- [x] **Step 5 — Verify `/usage`, `/diff`, `/copy`, `/init`, and `/cd` edge cases** (`direct`)
  - Evidence (2026-12-30): Added `UiMsg.CwdChanged` and `std.sys.Fs.exists(resolved)` validation in `tui_app.blood` `WorkerCmd.SetCwd`. Verified via PTY probes: `/cd <nonexistent>` emits `Directory does not exist` without corrupting `state.cwd`; `/cd <valid>` updates `cwd` and refreshes `AGENTS.md`/`CODEX.md` detection; `/diff` in a non-git directory handles stderr cleanly without crashing; `/copy` pipes exact raw UTF-8 bytes (`18 bytes`, `'COPY_ME_UTF8_café'`, no trailing newline) via `pbcopy` shim in `PATH` and falls back cleanly when `pbcopy` is missing.

### P2 — Unverified Real-Account / Live Gaps & Handoff Verification

- [x] **Step 6 — Verify real `/import` write path stays zero-write without confirm & note live macOS state** (`unverified` live write; `direct` verified by stub)
  - External gate: Do not import into the user's live Codex account during automated tests. Existing live `/import cwd` probe found no external agent config items on this Mac (`No external agent config items detected.`).
  - Evidence (2026-12-30): Documented in `README.md` and `COMPLETION_PLAN.md` that `/import` write flow is verified against `protocol-fixtures/codex-0.180.0/*.json` and `tui_pty_test.py` #41–42 (zero writes on toggle/back-out/cancel), while live account mutation stays intentionally gated to protect the user's account.

- [x] **Step 7 — Verify remaining handoff UX clarity (`/dot` experimental note, `/feedback` no-upload guarantee)** (`handoff`)
  - External/platform note: `tui_dots` is `under development` (`false` by default in `0.180.0`); `blood-codex` does NOT auto-enable it. `/feedback` NEVER auto-uploads logs.
  - Evidence (2026-12-30): Verified by `tui_pty_test.py` #48 (`/feedback save` writes local bundle without exiting or uploading) and #52 (all handoffs restore alt-screen/cursor, inherit TTY, pass exact `resume <thread_id> -C <cwd>` with zero experimental/upload flags).

### P3 — Final Integrated Acceptance & Usability Pass

- [x] **Step 8 — Grouped regression pass & final `README.md` sync** (`direct` + `handoff`)
  - Evidence (2026-12-30): Single grouped pass after all edits:
    - `BLOOD_TOOLCHAIN=local "$BLOOD" check` -> `ok: check`
    - `BLOOD_TOOLCHAIN=local "$BLOOD" test` -> **22/22 passed** (`failed=0 skipped=0 refused=0`)
    - `BLOOD_TOOLCHAIN=local "$BLOOD" build -o ./blood-codex` -> `ok: built main -> ./blood-codex`
    - `python3 scripts/acceptance_test.py` -> **16/16 passed**
    - `python3 scripts/tui_pty_test.py` -> **52/52 passed**
    - `python3 scripts/policy_pty_test.py` -> **12/12 passed**
  - Verified `/Users/jonbennett/Projects/blood-codex/blood-codex --help` from `/tmp`. Independent Mac check (recorded 2026-12-30): `~/.local/bin/blood-codex` remains a symlink to `/Users/jonbennett/Projects/blood-codex/blood-codex`. `README.md` synced with `--resume-last`, `/copy` (`pbcopy`), `/cd` validation, and `22/22` unit test count.

---

## Phase 2 — Reconciled In-App Parity Expansion (Post-Baseline)

Following reconciliation against installed official Codex `0.180.0` (`codex --help`, `codex exec --help`, and `codex app-server generate-json-schema --experimental`), the following high-impact workflows have documented official `app-server` RPCs that `blood-codex` can call **directly in-app** rather than relying on handoffs or partial local substitutes. Handoffs are NOT counted as equivalent in-app functionality.

- [x] **Step 9 — `thread/settings/update` in-app sync** (`direct`)
  - Evidence (2026-12-30): Added `encode_thread_settings_update` in `app_server.blood` and wired into `run_worker` for `/model`, `/reasoning`, `/plan`, `/cd`, `/permissions` (sandbox & auto-approve), and `/config set approval_policy|sandbox_mode` when an active `thread_id` exists. Kept `approval_policy = "never"` distinct from explicit auto-approve. Verified by unit test (`tests.blood`) and Phase 2 PTY wire probe (`5/5` `thread/settings/update` payloads verified: `model`, `effort`, `collaborationMode=plan`, `cwd`, `approvalPolicy`).

- [x] **Step 10 — Official `thread/search` & `fuzzyFileSearch`** (`direct`)
  - Evidence (2026-12-30): Added `/search <query>` (`thread/search`, `limit: 20`) and `/mention find <query>` (`fuzzyFileSearch`, `roots: [cwd]`) with encoders/extractors in `app_server.blood` and handlers in `tui_app.blood`. Verified by unit test and Phase 2 PTY wire probe (`{"searchTerm":"auth","limit":20}` and `{"query":"main","roots":[alt_dir]}`).

- [x] **Step 11 — Official `thread/shellCommand` & `thread/queue/*`** (`direct`)
  - Evidence (2026-12-30): Added `/shell <cmd>` (`thread/shellCommand`) and `/queue [list|add <text>|delete <id>]` (`thread/queue/list|add|delete`) with encoders/extractors in `app_server.blood` and handlers in `tui_app.blood`. Verified by unit test and Phase 2 PTY wire probe.

- [x] **Step 12 — Official `feedback/save` & voice settings in-app** (`direct` + `partial`)
  - Evidence (2026-12-30): Upgraded `/feedback save <path.zip>` to call official `feedback/save` (`includeLogs: false` default, zero upload; non-`.zip` paths keep local Markdown export fallback). Added `/voice status` (`account/voiceSettings/read`) and `/voice list` (`thread/realtime/listVoices`). Live mic/speaker audio stays documented as a terminal/platform limit requiring official TUI/Desktop handoff. Verified by unit test and Phase 2 PTY wire probe.

- [x] **Step 13 — Reconcile `README.md` parity matrix** (`docs`)
  - Evidence (2026-12-30): Updated `README.md` to explicitly classify rows as **Direct in-app**, **Partial (settings in-app, live audio handoff)**, **Handoff-only (no public app-server RPC)**, or **Platform/safety gate**; documented `/search`, `/shell`, `/queue`, `/mention find`, `/voice status|list`, `/feedback save <path.zip>`, and `thread/settings/update` sync; updated unit test count to `25/25`.

- [x] **Step 14 — Final grouped regression pass** (`direct` + `handoff`)
  - Evidence (2026-12-30):
    - Responsive auto-scroll fix in `tui_app.blood` (`count_entry_lines` now wraps using `state.term_cols` with bottom margin `8u64`, keeping both `/help` in `120x40` and wrapped policy notices in `80x24` visible).
    - `BLOOD_TOOLCHAIN=local "$BLOOD" check` -> `ok: check`
    - `BLOOD_TOOLCHAIN=local "$BLOOD" test` -> **25/25 passed** (`failed=0 skipped=0 refused=0`)
    - `BLOOD_TOOLCHAIN=local "$BLOOD" build -o ./blood-codex` -> `ok: built main -> ./blood-codex`
    - Phase 2 wire probe (temp dirs + stub `codex`) -> **10/10 passed**
    - `python3 scripts/acceptance_test.py` -> **16/16 passed**
    - `python3 scripts/tui_pty_test.py` -> **52/52 passed**
    - `python3 scripts/policy_pty_test.py` -> **12/12 passed** (added `s.wait_screen("Send a prompt...")` between `TRIGGER_CMD` and `TRIGGER_PERM`).

---

## Source-Verified Gaps (Supervisor, 2026-12-30)

Compared the official [Codex 0.180.0 slash-command source](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/tui/src/slash_command.rs) with the Blood handlers. These are open functional parity gaps, not completed work:

- [x] **Implement `/init` guide workflow**: the official command submits a repository-guide prompt. Blood now sends a similar request to the active backend, including an instruction not to modify an existing `AGENTS.md`. `blood check`, the installed build, and `scripts/init_parity_test.py` passed against a stub in a temporary workspace. Real authenticated turns created a nonempty guide in one disposable sample project and left an existing guide unchanged in another.
- [x] **Reconcile `/approve`**: done in-app (see Phase 4). The earlier handoff could not work: a new `codex resume` process does not hold this session's denials.
- [x] **Implement `/diff` content**: the official command shows a git diff including untracked files. Blood now shows staged, unstaged, and untracked changes with bounded output and a clear non-repository message. Supervisor verification: `blood check`, rebuilt installed binary, and `scripts/diff_parity_test.py` passed against a temporary repository, including staged/unstaged changes, an untracked filename containing spaces, scrolling to earlier changes, and a non-repository.
- [x] **Reconcile `/tui` behavior**: the official source describes selecting a mode for the next launch. Updated in Step 15 so `/tui`, `/tui toggle`, `/tui inline`, and `/tui alt` only set `state.tui_mode` for the next launch without mutating `state.raw_mode` on the running session; verified by `scripts/tui_pty_test.py` #45 (`[PASS] 45. /tui sets next-launch mode without switching running session`).

## Genuine External / Platform Gates

| Item | Reason | Current Behavior |
|---|---|---|
| `/daybreak` | Official TUI interactive mode (`cli_daybreak`, no app-server RPC) | Session-preserving handoff (`codex resume <id> -C <cwd>`) — **handoff-only**, not equivalent in-app |
| `/ide` | Official IDE extension bridge/IPC (no app-server RPC) | Session-preserving handoff; `/mention` + `/mention find` cover local workspace file refs |
| `/voice` live audio | Real-time mic capture & speaker playback WebRTC/audio I/O | `/voice status` & `/voice list` in-app; live audio requires official TUI/Desktop handoff |
| `/pets` (`/pet`) | Official TUI animated companion sprite UI (no app-server RPC) | Session-preserving handoff — **handoff-only**, not equivalent in-app |
| `/setup-default-sandbox` | Windows-only (`windowsSandbox/setupStart`) | Blocked with clear message; macOS/Linux sandboxing owned by Codex |
| `/debug-m-drop`, `/debug-m-update` | Internal `DO NOT USE` debug hooks | Blocked with safety message pointing to `/memories` |
| `/dot` (`tui_dots` flag) | Experimental (`under development`, `false` by default in `0.180.0`) | Resumes official CLI without enabling experimental flags |
| `/feedback` upload | Must avoid unsolicited uploads | Local `/feedback save <path.zip>` (`feedback/save`, no upload) or interactive resume without upload flag |
| Live `/import` write / live `/logout` | Must preserve user's live Codex account & config | Tested against stub + `0.180.0` JSON schemas; live check is read-only |
| Mid-turn policy change | Official `0.180.0` `turn/settings/update` omits `sandboxPolicy`/`approvalPolicy` | Uses `thread/settings/update` for subsequent turns; retroactive mid-turn change unsupported |

---

## Phase 3 — `/tui` Next-Launch, `/approve` Gate & Live Terminal Size Sync

- [x] **Step 15 — `/tui` next-launch-only behavior** (`direct`, local)
  - Evidence (2026-12-30): Updated `tui_app.blood` (`slash_registry` + `/tui`, `/tui toggle`, `/tui inline`, `/tui alt`) to set `state.tui_mode` for the **next launch only** without mutating `state.raw_mode` on the running session; notices now state `(running session unchanged; ...)` and point to `/raw` for live unboxed rendering. Updated `scripts/tui_pty_test.py` #45 and verified `[PASS] 45. /tui sets next-launch mode without switching running session`.

- [x] **Step 16 — `/approve` vs `/auto-approve` schema verification** (`handoff-only`, gate verified)
  - Evidence (2026-12-30): Verified against installed Codex `0.180.0` (`codex app-server generate-json-schema --experimental`):
    - `thread/approveGuardianDeniedAction` (`v2/ThreadApproveGuardianDeniedActionParams.json`) requires `["event", "threadId"]`, where `event` is documented only as **"Serialized `codex_protocol::protocol::GuardianAssessmentEvent`."** (no published JSON schema).
    - `item/guardianApprovalReview/completed` (`v2/ItemGuardianApprovalReviewCompletedNotification.json`) emits an `[UNSTABLE]` temporary v2 shape (`action`, `completedAtMs`, `decisionSource`, `review`, `reviewId`, `startedAtMs`, `targetItemId`, `threadId`, `turnId`) — not a serialized `GuardianAssessmentEvent`.
  - Decision: `/approve` remains an **honest session-preserving handoff** (`request_official_handoff(..., "approve", ...)`) strictly separate from `/auto-approve` (`state.auto_approve`). It is **not** marked as equivalent in-app functionality.

- [x] **Step 17 — Sync `state.term_cols`/`state.term_rows` from live `v.width()`/`v.height()` & verify both PTY suites together** (`direct`)
  - Evidence (2026-12-30): Updated `draw_ui` in `tui_app.blood` to sync `state.term_cols` and `state.term_rows` from `v.width()` and `v.height()` whenever non-zero and call `update_auto_scroll(mut state)` immediately on change (plus `term_rows` default `24u16`). Verified on the exact same rebuilt `./blood-codex` binary:
    - `BLOOD_TOOLCHAIN=local "$BLOOD" check` -> `ok: check`
    - `BLOOD_TOOLCHAIN=local "$BLOOD" test` -> **25/25 passed** (`failed=0 skipped=0 refused=0`)
    - `BLOOD_TOOLCHAIN=local "$BLOOD" build -o ./blood-codex` -> `ok: built main -> ./blood-codex`
    - `python3 scripts/policy_pty_test.py` -> **12/12 passed**
    - `python3 scripts/tui_pty_test.py` -> **52/52 passed** (including #30 `/help` and updated #45 next-launch `/tui`)

- [x] **Step 18 — Fix `work_rx.try_recv()` drop race in `run_worker` (`deferred_cmds`)** (`direct`)
  - Root cause: Inside `run_worker`'s streaming loop (`while !turn_done`), `work_rx.try_recv()` only handled `InterruptTurn`, `SteerTurn`, and `Shutdown`, silently dropping other `WorkerCmd` messages (such as `WorkerCmd.SendPrompt` arriving right after `Esc` interrupt before `turn/cancelled` cleared `turn_done`) via `_ => {}`. This caused the intermittent `scripts/tui_pty_test.py` test 5 timeout (`Timed out waiting for APPROVAL REQUIRED`).
  - Fix: Queued unhandled `WorkerCmd` items into a FIFO `deferred_cmds: Vec<WorkerCmd>` and drained them before `work_rx.recv()` in the main worker loop. No test assertions were weakened.
  - Evidence (2026-12-30):
    - `BLOOD_TOOLCHAIN=local "$BLOOD" check main.blood` -> `ok: check`
    - `BLOOD_TOOLCHAIN=local "$BLOOD" test tests.blood` -> **25/25 passed** (`ok listed=0 picked=25 executed=25 passed=25 failed=0 skipped=0 refused=0`)
    - `BLOOD_TOOLCHAIN=local "$BLOOD" build -o ./blood-codex` -> `ok: built main -> ./blood-codex` (`EXIT=0`)
    - `python3 scripts/tui_pty_test.py` (run 1, `/tmp/tui_fix_1.log`) -> `TUI1_EXIT=0`, `ALL 52 INTERACTIVE PTY CHECKS PASSED`
    - `python3 scripts/tui_pty_test.py` (run 2, `/tmp/tui_fix_2.log`) -> `TUI2_EXIT=0`, `ALL 52 INTERACTIVE PTY CHECKS PASSED`
    - `python3 scripts/tui_pty_test.py` (run 3, `/tmp/tui_fix_3.log`) -> `TUI3_EXIT=0`, `ALL 52 INTERACTIVE PTY CHECKS PASSED`
    - `python3 scripts/policy_pty_test.py` (`/tmp/policy_fix.log`) -> `POLICY_EXIT=0`, `ALL 12 POLICY / RESIZE / SYNC / CANCEL REGRESSION CHECKS PASSED`

---

## Phase 4 — Real-codex testing (2026-12-30, supersedes earlier `/approve` notes)

Method: real `codex-cli 0.180.0` against a fake Responses server on localhost with a temporary `HOME`/`CODEX_HOME`; no OpenAI usage. Regression: `scripts/real_codex_test.py`, plus unit tests in `tests.blood`.

Fixed:
- PTY timeout on `APPROVAL REQUIRED`: the suites read the real `~/.codex/config.toml` (`approval_policy = "never"`). They now use an empty `CODEX_HOME`.
- Exec: piped stdin was dropped; a warning item made a good run exit 1; `--resume-last`, `--reasoning-effort`, `--approval-policy` were ignored; no `--skip-git-repo-check`.
- Errors: spawn failures, bad `-C`, bad `--mode`/`--sandbox`, and a missing TTY failed silently or were accepted.
- Headless app-server: exited 0 after 10s of model silence; token usage always 0; failure message lost.
- TUI: turns Codex started itself (goal, queue, review, compact, shell) were never read; approvals in side threads were ignored; "accept for session" switched on blanket auto-approval; `userMessage`/`agentMessage` shown as actions; plan output hidden; `/plugins install` sent a request real Codex rejects; `/experimental enable` reported success when nothing changed.
- Config: keys inside TOML tables and trailing comments were misread; a default model (`gpt-5.4-codex`) was forced when none was set.
- `/approve`: now in-app via `thread/approveGuardianDeniedAction`, verified against real Codex.

Still open:
- No real OpenAI model turn since these changes.
- No positional `[PROMPT]`; `-p` means prompt, not profile.
- `/goal` with Esc between very short turns was not interruptible in the fake-model run; `/goal clear` stops it.
- Several list commands still print raw JSON.
- Not exercised against real Codex: `/login`, `/logout`, a successful `/usage` or `/voice status` (need an account), `/import` write, `/mcp login` success, user-input and permissions prompts, network-policy amendments.
