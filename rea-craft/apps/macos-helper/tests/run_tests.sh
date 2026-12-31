#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TMP_BIN="$(mktemp /tmp/brc-upstream-helper-tests.XXXXXX)"
trap 'rm -f "$TMP_BIN"' EXIT

clang -fobjc-arc -Wall -Wextra \
  -framework AppKit -framework Foundation -framework WebKit \
  "$SCRIPT_DIR/test_upstream_helper.m" \
  -o "$TMP_BIN"

"$TMP_BIN"
