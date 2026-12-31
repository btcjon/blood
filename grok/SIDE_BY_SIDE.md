# Side by side, 2026-12-31

Both programs on grok-4.7 through the same relay to api.x.ai, with a fresh folder and settings per
run and all tools approved (`tests/side_by_side.py`). 19 small tasks, one round on the final build.

| | blood-grok | Grok Build 2.0.15 |
|---|---|---|
| Passed | 19/19 | 18/19 |
| Total time | 94 s | 221 s |
| Model requests | 57 | 76 |
| Input tokens | 171k | 1,620k |

Grok's one miss (`workflow`) is by design, not a fault: its headless mode starts the workflow and
exits without waiting. blood-grok waits in headless mode.

The tasks are small. They do not show how the two compare on long work.
