#!/bin/sh
# Real CLI + stdio + HTTP regressions against a built binary directory (default ./dist).
# Uses a fresh temp directory and leaves it behind for inspection.
set -eu
DIST="$(cd "${1:-dist}" && pwd)"
T3="$DIST/blood-t3"
TMP="$(mktemp -d /tmp/blood-t3-verify-cli.XXXXXX)"
export BLOOD_T3_STATE_DIR="$TMP/state"
cd "$TMP"
mkdir ws
fail() { echo "FAIL: $1" >&2; exit 1; }
refused() { if "$@" >/dev/null 2>&1; then fail "accepted: $*"; fi; }

"$T3" new t1 ws >/dev/null
grep -q "\"workspace_path\":\"$(cd ws && pwd -P)\"" state/state.json || fail "workspace not stored absolute"
refused "$T3" thread
refused "$T3" new ../evil ws
refused "$T3" new "" ws
refused "$T3" new t2 ws no-such-provider
refused "$T3" new t2 ./missing-dir
refused "$T3" switch t1 no-such-provider
refused "$T3" rewind t1 abc
refused "$T3" run t1
refused "$T3" send t1 "   "

# A stop issued while nothing runs must not cancel the next run.
"$T3" stop t1 >/dev/null
out="$("$T3" run-cmd t1 sh -c 'echo after-stale-stop')"
[ "$out" = "after-stale-stop" ] || fail "stale stop cancelled the next run: $out"

# stdio answers every line, even when they arrive slowly or are large.
n=$( { printf '{"ArchiveThread":{"command_id":"a1","thread_id":"t1"}}\n'; sleep 1
       printf '{"UnarchiveThread":{"command_id":"a2","thread_id":"t1"}}\n'
       awk 'BEGIN{s="x"; while (length(s) < 200000) s = s s; printf "{\"SendUserMessage\":{\"command_id\":\"big\",\"thread_id\":\"t1\",\"body\":\"%s\"}}", s}'
     } | "$T3" stdio | grep -c committed_seq )
[ "$n" -eq 3 ] || fail "stdio answered $n of 3 commands"

# HTTP: honours the state dir, probes providers, refuses browser-originated writes.
PORT=$((20000 + $$ % 20000))
BLOOD_T3_HTTP_PORT=$PORT "$DIST/blood-t3-http" >"$TMP/http.log" 2>&1 &
HPID=$!
trap 'kill "$HPID" 2>/dev/null || true' EXIT
sleep 1
U="http://127.0.0.1:$PORT"
code() { curl -s -o /dev/null -w '%{http_code}' "$@"; }
curl -s "$U/threads" | grep -q '"t1"' || fail "http did not read BLOOD_T3_STATE_DIR"
curl -s "$U/providers" | grep -q '"available":true' || fail "no provider reported available"
[ "$(code -X POST "$U/compact")" = 200 ] || fail "local POST refused"
[ "$(code -X POST -H 'Origin: http://evil.example' "$U/compact")" = 403 ] || fail "cross-origin POST accepted"
[ "$(code -H 'Host: evil.example' "$U/threads")" = 403 ] || fail "rebound Host accepted"

# Damaged state is reported, never replaced.
printf '{broken' > state/state.json
[ "$(code -X POST "$U/compact")" = 500 ] || fail "damaged state not reported"
[ "$(cat state/state.json)" = "{broken" ] || fail "damaged state was overwritten"
refused "$T3" threads
echo "CLI_VERIFY_OK ($TMP)"
