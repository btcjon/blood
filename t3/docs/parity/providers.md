# Providers and models parity audit (read-only, code reading only; nothing built or run)

Original paths are relative to t3-original-source. Rewrite: main.blood, settings.blood, screens.blood = apps/desktop/src/; providers.blood, adapters.blood, stream.blood = packages/providers/src/. 'm123' = main.blood:123.
Counts (excluding the Copilot extra): have 14, partial 21, missing 48.

## Settings > Providers page

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Providers page: instance list + detail pane | apps/web/src/components/settings/ProviderSettingsPanel.tsx | partial | settings.blood:198-299; only claude/codex/grok plus other installed CLIs (s222-223) | M | med |
| Add provider (wizard: driver picker, name, ID, config, sign-in) | apps/web/src/components/settings/AddProviderInstanceDialog.tsx | missing | none | L | med |
| Multiple instances per driver (e.g. work/personal) | apps/web/src/components/settings/AddProviderInstanceDialog.tsx | missing | providers.blood:40-95 fixed list of 8 ids | L | med |
| Delete instance | apps/web/src/components/settings/ProviderInstanceCard.tsx | missing | none | S | low |
| Rename instance (display name) | apps/web/src/components/settings/ProviderInstanceCard.tsx | missing | none; names fixed at main.blood:2049-2057 | S | low |
| Reset default instance to defaults | apps/web/src/components/settings/ProviderSettingsPanel.tsx | missing | none | S | low |
| Accent colour per instance | apps/web/src/components/settings/ProviderAccentColorPicker.tsx | missing | none | S | low |
| Enable/disable provider | apps/web/src/components/settings/ProviderInstanceCard.tsx | partial | settings.blood:249, main.blood:3886-3894: only hides it from the picker rail (m3062); run_turn (m2546-2569) and new-thread defaults ignore it; sidebar provider buttons still list it (m3339-3344) | S | med |
| Status headline (installed / authenticated / needs attention / error text) | apps/web/src/components/settings/providerStatus.ts | partial | settings.blood:100-117, 276-281: Signed in / Not signed in / Not installed only | S | med |
| Show signed-in account (email/plan, redacted) | apps/web/src/components/settings/ProviderInstanceCard.tsx | missing | settings.blood:102-111: only 'Signed in' or 'with ChatGPT' | S | low |
| Version shown | apps/web/src/components/settings/ProviderInstanceCard.tsx | have | settings.blood:272 | S | low |
| Compatibility advisory (unsupported / broken version) | apps/web/src/components/settings/providerStatus.ts | missing | none | S | low |
| Update available badge, copy update command, run update | apps/web/src/components/settings/ProviderInstanceCard.tsx | missing | none | M | med |
| Auto-update provider CLIs toggle | apps/web/src/components/settings/ProviderSettingsPanel.tsx | missing | none | M | low |
| Refresh provider status button | apps/web/src/components/settings/ProviderSettingsPanel.tsx | have | settings.blood:214, main.blood:5411-5422 (also dumps diagnostics to terminal drawer) | S | med |
| Background status refresh interval | apps/web/src/components/settings/ProviderSettingsPanel.tsx | missing | none; probe only on open/refresh (main.blood:3848, 4802) | S | low |
| Binary path (editable per instance) | apps/web/src/components/settings/ProviderSettingsForm.tsx | partial | settings.blood:282-285 read-only text; only BLOOD_T3_*_BIN env var (providers.blood:100-120) | M | med |
| Launch arguments | apps/web/src/components/settings/ProviderSettingsForm.tsx | have | settings.blood own_args -> Msg.ProviderField; main.blood run_turn appends them | S | med |
| Environment variables per instance, with sensitive flag / secret source | apps/web/src/components/settings/ProviderSettingsForm.tsx | missing | none | L | med |
| CLAUDE_CONFIG_DIR / CODEX_HOME / shadow home | apps/web/src/components/settings/CodexSetupSection.tsx | partial | settings.blood own_home; providercfg.blood home_variable; main.blood run_turn exports it; no shadow home | M | med |
| Claude auto-compact window + compact idle threads | apps/web/src/components/settings/ProviderSettingsForm.tsx | missing | none | M | low |
| Other driver fields (OpenCode server URL/password, Cursor API endpoint, Antigravity auth method) | apps/web/src/components/settings/ProviderSettingsForm.tsx | missing | none | M | low |
| Per-project provider instance overrides / inheritance | apps/web/src/components/settings/ProviderSettingsForm.tsx | missing | only default provider + permission per project (main.blood:5659-5707) | L | low |
| Choose which device's providers to manage | apps/web/src/components/settings/ProviderSettingsPanel.tsx | missing | none; this Mac only | L | low |
| Usage access toggle per instance | apps/web/src/components/settings/ProviderInstanceCard.tsx | partial | one global Allow gate for log scan (screens.blood:398-404) | S | low |

## Sign-in and setup

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Sign in from the app (open browser, method select, copy link, paste redirect URL, cancel) | apps/web/src/components/settings/ProviderAuthenticationSection.tsx | missing | settings.blood:286-292: only 'Copy command' to run in a terminal | L | med |
| Sign out | apps/web/src/components/settings/ProviderAuthenticationSection.tsx | missing | none | S | low |
| Embedded auth terminal | apps/web/src/components/settings/ProviderAuthTerminal.tsx | missing | none | M | low |
| ChatGPT account connect / change / multiple accounts | apps/web/src/components/settings/CodexSetupSection.tsx, AddCodexAccountDialog.tsx | missing | none | L | med |
| Managed runtime install / cancel / remove download | apps/web/src/components/settings/ProviderSetupSection.tsx | missing | settings.blood:284 text only ('Install the CLI') | L | low |

## Models (settings)

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Model list per provider | apps/web/src/components/settings/ProviderModelsSection.tsx | partial | settings.blood:294-309; Claude list hard-coded (settings.blood:54-56); none for other drivers; no capability labels | M | med |
| Filter models in settings | apps/web/src/components/settings/ProviderModelsSection.tsx | missing | none | S | low |
| Set default model for new threads | apps/web/src/components/settings/ProviderSettingsPanel.tsx | have | settings.blood:307, main.blood:3872-3880 | S | med |
| Hide / show model in picker | apps/web/src/components/settings/ProviderModelsSection.tsx | have | eye button per model; hidden count with Show (2026-12-31) | M | high |
| Reorder models (move up/down) | apps/web/src/components/settings/ProviderModelsSection.tsx | missing | none | S | low |
| Favourite toggle in settings | apps/web/src/components/settings/ProviderModelsSection.tsx | missing | none | S | med |
| Add custom model by ID | apps/web/src/components/settings/ProviderModelsSection.tsx | have | settings.blood own_models; providercfg.blood custom_models/all_models (id must match the provider prefix) | M | med |
| Edit custom model (name, options, choices, copy from built-in) | apps/web/src/components/settings/CustomModelEditor.tsx | missing | none | M | low |
| Remove custom model | apps/web/src/components/settings/ProviderModelsSection.tsx | have | settings.blood own_models field; providercfg.blood cfg_set (delete the id from the list) | S | low |
| Text generators (model APIs for titles/commit messages, OpenRouter sign-in) | apps/web/src/components/settings/TextGeneratorsSettings.tsx | missing | none | L | low |

## ACP registry

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Search ACP registry and install an agent | apps/web/src/components/settings/AcpRegistrySearchStep.tsx | missing | none | L | low |
| Local ACP command provider | apps/web/src/components/settings/AcpRegistrySearchStep.tsx | missing | none | L | low |
| ACP native sessions (resume agent-owned conversations) | apps/web/src/components/settings/AcpSessionManagementSection.tsx | missing | none | L | low |
| ACP agent providers config (protocol, base URL, headers) | apps/web/src/components/settings/AcpSessionManagementSection.tsx | missing | none | M | low |

## Composer model picker

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Open picker, choose provider + model, saved per thread | apps/web/src/components/chat/ProviderModelPicker.tsx | have | main.blood:3044-3090, 4816-4850 | M | high |
| Provider rail | apps/web/src/components/chat/ModelPickerSidebar.tsx | have | main.blood:3059-3069 | S | high |
| Search models | apps/web/src/components/chat/ModelPickerContent.tsx | partial | main.blood:3072-3080: case-sensitive substring, current tab only, not across providers | S | high |
| Favourites (star, Favourites tab, default tab) | apps/web/src/components/chat/ModelListRow.tsx, ModelPickerSidebar.tsx | partial | star per model, favourites listed first; no Favourites tab (2026-12-31) | M | high |
| Keyboard: open picker shortcut | apps/web/src/components/chat/ProviderModelPicker.tsx | have | main.blood draw_screen cmd+shift+M -> Msg.ToggleModelMenu | S | med |
| Keyboard: jump 1-9, previous/next provider, arrow/Enter selection | apps/web/src/components/chat/ModelPickerContent.tsx | missing | none | M | med |
| New / Unavailable badges and disabled reasons | apps/web/src/components/chat/ModelListRow.tsx | missing | none | S | low |
| Lock to compatible providers once a session exists | apps/web/src/components/chat/ModelPickerContent.tsx | missing | any switch allowed; handoff sends last 8 messages (main.blood:2582) | S | low |
| Add provider / Provider settings entry from picker | apps/web/src/components/chat/ModelPickerContent.tsx, ComposerAddProviderDialog.tsx | missing | main.blood:3044-3125 has none | S | low |
| Reasoning effort choice, saved per thread | apps/web/src/components/chat/TraitsPicker.tsx, ComposerModelEffort.tsx | partial | main.blood:3091-3111, 1141-1147: fixed list per provider, not per model; no default marker; not sticky across new threads; Codex is passed '--effort' which codex exec likely rejects (UNVERIFIED) | M | high |
| Fast / ultrafast mode | apps/web/src/components/chat/TraitsSpeed.tsx | missing | none | S | med |
| Context window option (e.g. 1M) | apps/web/src/components/chat/TraitsPicker.tsx | missing | none | S | med |
| Thinking toggle / ultrathink | apps/web/src/components/chat/TraitsPicker.tsx | missing | none | S | low |
| Agent option (OpenCode etc.) | apps/web/src/components/chat/TraitsPicker.tsx | missing | none | S | low |
| Permission mode from composer | apps/web/src/components/chat/ComposerModelEffort.tsx | have | main.blood:3117-3121, 3540-3546 | S | high |
| Provider not set up / unauthenticated / broken banner with setup + refresh | apps/web/src/components/chat/ProviderStatusBanner.tsx | partial | main.blood:2557-2567: notice only, on send; no auth check | M | med |
| Usage limits panel in composer (per account, reset credits, manage) | apps/web/src/components/chat/ComposerUsageLimits.tsx | missing | none; separate Usage screen only | M | med |
| Usage limit reached banner: schedule resume / snooze | apps/web/src/components/chat/UsageLimitRecoveryBanner.tsx | missing | error text only (main.blood:1998-2008) | M | med |

## Usage per account

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Subscription limit windows | apps/web/src/components/usage/UsageLimits.tsx | partial | screens.blood:377-416; Claude + Codex only, one account each, Usage screen | M | med |
| Per-account / per-instance usage, reset credits redeem, pooled view | apps/web/src/components/usage/UsageLimitsPooled.tsx | missing | none | M | low |
| External usage sources (hub / HTTP) | apps/web/src/components/settings/UsageProviderSettings.tsx, AddUsageLimitSourceDialog.tsx | missing | none | M | low |

## Drivers and runtime

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Claude driver: run turn with streaming text and tool lines | apps/server/src/orchestration-v2/Adapters/ClaudeAdapter.ts | partial | main.blood:2546-2610, 2174-2215: CLI stream-json; thinking and tool results/output not shown | M | high |
| Claude session resume | apps/server/src/orchestration-v2/Adapters/ClaudeAdapter.ts | partial | main.blood:2571-2575, 2240: only if exactly one new message; after stop/failure/switch falls back to last 8 messages as text | M | high |
| Claude tool approvals | apps/web/src/components/chat/ComposerPendingApprovalActions.tsx | partial | main.blood:3509-3517, 4033: Allow/Deny only; no 'always allow this session', no cancel turn, no diff preview | M | high |
| Claude questions to user (AskUserQuestion) and plan approval | apps/web/src/components/chat/ComposerPendingUserInputPanel.tsx, ProposedPlanCard.tsx | have | main.blood:3509-3517 shows only Allow/Deny; reply returns input unchanged, no answers (updated 2026-12-31) | M | high |
| Codex driver: streaming | apps/server/src/orchestration-v2/Adapters/CodexAdapter.ts | partial | codex exec --json, not app-server; whole messages/actions, no token deltas ((adapters.blood:17-70) | L | high |
| Codex session resume | apps/server/src/orchestration-v2/Adapters/CodexAdapter.ts | missing | main.blood:2571-2575 resume is Claude only | M | high |
| Codex approvals in UI | apps/server/src/orchestration-v2/Adapters/CodexAdapter.ts | missing | stdin /dev/null; approval UI only for Claude (main.blood:1964) | L | high |
| Grok driver (original: 'Grok Build' = cursor driver) | packages/provider-cursor/src | partial | main.blood:2597-2605: grok CLI streaming; no resume, no approval UI, tool titles only | L | med |
| OpenCode driver | packages/provider-opencode/src | partial | providers.blood:388: 'opencode run <prompt>': raw text, no model, resume, approvals or permission mode | L | low |
| Pi driver | packages/provider-pi/src | partial | 'pi -p <prompt>' raw text only | L | low |
| Cursor agent driver | packages/provider-cursor/src | partial | generic '-p' raw text (providers.blood:396); ignores permission mode | L | low |
| Kiro driver | packages/provider-kiro/src | partial | generic '-p'; looks for 'kiro' but original binary is 'kiro-cli' (providers.blood:79-81, 396) | M | low |
| Antigravity (Gemini) driver | apps/server/src/provider/Drivers/AntigravityDriver.ts | missing | none | L | med |
| fx driver | packages/provider-fx/src | missing | none | L | low |
| Muse Code driver | packages/provider-muse/src | missing | none | L | low |
| ACP Registry driver | packages/provider-acp-registry/src | missing | none | L | low |
| (Extra) GitHub Copilot CLI entry, not in original | - | partial | providers.blood:67, 396; generic '-p' raw text | S | low |
| Run turns on several threads at once | apps/server/src/orchestration-v2/ | have | main.blood:2547-2550 'A reply is already running' (updated 2026-12-31) | L | high |
| Stop a running turn, keep partial reply | apps/web/src/components/chat/ComposerPrimaryActions.tsx | have | main.blood:4851-4900: works; partial for Codex/Grok is saved as raw JSON (m4862-4864) (updated 2026-12-31) | S | high |
