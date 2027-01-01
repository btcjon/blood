# Comprehensive Parity & Completion Plan — `blood-rea-craft`

Last updated: `2026-12-30`

## Pinned Inspiration Sources
- **REA (`morluto/rea`)**: `ecf9411a867f8360f162fd909caee0c0b4104a00` (inspected via public `README.md`, `docs/getting-started/cli.md`, `docs/reference/mcp-contracts.md`, `docs/getting-started/client-configuration.md`, `docs/guides/managed/managed-code-analysis.md`)
- **Craft Anything (`storytold/craft-anything`)**: `6862b13236a1d76e51caa44f3ee2aae0c0b4104a00` (inspected via public `README.md`, `docs/tool-status.md`, `docs/STATUS.md`, `docs/ROADMAP.md`)

## Standing Scope & Safety Invariants
- Authorized read-only inspection, evidence management, visual comparison, MCP, CLI, desktop workbench, and informational weekly GitHub metadata watch only.
- **Permanently excluded**: exploit development, intrusion, cryptanalysis, protection/DRM/anti-cheat circumvention, and autonomous offensive tooling.
- Preserve existing user data (`~/Library/Application Support/blood-rea-craft/`), the active user `LaunchAgent` (`~/Library/LaunchAgents/org.blood-rea-craft.upstream-agent.plist`, `StartInterval = 604800`), and any open user desktop window.

## Evidence-Backed Feature Parity Matrix

Legend: **Done** = implemented & tested on real/synthetic inputs · **Partial** = header/stub/subset implemented · **Missing** = planned feasible gap · **External/Blocked** = requires external tool/device/wall-clock/cert · **Excluded** = out of scope by policy.

| Capability / Workflow | Origin | Our Status | Current Evidence / Concrete Gap |
| --- | --- | --- | --- |
| Project lifecycle (`Study -> Build -> Check -> Ready`) | Craft Anything | **Done** | `pkg/core`, CLI, MCP, Desktop |
| Clean-room default & explicit `--deep` gating | Craft Anything | **Done** | `pkg/core`, CLI, MCP, Desktop (`CleanRoom` blocks deep tools; MCP `settings.set_mode` refuses silent elevation) |
| Evidence recording with confidence (`Observed`/`Inferred`/`Unknown`) & limitations | REA | **Done** | Core, CLI, MCP, Desktop (`Workbench` tab confidence selector + live filter) |
| Unknowns tracking & selective resolution | Unified | **Done** | Per-row `Resolve #<id>` + live filter in Desktop, CLI, MCP |
| Portable JSON snapshot export/import & schema validation | Unified | **Done** | `pkg/store` strict `schema_version`, `target`, `next_id`, `score_pct` checks |
| Markdown evidence report export | REA / Unified | **Done** | Core, Desktop (host verified with `REA_REPORT_CHECK`), CLI `report`, MCP `evidence.report_markdown` |
| SQLite project/evidence index & reopen | Unified | **Done** | `pkg/store` + CLI `sqlite-index`/`sqlite-status` + Desktop |
| `media.header_info` (PNG IHDR, BMP DIB dimensions/depth/color) | Craft Anything | **Done** | Pure-Blood `inspect_media_header`, CleanRoom allowed in MCP + CLI `inspect-media` (verified on `fixtures/img_a.png`: `16x16 px, 8-bit, color_type=2`) |
| `visual.compare` (visual token fixtures) | Craft Anything | **Done** | `pkg/core`, CLI `compare-visual`, MCP `visual.compare` |
| `compare-images` (decoded RGBA8 diff + overlay PNG + exact `bbox`) | Craft Anything | **Done** | `pkg/formats`, Desktop (host verified `87%`, `bbox=(0,0)-(1279,127)`, valid `1280x960` PNG), CLI `--overlay`, MCP `visual.compare_images` |
| Local HTML fixture capture (`WKWebView` -> PNG) | Craft Anything | **Done** | `apps/macos-helper --capture-html` + Desktop `Visual Diff` tab (host verified `1280x960`) |
| `archive.list_entries` (ZIP/APK/JAR member listing, no extraction) | Craft Anything | **Done** | Pure-Blood bounded local header walk + truncation flag + MCP + CLI `list-archive` + Desktop `Inspect` button |
| `wasm.inspect_module` (WebAssembly section table & custom names) | Unified | **Done** | Pure-Blood LEB128 section table parser + MCP + CLI `inspect-wasm` + Desktop `Inspect` button |
| `native.sections` (ELF64 & Mach-O64 sections / load commands) | Craft Anything | **Done** | Pure-Blood ELF64 `.shstrtab` & Mach-O64 load commands + MCP + CLI `inspect-sections` (verified on `dist/blood-rea-craft-cli`: `18/18 cmds`) + Desktop `Inspect` button |
| `native.symbols` (read-only exported symbol metadata preview) | Unified | **Done** | CLI `symbols <file> --deep`, MCP `native.symbols` (live JSON-RPC verified: CleanRoom `-32001`, Deep returns `__mh_execute_header`, `_main`), & Desktop `Inspect` `Symbols (nm)` button |
| `java.class_info` (JVM `.class` version, Java release, constant pool preview) | Craft Anything | **Done** | Pure-Blood parser + unit test + MCP |
| `dotnet.metadata` (PE32/PE32+ optional header + CLR directory check) | Unified | **Done** | Pure-Blood parser + unit test + MCP |
| `electron.asar_inspect` (ASAR pickle size + JSON header preview) | Unified | **Done** | Pure-Blood parser + unit test + MCP |
| `android.manifest` (APK metadata markers from ZIP entries) | Unified | **Done** | Marker detection (`AndroidManifest.xml`, `classes.dex`, `resources.arsc`) + unit test + MCP |
| `apple.bundle_info` (`.app` bundle / XML `Info.plist` metadata) | Craft Anything | **Done** | Pure-Blood XML plist parser + MCP (live JSON-RPC verified: 7 keys) + CLI `apple-bundle` + Desktop `Inspect` `Apple Bundle` button |
| `db.sqlite_schema` (SQLite3 header + read-only `sqlite_master` listing) | Craft Anything | **Done** | Pure-Blood 100-byte header parser + MCP + Desktop `Inspect` button + CLI `sqlite-schema` (`sqlite3 -readonly`, verified on temp DB) |
| `web.js_bundle_inspect` (JS/HTML lexical metadata, sourceMappingURL, imports) | REA | **Done** | Pure-Blood lexical scan + MCP + CLI `inspect-js` (verified on `fixtures/page_a.html`: `lines=20, bytes=810`) + Desktop `Inspect` button |
| `provider.bridge_query` (`/usr/bin/file -b`, `/usr/bin/otool -hv`) | REA | **Done** | Desktop `Inspect` tab + CLI `provider-bridge` + MCP `provider.bridge_query` (live JSON-RPC verified: CleanRoom `-32001`, Deep returns `Mach-O 64-bit executable arm64` + `otool -hv`) |
| `agent.setup` (MCP client config snippets) | Unified | **Done** | Multi-client snippets (Claude Code, Codex, Cursor, Gemini CLI) in MCP & CLI `setup` (verified `setup codex`) |
| Desktop `Inspect` tab (multi-parser buttons + searchable `Tools` catalog tab) | Craft Anything | **Done** | `Archive Entries`, `WASM Sections`, `ELF/Mach-O Sections`, `JS Bundle`, `SQLite Header`, `Apple Bundle`, `Symbols (nm)` + `Tools` tab verified in `FakeShell` test |
| Weekly upstream GitHub metadata watch (`LaunchAgent`, bounded pagination, unverified-lead report) | Unified | **Done (kickstart)** | `apps/macos-helper` (10/10 fixture tests, isolated 30-commit run); real `604800`s `LaunchAgent` exits `0` on manual kickstart; **natural 7-day elapsed run unobserved** |
| Native disassembler / CFG / pseudo-C lifting (x86/ARM/sBPF/WASM) | Craft Anything | **External/Blocked** | Requires heavy dedicated engine (or user-installed Ghidra/IDA/Hopper/Rizin) |
| External engine integrations (Ghidra, IDA, Hopper, JADX, Vineflower, ILSpy, Frida, LLDB, Rizin/Cutter, `adb`, `tshark`, `rtl_433`) | Both | **External/Blocked** | Requires external third-party installs / devices not present in sandbox |
| Multi-round autonomous AI coding-agent rebuild loop (`claude`/`codex` builds, site pinning, API keys) | Craft Anything | **External/Blocked** | Outside authorized read-only inspection & manual workbench scope |
| `SMAppService` `BundleProgram` registration | Unified | **External/Blocked** | `0 valid identities found` in Keychain; user `LaunchAgent` is the working scheduler |
| Natural 7-day elapsed `StartInterval = 604800` firing | Unified | **Unverified** | Wall-clock time has not elapsed; manual kickstarts do not prove scheduled timer firing |
| Exploit development, intrusion, cryptanalysis, DRM/protection bypass, offensive tooling | Policy | **Excluded** | Permanently out of scope |

## Implementation Roadmap & Status

### Phase P1 — Real Pure-Blood Read-Only Format & Container Parsers (`pkg/formats`)
- [x] **P1.1 — Bounded ZIP/APK/JAR Entry Lister (`list_zip_entries`)** — verified in `blood test`.
- [x] **P1.2 — WebAssembly Section Table Parser (`inspect_wasm_sections`)** — verified in `blood test`.
- [x] **P1.3 — JVM `.class`, Electron `ASAR`, & `.NET` CLR Metadata Readers** — verified in `blood test`.
- [x] **P1.4 — Read-Only ELF64 & Mach-O64 Section / Load-Command Parsers** — verified in `blood test` and CLI smoke test on `dist/blood-rea-craft-cli`.
- [x] **P1.5 — Static JS/HTML Lexical Inspector & SQLite3 Header Detail** — verified in `blood test` and CLI smoke test on `fixtures/page_a.html`.

### Phase P2 — Headless-First CLI & MCP Tool Parity (`pkg/mcp`, `apps/cli`)
- [x] **P2.1 — Wire All Real Parsers into `pkg/mcp/src/mcp.blood`** — real `formats.*` calls, `evidence.report_markdown`, `visual.compare_images`, multi-client `agent.setup`, `settings.set_mode` refusal, and UTF-8 `json_escape` fix verified in `blood test`.
- [x] **P2.2 — Expand `apps/cli/src/cli.blood`** — `report`, `--overlay`, `inspect-media`, `inspect-sections`, `list-archive`, `inspect-wasm`, `inspect-js`, `provider-bridge`, `setup` built and smoke-tested.

### Phase P3 — Desktop Workbench Depth (`apps/desktop`)
- [x] **P3.1 — Evidence Confidence Selector & Search Filter on `Workbench` Tab** — verified in `FakeShell` desktop test.
- [x] **P3.2 — Expanded `Inspect` Tab & Searchable `Tools` Catalog Tab** — verified in `FakeShell` desktop test.

### Phase P4 — Grouped Final Verification & Signing
- [x] **P4.1 — Build, Inside-Out Ad-Hoc Sign, Verify, & Smoke Tests**
  - `blood check`: `ok: check`
  - `blood test`: `11/11` passed after P1–P3; `15/16` passed on P5 initial run, then fixed `Info.plist` `MemFs` test path and re-ran `mcp.mcp p2` (`1/1` passed).
  - `./apps/macos-helper/tests/run_tests.sh`: `10/10` passed.
  - `codesign --verify --deep --strict --verbose=1 dist/blood-rea-craft.app`: `valid on disk`, `satisfies its Designated Requirement`.
  - Helper (`org.blood-rea-craft.upstream-agent-helper`, `Signature=adhoc`, `TeamIdentifier=not set`); App (`org.blood-rea-craft.workbench`, `Signature=adhoc`, `TeamIdentifier=not set`).
  - `--sm-status`: `LaunchAgent status: enabled (user LaunchAgent, 604800s)`.
  - CLI smoke tests passed (`inspect-media`, `inspect-js`, `setup codex`, `inspect-sections`).

### Phase P5 — Apple Bundle, Native Symbols, & Read-Only SQLite Schema
- [x] **P5.1 — Pure-Blood Apple XML `Info.plist` Parser (`inspect_apple_plist_xml`)** — unit test passed.
- [x] **P5.2 — MCP `apple.bundle_info` Wiring** — verified in `mcp.mcp p2`.
- [x] **P5.3 — CLI `apple-bundle`, `symbols`, & `sqlite-schema`** — built and smoke-tested on `dist/blood-rea-craft.app`, `dist/blood-rea-craft-cli`, and a temp SQLite3 DB (`index|idx_items_name`, `table|items`).

### Remaining Feasible / External / Unobserved Items
### Phase P6 — Full MCP & Desktop Parity for `native.symbols`, `provider.bridge_query`, & `apple.bundle_info`
- [x] **P6.1 — MCP `native.symbols` & `provider.bridge_query` + Desktop `Apple Bundle` & `Symbols (nm)` Buttons**
  - Added `.Process` capability to `pkg/mcp/package.blood` and `apps/cli/package.blood`, wired `native.symbols` (`/usr/bin/nm -gU`) and `provider.bridge_query` (`/usr/bin/file -b` + `otool -hv`) into `pkg/mcp/src/mcp.blood`, and added `Apple Bundle` and `Symbols (nm)` buttons + `FakeShell` assertions in `apps/desktop/src/desktop.blood`.
  - **Exact Verification Output (`/tmp/brc_p6.log`)**:
    - `blood check`: `ok: check`
    - `blood test`: `ok listed=0 picked=16 executed=7 passed=16 failed=0 skipped=0 refused=0 cached=9`
    - `blood build desktop.main`: `ok: built desktop.main -> dist/blood-rea-craft.app/Contents/MacOS/blood-rea-craft`
    - `blood build cli.main`: `ok: built cli.main -> dist/blood-rea-craft-cli`
    - `codesign --verify --deep --strict --verbose=1 dist/blood-rea-craft.app`: `valid on disk`, `satisfies its Designated Requirement`
    - `--sm-status`: `LaunchAgent status: enabled (user LaunchAgent, 604800s)`
    - Live MCP CleanRoom: `native.symbols` and `provider.bridge_query` both returned JSON-RPC `-32001` refusal.
    - Live MCP `--deep`: `native.symbols` returned 2 symbols (`__mh_execute_header`, `_main`); `provider.bridge_query` returned `Mach-O 64-bit executable arm64` + `otool -hv` (`MH_MAGIC_64 ARM64 ... EXECUTE 18 1848`); `apple.bundle_info` returned 7 XML `Info.plist` keys (`size=761`).

### Remaining Unverified / External Items
- [ ] **Natural 7-day elapsed `StartInterval = 604800` `LaunchAgent` firing** *(Blocker: wall-clock time)*
- [ ] **Optional Apple code-signing identity for `SMAppService`** *(Blocker: `0 valid identities found` in Keychain)*
- [ ] **External third-party engines / device tools** (Ghidra, IDA, Hopper, JADX, Frida, LLDB tracing, Rizin/Cutter, `adb`, `tshark`, `rtl_433`) *(Blocker: external installs / devices)*

## Live testing 2026-12-30 (Claude Code session)
- Fixed: MCP server exited after its first read, answered every request with id 1, only parsed JSON without spaces and advertised no arguments; streamed/macOS ZIPs listed wrong sizes and lost entries; universal binaries were unsupported (and read as Java classes); binary plists were unreadable; CLI errors exited 0 or printed a raw failure; MCP started fresh over an unreadable state file.
- Added 2026-12-30: net.capture_summary (classic pcap counts), firmware.regions (signatures and block variety), games.asset_catalog (by extension), web.visual_snapshot (local HTML screenshot), and JPEG in media/compare tools. Desktop app driven in the background: evidence, unknowns, export, index, capture, compare and mode gating work. The four new tools have no desktop buttons.
- Verified: blood test 18/18, macos-helper 10/10, live MCP session over all 33 tools, ZIP and /bin/ls checked against unzip and lipo. The desktop window was not driven.

## Port mode (2026-12-31)

An approved exception to read-only inspection: it runs the programs you name, to prove a rewrite behaves like the original. Design: `PORT_PLAN.md`.

```
scripts/setup_port.sh                       # once: the pinned TypeScript parser
blood-rea-craft port help
blood-rea-craft port run suites/blood-cc.json
```

- Both programs run sandboxed (macOS `sandbox-exec`): no internet, no keychain, no reading your home folder beyond what the suite lists, writes only in a throwaway folder.
- The agent in `port loop` is **not** sandboxed by this program; it runs with its own permission settings.
- TypeScript and JavaScript are parsed; other languages are read line by line, and the output says so.
- A feature is "proven" only by a full passing run of the current suite against the current rewrite.
- Over MCP, the tools that run programs need the server started with `--deep`.

## Ported Deep Tools (2026-12-31)

Adapted from `forgoneops/blood-craft-anything` (Apache-2.0): checksec + cert hints, YARA-style indicator scan, entropy heatmap, attack surface + string xrefs, demangle, AI model / game archive / pyc / runtime fingerprint / SourceMap / bplist / DEX headers, x86_64 + ARM64 pseudo-C lifters, arch scan, hex dump/search, HTML UI audit, and SARIF 2.1.0 evidence export. See `PARITY_INVENTORY.md` for the full table. `blood test` 44/44 passed; CLI `deep` and `sarif` smoke-tested; MCP verified.
