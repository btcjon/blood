# blood-t3

An **unofficial**, independent Blood (`0.0.30`) rewrite of the architecture behind T3 Code (`pingdotgg/t3code`, MIT-licensed). Not affiliated with or endorsed by T3 Tools, Inc.

## Status: NOT done, about 40% (2026-12-31)

This rewrite is **not at parity** with T3 Code. Of 656 audited features (hosted-only ones left out),
96 are done (15%), 181 are partial (28%) and 379 are missing (58%). "About 40%" counts partial
features as progress. The audit is a reading of the code, not a test of every feature.
Work is paused.

## Workspace Layout (8 Members)

- `packages/contracts` (`caps: []`) — Pure typed wire boundary with `@derive(std.Json)` codecs (`ThreadCommand`, `DomainEvent`, `ThreadProjection`, `CommandReceipt`, `OutboxEffect`, `OrchestratorSnapshot`, settings).
- `packages/providers` (`caps: [.Env, .Fs, .Process]`) — Capability-first provider registry (`claude`, `codex`, `opencode`, `pi`), local `PATH` probing (`which`), permission flag mapping, and mid-thread handoff context builder.
- `packages/git_ops` (`caps: [.Fs, .Process]`) — Worktree exclusivity checks for rewind safety, workspace existence check, branch naming, and `git status --short`.
- `packages/orchestrator` (`caps: [.Clock, .Db, .Fs, .Process]`) — Event-sourced `EventSink` committing events, projections, idempotent receipts, messages, steps, and lane-separated outbox effects (`ProviderCall`, `Control`, `Checkpoint`), plus crash recovery, compaction, step retention (`inline_work_output`), and durable JSON snapshot persistence (`.blood-t3/state.json`).
- `packages/client_runtime` (`caps: []`) — Shared multi-environment client state runtime with strict per-environment settings isolation and sequence-deduplicated event application.
- `apps/server` — Compiled CLI & newline-delimited JSON-RPC server (`dist/blood-t3`).
- `apps/tui` — Compiled interactive `pkg/tui` control plane (`dist/blood-t3-tui`), launched by `dist/Blood T3.app`.
- `apps/http_server` — Compiled HTTP/1.1 JSON-RPC server (`dist/blood-t3-http`) built with `@derive(http.Api)`.

## Native macOS Artifacts

- `dist/blood-t3` — CLI (`status`, `check-providers`, `threads`, `new`, `send`, `switch`, `stop`, `archive`, `rewind`, `events`, `drain`, `compact`, `prune`, `git-status`, `demo`, `stdio`).
- `dist/blood-t3-tui` — Interactive terminal UI control plane.
- `dist/blood-t3-http` — HTTP/1.1 RPC server on port `8787` (`GET /health`, `GET /threads`, `GET /events`, `POST /commands`, `POST /drain/control`).
- `dist/Blood T3.app` — Launchable macOS bundle containing all three binaries and launching `blood-t3-tui` in Terminal.app.

## Verification

```sh
blood check
blood test
blood build t3_tui.main -o dist/blood-t3-tui --release
blood build t3_http.main -o dist/blood-t3-http --release
blood build server.main -o dist/blood-t3 --release
```

Regression scripts (run after building into `dist/`):

```sh
sh scripts/verify_cli.sh dist
bash scripts/verify_concurrency_and_stream.sh
sh scripts/verify_mcp_http.sh
sh scripts/verify_pty.sh
```

## Environment

- `BLOOD_T3_STATE_DIR` — state directory for the CLI, TUI, desktop and HTTP server.
- `BLOOD_T3_HTTP_PORT` — HTTP server port (default `8787`, loopback only).
- `BLOOD_T3_AUTH_TOKEN` — require a bearer token. Without it the HTTP server refuses browser-originated requests.
- `BLOOD_T3_<PROVIDER>_BIN` — override a provider executable.

## Known limits

- `rewind` records the request only. It does not restore files or messages.
