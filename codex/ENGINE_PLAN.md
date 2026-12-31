# Blood engine plan

Status: proposed, 2026-12-31. Nothing here is built.

## Goal

Replace the official `codex` program under blood-codex with an engine written in Blood,
signed in with your ChatGPT plan.

## Sign-in: the official route

OpenAI documents this for open-source and locally hosted apps:
[ChatGPT plan usage](https://developers.openai.com/siwc/token-sharing-open-source)
([sign-in](https://developers.openai.com/siwc/token-sharing-open-source/sign-in),
[inference](https://developers.openai.com/siwc/token-sharing-open-source/models-and-inference),
[limits](https://developers.openai.com/siwc/token-sharing-open-source/preview-limitations)).

- Browser sign-in with PKCE. No secret and no partner key.
- First sign-in uses `client_id=dynamic_agent_client`, a stable host ID and our app name.
  OpenAI returns our own client ID.
- Callback on `http://127.0.0.1:<port>/auth/callback`.
- Tokens kept in `~/.config/blood-codex/`, mode 0600. We refresh them.
- Requests go to `https://api.openai.com/v1/responses` with `store: false`, `stream: true`
  and the full history. Not to `chatgpt.com/backend-api`.
- Never read `~/.codex/auth.json` and never present ourselves as Codex.
- A paid or remotely hosted version (for example inside Mia) needs OpenAI's interest form.
- It is a preview. OpenAI can change it.

## Design

The engine speaks the same protocol as `codex app-server`:

    blood-codex (screen, exists)  ->  blood-engine app-server (new)  ->  Responses API

- The screen and its tests work unchanged: point `--codex-bin` at the engine.
- Every engine feature can be compared with real `codex` against the same fake model server.
- The official `codex` stays the default until the engine passes.

## What can be reused from blood-pi

Agent loop, file and shell tools, MCP client, sessions, compaction, images, retries.

Missing in blood-pi: the Responses API (it uses Chat Completions and Anthropic Messages),
this sign-in, and any sandbox.

## Phases

Line counts are rough estimates.

| Phase | Builds | Done when | Size |
|---|---|---|---|
| 0. Proof | Sign-in, token refresh, model list, one streamed reply | A real reply arrives from Blood | ~800 |
| 1. Core | app-server protocol subset, shell, apply_patch, plan, approvals, interrupt | Existing screen tests pass on the engine | ~4,000 |
| 2. Sandbox | macOS seatbelt for read-only and workspace-write, network off | Escape tests match `codex` | ~1,000 |
| 3. Daily use | config.toml, AGENTS.md, profiles, resume/fork, compaction, images, MCP, web search | A week of your real work without falling back | ~3,000 |
| 4. Extras | Subagents, skills, review, goals, hooks | Side-by-side tests match | ~3,000 |

Phase 2 is the risky one: a weak sandbox lets model commands write where they should not.
Until it passes, the engine asks before every command.

Codex is open source (Apache-2.0), so its tool definitions and sandbox rules can be ported,
with attribution.

## What this route cannot do

Per the preview limits: image generation, file search, Code Interpreter, computer use,
hosted apps/connectors, `tool_search`, audio and transcription.
Codex cloud, remote control and voice also stay with the official program.
So parity means the local coding agent, not every `codex` feature.

## What you gain

| | Measured today | Blood engine |
|---|---|---|
| Memory | `codex app-server` with one thread: 97 MB | likely under 10 MB (blood-pi idles at 2 MB; not measured as an engine) |
| Program start | `codex --version` 74 ms | about 5 ms (`blood-pi --version`) |
| Model speed | same | same |

The gain matters mostly if you run many agents at once.

## Blocked or unknown

- A real model turn needs OpenAI usage. You said you were out until 2027-01-05.
  Everything else can be built and tested against the fake server.
- Phase 0 needs you to approve the sign-in once in your browser.
- Not verified: whether plan usage costs the same as in `codex`, and whether reasoning
  items can be carried between turns on this route.

## Recommendation

Build phase 0 only, then decide. It settles the two unknowns that could end the idea:
sign-in from Blood and streaming from the plan route.

## Status

2026-12-31: the engine is built past phase 0. Current state and measured numbers are in PARITY_PLAN.md. The estimates above are superseded. Not done: a real sign-in and a real reply.
