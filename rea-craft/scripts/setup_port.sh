#!/bin/sh
# Puts the pinned TypeScript parser where port mode looks for it. Usage: setup_port.sh [typescript-package-dir]
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
from=${1:-$HOME/Projects/ruddir-web/node_modules/typescript}
pin=3ae902c92cc44dac
got=$(shasum -a 256 "$from/lib/typescript.js" | cut -c1-16)
[ "$got" = "$pin" ] || { echo "typescript.js does not match the pinned version 5.9.3 ($got)" >&2; exit 1; }
mkdir -p "$root/tools/port/node_modules/typescript/lib"
cp "$from/lib/typescript.js" "$root/tools/port/node_modules/typescript/lib/"
cp "$from/package.json" "$from/LICENSE.txt" "$root/tools/port/node_modules/typescript/"
echo "parser ready"
