# Parity plan: blood-engine vs official Codex 0.180.0

2026-12-31. Replaces the phase table in ENGINE_PLAN.md.

## Audit

Measured by driving the installed `codex` against a local scripted model and by dumping
its protocol (`codex app-server generate-ts`).

- Protocol: 114 client requests, 10 server requests, 90 notifications. Our screen uses about 75.
- Tools sent to a model: `exec_command`, `write_stdin`, `view_image`, `request_user_input`,
  `web_search`, subagent tools (`spawn_agent`, `send_input`, `wait_agent`, `resume_agent`,
  `close_agent`), goal tools (`create_goal`, `get_goal`, `update_goal`). File edits go through
  `apply_patch`.
- Context sent: instructions, permissions text, skills list, AGENTS.md, environment block.
- Request: `store:false`, `stream:true`, full history, `include: reasoning.encrypted_content`,
  `prompt_cache_key`, `reasoning`.
- Sandbox: `/usr/bin/sandbox-exec` with a deny-by-default policy.

Blood has today: the screen, and the engine's sign-in, model list and one text reply.

## Scope

| Area | Build | Proof against `codex` |
|---|---|---|
| Protocol server | `blood-engine app-server`: initialize, thread/*, turn/*, item events, approvals, user input | same scenario, compare event sequence |
| Agent loop | history, streaming, function calls, reasoning items, retries, usage, interrupt, steer | same scripted model, compare requests and events |
| Shell | `exec_command`, `write_stdin`, PTY, background sessions, output limits | same commands, compare tool output |
| Edits | `apply_patch` (tool and shell heredoc), file change items, turn diff | same patches, compare resulting files and messages |
| Sandbox | read-only, workspace-write, full access, network off, writable roots | same escape attempts, compare allowed/blocked |
| Approvals | policies never/on-request/untrusted, escalation, prefix rules, "for session" | same prompts, compare what asks |
| Context | config.toml, profiles, `-c`, AGENTS.md, skills, environment | compare what reaches the model |
| Sessions | save, list, resume, fork, rename, archive, delete, rollback | same steps, compare results |
| Compaction | manual and automatic | compare events and later history |
| Tools | plan, images, web search, MCP (stdio and HTTP), goals, subagents, review | same scenarios |
| Settings | model, effort, permissions, features, account, rate limits | screen checks |
| Hooks | session start, prompt submit, pre/post tool, stop | same hook scripts |
| Command line | `exec`, `resume`, `review`, `login`, `logout`, `mcp list` through blood-engine | compare output and exit codes |

## Cannot be matched on this route

OpenAI's plan-usage preview blocks image generation, file search, Code Interpreter,
computer use, hosted apps/connectors and audio. Codex cloud, remote control, voice, the
plugin marketplace and the desktop app belong to OpenAI's program. The engine answers
those requests with a clear "not available" message.

## Order

1. Core: protocol server, agent loop, shell, apply_patch.
2. Sandbox and approvals.
3. Context, sessions, compaction, images, MCP, web search.
4. Goals, subagents, review, hooks, command line.
5. Side-by-side tests, then a report.

The official `codex` stays the default. The engine is chosen with `--engine blood`.

## Status (2026-12-31)

All five orders are built. Every check uses a scripted fake model; no real OpenAI model has run
yet (the engine has not been signed in).

Side by side with `codex` 0.180.0 (`scripts/parity/compare*.py`) covers every row of the Scope
table: core loop, shell, patches and turn diff, approvals, sessions, compaction, images,
questions, MCP, goals, subagents, review, settings, hooks, web search and the command line.
MCP over HTTP and sign-in are checked against fake servers in `engine/tests/`.

Measured on this Mac (Apple M2), median of 10:

| | codex | blood-engine |
|---|---|---|
| `--version` | 86 ms | 4 ms |
| one `exec` turn, fake model | 428 ms | 28 ms |
| `app-server` memory after 20 turns | 123 MB | 9 MB |

Model speed is the same: these numbers are program overhead only.

Known differences:

- `update_plan` is always offered.
- Tools are sent flat (the plan route has no tool namespaces), and codex's private
  `goal_objective` item is not sent.
- `list_agent_models` lists the account's models; `codex` lists its built-in catalogue.
- No unread markers (`readState`), which only the desktop app uses.
- `resume` and `fork` without a session list the saved ones instead of showing a picker.
- System skills are the ones an installed `codex` has written to `$CODEX_HOME/skills/.system`.
- Some warning texts differ.
- Not built: `agents`, `plugin`, `app`, `remote-control`, `update`, `debug`, `exec-server`,
  `queue`, `migrate-*`, `mcp login`/`logout`. Most of these belong to OpenAI's program.
- Not available on this route: see "Cannot be matched".
