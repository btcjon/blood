# Sidebar, navigation and side panels: parity audit

Method: static reading of both trees. Nothing was built or launched.
Original paths are relative to apps/web/src (or apps/, packages/ where shown). SB = components/Sidebar.tsx, SL = components/Sidebar.logic.ts, TAM = components/threadActionMenu.logic.ts.
Rewrite paths are relative to apps/desktop/src (orchestrator.blood: packages/orchestrator/src).
Counts: have 31, partial 48, missing 68.


## Thread list (sidebar)

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| List threads with title, project, age, host, provider icon | SB | have | main.blood:3349-3389 | S | high |
| Sidebar list scrolls to reach all threads | SB | have | main.blood draw_screen v.scroll("threads") | S | high |
| Newest / most recently active thread first | SL | partial | main.blood sidebar_order: pinned first, then newest created; not by latest activity | S | high |
| Group threads by project (folders, show more/less) | SB; sidebar/SidebarProjectFolderHeader.tsx | partial | none (only project name per row, main.blood:3373) (updated 2026-12-31) | M | high |
| Project scope filter / environment filter | sidebar/SidebarProjectScopeMenu.tsx, SidebarEnvironmentFilter.tsx | missing | none | M | med |
| Manual thread groups (create, icon, move, ungroup) | components/ThreadGroupDialog.tsx, sidebar/SidebarThreadGroup.tsx | missing | none | M | low |
| Pin / unpin thread, pinned section | SB, TAM | have | no pin command in contracts (updated 2026-12-31) | M | high |
| Pin / unpin project | components/ProjectPinButton.tsx | have | none (updated 2026-12-31) | S | med |
| Drag to reorder active/pinned threads, drag into folder | components/Sidebar.drag.ts | missing | none | M | med |
| Snooze (presets), wake | components/Sidebar.snooze.ts, TAM | partial | 1h, 1d, 1w from the thread menu; wakes on the next action (2026-12-31). Thread menu also has Settle, Mark unread, Rename, Regenerate title, Copy project path | M | high |
| Custom snooze time dialog | components/CustomSnoozeDialog.tsx | missing | none | S | med |
| Settle / un-settle thread | SB, TAM | partial | main.blood:4927,4955 (archive status), buttons behind top-bar ellipsis 3574; no row action or key | S | high |
| Settled section (collapsed, separate, paged) | SB | partial | main.blood:3392 toggle mixes settled into the same list; settings.blood:383 Archive page | S | med |
| Archive thread (distinct from settle) and unarchive | SB; settings/ArchivedThreadsPanel.tsx | partial | only settle=archive exists | S | med |
| Delete thread (with confirm) | SB | have | main.blood Msg.DeleteThread (second press confirms); orchestrator.blood .DeleteThread | S | high |
| Rename thread | SB, TAM | partial | main.blood:3431,4987 via ellipsis then Rename row; no inline/context rename | S | med |
| Auto-generated title / regenerate title | TAM | partial | main.blood:2140 first ~32 chars of prompt; no model title, no regenerate | M | med |
| Right-click context menu on thread | TAM; contextMenuFallback.ts | partial | none (no context menu anywhere) (updated 2026-12-31) | M | high |
| Multi-select and bulk snooze/settle/delete/mark unread | threadSelectionStore.ts, SB | missing | none | M | med |
| Copy thread path / branch / ID / reference | TAM | partial | main.blood menu_copy (project path), menu_copy_id, Msg.CopyThreadRef; no branch | S | med |
| Mark unread / unread "done" marker | TAM, Sidebar.logic.ts | partial | none (updated 2026-12-31) | M | high |
| Status badge: Working | Sidebar.logic.ts | have | main.blood:3364-3366 | S | high |
| Status badges: needs approval / needs input / plan ready / failed / connecting | Sidebar.logic.ts | partial | only Working, Settled, age (3366); approval card only for selected thread 3508 (updated 2026-12-31) | M | high |
| Row extras: branch, PR badge, diff stats, running terminal | components/ThreadStatusIndicators.tsx | missing | none | M | med |
| Thread hover card | components/ThreadHoverCard.tsx | missing | none | S | low |
| Move thread to project / turn into project | TAM | partial | main.blood:3332 "Use folder" re-attaches workspace of current thread | S | low |
| Draft threads (unsent new thread, discard draft) | sidebar/SidebarDraftBlock.tsx | partial | per-thread composer draft is saved, but New thread persists an empty thread (4644) with no way to discard | M | med |
| Undo notice for settle/snooze etc. | sidebar/SidebarThreadUndoNotice.tsx | missing | none | S | med |
| Drop files onto a thread row | sidebarPendingFileDropStore.ts | missing | none | S | low |
| Sidebar search: titles | SB | partial | no search field in sidebar (thread_filter at 3357 never set by UI); "Search" opens palette | S | high |
| Sidebar search: message content, highlights, recent searches | SB; shared/threadSearch.ts | missing | palette matches id/title/path/provider only (main.blood:913) | M | med |
| Toggle / resize sidebar | components/AppSidebarLayout.tsx | partial | main.blood Msg.ToggleSidebar (cmd+B); fixed 255 px, no resize | S | med |
| Host pressure warning, update pill in sidebar | sidebar/SidebarHostPressureWarning.tsx, SidebarUpdatePill.tsx | missing | none | M | low |
| "Boring sidebar" group-by-project mode and row layout settings | settings/SidebarNavigationSettings.tsx | partial | settings.blood General "Group by project" (Msg.ToggleGrouped); no row layout settings | M | low |

## Projects

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Add existing local folder | components/CommandPalette.tsx | have | main.blood:4079 native folder picker | S | high |
| Project list as a first-class object (add without creating a thread, remove, archive) | CommandPalette.tsx, routes/projects.$projectKey.tsx | missing | PickFolder immediately creates a thread; no project registry | M | high |
| Choose project for a new thread ("New thread in…") | CommandPalette.tsx | partial | folder picker (3457) or type a path (3330); no list of known projects | S | high |
| New project from name (git init) | CommandPaletteAddProject.tsx | missing | none | S | low |
| Clone repo (URL / GitHub / GitLab etc.) | CommandPaletteAddProject.tsx | missing | none | M | med |
| Project settings (defaults, repos, worktree layout) | settings/ProjectSettingsPanel.tsx | partial | settings.blood:364 save/clear provider+permission override, create t3.json | M | med |
| Project favicon / icon | ProjectFavicon.tsx, settings/ProjectIconPickerDialog.tsx | partial | letter badge only (main.blood draw_badge) | S | low |
| Project actions / scripts (run buttons, shortcuts) | ProjectScriptsControl.tsx | have | none (updated 2026-12-31) | M | med |

## Command palette

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Open palette, filter, run by click | CommandPalette.tsx | have | palette.blood:30-97 | S | high |
| Arrow-key navigation and Enter to run | CommandPalette.tsx | have | palette.blood:93 footer says "Click"; no key bindings (updated 2026-12-31) | S | high |
| Actions coverage (~35: new thread in, settings pages, theme, PRs, issues, usage, workflows, pin, find, etc.) | CommandPalette.tsx:1600-2230 | partial | 6 actions only (palette.blood:38) | M | med |
| Thread results (all, with status, thread actions submenu) | CommandPaletteThreadItems.tsx, CommandPaletteThreadActions.tsx | partial | max 6 threads, open only (palette.blood:70-80) | S | med |
| Project results | CommandPaletteProjectItems.tsx | missing | none | S | med |
| File picker mode (fuzzy, mod+P) | files/ProjectFilePicker.tsx | partial | "Go to file" opens flat list, case-sensitive substring, 100 max (main.blood:2994) | M | high |
| Project content search (mod+shift+F) | search/ProjectContentSearchDialog.tsx | have | none (updated 2026-12-31) | M | high |
| Find in thread (mod+F) | chat/ThreadFindBar.tsx | missing | none | M | med |

## Keyboard shortcuts

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| mod+K command palette | shared/src/keybindings.ts | have | main.blood:3288 | S | high |
| mod+N new thread | shared/src/keybindings.ts | have | main.blood:3289 | S | high |
| mod+shift+O new thread (alt) | shared/src/keybindings.ts | have | (2026-12-31, not pressed in a test) | S | med |
| mod+shift+N new local thread / mod+alt+N without project | shared/src/keybindings.ts | missing | none | S | low |
| mod+B toggle sidebar | shared/src/keybindings.ts | partial (added 2026-12-31) | none | S | med |
| F6 / shift+F6 / mod+F6 / mod+shift+F6 focus next/previous area | shared/src/keybindings.ts | missing | none | S | low |
| mod+[ / mod+] back / forward | shared/src/keybindings.ts | missing | none | S | med |
| mod+J toggle terminal | shared/src/keybindings.ts | have | none (updated 2026-12-31) | S | high |
| mod+alt+B toggle right panel | shared/src/keybindings.ts | have | none (updated 2026-12-31) | S | high |
| mod+alt+E maximize right panel | shared/src/keybindings.ts | missing | none | S | low |
| mod+shift+B toggle thread panel | shared/src/keybindings.ts | missing | none | S | low |
| mod+T new right-panel tab | shared/src/keybindings.ts | missing | none | S | med |
| mod+D / mod+shift+D split terminal | shared/src/keybindings.ts | missing | none | S | low |
| mod+shift+D dictation (composer) | shared/src/keybindings.ts | missing | none | S | low |
| mod+N new terminal (terminal focused) | shared/src/keybindings.ts | missing | none | S | low |
| mod+W close terminal / right-panel tab (rewrite: falls to Close Window, inferred) | shared/src/keybindings.ts | have | closes settings, diff, files or terminal (2026-12-31) | S | high |
| cmd+shift+[ / ] previous/next terminal | shared/src/keybindings.ts | missing | none | S | low |
| mod+shift+T reopen closed view | shared/src/keybindings.ts | missing | none | S | low |
| mod+D toggle diff | shared/src/keybindings.ts | have | none (updated 2026-12-31) | S | high |
| mod+shift+J toggle browser preview | shared/src/keybindings.ts | missing | none | S | med |
| preview: mod+R, mod+L, mod+= / -, mod+0, mod+F | shared/src/keybindings.ts | missing | none | S | low |
| mod+P file picker | shared/src/keybindings.ts | have | none (updated 2026-12-31) | S | high |
| mod+shift+F project search | shared/src/keybindings.ts | partial | main.blood draw_screen cmd+shift+f -> Msg.SearchFiles; bound to lowercase only (other shift chords bind both cases); untested | S | med |
| mod+U usage | shared/src/keybindings.ts | partial (added 2026-12-31) | none | S | low |
| mod+alt+A theme picker / mod+alt+shift+A appearance / mod+alt+shift+T theme editor | shared/src/keybindings.ts | missing | none | S | low |
| Escape stop running turn (rewrite Esc only closes overlays, 3291) | shared/src/keybindings.ts | have | none (updated 2026-12-31) | S | high |
| mod+shift+Enter and ctrl+Enter steer queued message | shared/src/keybindings.ts | missing | none | S | med |
| alt+Up edit queued message | shared/src/keybindings.ts | missing | none | S | low |
| mod+Enter alternate / background / send-and-next; mod+alt+Enter send-and-new | shared/src/keybindings.ts | missing | none | S | med |
| mod+F find in thread | shared/src/keybindings.ts | missing | none | S | med |
| mod+shift+M model picker | shared/src/keybindings.ts | have | (2026-12-31) | S | med |
| mod+shift+H host, +E effort, ctrl+shift+, / . effort down/up | shared/src/keybindings.ts | missing | none | S | low |
| mod+shift+A mode, +X workspace, +G branch, +L previous worktree | shared/src/keybindings.ts | missing | none | S | med |
| mod+shift+K copy PR number | shared/src/keybindings.ts | missing | none | S | low |
| mod+shift+Up/Down model picker provider | shared/src/keybindings.ts | missing | none | S | low |
| mod+O open in editor | shared/src/keybindings.ts | have | none (updated 2026-12-31) | S | high |
| mod+shift+[ / ] and ctrl+Tab / ctrl+shift+Tab previous/next thread | shared/src/keybindings.ts | have | none (updated 2026-12-31) | S | high |
| mod+shift+C copy thread reference | shared/src/keybindings.ts | partial | copies the thread ID (2026-12-31, not pressed in a test) | S | low |
| mod+shift+S settle thread (rewrite uses it for Stash draft, 3290) | shared/src/keybindings.ts | have | none (updated 2026-12-31) | S | high |
| mod+shift+P pin thread | shared/src/keybindings.ts | partial (added 2026-12-31) | none | S | med |
| mod+Z undo thread action | shared/src/keybindings.ts | missing | none | S | low |
| mod+1..9 jump to thread | shared/src/keybindings.ts | have | none (updated 2026-12-31) | S | high |
| mod+1..9 jump to model (picker open) | shared/src/keybindings.ts | have | none (updated 2026-12-31) | S | low |
| usage page: c, t, l, mod+shift+1/2, mod+alt+3/4 periods | shared/src/keybindings.ts | missing | none | S | low |
| mod+S stash composer draft | shared/src/keybindings.ts | partial | bound to mod+shift+S instead (main.blood:3290) | S | low |
| Edit keybindings (UI + keybindings.json, when-clauses, conflict warnings) | settings/KeybindingsSettings.tsx | partial | settings.blood:313 read-only list of 5 keys | M | med |

## Tabs, split views, navigation

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Back / forward history, trackpad swipe | navigationHistory.ts, HistorySwipeNavigation.tsx | missing | none | M | med |
| Recent thread switcher (ctrl+tab overlay) | recentThreads/RecentThreadSwitcher.tsx | missing | none | M | med |
| Reopen closed view | reopenClosedView.ts | missing | none | S | low |
| Thread as right-panel tab / side chat / split view | chat/SideThreadPane.tsx, rightPanelStore.ts | missing | none | L | med |
| Thread pop-out windows | ThreadPopoutHost.tsx, desktop DesktopWindow.ts | missing | single window | L | med |
| Saved views menu | SavedViewsMenu.tsx | missing | none | S | low |
| Restore last selected thread on launch | routes/_chat.index.tsx | partial | selected_idx defaults to 0 = oldest thread (main.blood:133); no persisted selection seen | S | med |
| Pull requests page | routes/_chat.pull-requests.tsx | partial | screens.blood:439 list + merge via gh, current project only; no detail/review | L | med |
| Issues page | routes/_chat.issues.tsx | partial | screens.blood:439 list, opens browser | L | low |
| Usage page | routes/_chat.usage.tsx | partial | screens.blood:393 tokens/limits, no day/week/month periods | M | low |
| Workflows page | routes/_chat.workflows.tsx | missing | none | L | low |
| Settings screen navigation and settings search | routes/_chat.settings.tsx, settings/settingsSearch.ts | partial | settings.blood:410, 12 pages vs ~30, no search | M | med |

## Right panel

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Right panel beside chat with tabs, add menu, close, mute, context menu | RightPanelTabs.tsx | missing | files/diff replace the chat column (main.blood:3437); env card only | L | high |
| Resize / maximize right panel | preview/RightPanelResizeHandle.tsx | missing | none | S | med |
| Thread details card (branch, changes, host, tasks, usage, PRs, servers) | chat/ThreadDetailsPanel.tsx | partial | main.blood:3126 host, checkout, editor, files, branch, up to 12 changed files | M | med |
| Diff panel: all changed files, syntax colours | DiffPanel.tsx | partial | main.blood:3016 one file at a time, 400 lines, lines cut at 92 chars (no wrap/scroll) (updated 2026-12-31) | M | high |
| Diff per turn / checkpoint / branch scope | DiffPanel.tsx | missing | uncommitted only (main.blood OpenDiff) | M | high |
| Diff split view, file tree, collapse, hide tests, viewed marks | diffs/DiffFileTree.tsx | missing | none | M | med |
| Diff line comments sent to agent | diffs/AnnotatableCodeView.tsx | missing | manual anchor/excerpt comment form only (Comments rail) | M | med |
| File tree explorer | files/FileBrowserPanel.tsx | partial | flat git file list, first 100 matches (main.blood:2994) | M | high |
| File tree context menu: copy path/mention, add to chat, open in tab/preview | files/FileBrowserPanel.tsx | missing | none | S | med |
| File viewer with highlighting, line numbers | files/FilePreviewPanel.tsx | partial | plain grey text, 400 lines, cut at 92 chars (main.blood:3016) (updated 2026-12-31) | M | high |
| File editor with save | files/fileSaveCoordinator.ts | missing | read-only | L | med |
| Rich previews: markdown, images, PDF, office, notebook, audio, tables, mermaid | files/*.tsx | partial | Preview / Quick Look buttons open an external helper (main.blood:4408; blood_t3_docpreview.swift) | L | med |
| Terminal: interactive PTY per thread | ThreadTerminalDrawer.tsx | partial | real PTY, but input is a line field + Send and key buttons; no typing into the grid (main.blood:3621-3680); global Enter is bound to SendPrompt (3537, effect in term field untested) | L | high |
| Terminal: multiple terminals, splits, tabs | ThreadTerminalDrawer.tsx | missing | one shell per thread | M | med |
| Terminal: auto resize, mouse selection/copy, clickable links, add selection to chat, full scrollback | terminal-links.ts, ThreadTerminalDrawer.tsx | missing | fixed 180 px box, 80x24/100x30 buttons, Page up/down buttons | M | high |
| Browser preview panel (URL bar, reload, zoom, find, tabs) | preview/PreviewView.tsx | missing | none | L | med |
| Preview: dev server port discovery, device sizes, annotate, screenshot/record, agent control, mini player | preview/*.tsx, browser/*.ts | missing | none | L | med |
| Device panel (iOS Simulator / Android) | device/DevicePanel.tsx | missing | none | L | low |
| Plan view (proposed plan card, plan mode, tasks list, implement) | chat/ProposedPlanCard.tsx, chat/ThreadDetailsTasks.tsx | partial | main.blood ExitPlanMode card; questions.blood plan_text; toolnotes.blood call_notes TodoWrite list; no way to enter plan mode | M | high |
| Subagents panel | chat/ThreadSubagentsPanel.tsx | missing | none | M | med |
| Pull request / linked items panel | pullRequest/PullRequestDetailPanel.tsx, ThreadPullRequestsPanel.tsx | partial | screens.blood draw_pulls detail + prdetail.blood pr_lines; full screen, no side panel or linked items | L | med |

## Open in editor, Mac app, notifications, window, links

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Open project in editor with picker of ~20 editors, remembered preference | chat/OpenInPicker.tsx, contracts/editor.ts | have | main.blood:4055 Cursor if installed else Finder; card only (updated 2026-12-31) | S | high |
| Open a specific file (and line) in editor | editorPreferences.ts, markdownFileHostPath.ts | have | none (updated 2026-12-31) | S | high |
| Mac app menu: app, Edit, Window | desktop/src/window/DesktopApplicationMenu.ts | have | framework default menu (strings in built binary: Hide, Quit, Undo..Select All, Minimize, Zoom, Full Screen) | S | med |
| Mac menu: Settings… (cmd+,), File, View, Check for Updates | DesktopApplicationMenu.ts | partial | main.blood draw_screen binds cmd+, -> ToggleSettingsRail; no menu items | S | high |
| Text zoom cmd +/-/0 | DesktopApplicationMenu.ts | partial | theme.blood text_scale via Appearance "Text size"; no shortcuts | S | med |
| Edit menu extras: Paste as Text, Speech, spellcheck | DesktopApplicationMenu.ts, SpellCheckerLanguages.ts | missing | none | S | low |
| Tray / menu bar icon | (none in original) | n/a | not applicable: original has no tray; not counted | S | low |
| Desktop notifications (done, failed, needs approval/input), click opens thread, settings | ThreadNotificationCoordinator.tsx, settings/NotificationSettings.tsx | partial | none (updated 2026-12-31) | M | high |
| Dock badge for unread | desktop/src/ipc/methods/notificationBadge.ts | missing | none | S | med |
| In-app toasts for errors/updates | components/ui toast | partial | single status text line (main.blood:3681) | S | med |
| Remember window size/position | DesktopWindow.ts:215-560 | missing | fixed 1280x860 (main.blood:5818 ui.app.run); no frame autosave | S | med |
| Full screen, minimise, zoom, close | DesktopWindow.ts | have | framework Window menu | S | low |
| Hold cmd+Q to quit guard | desktop/src/window/QuitHold.ts | missing | plain Quit | S | med |
| Keep Mac awake / no throttling while threads run | desktop/RunningThreadKeepAlive.tsx | have | main.blood start_stream_on_state runs caffeinate; Msg.ToggleKeepAwake | S | low |
| App stays alive and agents keep running with window closed; reopen from Dock | DesktopLifecycle.ts | partial | not verified in framework; no lifecycle code in app (inferred) | M | med |
| Deep links / URL scheme (auth callback, open-url) | desktop/src/app/DesktopClerk.ts:162 | missing | Info.plist has no CFBundleURLTypes | S | low |
| Open web links in app; t3 CLI opens project in app; install CLI command | DesktopWebLinks.ts, DesktopAppActivation.ts, DesktopCliShim.ts | missing | only https links to system browser (main.blood:3995) | M | low |
| Auto update | desktop/src/updates | missing | none | M | med |
| Global snapshot capture shortcut | desktop/src/snapShot, desktop/SnapShotCoordinator.tsx | missing | none | L | low |
