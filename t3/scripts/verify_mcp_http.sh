#!/bin/sh
set -eu

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CLI="$ROOT/dist/blood-t3"
TMP="$(mktemp -d /tmp/blood-t3-mcp-http-smoke-XXXXXX)"
WS="$TMP/ws"
mkdir -p "$WS"
SERVER_LOG="$TMP/server.out"
SERVER_ERR="$TMP/server.err"
SERVER_PID=""

cleanup() {
    if [ -n "$SERVER_PID" ]; then
        kill "$SERVER_PID" 2>/dev/null || true
        wait "$SERVER_PID" 2>/dev/null || true
    fi
    rm -rf "$TMP"
}
trap cleanup EXIT

python3 -u "$ROOT/scripts/mcp_http_fixture_server.py" \
    --host 127.0.0.1 --port 0 --token secret-t3 --workspace "$WS" \
    >"$SERVER_LOG" 2>"$SERVER_ERR" &
SERVER_PID=$!

PORT=""
for _ in $(seq 1 40); do
    if grep -q '^READY ' "$SERVER_LOG" 2>/dev/null; then
        PORT="$(awk '/^READY /{print $2; exit}' "$SERVER_LOG")"
        break
    fi
    sleep 0.05
done

if [ -z "$PORT" ]; then
    echo "FAIL: fixture server did not become ready" >&2
    cat "$SERVER_ERR" >&2 || true
    exit 1
fi

SCHEME="http"
HOST="127.0.0.1"
URL="${SCHEME}://${HOST}:${PORT}/mcp"
export BLOOD_T3_STATE_DIR="$TMP/state"

"$CLI" mcp-register-http "$WS" http-fix "$URL" secret-t3
"$CLI" mcp-specs "$WS" | grep -q "http-fix	http	enabled"

TOOLS="$("$CLI" mcp-tools "$WS" http-fix)"
echo "$TOOLS" | grep -q "sse_echo"
echo "$TOOLS" | grep -q "workspace_info"

ECHO_OUT="$("$CLI" mcp-call "$WS" http-fix echo '{"text":"live-http-ok"}')"
echo "$ECHO_OUT" | grep -q "echo: live-http-ok"

SSE_OUT="$("$CLI" mcp-call "$WS" http-fix sse_echo '{"text":"live-sse-ok"}')"
echo "$SSE_OUT" | grep -q "sse: live-sse-ok"

WS_OUT="$("$CLI" mcp-call "$WS" http-fix workspace_info '{}')"
echo "$WS_OUT" | grep -q "cwd=$WS"

if "$CLI" mcp-call "$WS" http-fix does_not_exist '{}' >"$TMP/bad.out" 2>"$TMP/bad.err"; then
    echo "FAIL: unknown tool should exit nonzero" >&2
    exit 1
fi
grep -q "unknown tool" "$TMP/bad.err"

"$CLI" mcp-register-http "$WS" bad-auth "$URL" wrong-token
if "$CLI" mcp-tools "$WS" bad-auth >"$TMP/unauth.out" 2>"$TMP/unauth.err"; then
    echo "FAIL: wrong bearer token should exit nonzero" >&2
    exit 1
fi
grep -q "401" "$TMP/unauth.err"

# Stop server and verify transport failure is surfaced cleanly
kill "$SERVER_PID" 2>/dev/null || true
wait "$SERVER_PID" 2>/dev/null || true
SERVER_PID=""
if "$CLI" mcp-tools "$WS" http-fix >"$TMP/dead.out" 2>"$TMP/dead.err"; then
    echo "FAIL: dead server should exit nonzero" >&2
    exit 1
fi
grep -q "transport failed" "$TMP/dead.err"

"$CLI" mcp-unregister "$WS" http-fix
"$CLI" mcp-unregister "$WS" bad-auth
echo "LIVE_MCP_HTTP_SMOKE_OK"
