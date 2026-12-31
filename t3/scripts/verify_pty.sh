#!/bin/sh
set -eu

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BIN="$ROOT/dist/blood-t3-desktop"
TMP="$(mktemp -d /tmp/blood-t3-pty-smoke-XXXXXX)"
PDIR="$TMP/pty"
mkdir -p "$PDIR"
DPID=""

cleanup() {
    if [ -n "$DPID" ]; then
        echo "STOP" >> "$PDIR/pty.in" 2>/dev/null || true
        kill "$DPID" 2>/dev/null || true
        wait "$DPID" 2>/dev/null || true
    fi
    rm -rf "$TMP"
}
trap cleanup EXIT

"$BIN" --pty-daemon "$PDIR" "$TMP" 24 80 >/dev/null 2>&1 &
DPID=$!
sleep 0.4

# 1. printf without trailing newline (no SIGWINCH) must remain visible in pty.screen and pty.cells
printf 'CMD printf T3_UI_PTY_OK\n' >> "$PDIR/pty.in"
sleep 0.3
grep -q 'T3_UI_PTY_OKsh-3.2\$' "$PDIR/pty.screen"
grep -q 'T3_UI_PTY_OKsh-3.2\$' "$PDIR/pty.cells"

# 2. Subsequent echo preserves both lines
printf 'CMD echo T3_OUTPUT_VERIFY\n' >> "$PDIR/pty.in"
sleep 0.3
grep -q 'T3_UI_PTY_OKsh-3.2\$' "$PDIR/pty.screen"
grep -q 'T3_OUTPUT_VERIFY' "$PDIR/pty.screen"

# 3. Multibyte UTF-8 rendered cleanly via raw term.feed()
printf 'CMD printf "\\342\\234\\223_UTF8_OK\\n"\n' >> "$PDIR/pty.in"
sleep 0.3
grep -q '✓_UTF8_OK' "$PDIR/pty.screen"

# 4. Resize flushes promptly and keeps prior history rows
printf 'RESIZE 30 100\n' >> "$PDIR/pty.in"
sleep 0.3
grep -q 'T3_OUTPUT_VERIFY' "$PDIR/pty.screen"
printf 'CMD echo AFTER_RESIZE_OK\n' >> "$PDIR/pty.in"
sleep 0.3
grep -q 'AFTER_RESIZE_OK' "$PDIR/pty.screen"

# 5. Ctrl-C interrupts sleep cleanly and STOP exits daemon
printf 'CMD sleep 10\n' >> "$PDIR/pty.in"
sleep 0.2
printf 'CTRLC\n' >> "$PDIR/pty.in"
sleep 0.2
printf 'CMD echo AFTER_CTRLC_OK\n' >> "$PDIR/pty.in"
sleep 0.3
grep -q 'AFTER_CTRLC_OK' "$PDIR/pty.screen"

# 6. A newer daemon on the same directory retires the older one (no double execution)
OLD=$DPID
"$BIN" --pty-daemon "$PDIR" "$TMP" 24 80 >/dev/null 2>&1 &
DPID=$!
sleep 0.5
if kill -0 "$OLD" 2>/dev/null; then
    echo "FAIL: the older PTY daemon is still running" >&2
    kill "$OLD" 2>/dev/null || true
    exit 1
fi

printf 'STOP\n' >> "$PDIR/pty.in"
wait "$DPID" 2>/dev/null || true
DPID=""
echo "PTY_DAEMON_SMOKE_OK"
