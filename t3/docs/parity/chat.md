# Chat thread and composer parity (original v0.1.17 vs blood-t3)

Read from code only; nothing built or run. Original paths are under apps/web/src (C = components/chat). M = apps/desktop/src/main.blood.


## Message display

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Markdown: headings, lists, emphasis, links, quotes | components/ChatMarkdown.tsx | partial | M:2835-2913 only #, -/*, **, backtick; no italics, links, quotes, numbered/nested lists (updated 2026-12-31) | L | high |
| Clickable web links with context menu (open, copy) | components/chat/externalLinkContextMenu.ts | have | none (links render as raw text) (updated 2026-12-31) | M | high |
| File links in replies (open, preview, diff, reveal) | components/chat/MarkdownFileLink.tsx | partial | none (updated 2026-12-31) | M | high |
| Thread links and pull request chips | components/chat/MarkdownThreadLink.tsx | missing | none | M | low |
| Tables (with copy as CSV/Markdown/HTML/PNG) | components/chat/MarkdownTable.tsx | partial | none (pipes shown as text) (updated 2026-12-31) | M | high |
| Task lists, footnotes, GitHub alerts, collapsible details | components/ChatMarkdown.tsx | partial | checkboxes only (2026-12-31) | M | low |
| Code block with language label and highlighting | components/chat/MarkdownCodeBlock.tsx | partial | M:2710-2783 generic keyword colouring; no real grammars; lines do not wrap or scroll | L | high |
| Copy code button | components/chat/MarkdownCodeBlock.tsx | have | M:2764, M:3900 | S | high |
| Code block wrap toggle and Run in terminal | components/chat/MarkdownCodeBlock.tsx | partial | Run button on shell blocks; no wrap toggle (updated 2026-12-31) | S | med |
| Math rendering | components/ChatMarkdown.tsx | missing | none | L | low |
| Mermaid diagrams | components/chat/MermaidDiagram.tsx | missing | none | L | low |
| HTML render frames and MCP app views | components/chat/HtmlRenderFrame.tsx, components/chat/McpAppFrame.tsx | missing | none | L | low |
| Inline images and video in messages | components/chat/ChatMarkdownMedia.tsx | missing | none | L | med |
| Expanded image viewer, zoom, draw/annotate on image | components/chat/ExpandedImageDialog.tsx | missing | none | L | med |
| User message bubble with attachment previews and download | components/chat/TimelineUserMessageRow.tsx | partial | M:3165-3204 filename text only | M | med |
| Long user message collapse (Show full message) | components/chat/TimelineUserMessageRow.tsx | have | folds past 12 lines (2026-12-31) | S | low |
| Message timestamps | components/chat/TimelineAssistantRows.tsx | partial | time on the "Worked for" line only (2026-12-31) | S | med |
| Copy message button | components/chat/MessageCopyButton.tsx | have | none (updated 2026-12-31) | S | high |
| Select and copy transcript text (rich markdown copy) | markdown-clipboard (web/src) | partial | palette: Copy conversation; no selection (2026-12-31) | L | high |
| Reply to response / cite selected text | components/chat/AssistantSelectionToolbar.tsx | missing | only Cite of a previewed file's first line M:4431 | M | med |
| Right-click context menus in chat | components/ChatMarkdown.tsx | partial | none (updated 2026-12-31) | M | med |
| Right-to-left text direction | components/chat/markdownTextDirection.ts | missing | none | M | low |

## Timeline behaviour

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Full scrollable history | components/chat/MessagesTimeline.tsx | partial | M:3462-3505 shows last 4 messages, no scroll; older only via "Show earlier messages" toggle | M | high |
| Follow output while streaming, scroll to end | components/chat/useTimelineFollow.ts | have | main.blood draw_screen messages anchor + btn_latest "Jump to latest"; Msg.ChatWheel | M | high |
| Restore scroll position per thread | components/chat/useTimelinePositionRestore.ts | partial | main.blood chat_offset/chat_scroll_tid keeps only the last scrolled thread | S | med |
| Load earlier turns / skipped items paging | components/chat/MessagesTimeline.tsx | partial | M:3462 toggle only | S | low |
| Timeline minimap and next/previous turn keys | components/chat/TimelineMinimap.tsx | missing | none | M | low |
| Find in thread with highlights | components/chat/ThreadFindBar.tsx | missing | none | L | med |

## Streaming and work display

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Live streaming reply | components/chat/MessagesTimeline.tsx | partial | M:1951-1979, M:3498-3502; re-parses whole log each tick; not shown in history view; only Claude/Codex/Grok parsed M:2163-2169 | M | high |
| Working indicator with elapsed time | components/chat/ThreadStatusLine.tsx, components/chat/AgentElapsed.tsx | partial | M:3501 static "Working…"; duration only after finish M:2011 | S | med |
| Tool call rows with status and failure | components/chat/TimelineWorkEntryRow.tsx | have | M:2199-2209 name plus one line, cut to 88 chars M:2827; no status or error (updated 2026-12-31) | L | high |
| Expand tool call to see input/output | components/chat/TimelineWorkEntryRow.tsx, components/chat/CommandOutputPanel.tsx | partial | none (tool results are dropped) (updated 2026-12-31) | L | high |
| File edit / read / search results with diffs | components/chat/FileToolResult.tsx, components/chat/FileReadResult.tsx, components/chat/FileSearchResults.tsx | partial | none in chat; only workspace diff from env card M:3816 (updated 2026-12-31) | L | high |
| Group/fold work per turn ("Worked for") | components/chat/TimelineWorkGroupRows.tsx | partial | M:2793-2831; one global toggle for all turns, tools moved away from their place in the text | M | high |
| Thinking / reasoning display | components/chat/TimelineWorkEntryRow.tsx | missing | none | M | med |
| Todo / task list progress | components/chat/ThreadDetailsTasks.tsx | have | none (shows only a TodoWrite line) (updated 2026-12-31) | M | high |
| Subagent bar, subagent threads, background work | components/chat/ProviderSubagentBar.tsx, components/chat/BackgroundWorkDetails.tsx, components/chat/ThreadSubagentsPanel.tsx | missing | none | L | med |
| Workflow and automation rows | components/chat/WorkflowOpeningBlock.tsx | missing | none | L | low |
| Context compaction rows and prompt to compact | components/chat/compaction.logic.ts | missing | only "/compact" in command list M:2300 | M | med |

## Turn control

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Send message | components/chat/ComposerPrimaryActions.tsx | have | M:4722-4797 | S | high |
| Stop generation | components/chat/ComposerPrimaryActions.tsx | have | M:4852-4925; for Codex/Grok saves raw JSON log as the reply (M:4863) (updated 2026-12-31) | S | high |
| Force stop when agent does not respond | components/chat/useForceStopThread.ts | partial | main.blood Msg.StopSelected -> kill_stream_pid (TERM then KILL on the process tree); no separate stuck-agent prompt | S | low |
| Run several threads at once | components/ChatView.tsx | have | one app-wide stream M:141, M:2547, M:4747 (updated 2026-12-31) | L | high |
| Queue a message while running (list, edit, remove, send now) | components/chat/QueuedRunsControl.tsx | have | M:4747-4749 rejects "A reply is already running" (updated 2026-12-31) | L | high |
| Steer the running turn | components/chat/ComposerPrimaryActions.tsx | partial | main.blood Msg.SendQueuedNow stops the reply and sends the queued message; no in-turn steering; queue.blood draw_queue | M | high |
| Send in background / send and new or next thread | components/chat/useComposerSend.ts | missing | none | M | low |
| Send to multiple models | components/chat/useMultipleModelSend.ts | missing | none | M | low |
| Retry failed or last turn | components/chat/ThreadErrorBanner.tsx | partial | M:3585, M:4798 "Retry reply" reruns from latest stored message (after a reply it is not a regenerate); hidden in ⋯ menu | S | med |
| Error banner with provider message and actions | components/chat/ThreadErrorBanner.tsx | partial | M:2002-2008 one notice line; partial reply text is discarded on failure (updated 2026-12-31) | M | high |
| Usage limit recovery (resume at reset, snooze) | components/chat/UsageLimitRecoveryBanner.tsx | missing | none | M | med |
| Edit message from here (revert, optionally files) | components/chat/useTimelineRewind.ts | partial | M:4268-4303 only records an event; nothing restored (updated 2026-12-31) | L | high |
| Checkpoints / revert files per turn | components/chat/useTimelineRewind.ts | missing | M:4285 says not restored | L | med |
| Fork from a response (/fork) | components/chat/TimelineAssistantRows.tsx | missing | none | L | med |
| Side chat (/side, /btw) | components/chat/SideThreadPane.tsx | missing | none | L | med |
| Resume provider session across turns | server side | partial | M:2571-2575 Claude only; Codex/Grok resend last 8 messages (providers.blood:254) | M | high |

## Approvals, questions, plans

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Command / file approval prompt | components/chat/ComposerPendingApprovalActions.tsx | partial | M:3508-3518, M:4033; Claude only, 4 lines of detail, no diff | M | high |
| Approval options: always allow this session, cancel, decline with feedback | components/chat/TimelinePendingApprovalRow.tsx | have | Allow/Deny only M:3515-3516 (updated 2026-12-31) | S | high |
| Child/subagent thread approvals | components/chat/ChildThreadApprovals.tsx | missing | none | M | low |
| Agent questions (options, multi-select, custom answer, navigation, attachments) | components/chat/ComposerPendingUserInputPanel.tsx | have | AskUserQuestion falls into generic Allow/Deny M:2375-2397; no answers sent (M:2400) (updated 2026-12-31) | L | high |
| Proposed plan card (expand, copy, download, save to workspace) | components/chat/ProposedPlanCard.tsx | partial | main.blood draw_screen ExitPlanMode card (plan_text, Approve and build / Keep planning); no copy, download or save | M | med |
| Secret request cards, pasted-secret protection | components/chat/SecretRequestCard.tsx, components/chat/PastedSecretChips.tsx | missing | none | L | low |
| Link / handoff / feedback request cards | components/chat/LinkRequestCard.tsx, components/chat/HandoffRequestCard.tsx, components/chat/FeedbackRequestCard.tsx | missing | none | M | low |

## Composer editing

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Multi-line input, Shift+Enter, auto-grow, expand | components/ComposerPromptEditorTiptap.tsx | partial | M:3536-3537 one fixed 54px field; Enter always sends (single-line inferred from toolkit use) (updated 2026-12-31) | L | high |
| Rich markdown editing (lists, code blocks, inline chips, undo grouping) | components/ComposerPromptEditorTiptap.tsx | missing | plain field M:3536 | L | med |
| Arrow-up prompt history | components/chat/composerPromptHistory.ts | partial | last prompt only, and only when the composer is not focused (2026-12-31) | S | med |
| Suggested next prompt | components/chat/usePromptSuggestion.ts | missing | none | M | low |
| Focus composer on thread open / type-to-focus / paste-to-focus | components/chat/useComposerFocus.ts, components/chat/usePasteToFocusComposer.ts | missing | none found | S | high |
| Prompt length limit warning | components/chat/ComposerPromptLengthValidation.tsx | missing | none | S | low |
| Per-thread draft saved | composerDraftStore.ts | partial | M:410-433, M:4241-4250; text and attachments saved; draft typed before first thread exists is not | S | high |
| Stash drafts (menu, restore, delete, shortcut) | components/chat/ComposerStashMenu.tsx | have | M:3290, M:3733-3751, M:5431; button hidden in ⋯ menu | S | med |

## Attachments and mentions

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Attach files button | components/chat/useComposerAttachmentIntake.ts | partial | M:3550, M:5281; text inlined up to 8 KB/file 24 KB total M:802-857 | M | high |
| Send images to the model | components/chat/composerAttachmentFiles.ts | missing | M:850 binary files become a path note only | L | high |
| Paste image / file into composer | components/chat/useComposerAttachmentIntake.ts | missing | none | M | high |
| Large paste folds into a text attachment | components/chat/useComposerAttachmentIntake.ts | missing | none | S | med |
| Drag and drop files/folders | components/chat/TimelineOverlays.tsx, components/chat/workspaceFileDrop.ts | missing | none (PARITY_MATRIX.md: toolkit gap) | L | high |
| Drag a thread into composer as context | components/chat/threadContextDrag.ts | missing | none | M | low |
| Attachment chips with thumbnails | components/chat/ComposerAttachmentStrip.tsx | partial | M:3527-3535 "× name" buttons | S | med |
| @ file mentions | components/chat/useComposerMenuItems.ts | partial | M:2275-2291, M:3538-3541; case-sensitive substring, 8 max, mouse only, inserts plain text, no folders/fuzzy | M | high |
| @ mention threads, pull requests, models, machines | components/chat/ComposerCommandMenu.tsx | missing | none | M | med |
| Slash commands: /model /fork /side /btw /clear | components/chat/useComposerMenuItems.ts | missing | none; list is /compact /init /review plus .claude/commands M:2298-2316 | M | med |
| Provider slash commands | components/chat/composerSlashCommandSearch.ts | partial | M:2299-2316, M:2578; Claude command files only, no descriptions, not from provider | M | med |
| Skills ($ / slash picker, inline chips) | components/chat/SkillInlineText.tsx | partial | user and project skills listed in the / picker; no chips or $ (2026-12-31) | M | high |
| Command menu keyboard navigation | components/chat/composerCommandKey.ts | have | M:3539-3541 buttons; Enter sends instead of picking (updated 2026-12-31) | S | high |

## Composer controls

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Model picker with search, provider rail | components/chat/ProviderModelPicker.tsx | have | M:3044-3089 | S | high |
| Model favourites, keyboard jump | components/chat/ModelPickerContent.tsx | partial | main.blood draw_model_picker star -> Msg.ToggleFavModel; modelprefs.blood arranged_models; no keyboard jump | S | med |
| Reasoning effort | components/chat/TraitsPicker.tsx | have | M:3091-3111, M:2595 | S | high |
| Fast mode / other model traits | components/chat/TraitsSpeed.tsx | missing | none | S | med |
| Permission mode menu | components/chat/runtimeModeConfig.ts | partial | M:3542-3547; 3 of 4 modes (no Auto); opened only from new-thread row or picker footer | S | high |
| Context window meter and usage limits in composer | components/chat/ComposerUsageLimits.tsx | missing | separate usage screen only | M | med |
| Provider status / setup / add provider banners | components/chat/ProviderStatusBanner.tsx, components/chat/ComposerAddProviderDialog.tsx | partial | M:2561-2568 notice text only | M | med |
| Composer banner stack (server update, held send, clone, etc.) | components/chat/ComposerBannerStack.tsx | missing | none | M | low |
| Collapsed/resting composer and pop-out composer | components/chat/useComposerRestingTransition.ts | missing | none | M | low |
| New-thread hero: project and branch / worktree / machine pickers | components/chat/DraftHeroHeadline.tsx, components/chat/ComposerControlsBar.tsx | partial | M:3444-3456, M:3596-3612 folder picker and branch label only | M | high |
| Worktree setup progress card | components/chat/WorktreeSetupCard.tsx | missing | M:4547 one-line result in drawer | M | low |

## Voice

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Dictation with level meter, stop, model setup, shortcut | components/chat/ComposerSpeechButton.tsx, components/chat/VoiceInputPill.tsx | partial | M:4385-4406 fixed 6 s recording, blocks the UI, unverified in window | M | med |
| Read aloud replies | components/chat/ReadAloudButton.tsx | missing | none | M | low |

## Thread header and actions

| feature | original file | status | evidence in rewrite | size | daily use |
|---|---|---|---|---|---|
| Title, project breadcrumb (click for new thread), rename by click | components/chat/ChatHeader.tsx | partial | M:3410-3428; rename only via composer ⋯ row M:3575, M:4987 | S | med |
| Thread actions menu / header context menu | components/threadActionMenu.logic.ts | partial | M:3423 opens extra buttons under the composer, M:3569-3593; no menu | M | med |
| Settle / unsettle | threadActionMenu.logic.ts | have | M:3578-3582, M:4927 | S | high |
| Pin, snooze, mark unread, groups | threadActionMenu.logic.ts | partial | main.blood sidebar menu: TogglePin, SnoozeThread, MarkUnread; group by project only, no manual groups | M | med |
| Regenerate title / auto title | threadActionMenu.logic.ts | partial | M:2140, M:4774 first-words title only | S | low |
| Copy thread ID / branch / path, delete or discard | threadActionMenu.logic.ts | partial | main.blood sidebar menu_copy, menu_copy_id, Msg.DeleteThread; no branch copy | S | med |
| Hand off to another provider or machine | components/chat/ThreadHandoffDialog.tsx | partial | M:4256 only previews text; provider switch via model picker M:4816 | M | low |
| Share with guest, pop-out thread | components/chat/GuestShareControls.tsx | missing | none | L | low |
| Open in editor picker | components/chat/OpenInPicker.tsx | partial | M:4055 Cursor or Finder only | S | med |
| Thread details panel (PRs, issues, tasks, servers, usage) | components/chat/ThreadDetailsPanel.tsx | partial | M:3126-3162 env card with branch and changed files | L | med |
| Child/parent thread relationships | components/chat/ThreadRelationshipsControl.tsx | missing | none | M | low |

Counts: have 18, partial 47, missing 42
