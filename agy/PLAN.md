# blood-agy: rewrite plan

Status: not started. Written 2026-12-31.

## Blocker

The Antigravity account on this Mac returns HTTP 403: "This service has been disabled in this
account for violation of Terms of Service." First seen in `~/.gemini/antigravity-cli/log` on
2026-12-29 08:02. Login, `models` and `session/new` still work; prompts do not.
Appeal: https://antigravity.google.com/appeal (owner only). Cause: unknown.

## What it is

A fast Blood terminal client for Google's `agy`, talking to the official `agy acp` server.
`agy` keeps doing the model calls, tools, sandbox and sign-in. blood-agy draws the screen.

## Why not a full rewrite

Google's terms (clause 6, https://antigravity.google/terms):

- Allowed: a third-party UI over ACP, or headless mode, on the unmodified harness.
- Forbidden: using its OAuth tokens in other software outside the official runtime; modifying or
  bypassing the runtime; using the harness as a raw model proxy.

So blood-agy never reads, copies or sends Google tokens.

## Rules

- Clean room: public docs and observed behavior only. No binary internals. REA Craft stays in
  clean-room mode.
- Never pass `--dangerously-skip-permissions` by default.
- Own name and look; say it is unofficial.

## Observed (agy 1.6.x, this Mac, load about 8 to 11)

| Item | Result |
|---|---|
| Program | 300 MB Mach-O arm64, Go |
| `agy --version` | 0.09 s, 136 MB |
| ACP `initialize` | 0.07 s |
| ACP `session/new` done | 0.96 s after start |
| `agy acp` memory, one session | 216 MB, plus an `ssh` child (likely from an MCP server, unchecked) |

ACP: protocol 1. Sessions load, resume, list, fork, close. Prompts take text, image, audio, files.
Modes: default, accept-edits, auto, plan. Options: model, thought_level, mode.
Updates seen: config_option_update, available_commands_update, usage_update, agent_message_chunk.

Not yet seen: tool call updates, permission requests, thinking chunks, plan updates, cancel.
Take their shapes from the public ACP spec, then confirm on the real server once unblocked.

Other useful surfaces: `agy -p --output-format stream-json`, `agy usage --json`,
`agy models`, `agy conversations list`.

## Speed: what to expect

`agy` still runs, so its 216 MB stays. blood-agy adds a few MB (blood-cc is about 3 MB in direct
mode). No speed or memory gain over `agy`'s own screen is claimed until measured (phase 5).

## Design

    terminal  <->  blood-agy (Blood)  <-- JSON-RPC lines on stdin/stdout -->  agy acp  <->  Google

| File | Job |
|---|---|
| `acp.blood` | start the child, send requests, match replies, decode updates |
| `session.blood` | transcript and turn state, pure and testable |
| `permissions.blood` | Allow / Deny box; deny if unsure |
| `main.blood` | screen and keys, taken from blood-cc |
| `cli.blood` | flags, slash commands, pass `agy` subcommands through unchanged |
| `tests/stub_acp.py` | stand-in server, so tests need no account |

Sign-in stays with `agy login`.

## Phases

1. **Wire.** `acp.blood` and the stub. Done: a scripted prompt streams text; a broken line, a
   child exit and an error reply are each shown, not hung.
2. **Screen.** Port the blood-cc screen: stream, multiline input, Esc stops a turn, Ctrl+C twice
   quits. Done: PTY tests pass.
3. **Permissions and tools.** Tool cards, Allow / Deny, modes on Shift+Tab. Done: deny leaves the
   file unchanged in the stub test.
4. **Sessions and commands.** Resume, list, fork, model and effort picker, agent's slash commands,
   `!` shell, `-p` handed to `agy` as is.
5. **Real checks** (needs the account back). Confirm the unseen shapes, run side by side with
   `agy`, measure start time and memory.

Phases 1 to 4 need no Google account. `-p` and subcommands pass straight to `agy`.

## Open questions

- What caused the block, and will the appeal succeed?
- Is the `ssh` child from the `executor` MCP server, and what does it cost at start?
- Does the screen need anything `agy acp` does not offer (rewind, agent view, remote control)?
