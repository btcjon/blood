# blood-pi: full parity with pi 1.12.0

Source: four audits run 2026-12-31 against a local stub model. Done means: behaves like pi in a side-by-side test.

## Excluded (with reason)
- Claude Pro/Max sign-in: Anthropic limits plan tokens to its own apps.
- Windows: cannot be built or tested on this Mac.
- SDK: pi's is a Node library; blood-pi's programmatic surface is `--mode rpc`.
- Live checks of providers without an account: built and stub-tested, marked unverified.

## Track A: models, providers, context (provider, stream, new models.blood, compaction, login)
- models.json: custom providers/models, baseUrl, headers, apiKey (`!cmd`, `$VAR`), compat, modelOverrides, thinkingLevelMap, costs, limits, samplingParams
- auth.json: `!cmd`, `$VAR`, per-credential env, PI_CODING_AGENT_DIR; ANTHROPIC_AUTH_TOKEN / OAUTH_TOKEN
- Anthropic: keep thinking signature with tool calls; adaptive thinking on newer models; model max output
- 300 s timeout; keys out of argv and URLs; private temp files
- Prompt caching; usage (incl. cache) and cost; stream_options.include_usage
- Default thinking medium, clamped per model; thinkingBudgets
- OpenAI Responses API with reasoning replay
- Missing providers; model catalog with real windows and prices; --list-models table
- llama.cpp and /llama; virtual models
- Compaction entry format, file lists, split turns, per-model windows and overrides

## Track B: tools, resources, MCP (tools, mcp, codemode, resources, packages, ansi themes)
- Security: untrusted project .pi/mcp.json and project resources must not run or load
- --tools / --no-tools / --exclude-tools / --no-builtin-tools / defaultTools control declared tools; grep, find, ls declared
- edit `edits[]`; bash timeout and truncation; grep/find/ls options; read images, caps, no line numbers
- Tool environment PI_* variables; shellPath, shellCommandPrefix
- Skills listed in the system prompt; ~/.agents/skills, project .agents/skills, nested folders; /skill location
- Prompt template arguments ($1, ${1:-x}, ${@:2}, quoting); skills/prompts settings arrays
- MCP: exposure, resources, images, persistent server, mcp.json commands (list/add/remove/login/logout), OAuth, /mcp
- Code mode: exit_code, store/load, searchTools, describeTool, image, models, options, auto-on for MCP
- Themes by name from themes folders and packages; system theme

## Track C: extensions (extensions, interop)
- Native loading even when official pi is installed
- Persistent host; relative imports and node_modules
- Built-in tool override, tool_result, tool_call input changes, terminate
- Events: agent_*, turn_*, message_end, input, before_agent_start, context, user_bash, session_*
- API: sessionManager, appendEntry, sendMessage, sendUserMessage, getCommands, tool control, flags, shortcuts, ctx.model, providers
- UI: dialogs, status, widgets, footer, editor, renderers, custom

## Track D: CLI, modes, settings, sessions (main, rpc, settings, session, pi_session, types, commands)
- -c picks newest session; session file names like pi; model_change and thinking_level_change entries
- -r picker on a terminal; session flag validation
- PI_OFFLINE still calls the model
- Tools run without approval by default, as pi (--approval still restricts)
- Context files: agent dir, parents, cwd; SYSTEM.md, APPEND_SYSTEM.md; --system-prompt reads a path; full system prompt
- Project trust for .pi settings and SYSTEM.md
- Piped/redirected output uses print mode; multiple messages are separate turns
- RPC: parse errors, full event stream, compaction/queue/bash events, result shapes; JSON error stopReason
- Exit codes; all settings keys; warn on invalid settings; bad thinking level warns

## Track E: interactive screen (tui, input)
- Bracketed paste keeps one draft; `!` / `!!` run the shell; Ctrl+C clears then exits; Ctrl+D exits only when empty
- Running tools: live output, Esc aborts, typing not frozen
- Project trust prompt; no approval prompt by default (as pi)
- Editor: word/yank/undo/jump keys, Shift+Enter (extended keys), wrapping and tall drafts, `@` file search, Tab path completion, history across restarts
- Markdown and syntax highlighting; Ctrl+O expands tool output; full footer
- Queue list and Alt+Up; model selector, Ctrl+L, argument completion; /settings menu; /scoped-models editor
- /resume picker (search, scope, sort, rename, delete); /tree (search, filters, folding, labels, edit message, branch summaries, Esc Esc)
- Image paste (Ctrl+V), Ctrl+X, Ctrl+Z; full keybindings.json; /debug; PageUp pages; mouse and transcript search
