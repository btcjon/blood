# Side-by-side tests, 2026-12-31

Original: T3 Code 0.1.17 server, run alone on 127.0.0.1:3999 with its own data folder, viewed
in a browser. Ours: Blood T3 driven offscreen by script. Same model (Claude Haiku 5.5), Full
access, same two-file starting repo in separate folders.

| Task | Original | Blood T3 |
|---|---|---|
| Fix a bug, add a test, run it | passed, 7.3 s | passed, 9 s |
| Change totals | +13 −1, per file | first showed +1 −1; fixed, new files now counted |
| Diff of a new file | listed, collapsible | shows the whole file as added lines |
| Access level picked before first message | applies | was dropped (ran as Standard); fixed |
| Commit | asks the agent ("commit this" suggestion) | Git screen: tick files, type message |
| Follow-up turn after restart | not run | passed (remembered the earlier code) |
| Thread title | short generated title | was the cut-off prompt; now generated |

## Later the same day, two more tasks (same model, same folder contents apart from one earlier test file)

| Task | Original | Blood T3 |
|---|---|---|
| Fix quoted-comma parsing with `csv`, add a test, run it | passed, 12 s | passed, 9 s |
| Follow-up question, no file changes (empty string) | correct, 2.9 s | correct, 4 s |

Also exercised in Blood T3 only, offscreen: Claude's question card (answered, Claude used the
answer), plan approval card (shown), queued message (sent itself after the first reply), a thread
in a new worktree (ran inside it), generated commit message, pull request details against a real
public repository (read only), project action, content search, keep-awake process.

Not triggered: Mac notifications (they would pop up on the screen), merge, pull request checkout.

## Seen in the original and still missing here
Suggested next message; clickable folder and file links in replies; right panel with browser,
terminal, files, diff, pull request, device and side chat; split/unified diff and wrap controls;
Fast mode and Ultracode; model favourites; more models listed.

## Not tested
Mouse clicks and key presses in our window (offscreen only, so nothing popped up on the Mac).
Codex and Grok turns (both at usage limits). Pull request creation and merge against a real
repository.

## Real input, offscreen (`--drive`)

Clicks, typing and key presses go through the toolkit's own hit testing and key routing into a windowless scene. Script lines: `click x y` (window points), `text words`, `key code mods`.

Checked on Claude Haiku: open Settings from the sidebar gear, Cmd+K opens search, click the message box, type, Enter and get the reply, click "Allow" on a permission card and the command runs.

Still not covered: a real window on screen (macOS event delivery, IME, Mac notifications).

## Side by side with the original: menus and settings (2026-12-31)

Original = T3 Code v0.1.17 server with isolated data, viewed in a background browser tab. Ours = offscreen.

| Area | Original | Blood T3 |
|---|---|---|
| Thread menu | Pin, Snooze, Settle, Mark unread, Rename, Regenerate title, Move to project, Continue on another machine, Copy link, Copy other, Archive, Delete | Pin, Snooze, Settle, Mark unread, Rename, Regenerate title, Copy project path, Delete |
| Still missing in the menu | | Move to project, Continue on another machine, Copy link, Copy other |
| Settings pages seen | General, Appearance, Chat, Diffs & pull requests, Keybindings, Voice, SnapShots, Providers, Threads, Browser, Devices, Scheduled tasks, Projects, Source control & issues, Worktrees, more below | General, Appearance, Chat, Keybindings, Providers, Threads, MCP servers, Projects, Source control, Archive, About |
| Settings pages missing | | Diffs & pull requests, Voice, SnapShots, Browser, Devices, Scheduled tasks, Worktrees, Connections |

Checked by real click on ours: Settle, snooze for a day, favourite and hide a model.
Not clicked: Rename, Regenerate title, Mark unread, the worktree-by-default switch.

## Third batch (2026-12-31)

Checked offscreen: Worktrees settings page lists a worktree and removes it after two clicks; long messages fold at 12 lines; checklists show boxes.
Not run: palette "Copy conversation" (it would replace the Mac clipboard), "Show full message" click.

## Fourth batch (2026-12-31)

Checked offscreen: Diffs settings page, a long diff line wraps to its end, Cmd+W closes an open diff.
Not run: the "Hide whitespace changes" effect, "Copy thread ID".

## Fifth batch (2026-12-31)

Checked offscreen: Cmd+Shift+M opens the model picker; Up in an unfocused composer brings back the last prompt. Up while the composer is focused does nothing.
Not run: Cmd+Shift+O, Cmd+Shift+C.

## Third side-by-side (2026-12-31, build b70adae)

| Task | Original | Blood T3 |
|---|---|---|
| Make a failing slug test pass and run it | passed, 9 s | passed, 6 s |

One run each, so the times show no real speed difference. Seen in the original and missing in ours:
a time on each reply, a "Working" group in the sidebar, a suggested next prompt.

## Sixth batch (2026-12-31)

Checked offscreen: a reply shows its time.
Not seen: the "Working" group in the sidebar (needs a screenshot while a turn is running).

## Seventh batch (2026-12-31)

Checked offscreen: a project skill appears when typing "/zz". Not run: sending a skill to Claude.
