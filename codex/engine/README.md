# blood-engine

The Blood replacement for the Codex engine (see ../ENGINE_PLAN.md). Phase 0: sign in
with ChatGPT and stream one reply. It uses OpenAI's official flow for open-source and
locally hosted apps, and the public `api.openai.com/v1` API.

    blood-engine login            # opens your browser; you approve once
    blood-engine models
    blood-engine ask "say hello"  # streamed reply, uses your ChatGPT plan
    blood-engine logout [--forget]

Tokens are kept in `~/.config/blood-codex/auth.json` (owner-only). It never reads
Codex's files.

Build: `blood build . -o blood-engine`. Test (fake server, no network or browser):
`python3 tests/fake_openai_test.py`.
