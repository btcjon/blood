# Port mode: prove a Blood rewrite behaves like the original

Approved by JB 2026-12-31 (all five items). New package `pkg/port`, CLI `blood-rea-craft port …`, MCP tools `port.*`.

## Rule change
Inspection stays read-only. Port mode is different: it **runs** the original and the rewrite.
- Every compared run is inside a macOS sandbox (`sandbox-exec`): no network except 127.0.0.1, writes only in a
  throwaway folder, no reads of the real home (except paths the suite lists), no keychain, no window server
  (so nothing can pop up), cleared environment, fake `HOME`.
- `sandbox-exec` is Apple's deprecated but working tool. It lowers the risk; it is not a VM. Run only programs you trust.
- The porting loop's coding agent is **not** sandboxed: it is your own `claude`, with its own permissions.
- MCP `port.*` tools that run programs need the server started with `--deep`.
- The excluded list in COMPLETION_PLAN.md is unchanged.

## 1. Side-by-side runner
A suite is a JSON file: how to start each side, and cases. A case gives args, stdin, seed files, env, optional fake
HTTP routes, optional terminal screen mode with keys. Compared: stdout, exit code, files written, requests sent,
screen text. Paths and ports are normalised. Result per case with the first difference, saved to `results.json`.
Done when: tests show a matching pair passes, and wrong output, wrong folder, wrong file and wrong request each fail.

## 2. Earned feature list
`features.json` is built from the original's `--help` (flags, subcommands), its source map, and suite case names.
Status is computed, never typed: **proven** (all its cases passed on the current rewrite), **failing**, **untested**,
**stale** (rewrite changed since the run).

## 3. Source reading
TypeScript/JavaScript with the pinned TypeScript parser (declarations, imports, env reads, flags, URLs). Rust,
Python, Go and others with a line scanner (marked as lexical). Output `map.json`; `port about <name>` lists the
files and lines that matter for one feature.

## 4. Blood helper
`port check <dir>` runs `blood check`/`test` and adds a known fix to each error that matches the idiom book.
`port idioms <words>` searches it; `port learn` adds to it. Seeded from Blood's traps guide and our own mistakes.

## 5. One-command loop
`port loop <suite>`: build → compare → hand the failures and idioms to the coding agent → repeat until all cases
pass, no progress for two rounds, or the round limit. The suite is hashed: if the agent edits it, the run fails.

## Acceptance
`blood test` green; a real suite against `blood-claude-code` produces a feature list and results; loop proven with a
stub agent (and one small real `claude` run); no windows opened.
