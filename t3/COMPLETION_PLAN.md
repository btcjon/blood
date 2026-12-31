# Blood T3 Mac Parity Completion Plan

**Target:** Unofficial Blood (`0.0.26`) rewrite of [`pingdotgg/t3code`](https://github.com/pingdotgg/t3code) (matrix target stable `v0.1.18`, nightly `v0.1.19-nightly.20261230.7019`).  
**Installed UI Reference & Version Drift:** `/Applications/T3 Code (Alpha).app` **`v0.1.17`** (matching public source tag `v0.1.17`, commit `7d83e0cad934e53da313b1e4e410695d9706669d` at `t3-original-source`). Note the **one-minor-tag drift** (`v0.1.17` installed reference vs. `v0.1.18` parity matrix target); UI/UX structure aligns to the observed `v0.1.17` window (`Sidebar.tsx`, `chat/ChatCanvas.tsx`, `chat/ChatComposer.tsx`, `ThreadTerminalDrawer.tsx`).  
**Constraints:** Preserve user data (`state.json`, `t3.json`, `t3.mcp.json`, sidecars); never fake unsupported toolkit APIs; never read/reproduce user conversation text from the reference window; keep backend/CLI/unit status strictly separate from independent host GUI verification.

> **Status Summary:** Autonomous Steps 1–7 are complete and verified in the rebuilt, ad-hoc signed `dist/Blood T3.app`. Full Mac parity is **not complete** — all pending independent host GUI acceptance gates (Host Gates A–F) remain explicitly unchecked below until verified in the live window.

## Current Verified Evidence (Baseline)

- **Host GUI verified independently (prior bundles)**:
  - Finder-safe Application Support state path, existing attached workspace, all 8 registered providers (including Pi), `+ Thread`, `Claude → Codex` provider switch, `Edit` permission persistence.
  - Persistent PTY: `Start PTY`, `echo T3_OUTPUT_VERIFY`, `100x30` resize, `Stop PTY`.
  - Git worktree: `New Worktree` create & attach.
  - MCP: stdio (`echo`, `workspace_info`) **and** Streamable HTTP fixture listing/calling.
  - Document Preview: temp text file `Preview`.
  - Composer & Navigation: `⌘K` Thread Palette (open, search, jump), attach temp file with spaces → `Stash` → restore → send via authenticated Codex CLI returning exact file code.
  - Thread lifecycle (Step 5, isolated app copy): created a thread, renamed it `Lifecycle check`, archived it, enabled archived view, restored it, and relaunched; title and restored state persisted.
  - Settings MCP & Preview/Cite (Steps 6–7, isolated app copy): `Settings` added and removed a stdio MCP fixture and persisted `t3.mcp.json` correctly; `Preview` showed a temp file; `Cite` added its first line to the draft **without sending**.
- **CLI / Unit verified (not yet host GUI verified)**:
  - `blood-t3-pick --check`, `blood-t3-voice --check`, `blood-t3-docpreview --pdf-text`, `.rtf`/`.md`/CoreGraphics `.pdf` CLI smoke, `verify_pty.sh`, `verify_mcp_http.sh`, `blood check apps/server apps/tui apps/http_server apps/desktop` (`ok: check`), `31/31` package tests (`12` executed, `19` cached), `17/17` desktop tests, `1/1` `native_media` focused test, `codesign --verify --deep --strict` (`UI6_BUILD_AND_SIGN_OK` / `FINAL_AUDIT_OK`, 7/7 executables bundled).

## Completed Baseline Steps

- [x] **Step 1 — Record Host GUI Evidence & Audit Bundle Consistency** (`Size: S`, `Depends on: none`)
  - Updated `PARITY_MATRIX.md` with confirmed host passes (`⌘K` Thread Palette, space-path attach + stash + restore + live Codex read).
  - Verified all 7 executables in `dist/Blood T3.app/Contents/MacOS/` and `codesign --verify --deep --strict`.

- [x] **Step 2 — In-App `Init t3.json` (Non-Overwriting) & Live Provider Re-Probe / Diagnostics** (`Size: S`, `Depends on: Step 1`)
  - Added `Init t3.json` (`Msg.InitProjectConfig`, `init_project_config_if_missing`), `Re-probe` (`Msg.ReprobeProviders`), and `Paths` (`Msg.ShowProviderPaths`) inside `Settings`.
  - Verified with `blood check apps/desktop` (`ok: check`) and desktop unit test (`13/13` passed).

- [x] **Step 3 — Binary Preview Guard & Backend Label Reporting** (`Size: S`, `Depends on: Step 2`)
  - Added `contains_nul_byte` guard in `preview_document` and `preview_backend_label` (`PDFKit`/`textutil`/`Quick Look`/`UTF-8 text`) in Desktop `Preview` status bar.
  - Verified with `blood test -k native_media packages/orchestrator` (`1/1` passed).

- [x] **Step 4 — Grouped Baseline Build, Test, Sign & Documentation Pass** (`Size: S`, `Depends on: Step 3`)
  - `blood check apps/server apps/tui apps/http_server apps/desktop` (`ok: check`), `30/30` package tests, `13/13` desktop tests, `BUILD_AND_SIGN_OK`.

## Remaining Feasible Core Mac Parity Steps (Autonomous)

- [x] **Step 5 — Thread Lifecycle Parity: Unarchive/Restore, Sidecar Rename & `⌘N` New Thread** (`Size: M`, `Depends on: Step 4`)
  - Added `UnarchiveThread` / `ThreadUnarchived` to `contracts`, `orchestrator`, and `client_runtime` (backwards-compatible tagged enum variants; existing `state.json` schema preserved).
  - Added sidecar-backed thread renaming (`<state_dir>/titles/<tid>.txt`, cached in `DesktopState.thread_titles` so `draw` stays pure), inline `Rename` field/button in the thread header, dynamic `Archive` / `Unarchive` button, custom-title matching in sidebar/palette search, and `⌘N` New Thread shortcut (`ui.KeyIn.Char { ch: 110u32 }`).
  - Verified with `blood test packages/orchestrator packages/client_runtime` (`14/14` passed), `blood check apps/server apps/tui apps/http_server apps/desktop` (`ok: check`), `blood test apps/desktop` (`14/14` passed), and release rebuild/sign (`BUILD_AND_SIGN_OK`, 7/7 executables).

- [x] **Step 6 — In-App MCP Server Management (Add/Remove Stdio & HTTP in `Settings`)** (`Size: M`, `Depends on: Step 5`)
  - Added `parse_mcp_spec_input`, cached `DesktopState.mcp_servers`, and `Settings` rail controls (`MCP name`, `cmd args… or http(s)://url`, optional `Bearer token`, `+ Add / Update MCP`, per-server `Remove`) wired directly to `orchestrator.register_mcp_spec` / `remove_mcp_spec` (`t3.mcp.json`).
  - Verified with `blood check apps/desktop` (`ok: check`) and `blood test apps/desktop` (`15/15` passed, including idempotent add/replace/remove preserving unrelated entries).

- [x] **Step 7 — Preview → Cite Selection to Composer** (`Size: S`, `Depends on: Step 6`)
  - Added `Cite` (`Msg.CitePreview`), `format_preview_citation`, `append_citation_to_draft`, and `first_preview_excerpt` right next to `Quick Look` in the composer action row, appending a quoted reference (preferring `comment_excerpt`, falling back to the first non-empty preview line) to the draft and saving the sidecar **without auto-sending**.
  - Verified with `blood check apps/server apps/tui apps/http_server apps/desktop` (`ok: check`), `blood test packages/orchestrator packages/git_ops packages/providers packages/contracts packages/auth packages/client_runtime` (`31/31` passed, `16` cached), `blood test apps/desktop` (`16/16` passed), and grouped release rebuild/sign (`GROUPED_BUILD_AND_SIGN_OK`, 7/7 executables).

## Pending Host GUI Acceptance Gates (Independent Host Verification Required)

> These cannot be executed inside the runner sandbox (WindowServer XPC blocked: `kLSNoExecutableErr -10827`). They remain unchecked until independently exercised in the signed `dist/Blood T3.app` window.

- [ ] **Host Gate A — Sidebar Navigation, Filtering & Settings Rail** (`Depends on: Step 4`)
  - Partial host pass (Step 5): `Archived: ON/OFF` exercised when archiving and restoring `Lifecycle check`.
  - Remaining acceptance criteria: `Filter threads` narrows visible rows; `▸ <workspace>` groups render cleanly; `Settings` persists `EnvironmentSettings` & `ProjectSettings` across app restart; `Init t3.json` creates defaults only when absent and refuses overwrite; `Re-probe` & `Paths` show live resolved executable paths.

- [ ] **Host Gate B — Native Attachment Picker (`Browse…`) & Inline Document Comments (`Notes(N)`)** (`Depends on: Step 4`)
  - Acceptance criteria: `Browse…` opens macOS `NSOpenPanel`, selects a file with spaces/Unicode (cancel returns cleanly with no error), adds removable chip; `Notes(N)` adds, persists across restart, removes, and serializes `[Document comment: ...]` on `Send`.

- [ ] **Host Gate C — Git Workspace, Worktrees, Diff, PRs, `t3.json` & Usage Panels** (`Depends on: Step 4`)
  - Acceptance criteria: `Branch:` header matches active branch; `Worktrees`, `Status`, `Diff`, `PRs` (via host `/opt/homebrew/bin/gh`), `t3.json`, and `Usage` return live output without blocking the UI.

- [ ] **Host Gate D — PTY Scrollback & Extended Document Previews (PDF / Office / Quick Look)** (`Depends on: Step 4`)
  - Acceptance criteria: PTY scrollback scrolls and returns to bottom cleanly after multi-screen output; `Preview` renders `.pdf` (`[PDFKit]`), `.rtf`/`.docx` (`[textutil]`), rejects a binary file with a clean error (no garbled bytes), and `Quick Look` opens `qlmanage -p`.

- [ ] **Host Gate E — Voice Dictation (Requires Host Mic & Speech TCC Grant)** (`Depends on: host TCC permission`)
  - Acceptance criteria: `Voice` button checks host permissions cleanly, records/transcribes on-device via `blood-t3-voice`, and appends text to the composer draft **without auto-sending**.

- [ ] **Host Gate F — Step 5–7 New UI Controls** (`Depends on: Steps 5–7`)
  - Host pass (Steps 5–7, isolated app copy): created thread, renamed to `Lifecycle check`, archived, enabled archived view, restored via `Unarchive`, and relaunched (title + restored state persisted); `Settings` added and removed a stdio MCP fixture and persisted `t3.mcp.json`; `Preview` showed a temp file; `Cite` added its first line to the draft **without sending**.
  - Remaining acceptance criteria: `⌘N` creates a thread; in-app HTTP MCP add/remove (only stdio exercised so far).

## Prioritized Screen-by-Screen UI/UX Work (REA Craft Observations)

> **Evidence Note:** Original T3 vs. isolated Blood T3 screenshots differ in dimensions and content, so REA Craft accurately reports a **dimension mismatch** — **no pixel-parity claim is valid**. The 8-batch REA conversion packet in `handoff/rea-t3-v0.1.17-selected-source-resolved.json` has been ingested in `UI-6` below while keeping every existing action, shortcut, and user data file intact.

- [x] **UI-1 — Collapse Auxiliary Panels by Default (Spacious Transcript & Composer)** (`Size: M`, `Status: implemented, pending host screenshot check`)
  - Right rail (`Ev`/`Stash`/`Notes`/`Set`) and `Terminal & Workspace` drawer now default to **hidden** (`show_events_rail = false`, `show_terminal = false`) so the central transcript (`h: .Fill`, up to 16 visible messages) and bottom composer dominate the window.
  - Clicking `Term`, `Stash`, `Notes`, `Set`, or `Ev` in the clean header bar opens/toggles the corresponding panel; output-producing actions (`Status`, `Diff`, `Worktree`, `List WT`, `PRs`, `t3.json`, `Usage`, `MCP`, `MCP Run`, `Preview`, `Handoff`, `Start PTY`) auto-open the drawer so results are never hidden.

- [x] **UI-2 — Eliminate Clipped Button Labels & Dense Persistent Controls** (`Size: S`, `Status: implemented, pending host screenshot check`)
  - Replaced the 12-button composer row with 6 short primary buttons (`Send`, `Run`, `Stop`, `Browse…`, `Stash`, `More ⋯`); secondary actions (`Rename`, `Rewind`, `Handoff`, `Archive`/`Unarchive`, `Refresh`, `Voice`, `Preview`, `Quick Look`, `Cite`, path-attach input) expand cleanly in balanced rows behind `More ⋯`.
  - Split the 14-button terminal/workspace row into two balanced 7-button rows (`wt_row_1`, `wt_row_2`).

- [x] **UI-3 — Compact Project/Thread Sidebar** (`Size: S`, `Status: implemented, pending host screenshot check`)
  - Compacted sidebar with `BLOOD T3` + `⌘K`, `+ Thread` + `Setup ▸`, `Filter threads`, and grouped thread rows (originally narrowed `260px → 236px`, then tuned to `256px` in `UI-3b` below).
  - Collapsed `Workspace` path input, `Attach WS`, `Archived: ON/OFF`, 8-provider switcher, and `Ask`/`Edit`/`Full` buttons behind `Setup ▸`, leaving a crisp `<provider> · <permission>` footer when collapsed.

- [x] **UI-3b — Queued Geometry Edits & Release Rebuild** (`Size: S`, `Status: implemented, pending host screenshot check`)
  - Applied and grep-confirmed 5 geometry updates in `apps/desktop/src/main.blood`:
    - `sidebar` width: `236.0 → 256.0` (line 1889)
    - `messages` padding: `12.0 → 16.0` (line 2040)
    - `composer` padding: `8.0 → 10.0` (line 2064)
    - `term_out` height: `150.0 → 180.0` (line 2155)
    - `events_rail` width: `284.0 → 280.0` (line 2166)
  - Verified with Blood `0.0.26`:
    - `blood check apps/desktop`: `ok: check` (exit `0`)
    - `blood test apps/desktop`: `ok listed=0 picked=16 executed=16 passed=16 failed=0 skipped=0 refused=0` (exit `0`)
    - `blood build t3_desktop.main -o dist/blood-t3-desktop --release` → copied into `dist/Blood T3.app/Contents/MacOS/blood-t3-desktop` → `codesign --force --deep --sign - "dist/Blood T3.app"` → `codesign --verify --deep --strict "dist/Blood T3.app"`: `ok: built t3_desktop.main -> dist/blood-t3-desktop`, `BUILD_AND_SIGN_OK` (exit `0`).

- [ ] **UI-4 — Host Visual Re-Capture at Matched Window Dimensions** (`Depends on: UI-1..UI-3b`)
  - Capture fresh original T3 and Blood T3 screenshots at **matched window dimensions** (e.g., `1280×860`) with comparable empty/sample workspace content, then re-run REA Craft to verify zero clipped button labels, compact sidebar proportion, and spacious transcript/composer balance.

- [ ] **UI-5 — Verify Expanded States (`Setup ▸`, `More ⋯`, `Term`, Right Rail Tabs)** (`Depends on: UI-4`)
  - Confirm no text truncation or overlap occurs when opening `Setup ▸`, `More ⋯`, `Term`, `Stash`, `Notes`, `Set`, and `Ev` individually on the host Mac.

- [x] **UI-6 — Optional Blood Conversion Packet Integration** (`Size: S`, `Status: implemented & verified; host window checks remain in UI-4/UI-5`)
  - Ingested the 8-batch REA conversion packet in `handoff/rea-t3-v0.1.17-selected-source-resolved.json` (`v0.1.17@7d83e0cad934e53da313b1e4e410695d9706669d`; plus `rea-t3-v0.1.17-selected-source.json` and `rea-t3-v0.1.17-source-linked.json`) without reading any user conversation text:
    - Mapped all 8 batches (`Sidebar.tsx`, `ChatComposer.tsx`, `ChatCanvas.tsx`, `ThreadTerminalDrawer.tsx` → `apps/desktop/src/main.blood`; `contracts/index.ts` → `packages/contracts`; `provider-pi/adapter.ts` → `packages/providers`; corrected `attachmentStore.ts` from `packages/providers` to `apps/desktop` sidecars + `packages/orchestrator` preview guard; resolved `DesktopWindow.ts` from `unmapped: review required` to `apps/desktop/src/main.blood` `ui.app.run` + `native/` Swift helpers + `Info.plist`).
  - Fixed two panel-visibility/state gaps uncovered during the `apps/desktop/src/main.blood` UI-6 audit:
    - Auto-open `show_terminal = true` on `Msg.InitProjectConfig`, `Msg.ReprobeProviders`, `Msg.ShowProviderPaths`, `Msg.AddWorktree`, and `Msg.VoiceDictate` error path so diagnostic output is never hidden when the drawer starts collapsed.
    - Clear `show_events_rail = false` when toggling `Set`, `Stash`, or `Notes` on so clicking an active right-rail header button closes the rail cleanly instead of falling back to `Ev`.
    - Added unit test `"drawer auto-opens for diagnostics and right-rail toggles close cleanly"` in `apps/desktop/src/main.blood`.
  - Verified with Blood `0.0.26`:
    - `blood check apps/server apps/tui apps/http_server apps/desktop`: `ok: check` (exit `0`)
    - `blood test apps/desktop`: `ok listed=0 picked=17 executed=17 passed=17 failed=0 skipped=0 refused=0` (exit `0`)
    - `blood build t3_desktop.main -o dist/blood-t3-desktop --release` → copied into `dist/Blood T3.app/Contents/MacOS/blood-t3-desktop` → `codesign --force --deep --sign - "dist/Blood T3.app"` → `codesign --verify --deep --strict "dist/Blood T3.app"`: `ok: built t3_desktop.main -> dist/blood-t3-desktop`, `UI6_BUILD_AND_SIGN_OK` (exit `0`).

## True Blockers, Toolkit Gaps & Next Viable Paths

| Item | Category | Concrete Evidence | Next Viable Path |
| --- | --- | --- | --- |
| Automated GUI clicking/screenshots inside runner | Runner env | WindowServer XPC blocked (`kLSNoExecutableErr -10827`). | Independent host GUI verification via Host Gates A–F above. |
| Runner access to host `~/.local/bin/pi`, Claude auth, `node` | Runner env | `pi` returns `Operation not permitted`; `claude` not logged in; `codex` lacks `node` in runner `PATH`. | Host-side runs against real installed/authenticated providers. |
| Microphone / Speech TCC grant in runner | Runner env | `blood-t3-voice --check` reports `speechAuth: denied`, `hasMicInput: false`. | Host Mac TCC authorization and Host Gate E check. |
| OS Finder drag-and-drop onto window | Pinned toolkit (`Blood 0.0.26`) | `ui.HostCap.FileDrop` bit exists, but `ui.Input`/`ui.View` expose no `FileDrop`/`on_drop` handler. | Keep native `NSOpenPanel` `Browse…` picker; revisit when Blood exposes a window `on_drop` callback. |
| Rendered click-to-highlight doc commenting | Pinned toolkit (`Blood 0.0.26`) | No rendered text-selection callback in `ui.View`. | Keep right-rail `Notes(N)` anchor/excerpt/comment panel + Step 7 `Cite` button; revisit when `ui.View` exposes text-selection ranges. |
| GPU glyph / Kitty graphics PTY renderer | Pinned toolkit (`Blood 0.0.26`) | No `ui.terminal` widget; uses `vt.Terminal` cell-run rendering. | Maintain `vt.Terminal` ANSI/RGB fidelity; adopt `ui.terminal` if added in a later Blood release. |
| Apple Developer ID signing & notarization | Credentials | Ad-hoc signed only; no Developer ID cert in workspace. | Sign with Developer ID cert + `xcrun notarytool` once credentials are provided. |
| Provider billing / cost APIs | External API | Local observed message/byte counts only. | Add optional per-provider usage API adapters only when keys/endpoints are provided. |
| Remote relay (T3 Connect / Cloudflare Tunnel) | Hosted infra | Localhost HTTP/1.1 RPC implemented only. | Deploy behind user-managed tunnel/relay when infra exists. |
| Mobile apps (iOS / Android) | Deferred scope | Deferred behind macOS desktop parity. | Scope separately after Host Gates A–F close. |
