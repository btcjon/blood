#!/usr/bin/env bash
set -euo pipefail

BIN="${1:-$(pwd)/dist/blood-t3}"
if [[ ! -x "$BIN" ]]; then
    echo "ERROR: executable not found: $BIN" >&2
    exit 1
fi

TMP_DIR="$(mktemp -d /tmp/blood-t3-verify.XXXXXX)"
trap 'rm -rf "$TMP_DIR"' EXIT

echo "=== 1. 18 simultaneous distinct thread creates ==="
cd "$TMP_DIR"
PIDS=()
for i in $(seq -w 1 18); do
    "$BIN" new "thr-$i" . inst-claude-default > "$TMP_DIR/out-$i.log" 2>&1 &
    PIDS+=("$!")
done

EXIT_OK=0
EXIT_FAIL=0
for i in $(seq 0 17); do
    if wait "${PIDS[$i]}"; then
        EXIT_OK=$((EXIT_OK + 1))
    else
        EXIT_FAIL=$((EXIT_FAIL + 1))
        idx="$(printf "%02d" $((i + 1)))"
        echo "FAIL thr-$idx:"
        cat "$TMP_DIR/out-$idx.log" || true
    fi
done

PERSISTED="$("$BIN" threads | grep -c '^thr-' || true)"
echo "CLI exit codes: ok=$EXIT_OK fail=$EXIT_FAIL"
echo "Persisted distinct threads: $PERSISTED / 18"

if [[ "$EXIT_OK" -ne 18 || "$PERSISTED" -ne 18 ]]; then
    echo "ERROR: concurrency check FAILED (ok=$EXIT_OK, persisted=$PERSISTED)" >&2
    "$BIN" threads >&2
    exit 1
fi

echo "=== 2. Streaming partial output + Stop suppression ==="
"$BIN" new thr-stream . inst-claude-default > /dev/null
STREAM_LOG="$TMP_DIR/stream.log"
"$BIN" run-cmd thr-stream sh -c 'echo line1; sleep 4; echo line2' > "$STREAM_LOG" 2>&1 &
STREAM_PID="$!"

SAW_LINE1=0
for _ in $(seq 1 40); do
    if grep -q "line1" "$STREAM_LOG" 2>/dev/null; then
        SAW_LINE1=1
        break
    fi
    sleep 0.05
done

if [[ "$SAW_LINE1" -ne 1 ]]; then
    echo "ERROR: line1 did not appear before process exit" >&2
    cat "$STREAM_LOG" >&2 || true
    kill "$STREAM_PID" 2>/dev/null || true
    exit 1
fi

if ! kill -0 "$STREAM_PID" 2>/dev/null; then
    echo "ERROR: stream exited before Stop could be tested" >&2
    exit 1
fi

"$BIN" stop thr-stream > /dev/null
wait "$STREAM_PID" || true

if grep -q "line2" "$STREAM_LOG" 2>/dev/null; then
    echo "ERROR: line2 was NOT suppressed by Stop!" >&2
    cat "$STREAM_LOG" >&2
    exit 1
fi

echo "Stream check OK: line1 arrived while running, line2 suppressed by Stop."
echo "ALL CHECKS PASSED"
