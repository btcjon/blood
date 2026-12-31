# Parity audit: git, work screens, platform services

Original: T3 Code v0.1.17. Rewrite: ~/Projects/blood-t3. Static code reading only; nothing was built or run.
Original paths starting apps/web, apps/server, apps/desktop are abbreviated (apps/web/src/components, apps/server/src, apps/desktop/src of the original). Rewrite paths are relative to the rewrite root.

Counts: have 13, partial 31, missing 67, hosted 10 (total 121)

## Git actions in the thread

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Commit changes from the thread (dialog, message) | apps/web/src/components/GitActionsControl.tsx | have | none (no commit in packages/git_ops/src/git_ops.blood) (updated 2026-12-31) | M | high |
| Commit dialog: include/exclude files, open a file | apps/web/src/components/GitActionsControl.tsx | partial | gitui.blood draw_git tick boxes (Msg.GitSkip), commit; cannot open a file from there | M | med |
| AI-written commit message and PR title/body; writing-style settings | apps/server/src/git/GitManager.ts | have | none (updated 2026-12-31) | M | high |
| Push / Commit & push, with cancel and default-branch confirm | apps/web/src/components/GitActionsControl.tsx; GitActionsControl.logic.ts | have | none (updated 2026-12-31) | M | high |
| Pull latest | apps/web/src/components/GitActionsControl.tsxLogic | have | gitui.blood pull + "Pull" button (Msg.GitPull) | S | med |
| Create pull request from the thread | apps/web/src/components/GitActionsControl.tsx | partial | apps/desktop/src/main.blood:3643 lists only; git_ops pr_create used only by apps/server/src/main.blood:459; no desktop UI (updated 2026-12-31) | M | high |
| One-click quick action + Git actions row with status (ahead/behind, PR) | apps/web/src/components/GitActionsControl.tsx | partial | gitui.blood draw_git ahead_text, Commit and push / Pull / Push; no one-click action in the thread, no PR status | M | high |
| Commit on new (feature) branch | apps/web/src/components/GitActionsControl.tsx | partial | gitui.blood switch_branch create (Msg.GitNewBranch), then commit; two steps | S | med |
| Publish repository (create remote, push) | apps/web/src/components/GitActionsControl.tsx | missing | none | M | low |
| Initialize Git | apps/web/src/components/GitActionsControl.tsx | missing | none | S | low |
| Git hook / push-hook output and approval | apps/web/src/components/chat/PushHooksApprovalDetails.tsx | partial | gitui.blood run_both captures stderr into git.result (first 8 lines shown); no approval | M | low |
| Show current branch | apps/web/src/components/BranchToolbar.tsx | have | apps/desktop/src/main.blood:1070,3126 env card and below composer | S | high |
| Branch picker: search, switch, create branch | apps/web/src/components/BranchToolbarBranchSelector.tsx | partial | none (branch is read-only text) (updated 2026-12-31) | M | high |
| Choose Current checkout vs New worktree before first send, with base branch | apps/web/src/components/BranchToolbarEnvModeSelector.tsx; WorktreeBaseBranchPicker.tsx | have | "Current checkout" is a static label in apps/desktop/src/main.blood (below_composer) (updated 2026-12-31) | M | high |
| Create isolated worktree for a thread | apps/server/src/vcs/GitVcsDriver.ts | have | apps/desktop/src/main.blood:4547; hidden under Terminal > Tools; no base branch; branch is blood-t3/<id> (updated 2026-12-31) | S | high |
| Reuse existing / previous worktree; new thread in this worktree | apps/web/src/components/PreviousWorktreeItemContent.tsx | partial | apps/desktop/src/main.blood:4337 prints git worktree list as text only | S | med |
| Remove worktree / automatic cleanup rules | apps/web/src/components/settings/WorktreesSettings.tsx | partial | settings.blood Worktrees page; main.blood Msg.RemoveWorktree; no automatic rules | M | med |
| Worktree settings: location, branch naming, submodules, sparse, fast checkout | apps/web/src/components/settings/WorktreesSettings.tsx | missing | none | M | low |
| Worktree setup script and custom worktree layout with command approval | apps/web/src/components/WorktreeLayoutApprovalDialogHost.tsx | missing | none | M | low |
| Uncommitted change list with +/- totals and per-file diff | apps/web/src/components/DiffPanel.tsx | have | apps/desktop/src/main.blood:3126,3016,3816; uncommitted vs HEAD only, plain text, 12 files max (updated 2026-12-31) | M | high |
| Branch comparison / commits view / per-turn git diff | apps/web/src/components/DiffPanel.tsx | missing | none | M | med |
| Multi-repository projects (discovery, per-repo git actions, worktrees) | apps/web/src/components/WorktreeRepositoriesControl.tsx | missing | none | L | low |
| Open in editor | apps/web/src/components/chat/OpenInPicker.tsx | partial | apps/desktop/src/main.blood:4055 Cursor or Finder only; no editor picker or shortcut | S | med |

## Source control accounts and settings

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| GitHub through gh login, account and versions shown | apps/web/src/components/settings/SourceControlSettings.tsx | have | apps/desktop/src/screens.blood:302,507 | S | med |
| GitLab, Forgejo/Gitea, Bitbucket, Azure DevOps, GitCafe, Origin, TanStack | packages/source-control-* | missing | none | L | low |
| Saved tokens, app sign-in, several GitHub accounts, host enable/disable | apps/web/src/components/settings/SourceControlAccountSettings.tsx; SourceControlTokenSettings.tsx | missing | none | M | low |
| Automatically pull the default branch | apps/server/src/vcs/VcsStatusBroadcaster.ts | partial | apps/desktop/src/screens.blood:271 runs only at launch and on toggle, one project (apps/desktop/src/main.blood:3962,5840) | S | med |
| Default merge method | apps/web/src/components/settings/SourceControlSettings.tsx | have | apps/desktop/src/screens.blood:283,507 | S | low |
| Remove agent credits when merging | apps/web/src/components/settings/SourceControlSettings.tsx | missing | none | S | low |

## Pull requests

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| PR list screen (open PRs) | apps/web/src/components/pullRequest/PullRequestsPage.tsx | partial | apps/desktop/src/screens.blood:236,439; 30 open PRs of the current project only, loads synchronously (updated 2026-12-31) | M | high |
| List across all projects/environments, groups, filters, search, sort, saved views | apps/web/src/components/pullRequest/PullRequestListFilters.tsx; pullRequestSavedViews.ts | missing | none | M | med |
| PR detail panel (summary, body, author, branches) | apps/web/src/components/pullRequest/PullRequestDetailPanel.tsx | partial | click opens browser: apps/desktop/src/main.blood:3997 (updated 2026-12-31) | L | high |
| PR code tab: diff, viewed files, line comments | apps/web/src/components/pullRequest/PullRequestCodeTab.tsx | missing | none | L | med |
| PR timeline/comments, reply, reactions, resolve threads | apps/web/src/components/pullRequest/PullRequestTimelineTab.tsx | missing | none | L | med |
| PR checks status, logs, approve workflows | apps/web/src/components/pullRequest/PullRequestChecksPopover.tsx | have | none (updated 2026-12-31) | M | high |
| Submit review (approve / request changes) | apps/web/src/components/pullRequest/PullRequestReviewForm.tsx | missing | none | M | med |
| Merge a PR with confirm | apps/web/src/components/pullRequest/PullRequestDetailActions.tsx | partial | apps/desktop/src/screens.blood:253, apps/desktop/src/main.blood:3945; no checks/conflict state, no auto-merge or queue | S | med |
| Close/reopen, draft/ready, auto-merge, revert, merge queue | apps/web/src/components/pullRequest/PullRequestActionsMenu.tsx | missing | none | M | med |
| Edit title/body/base, labels, reviewers | apps/web/src/components/pullRequest/PullRequestTitleEditor.tsx; PullRequestReviewerPicker.tsx | missing | none | M | low |
| Work on a PR: check out into thread or new worktree | apps/web/src/components/PullRequestThreadDialog.tsx | partial | none (updated 2026-12-31) | M | high |
| Add PR / check / comment to chat context | apps/web/src/components/PullRequestContextDetails.tsx | missing | none | M | med |
| Link PRs to a thread; auto-link; sidebar PR badge | apps/web/src/components/pullRequest/LinkPullRequestDialog.tsx; ThreadStatusIndicators.tsx | missing | none | M | high |
| Watch / babysit a PR (wake agent on checks, comments) | apps/server/src/pullRequest/PullRequestWatchService.ts | missing | none | L | med |
| Agent PR tools (read, open, comment, merge) | apps/server/src/pullRequest/PullRequestService.ts | missing | none | M | med |
| Stacked PRs: view, merge, rebase stack | apps/web/src/components/pullRequest/PullRequestStackMenu.tsx | missing | none | L | low |
| AI review guide tab | apps/web/src/components/pullRequest/PullRequestGuideTab.tsx | missing | none | M | low |
| Sharing PR reads across environments | apps/web/src/components/settings/PullRequestRoutingSettings.tsx | missing | none | L | low |

## Issues

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Issues list screen | apps/web/src/components/issue/IssuesPage.tsx | partial | apps/desktop/src/screens.blood:236, apps/desktop/src/main.blood:3933; 30 open GitHub issues of one project, click opens browser | S | med |
| Issue filters, search, saved views, cross-project | apps/web/src/components/issue/IssueListFilterPickers.tsx | missing | none | M | low |
| Issue detail: comments, edit, transition, labels, assignees | apps/web/src/components/issue/IssueDetailPanel.tsx | missing | none | L | med |
| Link issue to thread / add to chat; agent link_issue | apps/web/src/components/issue/IssueThreadLinks.tsx | missing | none | M | med |
| Linear and Jira trackers | packages/issue-tracker-linear; issue-tracker-jira | missing | none | L | low |
| Triage an issue (no-project triage thread) | apps/server/src/triage/TriageService.ts | missing | none | S | low |

## Usage and limits

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Usage screen with consent, tokens and estimated cost | apps/web/src/components/usage/UsagePage.tsx | have | apps/desktop/src/screens.blood:393, apps/desktop/src/main.blood:3965 | S | med |
| Breakdown by agent / model / day; time ranges and cost/token toggle | apps/web/src/components/usage/UsagePage.tsx; usageBreakdown.ts | partial | apps/desktop/src/screens.blood:393 fixed 30 days (14 recent days), bars only | M | med |
| Providers covered (Grok, OpenCode, Antigravity, Pi, Muse) | apps/server/src/usage/UsageService.ts | partial | apps/desktop/helpers/usage_scan.py:59 Claude and Codex only | M | med |
| Per-agent usage access settings | apps/web/src/components/usage/UsageAccessDialog.tsx | partial | apps/desktop/src/screens.blood:393 one global Allow; cannot revoke | S | low |
| Subscription limits tab | apps/web/src/components/usage/UsageLimits.tsx | partial | apps/desktop/src/screens.blood:377; Claude + Codex, this Mac only, no pooling | M | high |
| Limits inside chat (/usage-limits, composer, thread details) | apps/web/src/components/chat/ComposerUsageLimits.tsx | missing | none | S | med |
| Redeem reset credits | apps/web/src/components/usage/UsageLimits.tsx | missing | none | M | low |
| Custom model prices, model mapping and filters | apps/web/src/components/usage/UsagePriceOverrides.tsx | missing | prices hard-coded in usage_scan.py | M | low |
| Usage providers: CLIProxyAPI hub / HTTP quota source | apps/web/src/components/settings/AddUsageLimitSourceDialog.tsx | missing | none | M | low |

## Workflows, scheduled tasks, background work

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Workflows engine (TypeScript files, triggers, agent steps) | apps/server/src/workflows/WorkflowEngine.ts | missing | none | L | low |
| Workflows page: inbox, runs, approvals, definition editor | apps/web/src/components/workflows/WorkflowsPage.tsx | missing | none | L | low |
| Scheduled tasks: create, edit, pause, run now | apps/web/src/components/settings/ScheduledTasksSettings.tsx | missing | none | L | med |
| Webhook automations (local or LAN URL) | apps/server/src/scheduledTasks/webhookRoute.ts | missing | none | L | low |
| Public webhook URL and offline holding (T3 Connect) | apps/server/src/scheduledTasks/RelayDeliveryProof.ts | hosted | none | L | low |
| Background service (runs with window closed, starts at login) | apps/server/src/cloud/bootService.ts | missing | none (apps/http_server is a manual loopback API, not a service) | M | med |
| Keep awake / background activity and power policy | apps/server/src/background/KeepAwake.ts | have | none (updated 2026-12-31) | S | med |
| Continue active threads after restart, crash or update | apps/server/src/serverRuntimeStartup.ts | partial | state and provider session persist (apps/desktop/src/main.blood:2240,2255); no auto-resume of an interrupted turn | M | med |

## Onboarding, projects, data import

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Welcome / first-run page | apps/web/src/components/onboarding/WelcomePage.tsx | missing | none | M | low |
| Install and sign in to agents from the app | apps/web/src/components/onboarding/WelcomeAgentSetup.tsx | partial | apps/desktop/src/settings.blood:249 shows status and copies the login command; no install or in-app sign-in | M | med |
| Import projects and past Claude/Codex/Pi conversations | apps/server/src/project/AgentSessionImporter.ts | missing | none (session logs read only for token counts) | L | high |
| Migrate threads from T3 Code database (V1/V2) | docs/user/thread-migration.md; apps/server/src/persistence | missing | none (no reader for ~/.t3 state) | M | high |
| Browser profile/session import | apps/web/src/components/settings/BrowserImportWizard.tsx | missing | none | L | low |
| Add project from a local folder | apps/web/src/components/CommandPaletteAddProject.tsx | partial | apps/desktop/src/main.blood:4079 native picker then new thread; no project record without a thread | S | high |
| Clone a repository (URL or host search, background) | apps/web/src/components/CommandPaletteAddProject.tsx; ProjectCloneToastCoordinator.tsx | missing | none | M | med |
| New project from scratch (git init, README, GitHub repo) | apps/server/src/project/ManagedProjectFolders.ts | missing | none | M | low |
| Threads with no project (scratch) | docs/user/thread-sidebar.md; apps/server/src/project | missing | none (falls back to current folder or HOME, apps/desktop/src/main.blood:4644) | S | med |
| New-thread project picker | apps/web/src/components/CommandPalette.tsx | partial | apps/desktop/src/main.blood:3453 "or choose another project" opens folder picker; no list of known projects | S | high |
| Project page / settings (/projects/$key): list all projects, per-project overrides | apps/web/src/routes/projects.$projectKey.tsx; apps/web/src/components/settings/ProjectSettingsPanel.tsx | partial | apps/desktop/src/settings.blood:364 current folder only: Save/Clear provider+permission, Create t3.json | M | med |
| Project icon, rename, pin, archive, remove; sidebar project filter and grouping | apps/web/src/components/settings/ProjectsSettings.tsx; sidebar/SidebarProjectScopeMenu.tsx | partial | main.blood Msg.ToggleGrouped / group_order, draw_badge initials; no rename, pin, archive, remove or filter | M | med |
| Project actions (t3.json scripts) run from header | apps/web/src/components/ProjectScriptsControl.tsx | partial | t3.json loaded and printed apps/desktop/src/main.blood:4369; CLI run-cmd only; no action buttons | M | med |
| Inherit project defaults from t3.json | docs/user/t3-json.md | partial | apps/desktop/src/main.blood:4644 provider and permission only | S | low |

## Remote environments, pairing, SSH, Tailscale

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Server that remote clients can drive (full API, live events) | apps/server/src/ws.ts | partial | apps/http_server/src/main.blood:174 loopback HTTP, token, no streaming; desktop does not use it | L | med |
| Add environment and switch between machines in the app | apps/web/src/components/settings/AddEnvironmentDialog.tsx | missing | packages/client_runtime not used by apps/desktop | L | med |
| LAN network access and pairing link/QR | apps/desktop/src/backend/DesktopServerExposure.ts; apps/server/src/auth/PairingGrantStore.ts | missing | none | L | med |
| Authorized devices list, sessions, revoke, access scopes | apps/web/src/components/settings/AuthorizedClientsSettings.tsx | missing | packages/auth has token scopes only; no UI | M | low |
| Desktop-managed SSH environments | apps/desktop/src/ssh/DesktopSshEnvironment.ts; packages/ssh | missing | none | L | med |
| Tailscale HTTPS and multiple routes per machine | apps/desktop/src/backend/tailscaleEndpointProvider.ts; packages/tailscale | missing | none | M | med |
| Environments map, names/icons, offline handling | apps/web/src/components/settings/EnvironmentsMap.tsx | missing | none | M | low |
| Load balancing new threads across machines | apps/web/src/components/settings/LoadBalancingSettings.tsx | missing | none | M | low |
| Link environments: cross-machine delegation and thread read | apps/server/src/peer/PeerLinks.ts | missing | none | L | low |
| Continue a thread on another machine | apps/server/src/peer/handoff | missing | "Handoff" button is a local provider preview, not a machine move | L | low |
| Port forwarding / remote browser streaming | apps/web/src/components/CommandPalettePortForwardItems.tsx | missing | none | L | low |
| Headless CLI (t3 up/serve/pair/status/doctor) | apps/server/src/cli | partial | apps/server/src/main.blood:205 local thread/git/mcp commands; no up, pair, service, connect | M | low |
| Outside agents control the app over MCP | apps/server/src/mcp | missing | none (app is an MCP client only) | L | med |
| WSL backend (Windows only) | apps/desktop/src/wsl | missing | none | L | low |

## Cloud and account

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| T3 account sign-in (Clerk) and welcome sign-in step | apps/web/src/components/clerk; onboarding/DesktopSignInStep.tsx | hosted | none | M | low |
| T3 Connect tunnel: link host, all devices auto-add | apps/server/src/cloud/CloudLink.ts | hosted | none | L | med |
| Host join requests and new-device approval | apps/web/src/components/cloud/HostRequests.tsx | hosted | none | M | low |
| Tunnel usage, relay client, T3 Chat plan limits | apps/web/src/components/cloud/TunnelUsage.tsx | hosted | none | S | low |
| Hosted web app app.t3.codes | apps/web/src/routes/pair.tsx; apps/web | hosted | none | L | low |
| Guest share links for a thread | apps/server/src/guest/GuestShareService.ts | hosted | none | L | low |
| Prompt links / copy prompt link (t3code:// deep links) | docs/user/prompt-links.md | missing | no URL scheme or link copy | S | low |
| Agent feedback reports to T3 | apps/server/src/feedback/FeedbackService.ts | hosted | none | M | low |
| Product telemetry / OTLP diagnostics export | apps/desktop/src/telemetry | missing | none (ingest to T3 is hosted; custom OTLP export is not) | M | low |
| Managed policy (admin lockdown) | docs/user/managed-policy.md | missing | none | M | low |

## Mobile companion

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| iOS/Android app: threads, chat, approvals, terminal, git, PRs, usage | apps/mobile; apps/mobile-nitro | missing | none | L | high |
| Pair phone by QR over LAN/Tailscale | apps/server/src/cli/pair.ts | missing | none | M | high |
| Push notifications and Live Activities | apps/server/src/relay/AgentAwarenessRelay.ts | hosted | none | L | med |
| Phone use away from home via T3 Connect | apps/server/src/cloud | hosted | none | L | med |
| Home-screen widgets made by agents | apps/server/src/homeWidgets.ts | missing | none | L | low |

## Install and auto-update

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Signed, distributable Mac app (download, brew) | packaging; scripts | partial | dist/Blood T3.app is a local ad-hoc signed build; no installer or release feed | M | med |
| Desktop auto-update (check, download, restart, release notes) | apps/desktop/src/updates/DesktopUpdates.ts | missing | none | L | med |
| Stable / Nightly update track | apps/desktop/src/updates/updateChannels.ts | missing | none | S | low |
| Update everything (app, servers, providers) | apps/web/src/components/sidebar/UpdateEverythingDialog.tsx | missing | none | M | low |
| Provider CLI update notices and one-click/auto update | apps/web/src/components/ProviderUpdatesAction.tsx | missing | apps/desktop/src/settings.blood:235 shows version only | M | med |
| About page with version and welcome reopen | apps/web/src/routes/_chat.settings.about.tsx | partial | apps/desktop/src/settings.blood:401 name and data file only; no version | S | low |
| Add the t3 command to PATH | apps/web/src/components/InstallT3Commands.tsx | missing | none | S | low |
| Devices panel (simulators/emulators) and agent device tools | apps/web/src/components/device/DevicePanel.tsx | missing | none | L | low |
