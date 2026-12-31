# Source conversion packet: first slice

Status: **first slice checked and smoke-tested; conversion workflow incomplete**.

The intended CLI entry point is:

```text
blood-rea-craft-cli conversion-discover <source-root>
blood-rea-craft-cli conversion-packet --target "T3 Code" --revision v0.1.17 [--repository https://example.invalid/repo] [--root source-root] [--prior packet.json] [--query sidebar] <explicit-source-file>...
blood-rea-craft-cli conversion-handoff packet.json
blood-rea-craft-cli conversion-scaffold packet.json <new-output.blood>
```

`conversion-discover` emits path-only JSON, grouping each path by parent directory without reading file contents. It skips child symlinks, hidden paths, common generated directories, secret-like names, and unsupported extensions; it limits traversal to depth 4, 250 directories, and 1,000 paths and reports truncation or listing errors. The explicit root may itself resolve through a symlink. Ordering is filesystem-dependent, and `Fs.list` loads each directory's entries before applying the output cap, so an exceptionally large single directory is not memory-bounded. Discovery is a shortlist, not complete source coverage.

`conversion-packet` emits a versioned JSON packet with one independently searchable row per explicitly supplied source file and a priority-ordered review queue. Each row records its parent group path, read status and observed markers, an inferred Blood destination and priority, unassessed implementation and test status, and up to 50 lexical single-line JS/TS import hints with line numbers. The import scan is deliberately incomplete; it is not a full parser or dependency resolver. Secret-like or URL-like import strings are omitted, but paths and import specifiers can still be sensitive and must be reviewed. Priorities are path-based heuristics, not verified dependency ordering. `--prior` merges a matching target and revision: untouched rows remain, refreshed rows reset to unassessed, and duplicate paths collapse. The command is bounded to 100 incoming files and skips text files larger than 1 MiB. Query-filtered output is a view, so use unfiltered output as the next `--prior` packet.

With `--root`, the tool resolves supported relative JS/TS import literals only to canonical existing files inside that source root. Missing imports, package aliases, parent escapes and symlink escapes remain explicitly unresolved. Resolution is lexical, does not verify behavior, and does not cover every TypeScript/module-resolution rule. A prior packet with a nonempty source root must use the same root; older packets with no root remain readable. Never redirect incremental output onto the same `--prior` file: the shell would truncate it before the program reads it.

`--repository` optionally records an HTTPS source location for agents that cannot access the local checkout. URLs containing userinfo, query strings, fragments, or whitespace are rejected; review the entire URL and path yourself before sharing because the program cannot detect every possible secret. A prior packet with a nonempty repository must use the same URL; older packets without one remain readable.

An incremental merge is limited to 1,000 distinct source items, matching the handoff limit. Larger inventories must be split into smaller packets. A focused 1,000-plus-one fixture verified that the command fails without emitting an unsupported packet.

`conversion-scaffold` creates one deliberately incomplete Blood starting point and behavior-test TODOs using exclusive creation; it refuses to overwrite an existing output. Full source files are not embedded. The current scaffold is a placeholder, not a semantic translation. Detailed dependency resolution, interface extraction, incremental content-change detection, meaningful generated parity tests, a UI, and broader error-path coverage remain unimplemented or unverified. Treat the packet as project data.

`conversion-handoff` emits JSON review batches in queue order, one per source item. Each batch contains its source evidence path and import-line references, lexical dependency hints with their resolution status, an inferred Blood destination, proposed implementation and test steps, and explicit unknowns. These are starting points for an agent, not verified feature behavior or executable acceptance tests.

Validation: `blood check --offline apps/cli` and `blood test --offline pkg/conversion` passed with Blood 0.0.26. A bounded serial CLI test read the public T3 v0.1.17 `Sidebar.tsx` and `ChatComposer.tsx`, merged two rows containing 100 capped import hints, generated two evidence-referenced review batches and a new scaffold, and confirmed a second scaffold export refused to change the existing output. A discovery smoke test verified exclusions in a synthetic tree and found 414 path-only records in the public T3 chat component directory, without truncation. A synthetic resolution fixture verified ordinary relative imports and refusal of parent/symlink escapes. Incrementally refreshing an older eight-file T3 packet resolved 174 root-contained relative import hints and retained 109 unresolved; another smoke test verified old-packet repository metadata and rejected userinfo/query URLs without echoing them. The live REA app bundle and scheduler were not changed.
