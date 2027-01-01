# Pinned Parity Inventory — `blood-rea-craft`

Pinned upstream cursors from `upstream-watch.json` (checked `2026-12-30T12:10:26Z`):
- **REA (`morluto/rea`)**: `ecf9411a867f8360f162fd909caee0c0b4104a00` — https://github.com/morluto/rea
- **Craft Anything (`storytold/craft-anything`)**: `6862b13236a1d76e51caa44f3ee2aae0c0b4104a00` — https://github.com/storytold/craft-anything

Scope boundary: authorized read-only inspection, evidence management, visual comparison, MCP, CLI, and manual workbench workflows only. Exploit development, intrusion, cryptanalysis, protection bypass, and autonomous offensive tooling are permanently out of scope.

| Workflow / Capability | Origin | Status | Entry Points | Verification / Notes |
| --- | --- | --- | --- | --- |
| Project lifecycle (`Study -> Build -> Check -> Ready`) | Craft Anything | Implemented | Core, CLI, MCP, Desktop | Verified in `core` & `desktop` tests |
| Clean-room default & `--deep` gating | Craft Anything | Implemented | Core, CLI, MCP, Desktop | Refuses deep inspection in `CleanRoom` mode; MCP `settings.set_mode` refuses silent elevation |
| Evidence recording with confidence (`Observed`/`Inferred`/`Unknown`), limitations & filter | REA | Implemented | Core, CLI, MCP, Desktop | Confidence selector + live filter in Desktop `Workbench` tab (`FakeShell` verified) |
| Unknowns tracking & selective resolution | Unified | Implemented | Core, CLI, MCP, Desktop | Per-row `Resolve #<id>` + live filter in Desktop `Workbench` tab |
| Portable JSON snapshot export/import & validation | Unified | Implemented | Store, CLI, MCP, Desktop | Strict `schema_version`, target, `next_id`, `score_pct` checks |
| SQLite project/evidence index & reopen | Unified | Implemented | Store, CLI, Desktop | Full project write/reopen round-trip tested in `store` |
| Pure-Blood format/container parsers (`ELF64`, `Mach-O64`, `PE/CLR`, `WASM`, `JVM .class`, `Electron ASAR`, `ZIP/APK/JAR`, `SQLite3`, `Apple XML Info.plist`, `JS lexical`, `PNG/BMP`) | Unified | Implemented & Verified | Formats, CLI, MCP, Desktop | Unit tests passed in `blood test`; CLI smoke tests passed on `fixtures/img_a.png` (`PNG 16x16`), `fixtures/page_a.html` (`lines=20, bytes=810`), `dist/blood-rea-craft-cli` (`18/18` Mach-O load cmds), `dist/blood-rea-craft.app` (`7` plist keys), and temp SQLite DB (`index|idx_items_name`, `table|items`) |
| Native exported symbols preview (`/usr/bin/nm -gU`) | Unified | Verified (CLI, MCP, Desktop) | CLI `symbols <file> --deep`, MCP `native.symbols`, Desktop `Inspect` `Symbols (nm)` | Live MCP & CLI verified on `dist/blood-rea-craft-cli` (`__mh_execute_header`, `_main`); CleanRoom `-32001` / `GATE BLOCKED` verified |
| Decoded RGBA8 pixel diff (`image.decode` + `image.diff`) | Craft Anything | Implemented | Formats, CLI, MCP, Desktop | Equal PNG/BMP = 100%, different colors = 0% |
| Visual diff highlighted overlay PNG & mismatch bounding box | Craft Anything | Verified on Mac | Formats (`compare_image_with_overlay`), Desktop `Visual Diff` tab, CLI `--overlay`, MCP `visual.compare_images` | Independent host window acceptance (isolated `HOME` app copy) captured both fixture pages (`1280x960`), reported `87%`, `bbox=(0,0)-(1279,127)`, and wrote a valid `1280x960` overlay PNG |
| Markdown evidence report export | REA / Unified | Verified on Mac | Core (`render_markdown_report`), Desktop `Workbench` tab, CLI `report`, MCP `evidence.report_markdown` | Independent host window acceptance recorded `REA_REPORT_CHECK`, exported Markdown, and verified file contents; UTF-8 `json_escape` fixed in MCP |
| Visual token fixture comparison (`layout`, `colors`, `typography`, `spacing`) | Craft Anything | Implemented | Core, CLI, MCP | Verified with `fixtures/site_a.json` & `site_b.json` |
| MCP stdio JSON-RPC server & multi-client `agent.setup` | Unified | Implemented & Verified | `pkg/mcp`, CLI `setup` | Real parsers wired, CleanRoom gated, snippets for Claude Code, Codex, Cursor, Gemini CLI (`setup codex` smoke-tested) |
| Native desktop workbench with tab navigation | Craft Anything | Implemented & Verified | `apps/desktop` | Tabs: `Workbench`, `Inspect` (7 parser buttons incl. `Apple Bundle` & `Symbols (nm)`), `Visual Diff`, `Tools` (searchable catalog), `Upstream`; `blood test` `16/16` passed |
| Weekly upstream GitHub metadata watch & user `LaunchAgent` scheduler | Unified | Verified on Mac (kickstart) | `pkg/upstream`, `apps/desktop/native/sm_bridge.m`, `apps/macos-helper`, Desktop | User `~/Library/LaunchAgents/org.blood-rea-craft.upstream-agent.plist` (`StartInterval = 604800`, `RunAtLoad = false`); `--sm-status` reports `enabled (user LaunchAgent, 604800s)`; manual kickstarts exited `0` (natural 7-day elapsed timer run unobserved); `./apps/macos-helper/tests/run_tests.sh` `10/10` passed |
| Visible upstream report & unverified commit-title leads | Unified | Implemented / Verified on Mac | `apps/macos-helper`, `pkg/upstream`, Desktop `Upstream` tab | Labels entries **Unverified Commit-Title Leads (Informational Only)** with explicit limits and inline `INCOMPLETE (cursor preserved)` badges |
| Local HTML fixture capture (`WKWebView` -> PNG) to pixel diff | Craft Anything | Verified on Mac | `apps/macos-helper` (`--capture-html`), Desktop `Visual Diff` tab | Verified on Mac (`640x480` logical -> `1280x960` pixels) |
| Bundle code-signing & verification | Unified | Verified on Mac | `dist/blood-rea-craft.app` | Inside-out ad-hoc signed; `codesign --verify --deep --strict --verbose=1` returned `valid on disk` and `satisfies its Designated Requirement` (`Signature=adhoc`, `TeamIdentifier=not set`) |
| External read-only provider bridge (`/usr/bin/file -b`, `/usr/bin/otool -hv`) | REA | Verified (CLI, MCP, Desktop) | Desktop `Inspect` tab, CLI `provider-bridge`, MCP `provider.bridge_query` | Gated behind `Deep` mode; CleanRoom `-32001` / `GATE BLOCKED` and live MCP `--deep` output (`Mach-O 64-bit executable arm64` + `otool -hv`) verified |
| Exploit, intrusion, cryptanalysis, protection bypass, autonomous offensive tooling | Out of Scope | Excluded | None | Intentionally excluded by standing scope policy |

## Known Limitations & Honest Gaps
- **`SMAppService` not viable under ad-hoc signing**: With `0 valid identities found` in Keychain, macOS 14+ `SMAppService` `BundleProgram` agents left LWCR `cdhash` empty and failed at spawn with `OS_REASON_CODESIGNING` / `job state = spawn failed`. The user `LaunchAgent` is the working scheduler until/unless the app is signed with an Apple Development or Developer ID identity.
- **Bounded pagination cap**: GitHub commit pagination fetches `per_page=100` up to `5` pages (`500` commits per repo per check). If a prior cursor is not reached (rate limit, page error, cap hit, or history rewrite/force-push), the cursor is preserved verbatim and marked `incomplete` or `cursor_not_found`.
- **Natural 7-day elapsed run unobserved**: The `604800`s interval is configured and manually kickstarted successfully, but a full seven-day wall-clock interval has not yet elapsed.
- **Commit-title leads are unverified**: Keyword rules cannot prove a feature exists or fits this project; users must inspect the linked commit URL directly.
- **External analysis engines**: Heavy third-party engines (Ghidra, IDA, Hopper, JADX, Frida, LLDB tracing, Rizin/Cutter, `adb`, `tshark`, `rtl_433`) and autonomous AI rebuild loops remain external/out of scope.

## Deep read-only tools (adapted from `forgoneops/blood-craft-anything`, Apache-2.0)

Ported as pure-Blood modules in `pkg/formats/src/` (namespaces `formats`, symbols prefixed per file), exposed as MCP tools (all require `--deep` except `symbols.demangle` and `ui.audit_html`) and CLI `deep <tool> <file> [--pattern TEXT] --deep`; `evidence.report_sarif` / CLI `sarif <out.sarif>` renders SARIF 2.1.0. Desktop `Inspect` tab has a `Deep Scan` button (checksec + runtime fingerprint + indicator scan + entropy in one pass).

| Tool | Module | What it does | Limitation |
| --- | --- | --- | --- |
| `security.checksec` | `security_checksec.blood` | ELF64 PIE/NX/RELRO/canary/FORTIFY, score and grade | ELF64 only; other formats report `is_elf64=false` |
| `security.certs` | `security_checksec.blood` | PEM/DER/Authenticode/Apple CodeSign marker hints | Marker detection, not signature validation |
| `scan.yara` | `yara_rules.blood` | 18 built-in indicator rules + optional custom needle | Heuristic string/byte rules; false positives possible |
| `analysis.entropy_map` | `entropy_map.blood` | Shannon entropy per window + sparkline | Windowed estimate only |
| `analysis.attack_surface` | `xref_surface.blood` | Dangerous-import / CWE-style surface map | Static import-name matching |
| `analysis.string_xrefs` | `xref_surface.blood` | RIP-relative x86_64 string references | x86_64 only, bounded |
| `symbols.demangle` | `demangle.blood` | C++ (Itanium), Rust, Swift symbol demangling | Name schemes only |
| `format.ai_model` | `ai_game_formats.blood` | GGUF / Safetensors headers | Header metadata only |
| `format.game_archive` | `ai_game_formats.blood` | Godot `.pck`, UnityFS, Unreal `.pak` headers | Header metadata only |
| `format.pyc` | `ai_game_formats.blood` | Python `.pyc` header | Header only |
| `format.runtime_fingerprint` | `runtime_smap.blood` | Runtime/packer markers (Go, Rust, PyInstaller, UPX, Node SEA, Bun, Electron, Blood) | Marker heuristics; can over-report |
| `format.sourcemap` | `runtime_smap.blood` | SourceMap v3 JSON summary | Static parse |
| `format.bplist` | `runtime_smap.blood` | Apple `bplist00` header | Header only |
| `format.dex` | `dex_mobile.blood` | Android DEX header | Header only |
| `disasm.x86_pseudo_c`, `disasm.arm64_pseudo_c` | `pseudo_lifter.blood`, `arm64_lifter.blood` | Heuristic pseudo-C lifting | Best effort, not a full disassembler |
| `disasm.scan` | `disasm_native.blood` | x86_64 prologue/call/syscall/ret scan | Pattern scan |
| `bytes.hex_dump`, `bytes.search` | `hex_search.blood` | Hex dump; hex/wildcard/text search | Bounded output |
| `ui.audit_html` | `ui_craft_critic.blood` | WCAG contrast, a11y gaps, generic design tells | Static HTML audit |
| `diff.binary_patch` | `binary_diff_v2.blood` | Byte-level patch diff of two files: similarity %, changed hunks, prologue counts | Byte comparison, not semantic diff |

Dropped from that repo: `sbom_supply`, `binfmt_forensics` (depend on their `binfmt` package and `native_re`), `ui_audit_ui_target` (depends on their browser/Workbench HTML), and the synthesis/council/harness/server modules that overlap our port mode and native desktop app.
