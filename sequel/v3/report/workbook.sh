#!/bin/bash
set -eu
root="$(pwd -P)"
"$CODEX_PRIMARY_RUNTIME_PYTHON" report/exhibits.py
temp="$(mktemp -d /tmp/group11-book-XXXXXXXX)"
ln -s "$CODEX_PRIMARY_RUNTIME_NODE_MODULES" "$temp/node_modules"
cp report/workbook.mjs "$temp/"
cd "$temp"
"$CODEX_PRIMARY_RUNTIME_NODE" workbook.mjs "$root"
