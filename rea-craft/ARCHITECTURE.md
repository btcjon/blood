# blood-rea-craft Architecture

Unified Blood rewrite combining the complementary features of:
- **REA** (`morluto/rea`, Node.js/TypeScript, MIT) — evidence-first software inspection with explicit limitations and external analysis provider integration.
- **Craft Anything** (`storytold/craft-anything`, Rust, MIT/Apache-2.0) — clean-room-by-default `Study -> Build -> Check -> Ready` rebuild workbench, MCP server, CLI, and desktop UI (~320 tools).

## Why Blood Fits This Architecture

1. **Effect-enforced Clean Room vs. Deep mode:** Blood's `needs { ... }`, `provide { ... }`, and manifest `caps` let clean-room packages omit deep file/process access statically at compile time rather than relying solely on runtime tool filtering.
2. **Typed MCP & CLI contracts:** `@derive(std.Json)` plus Blood's `jsonrpc` package maps tool catalogs directly to MCP servers and CLI commands from one schema.
3. **Built-in batteries:** `bsqlite`/`sql` for persistent evidence & session storage, `http` for web inspection, `diff`/`fuzzy`/`image` for parity checks, and `ui` for the Simple/Advanced desktop workbench.

## Feature Matrix & Target Package Layout

| Area | From REA | From Craft Anything | Planned Blood Package |
| --- | --- | --- | --- |
| Core contracts & policy | Evidence records, observations, explicit limitations | Clean-room (default) vs. Deep mode gating, approvals | `pkg/core` (started in `src/blood_rea_craft.blood`) |
| Workflow engine | Agent-driven Q&A inspection loop | `Study -> Build -> Check -> Ready` project loop & parity checks | `pkg/workflow` |
| Persistence | Save/export/import Evidence snapshots | Project state, jobs, logs, unknowns | `pkg/store` (`sql` + `bsqlite`) |
| Server & CLI | MCP server + CLI (`rea-agents`) | MCP server + CLI + ACP agent integration | `pkg/mcp`, `apps/cli` |
| External providers | Hopper, Ghidra, IDA, Kuna bridges | Ghidra bridge in Deep mode | `pkg/providers` |
| Built-in decoders & analyzers | JS/Electron, .NET, Web, native parsers | Own format decoders, structured readers (~17 toolsets) | `pkg/engines/*` |
| Visual/Web inspection | Website inspection | Rendered layout, typography, colors, spacing, diffs | `pkg/web`, `pkg/check` |
| Desktop GUI | Community GUI (`marrow`) | Simple + Advanced workbench | `apps/desktop` (`ui`) |

## Phased Porting Roadmap

1. **Phase 1 — Foundation (done):** Blood 0.0.26 package, core domain types (`AnalysisMode`, `WorkflowPhase`, `EvidenceItem`, `ToolSpec`), clean-room gate, workflow state machine, and starter CLI.
2. **Phase 2 — Evidence Store & MCP Server:** Split into a Blood `Workspace`, add `bsqlite` persistence, implement JSON-RPC 2.0 MCP stdio server exposing the unified tool registry.
3. **Phase 3 — Clean-Room Web & Parity Loop:** Port the `Study -> Build -> Check -> Ready` runner, screenshot/layout/token diffing, and agent setup/config helpers.
4. **Phase 4 — Format Decoders & Provider Bridges:** Incrementally port read-only format readers (PE/ELF/Mach-O headers, WASM, JS/Electron bundles, archives, SQLite) and external provider adapters (Ghidra/Hopper/IDA).
5. **Phase 5 — Desktop Workbench (`ui`):** Build the Simple project view and Advanced evidence/inspector workbench on Blood's native GPU `ui` package.
