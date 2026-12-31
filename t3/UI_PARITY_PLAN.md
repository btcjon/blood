# Blood T3: matching T3 Code (design and function)

## Process
1. Reference: run the real T3 Code server privately (own data folder, demo project) and drive it in headless Chrome. Screenshots in docs/reference/, sizes and colors measured from the page, not guessed.
2. One screen at a time: rebuild, render offscreen (`blood-t3-desktop --render out.png "<actions>"`, no window), screenshot at the same 1280x830, compare side by side, fix.
3. A screen is done when layout, sizes, colors and behavior match and it has been used with a real agent. Tests pass, then install and commit.

## Measured tokens (dark)
Window/canvas #000000. Selected row #1b1b1b (r6). User bubble #1e1e1e (r16). Composer #0f0f0f-#141414 (r16, 1px #1f1f1f). Right card #0f0f0f (r16, 1px #181818). Code block #090909 (r8). Inline code #181818. Send button #1d1d1d circle, 32. Text #f5f5f5, muted #a1a1a1. Body 14px, row meta 12px. Sidebar 255 wide, 1px divider. Header 52 high. Chat column ~650 centered. Thread row 239x78, three lines.

## Order
| # | Area | State |
|---|------|-------|
| 1 | Shell: black theme, sidebar (brand, search, new thread, 3-line thread rows, Settled, icon bar), breadcrumb header, header icon buttons | mostly done: no thread age |
| 2 | Centered chat column, right-aligned user bubble, "Worked for Ns", markdown headings/bullets/code blocks | mostly done: no "Worked for", inline code chips or bold spans |
| 3 | Composer: rounded box, paperclip, model + reasoning, mic, round send/stop, checkout/branch/access row below | mostly done: no mic |
| 4 | New-thread screen: "What should we build in <project>?" | done |
| 5 | Right environment card: machine, checkout, Open in editor, branch, Changes +N -N | done (editor is Cursor, else Finder) |
| 6 | Model picker popover: provider rail, search, models, reasoning levels | partial: model list and reasoning levels; no search or provider rail |
| 7 | Projects: folder picker, add/remove | mostly done: add via folder dialog; no remove |
| 8 | Changes/diff panel, file viewer, terminal drawer | partial: per-file diff done; no file viewer; terminal is the old drawer |
| 9 | Approvals (Supervised / Auto-accept / Full access) with in-chat prompts | partial: after a refusal the app offers edit or full access and continues; no live per-tool prompt |
| 10 | Search, settings screens, Settle, PR/issues/usage views | todo |
| 11 | Slash commands, @ files, $ skills, image attach, voice | todo |

## Known toolkit limits (Blood UI)
No rich inline text found yet (inline code chips, bold spans inside a line). Check the engine before promising an exact match there.

## Also working
- Follow-ups resume the same Claude session (starts fresh after a rewind, provider switch or failed turn).
- Claude asks before each tool with an Allow / Deny card (prompt and answers go over stdin).
- `@` file and `/` command suggestions; custom commands from `.claude/commands`.
- File browser and viewer (environment card), thread search, Settings page.

- Bold and inline code, "Worked for" time, thread age, attachments (text and images).
- Terminal drawer and side panels simplified.

## Still behind
Mic, model search, remove project, PR/issues/usage screens, `$` skills, voice, inline image previews.

## Main-screen match pass (2026-12-31)

Matched against `docs/reference/`: sidebar rows and footer, header, environment card,
new-thread hero and composer, model picker (rail, search, models, reasoning), reply fold,
code blocks with colour and copy, inline code chips.

Still different: no sidebar collapse button, no "Add project script", no Standard/Fast toggle,
no `$` skills, no image previews, no code wrap toggle, stand-in provider icons, and the
"or start without a project" line reads "or choose another project".

## Settings and providers pass (2026-12-31)

Reference: the T3 Code web client bundled in the installed app, run on an isolated data
folder (`bin.mjs serve --base-dir <scratch>`), so every screen can be compared.

Done: settings frame and side list; Providers, General, Chat, Keybindings, Threads,
MCP servers, Projects, Archive, About; command palette. Claude, Codex (OpenAI) and Grok
(xAI): models, reasoning levels, sign-in state, readable replies and error reasons.
Codex and Grok were verified up to their usage-limit reply, not a successful answer.

Still missing: T3's Diffs & pull requests, Voice, SnapShots, Browser, Devices,
Scheduled tasks, Worktrees, Environments, Sharing, Maintenance and Labs
pages; the Issues screen; adding a second account for a provider;
custom models; live permission prompts for Codex and Grok.

## Appearance pass (2026-12-31)

Done: colour scheme (system, light, dark), six themes, text size, chat width, effort as
name or bars; saved in `<state>/appearance`. Screens are drawn in the dark palette and
`apps/desktop/src/theme.blood` recolours the finished style table, so new screens get
light mode and themes without extra code.

Not done: custom themes, contrast and opacity sliders, maths rendering. "System" is read
at launch and when an appearance setting changes.

## Usage, pull requests, source control (2026-12-31)

Done: Usage (tokens by agent, model and day for 30 days, Codex limits), Pull requests
(open ones for the current project, click to open), Source control settings page.
`apps/desktop/helpers/usage_scan.py` reads only usage fields from session logs; packaging
must copy it to `Contents/Resources`.

Also done: Issues screen, Merge with a confirm step (`gh pr merge`), default merge method,
auto-pull (fast-forward of a clean default branch, at launch and when switched on), estimated
cost at API list prices (table in `usage_scan.py`, checked 2026-12-31), Claude limits from
`claude -p /usage`.

Not done: per-project auto-pull, periodic pulling while open, pull request detail view.
