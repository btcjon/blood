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

## Remaining work (2026-12-31)

Counted from the five tables after checking each `missing` row against the source (code reading only;
nothing built or run). This replaces the totals in the table at the top. Areas overlap a little.

| Area | Features | Have | Partial | Missing | Hosted |
|---|---|---|---|---|---|
| Providers and models | 83 | 14 | 21 | 48 | 0 |
| Settings pages | 202 | 15 | 30 | 157 | 0 |
| Chat and composer | 107 | 18 | 47 | 42 | 0 |
| Sidebar, panels, navigation | 147 | 31 | 48 | 68 | 0 |
| Git, work screens, services | 121 | 13 | 31 | 67 | 10 |
| Total | 660 | 91 | 177 | 382 | 10 |

### Still missing, high daily use (18)

Grouped by the effort column.

Small (1):
- Focus composer on thread open / type-to-focus / paste-to-focus (chat.md)

Medium (9):
- Codex session resume (providers.md)
- Environment-wide servers (all projects) (settings.md)
- Paste image / file into composer (chat.md)
- Project list as a first-class object (add without creating a thread, remove, archive) (navigation.md)
- Diff per turn / checkpoint / branch scope (navigation.md)
- Terminal: auto resize, mouse selection/copy, clickable links, add selection to chat, full scrollback (navigation.md)
- Link PRs to a thread; auto-link; sidebar PR badge (work.md)
- Migrate threads from T3 Code database (V1/V2) (work.md)
- Pair phone by QR over LAN/Tailscale (work.md)

Large (8):
- Codex approvals in UI (providers.md)
- OAuth sign in / out, client registration (settings.md)
- Agent browser access (settings.md)
- Send images to the model (chat.md)
- Drag and drop files/folders (chat.md)
- Right panel beside chat with tabs, add menu, close, mute, context menu (navigation.md)
- Import projects and past Claude/Codex/Pi conversations (work.md)
- iOS/Android app: threads, chat, approvals, terminal, git, PRs, usage (work.md)
