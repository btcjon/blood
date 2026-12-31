# Parity plan: blood-grok vs Grok Build 2.0.15

Audited 2026-12-31 from the installed program (`grok --help`, `grok help <command>`,
`grok inspect`, `~/.grok/docs/user-guide`).

Goal: everything Grok Build does **on this Mac** works in blood-grok with an xAI sign-in.

## Excluded, with the reason

| Feature | Reason |
|---|---|
| Cloud agents, `cloud`, `env`, `worker`, `automations`, `team`, `dashboard`, `persist`, agent-host, relay/`serve`/`leader` | Run on Grok Build's (Cursor's) servers; an xAI sign-in cannot reach them |
| `clone` (Grove file system), Grove worktree commands, `bedrock`, `trace`, `feedback`, telemetry, `update`, `setup` | Belong to their service or installer |
| `login`/`logout` of Grok Build, `--oauth`, `--restore-code` | blood-grok signs in with `pi auth login xai` |
| Voice, `/imagine-video`, Grok Build's exact screen design | Proprietary service or look; blood-grok keeps its own screen |

## Status

Checked 2026-12-31. "Done" means built and covered by a test in `tests/`.

### Done

- Rules, skills, commands, agents, plugins (Grok, Claude, Cursor, project), folder trust
- MCP servers from every config file; large tool sets are searched on demand; tool lists cached
- Hooks: SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, PostToolUseFailure, Stop, SessionEnd
- Allow, ask and deny rules from flags, Grok config and Claude settings
- Tools: read, write, edit, shell, grep, find, ls, web_search, x_search, web_fetch, image_gen,
  subagents (built-in and custom types), todo list, ask user, background commands, memory
- Headless flags and output formats (plain, json, streaming-json, stream-json), JSON schema
- Commands: inspect, models, sessions, export, memory, mcp, plugin, worktree, doctor, du,
  completions, version, whoami, agent stdio (ACP, for editors)
- Slash commands, including /goal, /loop, /btw
- Sandbox profiles (macOS seatbelt), worktrees

### Not at parity

| Gap | Effect |
|---|---|
| MCP servers that need a browser sign-in (OAuth) | They do not connect |
| An MCP server is started again for each tool call | Servers that keep state lose it between calls |
| Workflows (`/workflow` scripts) | Not available |
| LSP tool | Not available (no language server is configured on this Mac) |
| Hook events Notification, PreCompact, PostCompact, PermissionDenied, Subagent*; hooks written in TOML | Those hooks do not run |
| A hook answering "ask" | The call is blocked instead of prompting |
| Subagents run one at a time, in the foreground | Slower on wide jobs |
| "auto" permission mode and saved per-project grants | Use ask, always-approve, or rules |
| Memory is plain notes, not Grok's searched memory | Simpler recall |
| `/loop` is a background shell loop | Results land in the task log, not the chat |
| Screen design, status line, key bindings, themes | blood-grok keeps the blood-pi screen |

## Side by side, 2026-12-31

Both programs on grok-4.7 through the same relay to api.x.ai, fresh folder and settings per run,
all tools approved (`tests/side_by_side.py`). 16 small tasks, one round on the final build:

| | blood-grok | Grok Build 2.0.15 |
|---|---|---|
| Passed | 16/16 | 16/16 |
| Total time | 140 s | 292 s |
| Model requests | 53 | 64 |
| Input tokens | 155k | 1,334k |

An earlier three-round run scored 47/48 and 48/48; the failure was a shell command with no time
limit, since fixed. Grok sends a much larger prompt and tool list, which explains most of the
token and time difference. The tasks are small; they do not show how the two compare on long work.
