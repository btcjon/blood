# Settings parity audit (Providers excluded)

Original paths are under apps/web/src/components/settings; rewrite paths under apps/desktop/src unless stated. Rows marked (rewrite-only) are not counted.

Counts: have 15, partial 30, missing 157

## Settings shell, search, scope

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Settings screen with grouped side list and close/Esc | SettingsSidebarNav.tsx | have | settings.blood:410-445; main.blood:3291 | S | high |
| Breadcrumb (Settings / page) | SettingsBreadcrumb.tsx | have | settings.blood:440-442 | S | low |
| Open settings from gear button and command palette | SettingsSidebarNav.tsx | have | main.blood:3401; palette.blood:38 | S | high |
| Settings search box with jump to setting | settingsSearch.ts | missing | none | M | med |
| Scope picker (machine / environment / project / checkout) | SettingsScopeSentence.tsx | partial | only one "This project" card with Save/Clear: settings.blood:365-375 | L | med |
| Inherited / overridden-by markers and per-setting reset | SettingInheritance.tsx | missing | none | M | low |
| Restore device defaults | ../../routes/_chat.settings.tsx | missing | none | S | low |
| Deep links to a setting (old-route redirects) | settingsSectionNavigation.ts | missing | none | S | low |

## General

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Project grouping | SettingsPanels.tsx | partial | settings.blood General "Group by project" (Msg.ToggleGrouped); no grouping modes | M | med |
| Navigation entries (show/hide sidebar items) | SidebarNavigationSettings.tsx | missing | none | M | low |
| Project order | SettingsPanels.tsx | missing | none | S | med |
| Working section in sidebar | SettingsPanels.tsx | partial | main.blood draw_screen "Working N" section (working_head); always on, no setting | M | med |
| Thread notifications (sound / system) | NotificationSettings.tsx | partial | no notification code anywhere (updated 2026-12-31) | M | high |
| In-app notifications | SettingsPanels.tsx | partial | settings.blood "Notify when a reply finishes"; prdetail.blood notify (Mac notification only) | M | high |
| Language | SettingsPanels.tsx | missing | none | L | low |
| Show usage consumed (vs remaining) | SettingsPanels.tsx | missing | none | S | low |
| Timestamp format (12h/24h/system) | SettingsPanels.tsx | missing | none | S | low |
| Confirm thread unpinning | SettingsPanels.tsx | missing | none | S | low |
| Confirm thread archiving | SettingsPanels.tsx | missing | none | S | med |
| Confirm thread deletion (no thread delete exists either) | SettingsPanels.tsx | partial | main.blood Msg.DeleteThread always asks twice; no setting | M | med |
| Confirm terminal closing | SettingsPanels.tsx | missing | none | S | med |
| Quit shortcut behavior (press twice / hold) | SettingsPanels.tsx | missing | none | S | med |
| (rewrite-only) Show settled threads toggle | SettingsPanels.tsx | partial | settings.blood:294-295; not saved, resets on restart: main.blood:5125-5126 | S | med |

## Appearance

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Color scheme System/Light/Dark | AppearanceSettingsPanel.tsx | have | theme.blood:275-277; saved theme.blood:207 | S | high |
| Built-in theme choice | ThemeSettings.tsx | partial | six accent-only presets theme.blood:281-288; no light/dark variants per theme | M | med |
| Separate light and dark theme per mode | ThemeSettings.tsx | missing | none | M | low |
| Theme editor (create, edit, duplicate, delete, colors, CSS) | ThemeEditorPanel.tsx | missing | none | L | low |
| Theme import / export | ThemeImportDialog.tsx | missing | none | M | low |
| Theme search / catalog | ThemeSearchSection.tsx | missing | none | M | low |
| Contrast slider | AppearanceSettingsPanel.tsx | missing | none | M | low |
| Glass opacity | AppearanceSettingsPanel.tsx | missing | none | M | low |
| Chat width | AppearanceSettingsPanel.tsx | have | theme.blood:294; used main.blood:3468,3509 | S | med |
| HTML preview width | AppearanceSettingsPanel.tsx | missing | no inline HTML preview | S | low |
| Effort display | AppearanceSettingsPanel.tsx | have | theme.blood:296; used main.blood:3552 | S | low |
| Render math | AppearanceSettingsPanel.tsx | missing | none | L | low |
| Panel animation duration + preview | AppearanceSettingsPanel.tsx | missing | none | S | low |
| Environment identification (icon/color) | AppearanceSettingsPanel.tsx | missing | none | M | low |
| Shared right-panel width across threads | AppearanceSettingsPanel.tsx | missing | none | S | low |
| Keep composer context visible | AppearanceSettingsPanel.tsx | missing | none | S | low |
| Thread details items (choose/order rows) | ThreadDetailsItemsRow.tsx | partial | whole card on/off only: settings.blood:301-302; not saved main.blood:3812 | M | med |
| Sidebar thread row layout | SidebarRowLayoutRow.tsx | missing | none | M | low |
| Interface font family | TypographySettings.tsx | missing | none | M | low |
| Interface font size | TypographySettings.tsx | partial | one Small/Default/Large scale for all text: theme.blood:292 | S | med |
| Prompt font family and size | TypographySettings.tsx | missing | none | S | low |
| Code font family and size | TypographySettings.tsx | missing | none | S | med |
| Terminal font family and size | TypographySettings.tsx | missing | none | S | med |
| Separate fonts switch | TypographySettings.tsx | missing | none | S | low |
| Font smoothing | TypographySettings.tsx | missing | none | S | low |
| Word wrap default for code, diffs, previews | TypographySettings.tsx | partial | settings.blood Diffs "Wrap long lines" (Msg.ToggleDiffWrap); diffs only | S | med |

## Chat

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Open threads at your last message | SettingsPanels.tsx | missing | none | S | med |
| Tool calls in chat (visibility mode) | SettingsPanels.tsx | partial | on/off only settings.blood:309-310; not saved main.blood:3897 | S | high |
| Screen reader announcements | SettingsPanels.tsx | missing | none | M | low |
| Screen reader window title | SettingsPanels.tsx | missing | none | S | low |
| Show skills in slash menu | SettingsPanels.tsx | partial | main.blood load_commands lists skills; always on, no setting | S | med |
| Rich text composer | SettingsPanels.tsx | missing | none | L | med |
| Send shortcut (Enter vs Cmd+Enter) | SettingsPanels.tsx | missing | Enter is fixed main.blood:3537 | S | med |
| Resize image attachments | SettingsPanels.tsx | missing | none | M | low |
| Follow-up behavior (queue / steer) | SettingsPanels.tsx | partial | main.blood Msg.SendPrompt queues while running; queue.blood "Send now"; no setting, no true steer | M | high |
| Open subagents and side chats in (panel / main) | SettingsPanels.tsx | missing | no side chats | M | low |

## Diffs and pull requests

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Diff colors (red-green / blue-orange) | SettingsPanels.tsx | missing | none | S | low |
| Diff layout (stacked / split) | SettingsPanels.tsx | missing | none | M | med |
| Hide whitespace changes | SettingsPanels.tsx | have | settings.blood Diffs t_space (Msg.ToggleDiffSpace); git_ops file_diff_ignoring_space | S | med |
| Default diff file state (expanded / collapsed) | SettingsPanels.tsx | missing | none | S | low |
| Open subagent, PR and changes panels proactively | SettingsPanels.tsx | missing | none | M | med |

## Keybindings

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| List of commands and their keys | KeybindingsSettings.tsx | partial | static list of 5: settings.blood:313-331; real bindings main.blood:3288-3307 | M | med |
| Search keybindings | KeybindingsSettings.tsx | missing | none | S | low |
| Rebind / unassign / reset a command | KeybindingsSettings.tsx | missing | none | L | med |
| Add new keybinding | KeybindingsSettings.tsx | missing | none | M | low |
| When-expression editor (conditions) | KeybindingsSettings.tsx | missing | none | L | low |
| Open keybindings.json | KeybindingsSettings.tsx | missing | no keybindings file | S | low |

## Threads

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Default model (provider, model) | ProjectDefaultsSettings.tsx | partial | read-only on Threads page settings.blood:336-337; set with "Use" on Providers settings.blood:265; no effort; global only | S | high |
| Default reasoning effort | SettingsPanels.tsx | missing | effort saved per thread only main.blood:3805 | S | med |
| Default permissions | SettingsPanels.tsx | have | settings.blood:341-344; read main.blood:1028 (t3.json overrides it) | S | high |
| Fallback model | ProjectDefaultsSettings.tsx | missing | none | M | med |
| Project defaults and overrides (model, permissions) | ProjectDefaultsSettings.tsx | partial | Save/Clear current values for provider+permission settings.blood:373-375; read main.blood:1029-1043; no view or edit of saved values | M | med |
| Default workspace for new thread (checkout / new worktree) | ProjectDefaultsSettings.tsx | have | General: New threads start in a worktree (2026-12-31) | M | high |
| Snooze options editor | SnoozePresetsSettings.tsx | missing | no snooze | M | low |
| Snooze until usage limits reset | SettingsPanels.tsx | missing | none | M | low |
| Resume after usage limits | SettingsPanels.tsx | missing | none | M | med |
| Auto-settle inactive threads + days | SettingsPanels.tsx | missing | none | M | med |
| Auto-settle merged threads | SettingsPanels.tsx | missing | none | M | med |
| Keep threads with a PR | SettingsPanels.tsx | missing | none | S | low |
| Text generation model (titles etc.) | SettingsPanels.tsx | partial | no title or commit-message generation (updated 2026-12-31) | M | high |
| Thread title instructions | ThreadTitleInstructionsSettings.tsx | missing | none | S | low |
| Suggest next prompt | SettingsPanels.tsx | missing | none | M | med |
| Response streaming (on/off) | SettingsPanels.tsx | missing | always streams | S | low |
| Add project base directory | SettingsPanels.tsx | missing | none | S | low |
| Add project starts in | SettingsPanels.tsx | missing | none | S | low |
| Clone into host folders (ghq layout) | SettingsPanels.tsx | missing | no clone flow | M | low |

## Projects

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Project list and picker, show all environments | ProjectsSettings.tsx | missing | only the active project is shown settings.blood:364-372 | M | med |
| Add project | ProjectSettingsPanel.tsx | have | settings.blood:371-372 (Msg.PickFolder main.blood:4079) | S | high |
| Project name | ProjectSettingsPanel.tsx | missing | none | S | med |
| Project icon (emoji, image, favicon) | ProjectIconPickerDialog.tsx | missing | none | M | low |
| Pin project | ProjectSettingsPanel.tsx | missing | none | S | med |
| Remove project / checkout (and archive) | ProjectSettingsPanel.tsx | missing | none | M | med |
| Checkouts list | ProjectSettingsPanel.tsx | missing | none | M | low |
| Grouping rule override | ProjectSettingsPanel.tsx | missing | none | S | low |
| Repositories: add/remove extra folders | ProjectRepositoriesSettings.tsx | missing | none | M | low |
| Project actions / scripts (add, edit, run, import from t3.json) | ProjectActionsSettings.tsx | have | setup_script and dev_script are only printed project_config.blood:117, never run (updated 2026-12-31) | L | high |
| (rewrite-only) Create t3.json | ProjectSettingsPanel.tsx | have | settings.blood:379-380; read main.blood:4661 | S | low |

## Worktrees

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Worktree location | StorageSettings.tsx | missing | hardcoded state_dir/worktrees/<thread> main.blood:4551 | S | med |
| Start new worktrees from remote | WorktreesSettings.tsx | missing | git worktree add from HEAD git_ops.blood:99-101 | S | med |
| Worktree branch prefix | BranchNamingSettings.tsx | missing | fixed blood-t3/ git_ops.blood:202 | S | med |
| Branch naming instructions | BranchNamingSettings.tsx | missing | none | M | low |
| Submodules handling | ProjectDefaultsSettings.tsx | missing | none | S | low |
| Worktree layout commands approve/revoke | ProjectWorktreeLayoutSettings.tsx | missing | none | M | low |
| Automatic worktree cleanup (deleted/merged/inactive/settled/unchanged, days) | StorageSettings.tsx | missing | none | L | med |
| Keep worktrees with local changes rule | StorageSettings.tsx | missing | none | S | med |

## Source control and issues

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Git and host status (installed, signed in) | SourceControlSettings.tsx | partial | git and GitHub only, read-only: screens.blood:528-543 | M | med |
| Rescan server environment | SourceControlSettings.tsx | partial | reloads only when page is reopened main.blood:3849 | S | low |
| Other hosts (GitLab, Bitbucket, Azure etc.) | SourceControlSettings.tsx | missing | none | L | low |
| Offer host when adding/publishing a project | SourceControlSettings.tsx | missing | none | S | low |
| Accounts: multiple, default, per owner/repo override | SourceControlAccountSettings.tsx | missing | none | L | med |
| Token entry / removal | SourceControlTokenSettings.tsx | missing | text says run gh auth login screens.blood:540 | M | low |
| GitHub app sign-in / device code | SourceControlAppSignInSettings.tsx | missing | none | M | low |
| Automatically pull | ProjectDefaultsSettings.tsx | partial | screens.blood:513-515; runs at launch and on toggle only main.blood:3962,5840; one folder | S | med |
| Default merge method | ProjectDefaultsSettings.tsx | have | screens.blood:519-523; used main.blood:3948 | S | med |
| Remove agent credits when merging | ProjectDefaultsSettings.tsx | missing | none | S | med |
| Commit/PR writing style (conventions, custom instructions) | SourceControlWritingSettings.tsx | missing | none | M | med |
| Follow PR templates | SourceControlWritingSettings.tsx | missing | none | S | low |
| Review guides (model, instructions) | SourceControlWritingSettings.tsx | missing | none | M | low |
| Source control writer model | SourceControlWritingSettings.tsx | missing | none | M | med |
| Pull request routing permission | PullRequestRoutingSettings.tsx | missing | none | M | low |
| Issue trackers (connect, accounts, project mapping) | IssueTrackerSettings.tsx | missing | issues list via gh only, no settings | L | med |
| (rewrite-only) Project branch, remote, View PRs | SourceControlSettings.tsx | have | screens.blood:544-562 | S | med |

## Tools / MCP

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| MCP server list | ToolsSettingsPanel.tsx | partial | settings.blood:347-358; per project only; not passed to agents (no mcp in packages/providers args); used only by manual buttons main.blood:4484,4506 (updated 2026-12-31) | L | high |
| Add server (stdio or URL, name) | McpServerDialog.tsx | partial | settings.blood:359-362; saved, but agents never get it (updated 2026-12-31) | M | high |
| Remove server | ToolsSettingsPanel.tsx | have | settings.blood:356 | S | med |
| Edit server | McpServerDialog.tsx | missing | none | S | med |
| Headers and environment variables | McpServerDialog.tsx | partial | one HTTP bearer token field only settings.blood:361 | M | med |
| OAuth sign in / out, client registration | McpServerDialog.tsx | missing | none | L | high |
| Status check / needs attention / check again | ToolsSettingsPanel.tsx | missing | none | M | med |
| Turn server off/on for agents | ToolsSettingsPanel.tsx | missing | none | S | med |
| Environment-wide servers (all projects) | ToolsSettingsPanel.tsx | missing | none | M | high |
| Found in your agents (import from agent configs) | ToolsSettingsPanel.tsx | missing | none | M | med |
| (rewrite-only) Terminal-drawer MCP tools / Run tool | (rewrite) | have | main.blood:4484,4506 | S | low |

## Voice

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Dictation itself (mic button) | VoiceSettingsPanel.tsx | partial | fixed 6 s recording, en-US, Apple Speech main.blood:4385-4391; no settings page | M | med |
| Transcribe with (off / this Mac / environment / cloud) | VoiceSettingsPanel.tsx | missing | none | M | low |
| Cloud transcription provider, API key, model | CloudVoiceConfiguration.tsx | missing | none | L | med |
| Microphone selection and order | MicrophoneOrderList.tsx | missing | none | M | med |
| Test microphone | MicrophoneTest.tsx | missing | none | S | low |
| Dictation shortcut and mode | VoiceSettingsPanel.tsx | missing | none | M | med |
| Transcription language / translate | VoiceSettingsPanel.tsx | missing | en-US hardcoded | S | low |
| Dictionary and project dictionary, aliases | VoiceSettingsPanel.tsx | missing | none | M | low |
| Clean up transcripts (model, instructions, correction cue) | VoiceSettingsPanel.tsx | missing | none | M | med |
| Silence filtering, filler words, raw audio | VoiceSettingsPanel.tsx | missing | none | S | low |
| Local model download/select, hardware, unload, streaming, test | VoiceSettingsPanel.tsx | missing | none | L | low |
| Read aloud (provider, key, model, voice, speed, skip code, word timing) | ReadAloudSettingsSection.tsx | missing | none | L | low |

## Scheduled tasks

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Page absent: task list, enable, edit, delete, run now, examples | ScheduledTasksSettings.tsx | missing | none | L | med |
| Schedule types (once, interval, days at time) | ScheduledTasksSettings.tsx | missing | none | M | med |
| Webhook trigger (URL, signature, dedupe, coalesce, filters, deliveries) | ScheduledTasksSettings.tsx | missing | none | L | low |
| Task target (project, workspace, branch, model, prompt, thread, gate script) | ScheduledTasksSettings.tsx | missing | none | M | med |

## Secrets

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Page absent: add / edit / remove secret providers | SecretProviderDialog.tsx | missing | none | L | low |

## SnapShots

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Enable SnapShots and setup/permissions | SnapShotSettings.tsx | missing | none | L | med |
| Include app text | SnapShotSettings.tsx | missing | none | M | low |
| Capture shortcut | SnapShotSettings.tsx | missing | none | M | med |
| Capture sound, flash, animation | SnapShotSettings.tsx | missing | none | S | low |

## Maintenance / storage

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Provider update checks | SettingsPanels.tsx | missing | none | M | med |
| Continue threads after restarts | SettingsPanels.tsx | missing | none | M | med |
| Background activity profile and advanced pause rules | BackgroundActivitySettings.tsx | missing | none | M | low |
| Keep awake while agents work | SettingsPanels.tsx | have | none (updated 2026-12-31) | S | high |
| Delete old browser artifacts and rotated logs | StorageSettings.tsx | missing | none | M | low |
| Cleanup "Delete now" and last-run report | StorageSettings.tsx | partial | main.blood Events rail "Prune" (Msg.PruneSteps) shows a count; no settings control or report | S | low |
| Reclaim database space | DatabaseStorageNotice.tsx | partial | main.blood Events rail "Compact" (Msg.CompactEvents); not in settings | M | low |

## Diagnostics

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Page absent: live and child processes with kill | DiagnosticsSettings.tsx | missing | none | L | low |
| Process/resource history and resource monitor | ResourceTelemetryDiagnostics.tsx | missing | none | L | low |
| Trace diagnostics (spans, failures, logs) | DiagnosticsSettings.tsx | missing | none | L | low |
| Open logs folder | DiagnosticsSettings.tsx | missing | none | S | med |
| OpenTelemetry export endpoints and test | TelemetryExportSettings.tsx | missing | none | M | low |

## Connections / sharing and access

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Environments list (add, rename, remove, version, icon) | ConnectionsSettings.tsx | missing | auth and client_runtime packages have no UI | L | med |
| Environments map | EnvironmentsMap.tsx | missing | none | L | low |
| Local environment on/off | LocalEnvironmentSetting.tsx | missing | none | S | low |
| Load balancing preference | LoadBalancingSettings.tsx | missing | none | M | low |
| Linked environments | LinkedEnvironmentsSettings.tsx | missing | none | L | low |
| Network access toggle | ConnectionsSettings.tsx | missing | none | M | med |
| Tailscale HTTPS | ConnectionsSettings.tsx | missing | none | M | med |
| Pairing links / QR with scopes | AuthorizedClientsSettings.tsx | missing | none | L | med |
| Authorized clients list and revoke | AuthorizedClientsSettings.tsx | missing | none | M | med |
| T3 Connect devices approve/deny | ConnectDeviceApprovalSettings.tsx | missing | none | M | low |
| Guest links / use in another app (MCP) | AuthorizedClientsSettings.tsx | missing | none | M | low |

## Devices

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Page absent: device hub, agent device access, local simulators | DeviceSourcesSettings.tsx | missing | none | L | med |
| Device sources (SSH machine, Expo, Simlock) add/test | DeviceHostEditor.tsx | missing | none | L | low |

## Browser / integrations

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Agent browser access | IntegrationsSettings.tsx | missing | no built-in browser | L | high |
| Auto-show floating preview | IntegrationsSettings.tsx | missing | none | S | low |
| Browser profiles (add, rename, default, clear, remove) | IntegrationsSettings.tsx | missing | none | L | med |
| Import cookies from other browser | BrowserImportWizard.tsx | missing | none | L | med |
| Default viewport, zoom, appearance | IntegrationsSettings.tsx | missing | none | M | low |
| Recording: key/mouse presses, frame rate | IntegrationsSettings.tsx | missing | none | M | low |
| Open links in (app / system), search engine | IntegrationsSettings.tsx | missing | none | M | med |
| Open pull requests in app | IntegrationsSettings.tsx | missing | none | S | low |

## Labs

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Page absent: warning gate | LabsSettingsPanel.tsx | missing | none | S | low |
| Boring sidebar, thread groups, tint, two-line rows | LabsSettingsPanel.tsx | partial | settings.blood General "Group by project" only | M | low |
| Broadcast mode, thread pop-out windows | LabsSettingsPanel.tsx | missing | none | M | low |
| Guest links, Workflows, Background compaction | LabsSettingsPanel.tsx | missing | none | L | low |
| MCP gateway, Simlock hosts, fast worktree checkout, agent feedback | LabsSettingsPanel.tsx | missing | none | L | low |

## About

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| App version and update check | SettingsPanels.tsx | missing | only app name settings.blood:403 | M | med |
| Update track Stable/Nightly | SettingsPanels.tsx | missing | none | M | low |
| t3 command: add to PATH | CliCommandSettingsRow.tsx | missing | none | S | low |
| Mobile app QR | MobileAppSettingsRow.tsx | missing | none | S | low |
| Welcome page, help, organization links | SettingsPanels.tsx | missing | none | S | low |
| Privacy policy | SettingsPanels.tsx | missing | none | S | low |
| Open source licenses page | OpenSourceLicenses.tsx | missing | none | S | low |
| (rewrite-only) Data file path | SettingsPanels.tsx | have | settings.blood:405 | S | low |

## Archive

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| List archived/settled threads and open | ArchivedThreadsPanel.tsx | have | settings.blood:383-398 | S | med |
| Restore (unarchive) from the page | ArchivedThreadsPanel.tsx | partial | no button on page; open then "Unsettle" main.blood:3578-3579 | S | med |
| Delete archived thread | ArchivedThreadsPanel.tsx | partial | main.blood sidebar menu Delete works on settled threads; none on the Archive page | M | med |
| Search archived threads and group by project | ArchivedThreadsPanel.tsx | partial | palette.blood palette_entries searches settled threads too; Archive page has no search or grouping | S | med |
