# Side by side, 2026-12-31

Both programs on grok-4.7 through the same relay to api.x.ai, with a fresh folder and settings per
run and all tools approved (`tests/side_by_side.py`). 19 small tasks, one round on commit d34f7e8.

| | blood-grok | Grok Build 2.0.15 |
|---|---|---|
| Passed | 19/19 | 18/19 |
| Total time | 76 s | 195 s |
| Model requests | 60 | 74 |
| Input tokens | 172k | 1,622k |

Grok's one miss (`workflow`) is by design, not a fault: its headless mode starts the workflow and
exits without waiting. blood-grok waits in headless mode.

An earlier round on commit 5385252 scored 18/19 for both: blood-grok's `workflow` task failed
because the model refused one subagent's instruction ("No. I won't reply with only that word."),
and the same task passed on d34f7e8.

The tasks are small. They do not show how the two compare on long work.
