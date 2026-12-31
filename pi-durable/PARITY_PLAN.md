# Parity plan: pi-durable 1.6.0 (TypeScript) to Blood

Upstream: `@earendil-works/pi-durable` 1.6.0 (MIT) with `@earendil-works/chord` 1.6.0.
Basis: reading the compiled JS, `.d.ts` and README. Nothing was run, so every observable is a proposed test, not a recorded result.
Read in full: types, session, harness, SQLite storage. Read in part: chord delta, env, codemode, images. Not read: memory, JSONL and IndexedDB internals, the conformance suites (use them as a test source).

Paths are relative to the upstream `dist/`. `chord/` means chord `dist/`. Size: S (under a day of work, relative), M, L.

Status as of 2026-12-31: 12 done, 58 partial, 74 not started. "partial" means the common path works but some rules in the row are missing or untested.

## 1. Feature checklist

### A. Storage

| # | Behavior and non-obvious rules | Upstream | Observable | Size | Status |
|---|---|---|---|---|---|
| 1 | Open: create parent dir, set WAL, synchronous=NORMAL, autocheckpoint 1000, busy timeout 5000; writers use BEGIN IMMEDIATE; close runs wal_checkpoint(TRUNCATE) | chord/sqlite/node.js | PRAGMAs; no WAL left after close | S | partial |
| 2 | Versioned migrations: contiguous from 1, one transaction, newer version refused | chord/sqlite/migrations.js | `durable_schema.version`; open of v3 file fails | S | todo |
| 3 | Schema v1 and v2 (v2 rebuilds `tasks` to allow `sleeping`); optional table prefix | storage/sqlite/{schema,migrations}.js | `sqlite_master` text; v1 file upgrades | S | partial |
| 4 | Global ID space: `mintId` is in memory; `next_id` persists only with a stored batch | storage/sqlite/storage.js | IDs after reopen with unused mints | S | partial |
| 5 | Batch commit: several batches in one transaction, each checked against earlier ones; first refusal stops, earlier ones stay; one seq per stored batch; receipts after COMMIT | storage/sqlite/{storage,commit}.js | stored count, seqs, refused error | M | partial |
| 6 | ID claims: conversation, entry, document IDs are write-once (also inside a batch); task and submission may be rewritten, same type only | storage/sqlite/commit.js | refusal messages; `record_ids` | S | partial |
| 7 | Upsert net effect: last task/submission write per call wins; conversation/entry insert only; entry gets `commit_seq` | storage/sqlite/commit.js | row contents | S | partial |
| 8 | Record reads and filtered scans (status, kind, owner, background, abortRequested, requestId) | storage/sqlite/storage.js | result lists | M | partial |
| 9 | Keyset pages: entries default descending, others ascending; limit+1; cursor keeps order; order mismatch is a request error | storage/scan.js | pages and cursors | S | todo |
| 10 | Fork-aware entry read, scan and head-marker search: walk parents, upper bound min(upper, fork point), inclusive | storage/sqlite/storage.js | scans on nested forks | M | partial |
| 11 | Request errors fail only that read; any other storage error poisons the Session | errors.js, session/writer.js | later calls fail with SessionFailed | S | todo |
| 12 | In-memory storage with the same contract (test double) | storage/memory.js | conformance suite equal | M | todo |
| 13 | JSONL storage: `main.jsonl` commit markers plus sidecars, recovery of torn writes (optional, see section 2) | storage/jsonl/storage.js | files after crash and reopen | L | todo |

### B. Records

| # | Behavior and non-obvious rules | Upstream | Observable | Size | Status |
|---|---|---|---|---|---|
| 14 | Five record types with exact JSON shapes; absent means omitted, never null | types.d.ts | parsed record equality | M | partial |
| 15 | Root conversation is ID 1; `root()` creates it once, then returns it | types.js, harness/harness.js | record 1 | S | done |
| 16 | Built-in entry kinds pi.user/assistant/system/tool-result/reset/compaction; draft `head:"self"` becomes own ID | entries.js, session/transaction.js | entry records | S | done |
| 17 | Entry `edits` (omit/replace) targeting earlier entries | types.d.ts | stored edits; context result | S | partial |

### C. Session, transactions, commits

| # | Behavior and non-obvious rules | Upstream | Observable | Size | Status |
|---|---|---|---|---|---|
| 18 | One mutation line: transaction callbacks run one at a time, publications in line order | session/{session,writer}.js | interleaved commit order | M | todo |
| 19 | No table read after the first table write (`ReadAfterWrite`, also for `submit(tx)`) | session/transaction.js | error name | S | todo |
| 20 | Write order in a batch: conversations and entries in call order, then submissions, tasks, documents (retire after content) | session/transaction.js | write list | S | partial |
| 21 | Terminal task retires all its task-scoped documents in the same commit | session/transaction.js | `retired_at` | S | partial |
| 22 | `startedAt` set on first running, `endedAt` on terminal | session/transaction.js | task record with fake clock | S | partial |
| 23 | Group commit: queued commits share one storage call; at most 256 outstanding | session/writer.js | storage calls per N commits | M | todo |
| 24 | Deferred commits: only existing conversation "latest"/"initial" docs at same version; held in memory, stored by next commit touching the doc, a deadline, or close | session/session.js, writer.js | revisions on disk vs watch frames | M | todo |
| 25 | Commit listeners and post-commit cache adoption; adoption failure fails the Session | session/session.js | listener payloads | M | todo |
| 26 | Record and document cache with retention (600000 ms) | session/cached-storage.js | read counts | M | todo |
| 27 | Read-only mode refuses writes and task-running calls, stays usable | session/session.js, errors.js | ReadOnlySession | S | todo |

### D. Documents and deltas

| # | Behavior and non-obvious rules | Upstream | Observable | Size | Status |
|---|---|---|---|---|---|
| 28 | Document tokens: kind, scope, history, fork, initial, migrate, checkpointWhen; keyed families | documents.js | definition errors, initial value | M | todo |
| 29 | Address = (kind, scope, owner, key); at most one live incarnation; create is always a base | session/transaction.js, commit.js | refusals | S | todo |
| 30 | Delta ops `r s d a t p m`: apply without mutating the input; array `d` splices | chord/delta/apply-immutable-trusted.js | apply results on shared vectors | M | partial |
| 31 | Op recording/diff: what a change produces (append for string growth, splice, trim, reorder) | chord/delta/{tracker,diff}.js | stored delta JSON | L | partial |
| 32 | Pending ops merge (`a`+`a`, `s` replaces, `r` drops earlier); more than 10000 ops becomes one base | chord/delta/pending.js | op list length and kind | S | partial |
| 33 | Base vs delta: `checkpointWhen(value, ops, deltasSinceBase)`; unchanged doc writes nothing | session/transaction.js | revision kinds | M | partial |
| 34 | Version migration on load; upgrade stores a base even with no ops; delta must match previous version | session/transaction.js, commit.js | revision rows | M | todo |
| 35 | Current-only docs (not conversation scope, or history "latest"): a new base deletes older revisions; retire deletes all | storage/sqlite/commit.js | `document_revisions` rows | S | partial |
| 36 | Materialize: newest base at or before the point, then deltas ascending; as-of read of current-only is a request error | storage/sqlite/storage.js | values as of a seq | M | partial |
| 37 | Retired-incarnation lookup: newest by `created_at`; alive rule `created<=at<retired` | storage/sqlite/storage.js | find results | S | todo |
| 38 | `document.copy` writes a base from the source's pre-batch state; same kind/key/history/fork; source unchanged in that batch | storage/sqlite/{storage,commit}.js | copied revision | S | partial |
| 39 | `assignJson`: assign leaf by leaf so partial messages give append ops; never merge into `__proto__` | harness/json.js | ops per flush | S | todo |

### E. Forks

| # | Behavior and non-obvious rules | Upstream | Observable | Size | Status |
|---|---|---|---|---|---|
| 40 | Fork at entry: parent chain recorded, entries shared, not copied | session/forks.js, types | child scan | M | done |
| 41 | Doc fork policy: asOf from the conversation that owns the entry, at its commit seq; current from the direct parent; initial not copied; duplicate address errors | session/forks.js | child docs | M | partial |
| 42 | Same transaction may not both fork and change a source current-policy doc or source docs | session/transaction.js | error | S | todo |
| 43 | New task-owned conversation copies the owner's `pi.agent`; creation commit also makes live, inbox, usage, provider docs | harness/{harness,agent}.js | creation write list | S | partial |

### F. Tasks and scheduler

| # | Behavior and non-obvious rules | Upstream | Observable | Size | Status |
|---|---|---|---|---|---|
| 44 | Task definition with phases and abort handler; step is a checkpoint state machine | tasks.js, harness/scheduler.js | task record trace | M | partial |
| 45 | States pending, running, waiting, sleeping, completing, terminal; five outcomes; memos and restarts dropped at completing/terminal | types.d.ts, session/transaction.js | records | M | todo |
| 46 | Nothing runs until `resume()` (submit, wait, compact, abort, signal, waitFor* call it) | harness/harness.js | no status change before resume | S | todo |
| 47 | Open recovery: running to pending with restarts+1 (keep checkpoint and wake); abandonOnRestart tasks marked abort "restart" unless owner keeps them (tool in call/parked) | harness/scheduler.js | records after kill and reopen | L | partial |
| 48 | Clean close writes running to pending without counting a restart | harness/scheduler.js | restarts unchanged | S | todo |
| 49 | Restart limit: abort handler or non-built-in kind gives faulted {reason:"restart_limit"}; built-ins end themselves (salvage only at exactly the limit) | harness/scheduler.js, generation.js, tool.js | outcome after N kills | M | partial |
| 50 | Step guard: stop if closing, abort marked, or owner cancelled; uncaught throw is faulted; unchanged checkpoint (key-order-insensitive compare) is faulted "returned without durable progress" | harness/scheduler.js | outcome | M | todo |
| 51 | Definition resolve: missing, too old, migration failed give blocked; abort-marked blocked gives orphaned | harness/{scheduler,task-graph}.js | graph `blocked`, outcome | M | todo |
| 52 | Hot swap: new definition takes over at a phase boundary or reports `task_outdated` | harness/scheduler.js | report, version | M | todo |
| 53 | Abort handler runs once; no terminal outcome is faulted; cannot wait or sleep | harness/scheduler.js | outcome | S | todo |
| 54 | Ownership tree: task parent is owner task or conversation; background blocks traversal; child task not background and in owner's conversation; no new work under terminal/completing/abort-marked owner | session/transaction.js | refusals, graph | M | todo |
| 55 | Completing: terminal with live ordinary owned work waits; finalize pass goes bottom-up | harness/scheduler.js | order of terminal commits | M | todo |
| 56 | Cancellation cascade: abortRequested or non-completed outcome marks live non-background descendants; "restart" propagates only from restart-marked non-failed owner; request mark upgrades restart mark and clears restarts | harness/scheduler.js | marks per task | L | todo |
| 57 | Wait on tasks: failFast, allSettled, any; failFast aborts the other members and requires owned tasks; wait cycles rejected (wait plus ownership edges) | harness/scheduler.js | wake reason, errors | M | todo |
| 58 | Abort-marked waiter runs only after its live owned work ends (bottom-up) | harness/scheduler.js | dispatch order | S | partial |
| 59 | Sleep until time and/or signals; wake reason time, expired or signal; needs `until` or signals; consumed or expired key refused | harness/scheduler.js, signals.js | wake record | M | todo |
| 60 | Signal delivery: delivered, duplicate, invalid, closed, not_found; memo `pi.signal.<signal>/<key>`; past deadline marks expired; first listed unused key wakes and is consumed | signals.js | return value, memos | M | todo |
| 61 | Task runtime: commit re-reads and requires running and no abort mark; memo first-write-wins; abortOwned; outcomes of terminal tasks only | harness/{scheduler,context}.js | errors, records | M | todo |
| 62 | Timers: long delays split; host timer hook that fails falls back and is reported | timers.js | fake timer trace | S | todo |
| 63 | waitForTask, waitForIdle, settlement of completing work | harness/harness.js | resolve order | S | todo |
| 64 | Conversation abort: one commit marks live non-background tasks and withdraws queued inputs (keeps writes and onAbort "keep"), then waits idle; background option | harness/harness.js | single seq; submission states | M | partial |
| 65 | Live task graph view (kind, owner, status, phase, blocked) | harness/task-graph.js | frames | M | todo |

### G. Submissions, inbox, queueing

| # | Behavior and non-obvious rules | Upstream | Observable | Size | Status |
|---|---|---|---|---|---|
| 66 | Types input, write, continue; states queued, placed, done, unanswered | harness/submissions.js | records | M | partial |
| 67 | requestId is idempotent: returns the existing one; type mismatch throws; input entry kind may not start `pi.` | harness/submissions.js | same ID, errors | S | done |
| 68 | Display-only write (no model, head, edits) appends at once even when busy, unless a reset is queued | harness/submissions.js | entry order | S | todo |
| 69 | Busy: queue or ConversationBusy; idle with whenIdle reject: ConversationIdle; idle with queued items: queue, then run the final boundary | harness/submissions.js | errors, `pi.inbox` | M | partial |
| 70 | Boundary: writes first, then user items, each in ID order; steer all or first; followUp only at final boundary or with queued reset; stale-head write is unanswered "stale" | harness/inbox.js | entry order, reasons | L | partial |
| 71 | Abort submission: aborted, already_placed, settled, not_found | harness/submissions.js | result | S | done |
| 72 | notify: signal `pi.submission-settled` delivered in the settling commit | harness/submissions.js, signals.js | task wake | S | todo |

### H. Generation

| # | Behavior and non-obvious rules | Upstream | Observable | Size | Status |
|---|---|---|---|---|---|
| 73 | Phases prepare, request, retry, poll, tools, afterTools, finish, drain, yield (task v3); `nothing_to_answer` if last non-system message is not user or toolResult | harness/generation.js | checkpoint sequence | L | partial |
| 74 | Context build: newest head marker, latest edit per target, drop aborted/error/deferred assistants, tool results in call order, synthesize missing ones (fixed text), drop unmatched, hoist first system message | harness/context.js | message list | L | partial |
| 75 | Partial message into `pi.live` every partialIntervalMs, deferred | harness/generation.js, partial-changes.js | live ops | M | todo |
| 76 | Interrupted attempt (restarts set): partial becomes aborted assistant entry, then retry or "interrupted" | harness/generation.js | entries after kill mid-stream | M | partial |
| 77 | Retry: retryable errors only, attempt up to maxRetries (3), base 2000 ms, cap 60000 | harness/{generation,provider}.js | retry times | M | partial |
| 78 | Deferred provider results: poll, default 5000 ms, pollAt strictly increasing | harness/generation.js | poll times | M | todo |
| 79 | Overflow: compact once, then fail | harness/generation.js | task sequence | S | done |
| 80 | Run end: stop, length, or toolUse with no calls answers; onYield first decision wins and continues only with no queued user item or reset; turns reset | harness/generation.js | entries, run record | M | partial |
| 81 | maxTurns gives turn_limit; queued reset at post-tools boundary ends run "reset" | harness/generation.js | runFailure | S | done |
| 82 | afterRun tasks hold the run; inputs settle done first | harness/{generation,live}.js | settle order | M | todo |
| 83 | Run failure recorded in `pi.live`; `continue` reruns it and keeps failure info | harness/{generation,live}.js | runFailure, compactionFailure | M | partial |
| 84 | Provider session ID (uuidv7) per conversation; stream options | harness/provider.js | request params | S | partial |
| 85 | `pi.live` v3 doc: run, generation, tool slots, nested, compactions; base when no generation and nothing running; migration from older versions | harness/live.js | doc values and revisions | M | partial |

### I. Tools, parking, subagents

| # | Behavior and non-obvious rules | Upstream | Observable | Size | Status |
|---|---|---|---|---|---|
| 86 | Tool round: one task per call; sequential if settings or any offered called tool says so; unoffered calls get a result | harness/generation.js | task timing, results | M | partial |
| 87 | Resolve (model: tools, nested: callable), tool_unavailable, prepareArguments, validate, beforeTool (first block or sleep wins, throw blocks), revalidate | harness/tool.js | result diagnostics | M | partial |
| 88 | Intent before effect: execute checkpoint durable before the tool runs | harness/tool.js | seq order | S | done |
| 89 | Replay: rerun only if stored and current policy are "safe"; else cancel if woken, or "interrupted" failure | harness/tool.js | effect count after kill | M | done |
| 90 | Parking: exactly one of sleep or wait, no result fields, wait only on own tasks, wrapper must keep base park; else invalid_park; resume and cancel | harness/{tool,parks}.js | states, errors | L | todo |
| 91 | Streaming output with progress rate limit (100 KiB/s), sanitize control and ANSI sequences | harness/tool.js, chord/output.js | live frames | M | todo |
| 92 | Bounded result: 2000 lines or 50 KiB, head or tail retention on character and line boundaries, dropped byte/line counts, warn diagnostic; fallback to retained output | truncate.js, chord/output.js | content and counts | M | partial |
| 93 | afterTool, structuredOutput validation (nested: error; model: dropped and reported), `<harness>` diagnostics block, `data.diagnostics`, throw gives tool_error | harness/tool.js | entry bytes | M | partial |
| 94 | Controls only on completed: terminate (all calls must ask), addTools, handoff (last wins) | harness/{tool,generation}.js | next request, reset entry | M | todo |
| 95 | Nested calls: ID `<callId>/<key>`; positional keys, explicit after wake; key rules; same key needs same name and args; non-safe caller makes abandonOnRestart children; settle aborts live children first; error summary 500 chars | harness/tool.js | task IDs, `NestedCallDoc` | L | todo |
| 96 | Subagents: task-owned child conversation, wait on its work, abort cascade | harness/{tool,scheduler,context}.js | tree and results | M | todo |

### J. Hooks, extensions, registry, agent

| # | Behavior and non-obvious rules | Upstream | Observable | Size | Status |
|---|---|---|---|---|---|
| 97 | Extension = tools, sections, hooks, tasks, wrappers, namespace | harness/define.js, types.d.ts | registry snapshot | M | partial |
| 98 | Install replaces same name in place; duplicate task names rejected; built-ins fixed; snapshot failure fails Session | harness/registry.js | order, errors | M | todo |
| 99 | Hook chains per task type in extension order; throw reports `extension_error` | harness/{registry-reader,generation,tool,compaction}.js | call order | M | partial |
| 100 | Wrappers apply in order; throwing or renaming wrapper drops the target | harness/agent.js | tool list | S | todo |
| 101 | Agent resolution: extension list add/remove, unknown skipped, later name wins, tools filter order, callers, modelTools add (deferred, load order) | harness/agent.js | resolved agent | M | partial |
| 102 | `pi.agent` settings and configure (model, thinking, instructions, cwd, maxTurns, compaction); layered over harness settings | harness/{agent,harness}.js | doc revisions | M | partial |
| 103 | Host errors reported with fixed kinds (storage_failed, task_faulted, task_interrupted, and others) | harness/harness.js, types.d.ts | report list | S | todo |

### K. Prompt sections

| # | Behavior and non-obvious rules | Upstream | Observable | Size | Status |
|---|---|---|---|---|---|
| 104 | Sections rendered `<key>\n...\n</key>` unless tag false; key regex `^[a-z][a-z0-9_-]*$`; `instructions` appended last | harness/{prompt,agent}.js | system message bytes | S | partial |
| 105 | Replay of positional `pi.system` entries: set in place, null deletes, re-add appends; reorder is remove-all then add; throwing section keeps shown text | harness/prompt.js | pi.system entries over turns | L | partial |
| 106 | After a head marker with no later pi.system, write a full baseline and omit earlier system entries | harness/prompt.js | entry edits | S | todo |
| 107 | Tool set changes ride on the last planned entry; reorder is remove-all then re-add | harness/prompt.js | tool declarations per turn | M | todo |

### L. Compaction

| # | Behavior and non-obvious rules | Upstream | Observable | Size | Status |
|---|---|---|---|---|---|
| 108 | Policy layering; defaults reserve 16384, keepRecent 20000, background 32768; conversation enabled:false wins | harness/compaction.js | effective policy | S | partial |
| 109 | Triggers: manual, threshold (blocking above window minus reserve; background earlier), overflow | harness/{compaction,generation}.js | task triggers | M | done |
| 110 | Cut selection: walk back to keepRecent tokens; cut only at assistant or a user not before pending tool results | harness/compaction.js | firstKept ID | M | done |
| 111 | Summary request: fixed prompts, tool results cut to 2000 chars, thinking omitted, maxTokens min(0.8 reserve, model max); accept only clean stop with text | harness/{compaction,transcript}.js | request bytes | M | partial |
| 112 | Placement: blocking appends directly; otherwise write submission requestId `compaction:<taskId>`; beforeCompact hook can decline or supply | harness/compaction.js | entry head, data.reason | M | partial |
| 113 | Reset and handoff entries (head self) | harness/{harness,generation}.js | context after reset | S | done |

### M. Usage

| # | Behavior and non-obvious rules | Upstream | Observable | Size | Status |
|---|---|---|---|---|---|
| 114 | `pi.usage` buckets by `provider/model` and tool name, added once per appended assistant or result | harness/usage.js | doc values after retries and kills | M | partial |
| 115 | Harness.usage sums all conversations | harness/harness.js | totals | S | todo |

### N. Watch and views

| # | Behavior and non-obvious rules | Upstream | Observable | Size | Status |
|---|---|---|---|---|---|
| 116 | Watch primitive: snapshot then ordered change frames, slow consumer catch-up | chord/watch.js | frame sequence | M | todo |
| 117 | Conversation view: newest entries window (min 50, max 100 by default), `from`, `before` paging, overflow drops to min | harness/view.js | view JSON and ops | M | todo |
| 118 | View mounts pi.agent, pi.live, pi.inbox, pi.provider, pi.usage; ops prefixed `["docs",kind]` | harness/view.js | ops | S | todo |
| 119 | Document and record watches from Session/Harness | session/session.js, harness/harness.js | frames | M | todo |

### O. Execution env and built-in tools

| # | Behavior and non-obvious rules | Upstream | Observable | Size | Status |
|---|---|---|---|---|---|
| 120 | Env interface with Result values and fixed file/exec error codes | env/index.js | codes per failure | M | todo |
| 121 | Filesystem: `~` and `file://` paths, readers, noFollow, flush, rename, dir reader, temp files | env/node.js | env conformance suite | L | todo |
| 122 | Line scan and streaming UTF-8 decode without loading the file | env/{line-scan,decode}.js | offsets and totals | M | todo |
| 123 | Shell: `/bin/bash -c`, then bash on PATH, then sh; argv form without shell; process-group SIGKILL on abort/timeout; 100 ms stdio grace after exit; spill complete output to file past limits, with backpressure | env/node.js | exit code, spill bytes, no orphans | L | todo |
| 124 | File watching, native or polling, overflow and failed events | env/node-watch.js | change events | L | todo |
| 125 | `read`: offset/limit with JS slice rules, truncation and continuation diagnostics, long-line case, images, reread if file changed | tools/read.js, path-utils.js | output and messages | M | partial |
| 126 | `write` and `edit` serialized per canonical file in process | tools/{write,file-mutation-queue}.js | concurrent edit result | S | todo |
| 127 | `edit`: argument repair, exact then fuzzy match (NFKC, quotes, dashes, spaces), uniqueness counted in fuzzy space, no overlap, keep BOM and CRLF, unchanged lines preserved | tools/{edit,edit-diff}.js | file bytes and error text | L | partial |
| 128 | `edit` details: diff and unified patch (same algorithm as `diff` 8.0.4) | tools/edit-diff.js | patch bytes | M | partial |
| 129 | `bash` (and optional powershell): tail retention, spill path diagnostic, exit_code error result, timeout message, structured output | tools/bash.js | result | M | partial |

### P. Codemode

| # | Behavior and non-obvious rules | Upstream | Observable | Size | Status |
|---|---|---|---|---|---|
| 130 | `codemode` tool: run a JS script in a sandbox with `tools.*` as nested calls | codemode/codemode.js (needs external pi-codemode) | script result | L | todo |
| 131 | Replay journal: start data, results in delivery order, call counts; calls launch after count commit; divergence, version or VM change, and deadline end the run | codemode/codemode.js | journal docs after kill | L | todo |
| 132 | `store`/`load` doc, rewindable and fork-aware | codemode/codemode.js | doc values | S | todo |
| 133 | `models.*` as internal nested tools, max 4 in flight | codemode/models.js | usage, tasks | M | todo |
| 134 | Output format and token budget (10000), full text and images to temp files | codemode/output.js | content bytes | M | todo |
| 135 | Tool declarations section within 3000 tokens, by namespace | codemode/describe.js | section text | M | todo |

### Q. Tool search

| # | Behavior and non-obvious rules | Upstream | Observable | Size | Status |
|---|---|---|---|---|---|
| 136 | BM25 (k1 1.2, b .75) with exact-name, coverage, name x3, namespace x0.5 rules; tokenizer, stop words, naive stemming; ties keep order | search.js | ranked names | M | todo |
| 137 | `tool_search` tool: deferred tools only, limit 8, loads via addTools, replay safe | tool-search/tool-search.js | output text, modelTools | S | todo |

### R. Images

| # | Behavior and non-obvious rules | Upstream | Observable | Size | Status |
|---|---|---|---|---|---|
| 138 | Type sniff and dimensions from bytes; limits 2000x2000, 4.5 MiB base64, per-model override | tools/{image,image-processor}.js | detected type, errors | S | todo |
| 139 | Processor: EXIF rotate, resize, PNG/JPEG quality ladder, then 3/4 dimension steps; BMP to PNG | images/{index,fit,exif}.js, tools/image-processor.js | dimensions, type, notes (not bytes) | L | todo |
| 140 | `fit-images` afterTool hook: model-facing results only; omit with note on failure | images/fit.js | diagnostics | S | todo |

### S. Telemetry

| # | Behavior and non-obvious rules | Upstream | Observable | Size | Status |
|---|---|---|---|---|---|
| 141 | Spans pi.durable.submit and pi.durable.phase; events entry, submission, report, checkpoint, replay | harness/telemetry.js | span list with a test sink | S | todo |
| 142 | Metrics: reports, phase duration, active tasks; no-op by default | harness/telemetry.js | counters | S | todo |

### Cross-cutting (test support)

| # | Behavior and non-obvious rules | Upstream | Observable | Size | Status |
|---|---|---|---|---|---|
| 143 | External pi-ai behaviors: message types, scripted test provider, argument validation and coercion, retryable and overflow detection, token estimate, retry delay, streaming JSON parse, tool declarations | pi-ai (outside this package) | shared test vectors | L | partial |
| 144 | Injected clock, timers and fake models for deterministic side-by-side runs; kill at each commit seq and reopen | types.d.ts, testing/ | identical DB dumps | M | partial |

## 2. Do not port

| Item | Reason |
|---|---|
| IndexedDB storage | Browser API only |
| Cloudflare Durable Object SQLite adapter, `images/cloudflare`, remote codemode sandbox | Cloudflare platform only |
| Host `onWake` pattern for Durable Object eviction | Platform specific. Keep `wake` semantics if sleeping tasks need it |
| Photon WASM loading and Node image worker | Replace with a native image library; compare dimensions and notes, not bytes |
| `storage/store` (chord StoreStorage) and the `publishing` hook | Adapter for a JS host store |
| pi-schema static typing | TypeScript types. Keep the runtime validation and its error text |
| JS Proxy drafts for document changes | Language mechanism. Keep the op format and the ops produced |
| AbortSignal, Promise, macrotask, WeakMap, Symbol mechanics | Use Blood concurrency and cancellation; keep the observable ordering |
| PowerShell tool, Windows shell and WSL handling | Only if Windows is a target |
| JSONL storage | Judgement call. Not needed for SQLite file sharing; skip at first |
| QuickJS codemode (rows 130-135) | Decide before starting: needs a JS engine embedded in Blood |

## 3. Build order

Each stage ends with a side-by-side test. Row numbers refer to section 1.

| Stage | Content | Rows | Needs |
|---|---|---|---|
| 0 | JSON with JavaScript-equal encoding, UTF-16 string ops, delta apply; test harness with fake clock and models | 30, 32, 144 | none |
| 1 | SQLite storage; prove TS and Blood open each other's files | 1-12, 14, 35-38 | 0 |
| 2 | Session, transactions, documents, op recording, forks | 15-29, 31, 33, 34, 39-43 | 1 |
| 3 | Scheduler core: states, recovery, sleep, signals | 44-53, 59-63 | 2 |
| 4 | Ownership, waits, cancellation, task graph | 54-58, 64, 65 | 3 |
| 5 | Registry, extensions, agent resolution; pi-ai equivalents | 97-103, 143 | 2 |
| 6 | Submissions and inbox | 66-72 | 4 |
| 7 | Context, prompt sections, generation without tools, usage | 73-85, 104-106, 114, 115 | 5, 6 |
| 8 | Tools, parking, nested calls, subagents | 86-96, 107 | 4, 7 |
| 9 | Compaction and reset | 108-113 | 7 |
| 10 | Watches and views | 116-119 | 2 (live data from 7) |
| 11 | Env and built-in tools | 120-123, 125-129 | 8 |
| 12 | Tool search, images, telemetry | 136-142 | 8, 11 |
| 13 | Optional: file watch, JSONL, codemode | 124, 13, 130-135 | 11 |

## 4. SQLite compatibility contract

A database written by either side must open in the other.

### 4.1 Version and tables

- `durable_schema(singleton INTEGER PRIMARY KEY CHECK (singleton = 1), version INTEGER NOT NULL CHECK (version >= 0)) STRICT`. Current version 2. Insert `(1,0)` with OR IGNORE, then run migrations. Refuse a newer version.
- A prefix, if used, applies to every table and index name, matches `^[A-Za-z_][A-Za-z0-9_]*$` and does not start with `sqlite_`.
- All tables are STRICT. Copy DDL and index names from `storage/sqlite/migrations.js` exactly, including CHECKs (`json_valid(record)`).

| Table | Columns |
|---|---|
| durable_metadata | singleton (=1), next_id TEXT, next_seq INTEGER. Initial `(1,'2',1)` |
| record_ids | id PK, record_type: conversation, entry, task, submission, document |
| conversations | id, owner_conversation_id, owner_task_id, record |
| entries | id, conversation_id, head, commit_seq, record |
| tasks | id, conversation_id, kind, status, abort_requested 0/1, background 0/1, record |
| submissions | id, conversation_id, request_id (nullable), status, record |
| documents | id, kind, family 0/1, key_value, scope_kind, owner_id, created_at, retired_at, record |
| document_revisions | document_id, seq, kind base/delta, version, content. PK (document_id, seq) |

### 4.2 IDs and seq

- One ID space for all five record types. ID 1 is reserved for the root conversation, so `next_id` starts at `'2'`.
- On open `nextId = Number(next_id)`. Minting does not write. A commit with at least one stored batch writes `next_id = max(stored, highest claimed id + 1)` as TEXT.
- IDs may have gaps. Keep them within JavaScript safe integers (2^53-1).
- `next_seq` is read inside the write transaction. Each accepted batch takes one seq and increments it. A refused batch takes none.
- One writer process only. A second writer would mint the same IDs; task and submission rows of the same type would be silently overwritten.

### 4.3 Encoding

- `record` and `content` are `JSON.stringify` output.
- Indexed strings are stored JSON-encoded, **with quotes**: `tasks.kind`, `submissions.request_id`, `documents.kind`, `documents.key_value`. No key is stored as `""` (two quote characters) with `family=0`; an empty-string key is the same text with `family=1`.
- Lookups compare these as text, so escaping must match byte for byte: non-ASCII stays raw, control characters use `\n`-style or lowercase `\u00xx`, `/` is not escaped, lone surrogates become `\udxxx`.
- Status columns are plain strings. `request_id` is SQL NULL when absent.
- `owner_id`: session 0, conversation = conversationId, task = taskId.
- Readers must accept any key order. For byte-equal diff tests, reproduce JS order: integer-like keys first in numeric order, then insertion order.
- Numbers use JavaScript formatting (`1`, not `1.0`; exponent form past 1e21 and below 1e-6).

### 4.4 Record shapes

`?` means the property is omitted when absent.

```
Conversation {id, parent?:{conversationId,at}, owner?:{conversationId,taskId}}
Entry        {id, conversationId, kind, model?, data?, head?,
              edits?:[{target, action:"omit"|"replace", messages?}], byTaskId?}
Task         {id, conversationId, kind, version, input, trace?, links?, owner?,
              background, abortRequested, abortReason?:"restart", abandonOnRestart?:true,
              state, startedAt?, endedAt?, restarts?, memos?}
  state      pending|running {status, checkpoint, wake?}
             waiting   {status, checkpoint, on:[ids], policy:"failFast"|"allSettled"|"any"}
             sleeping  {status, checkpoint, until?, signals?:[{signal,key}]}
             completing|terminal {status, outcome}
  outcome    completed{result} | failed{error:{message,detail?},result?} |
             aborted{reason?,result?} | orphaned{reason} | faulted{error}
  wake       {reason:"time"} | {reason:"expired"} | {reason:"signal",signal,key} |
             {reason:"tasks",ended}
Submission   {id, conversationId, requestId?, trace?, notify?:{taskId,key},
              type:"input"|"write"|"continue", status, entry?, answer?, reason?, detail?}
Document     {id, kind, key?, scope, history?, fork?, createdAt, retiredAt?}
  scope      {kind:"session"} | {kind:"conversation",conversationId} | {kind:"task",taskId}
Signal memo  "pi.signal.<signal>/<key>" = {version,value,consumed?:true} | {expired:true}
```

Built-in task checkpoints and document values are also on-disk format: `pi.generation` v3, `pi.tool` v4, `pi.compaction` v1; docs `pi.live` v3, `pi.inbox` v1, `pi.agent` v1, `pi.provider` v1, `pi.usage` v1, `pi.tool.nested-call` v1. Resuming a half-finished run across implementations needs the same phase names and checkpoint fields (`harness/{generation,tool,compaction}.js`) and the same memo names.

### 4.5 Document revision rules

- `createdAt` and `retiredAt` are commit seqs and appear both in the record and the columns. Create and retire in one batch sets both. Retirement updates only `retired_at` and `record`.
- `content`: base = JSON of the value; delta = JSON array of ops. `seq` = the batch seq.
- Create is a base. A delta requires an earlier revision with the same `version`.
- At most one content command and one retirement per document per batch. A retired document takes nothing more. At most one unretired row per (kind, scope_kind, owner_id, family, key_value). No DB constraint enforces this; code must.
- Current-only = `scope.kind != "conversation"` or `history == "latest"`. A new base deletes all earlier revisions; retirement deletes all revisions.
- Rewindable documents keep all revisions. As-of value: newest base with `seq <= at`, then deltas with larger seq up to `at`, ascending.
- Current lookup: `retired_at IS NULL`, newest `created_at`. As-of lookup: `created_at <= at AND (retired_at IS NULL OR retired_at > at)`.
- `entries.commit_seq` is what an as-of fork uses to read documents.

### 4.6 Delta ops

`["r",value]` replace root. `["s",path,value]` set. `["d",path]` delete (splices arrays). `["a",path,string]` append. `["t",path,count]` drop `count` code units from the **start** of a string. `["p",path,start,deleteCount,items]` splice. `["m",path,perm]` reorder, `new[i]=old[perm[i]]`. Path segments are strings or numbers. Stored ops have inline paths (no wire path IDs). Reject prototype segments such as `__proto__` as upstream does.

`t` and all string lengths count UTF-16 code units, not bytes or code points. A port that stores UTF-8 must convert, including a cut that splits a surrogate pair.

## 5. Highest risks

1. UTF-16 and JSON differences (rows 30, 31; 4.3, 4.6): silent corruption of shared files.
2. Scheduler recovery, cancellation and completion (rows 47-58): behavior depends on commit order and only shows after a kill.
3. pi-ai and codemode live outside this package (rows 130-135, 143): their behavior is not specified by this source and needs its own inventory.

Not checked: Blood support for SQLite, concurrency, Unicode normalization and word segmentation. Check these before stage 1.
