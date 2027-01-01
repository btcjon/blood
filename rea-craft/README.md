# Blood REA Craft

Use the Mac workbench to inspect files and collect evidence. The CLI also generates Blood starters, compares programs, reviews folders and replays local web interactions. Use owned or authorized fixtures. Start in CleanRoom mode and request Deep mode explicitly for byte inspection and inventories.

## Build on macOS

Use Blood 0.0.26, Node 22 or later with npm, and Google Chrome for browser replay. Run these commands inside the REA Craft directory.

```sh
npm ci --prefix tools/port --ignore-scripts
mkdir -p dist
blood build cli.main -o dist/blood-rea-craft-cli
blood test
node --test tools/port/review.test.mjs
```

The examples use `rea` for `dist/blood-rea-craft-cli`. Keep the CLI in this tree or set `REA_CRAFT_HOME` to the trusted installation root. Set `REA_BLOOD` if the compiler is outside PATH. The installed Mac CLI is named `blood-rea-craft`.

## Start a conversion

```sh
rea port scaffold ./source ./rewrite
(cd rewrite && blood check && blood build rewrite.main -o demo)
rea port new ./original ./rewrite/demo ./suite.json
# Customize suite.json with representative cases before comparing.
rea port run ./suite.json
```

The Node helper uses the TypeScript parser for JS and TS declarations, including interfaces, enums and methods. Python, Go and Rust support covers basic single-line function signatures. It skips symlinks, hidden folders and common dependency/build folders. Select up to 500 source files totaling 8 MiB. It never loads the source as an executable module.

The new folder contains a Blood package, a source file and a conversion.json mapping of original names, locations, route hints and type approximations. Unknown types become strings. Generated functions return defaults and main exits 1. Replace these stubs and compare behavior before claiming parity. The older conversion-scaffold command still produces a checklist from a packet.

## Inspect bytes and folders

```sh
rea deep bytes.search fixtures/page_a.html --pattern html --mode text --deep
rea deep bytes.search fixtures/page_a.html --pattern '68 74 ?? 6c' --mode hex --deep
rea deep bytes.hex_dump fixtures/page_a.html --offset 768 --length 42 --deep
rea review batch fixtures files.json --deep
rea review sbom tools/port/package-lock.json dependencies.json --deep
```

Search reports up to 64 zero-based byte offsets. Use explicit text mode for a literal such as ff. Auto mode interprets a leading two-digit hex token or wildcard as hex. Hex pages default to 256 bytes and accept lengths from 1 to 4096. MCP uses the same argument names. The desktop Inspect tab has text and hex search plus a 16-byte view at a decimal offset for files up to 16 MiB.

The batch report combines format, size, parser notes and SHA-256. Both inventories stop at 120 regular files or 1,000 visited entries, skip symlinks, and limit files to 16 MiB each and 128 MiB total. Inspect skipped and truncated fields. CycloneDX 1.5 coverage is partial. It reads npm manifests, npm v2/v3 locks and Mach-O linked libraries via otool. Use a lockfile alone for resolved npm versions. Manifest ranges and resolved versions are separate observations.

## Cite evidence

```sh
rea init demo --state demo.json
rea record inspect 'The header includes a search field' --state demo.json
rea review finding demo.json 1 'Search is visible on the initial page'
rea review finding demo.json 1 'Search may filter results locally' hypothesis
rea review html demo.json findings.html
```

Keep demo.json.findings.json beside the snapshot when moving it. Comma-separated evidence IDs must exist. The standalone report links citations and flags changed or missing evidence. Review outputs require new filenames. Findings append to the companion file.

MCP checks tool replies for selected instruction phrases, hidden controls and size over 64 KiB. A withheld reply returns -32003. This heuristic can miss harmful text or suppress benign content. Treat inspected material as untrusted. A withheld reply does not undo an operation.

## Compare local pages

Save steps.json with a sequence of actions and the element to observe after each action.

```json
{"steps":[
  {"action":"fill","selector":"#name","value":"Ada","observe":"#name"},
  {"action":"click","selector":"button","observe":"#result","waitText":"Ada"}
]}
```

```sh
rea review record original/index.html steps.json trace.json
rea review verify rewrite/index.html trace.json
```

Use trusted, self-contained fixture directories and synthetic data. Playwright runs Chrome in a fresh context and serves local assets from the page directory. Requests outside the fixture origin and WebSockets are blocked. Record runs a supplied script of up to 24 click, fill, select or read actions. It stores plain-text inputs, observable text, form state, expanded state, URL query and fragment. Verify compares those observations at every step and exits nonzero on mismatch. Use waitText for asynchronous changes. Use compare-images separately for visual differences.
