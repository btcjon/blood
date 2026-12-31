# blood-pi-durable

The core of [pi-durable](https://www.npmjs.com/package/@earendil-works/pi-durable) 1.6.0 in Blood: a durable agent run loop on SQLite. A process can be killed at any point and `resume` finishes the work. It uses the same database format as the original, so either one can open the other's file.

This is **not** full parity. See "Missing" below.

```sh
blood build . -o bpd --release
OPENAI_API_KEY=... ./bpd submit work.db "list the files here" --model gpt-4.1-mini
./bpd resume work.db
./bpd show work.db
```

`OPENAI_BASE_URL` points it at any OpenAI-compatible endpoint. `--provider scripted --model replies.json` replays fixed replies for tests. The tools run with your own permissions and ask for no approval.

## Works

Conversations and submissions (idempotent request IDs, follow-up and steer queueing), the generation and tool tasks (commands in one round run in parallel), forks, retry, crash recovery with a restart limit, abort between steps, reset, compaction (manual, threshold, background and overflow), document deltas, and the `read`, `bash`, `edit`, `write` tools.

Checked against the original by running both on the same scripted model and comparing every stored record (times, model names, token usage and temporary file names ignored). 21 scenarios match: plain and multi-turn runs, failed and retried model calls, a kill during a tool, each side continuing the other's database, several and parallel tool calls, a failing command, reset, forks, manual, threshold, background and overflow compaction, queued input after a crash, the file tools including fuzzy edits and their errors, truncated, missing and timed-out tool output, a host extension (custom tool, prompt section, blocked call, continued run), abort with queued input, and the turn limit.

It has not been run successfully against a live model: the only key to hand had no balance. The HTTP path was checked against a local stand-in server.

## Extending

Write one layer of the `Extension` service and provide it at your program's root. It can add tools and prompt sections, block a call, rewrite a result, and continue a run after an answer. `demo.blood` is a complete example (`--demo` turns it on).

## Missing

- A registry of several extensions, wrappers, and the hooks around model requests and compaction.
- Subagents and nested calls, parked tools, sleep and signals.
- Codemode, tool search, images, watches and views, telemetry.
- Streaming partial replies and deferred provider results.
- Providers other than OpenAI-compatible chat completions.
- Edit matching covers quotes, dashes, spaces and trailing space, not full Unicode NFKC.
- Documents are written as full values rather than delta ops (either is read).
- In-memory and JSONL storage.

`PARITY_PLAN.md` has the status of all 144 upstream behaviours.

## Measured

100 tool rounds, scripted model, one Mac: about 0.9 s and 13 MB here, about 0.4 s and 88 MB for the original under Node. About twice as slow, and about a seventh of the memory.

## Licence

MIT. Ported from `@earendil-works/pi-durable` and `@earendil-works/chord`, MIT, Copyright Earendil Inc.
