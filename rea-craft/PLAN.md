# blood-rea-craft Parity Plan

Goal: combine **REA** (`morluto/rea`, evidence-first software inspection with explicit limitations and external provider bridges) and **Craft Anything** (`storytold/craft-anything`, clean-room-by-default `Study -> Build -> Check -> Ready` rebuild workbench, MCP server, CLI, and desktop UI) into one native **Blood 0.0.26** codebase.

## Design Principles

1. **Static Clean-Room Safety via Blood Effects:** Clean-room tools stay strictly observational; Deep-mode tools require explicit `--deep` opt-in at runtime and map to separate Blood capability manifests (`caps`) as we split into workspace members.
2. **One Registry, Every Surface:** Every tool is defined once in the unified catalog with `origin` (`Rea`, `CraftAnything`, `Unified`), `toolset`, `requires_deep`, and `summary`, and exposed identically via CLI and MCP JSON-RPC 2.0.
3. **Evidence Over Guessing:** Findings record `confidence` (`Observed`, `Inferred`, `Unknown`) plus explicit `limitation` text stating what could not be inspected.
4. **Honest Scope:** Full 1:1 parity with ~10k files of REA and ~320 Rust tools in Craft Anything is a multi-milestone engineering program. This plan tracks each milestone to completion with testable exit gates.

## Milestones

### M1 — Core Engine, Registry, Format Detector & Live MCP Server (Implemented now)
- Unified domain model: `AnalysisMode`, `WorkflowPhase`, `ToolOrigin`, `Confidence`, `ToolSpec`, `EvidenceItem`, `UnknownItem`, `ParityCheck`, `ProjectState`, `GateBlocked`.
- Complete 17-toolset catalog skeleton unifying REA + Craft Anything categories with search/filter and clean-room gating.
- Pure-Blood read-only file format header detector (`ELF`, `Mach-O 32/64/Fat`, `PE/MZ`, `WebAssembly`, `SQLite3`, `ZIP/APK/JAR`, `PNG`, `JSON`, `HTML`).
- Live JSON-RPC 2.0 MCP server over stdio (`initialize`, `ping`, `tools/list`, `tools/call`) with clean-room refusal responses.
- CLI with `status`, `tools`, `init`, `inspect`, `mcp`, and `help`.
- Unit test suite verifying gating, workflow state, parity math, format detection, and MCP dispatch.

**Exit gate:** `blood check`, `blood test`, and `blood build` pass on Blood `0.0.26`, and `blood run -- tools` / `inspect` / `mcp` work end-to-end.

### M2 — Workspace Split & Persistent Evidence Store (`bsqlite`)
- Split into `Workspace { members: ["pkg/*", "apps/*"] }` with explicit `caps` per package (`core`, `workflow`, `store`, `mcp`, `formats`, `providers`, `web`, `check`, `cli`).
- Add `sql` + `bsqlite` persistence for projects, evidence snapshots, unknowns, parity runs, jobs, and logs.
- Implement full REA evidence export/import snapshot schema with deterministic JSON serialization (`@derive(std.Json)`).

**Exit gate:** Evidence persists across CLI/MCP restarts and round-trips cleanly via snapshot export/import tests.

### M3 — Clean-Room `Study -> Build -> Check -> Ready` Runner
- Add HTTP/web capture & visual token extraction (DOM text, layout metrics, colors, typography, spacing) using Blood's `http` and `image` packages.
- Add `Check` parity comparators (`diff`, `fuzzy`, image delta) returning per-dimension similarity scores and concrete mismatch lists.
- Add agent config/setup helpers (`setup` command) for Claude Code, Codex, Cursor, Gemini CLI, and ACP agents.

**Exit gate:** End-to-end clean-room run against a local fixture site produces Study evidence, Build scaffold, Check parity report, and Ready status.

### M4 — Deep Format Readers & External Provider Bridges
- Deepen pure-Blood read-only parsers across the 17 toolsets: ELF/Mach-O/PE section & symbol tables, WASM modules, JS/Electron AST/module graphs, .NET metadata, Android APK/ZIP manifests, SQLite schema/rows, archives, and media/game container metadata.
- Add optional external provider bridges (`pkg/providers`) invoking locally installed Ghidra, Hopper, IDA, or Kuna in Deep mode via explicit subprocess `caps: [.Process]`.

**Exit gate:** Each parser passes golden fixture tests and records explicit limitations on truncated, stripped, or unsupported inputs.

### M5 — Native Desktop Workbench (`apps/desktop`)
- Build Simple mode (`Study -> Build -> Check -> Ready` card, plain-language progress, parity score, approval prompts) and Advanced mode (tool palette, evidence table, unknowns, logs, hex/structure views, agent console) using Blood's native GPU `ui` package.

**Exit gate:** Builds cleanly on macOS Apple Silicon and drives the same `pkg/mcp` / `pkg/core` engine as the CLI.
