# Full parity plan (original T3 Code v0.1.17 -> Blood T3)

Audit of 2026-12-31, from reading both source trees. The five tables beside this file list
every feature with its status. Areas overlap a little, so some features appear twice.

| Area | Features | Have | Partial | Missing | Hosted |
|---|---|---|---|---|---|
| Providers and models | 83 | 6 | 20 | 57 | 0 |
| Settings pages | 202 | 11 | 16 | 175 | 0 |
| Chat and composer | 107 | 6 | 31 | 70 | 0 |
| Sidebar, panels, navigation | 147 | 8 | 30 | 109 | 0 |
| Git, work screens, services | 121 | 4 | 23 | 84 | 10 |
| Total | 660 | 35 | 120 | 495 | 10 |

Rules: a phase is done when its items work, are tested, installed and committed. Nothing is
faked: what the toolkit cannot do is marked so here. "Hosted" items need T3's own service and
are out of scope.

## Phase 0: broken or blocking daily use
- [x] Stop on Codex or Grok saved the raw log as the reply
- [x] Sidebar: newest first, scrolls, delete thread, no empty threads saved
- [x] Transcript: whole history, scrollable
- [x] Composer: multi-line (Shift+Enter) with keyboard choice in menus; was: multi-line (Shift+Enter), keyboard choice in @ and / menus
- [x] A failed turn keeps the partial reply
- [x] A disabled provider cannot be chosen or run
- [x] MCP servers are passed to Claude and Codex (not Grok; Codex skips servers with a token)
- [x] View toggles survive a restart
- [x] More than one thread can run at once

## Phase 1: chat and composer (chat.md, high then medium)
Tool cards with output and diffs; questions with answers; plan view; queue and steer;
Markdown (links, lists, tables, quotes, italics); images and paste/drop; copy; retry, edit,
fork, rewind; Codex and Grok session resume; skills.

## Phase 2: git and pull requests (work.md)
Done: commit with file choice and typed message, push, pull, create PR, switch and create
branches. Left: a written-for-you message, worktree before first send; PR detail with diff, comments, checks; open a PR in a thread.

## Phase 3: providers and models (providers.md)
Instances (add, remove, rename, colour); binary path, arguments, environment, config home;
custom, hidden and ordered models; favourites and search; effort and other options; sign-in
and sign-out; Codex approvals and streaming; other drivers.

## Phase 4: sidebar, panels, shortcuts (navigation.md)
Status badges and notifications; context menus; projects; pin, snooze, settle; default
shortcuts; command palette; tabbed right panel; file tree and editor; diff viewer; terminal.

## Phase 5: settings pages (settings.md)
The 14 absent pages and missing controls, settings search and project overrides.

## Phase 6: the rest
Import of projects and conversations, workflows, scheduled tasks, onboarding, remote
environments, updater.

## Phase 7: side-by-side tests
The same scripted tasks in both apps, in the background, with isolated data.
