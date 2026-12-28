#!/usr/bin/env bash
# Run from sequel/v3 on the bundled authoring runtime.
set -eu
export RUNTIME_NODE="$CODEX_PRIMARY_RUNTIME_NODE"
export RUNTIME_NODE_MODULES="$CODEX_PRIMARY_RUNTIME_NODE_MODULES"
export RUNTIME_BIN_DIR="$CODEX_PRIMARY_RUNTIME/dependencies/bin/override"
export RUNTIME_PYTHON="$CODEX_PRIMARY_RUNTIME_PYTHON"
test -x "$RUNTIME_NODE"
test -d "$RUNTIME_NODE_MODULES"
test -d "$RUNTIME_BIN_DIR"
test -x "$RUNTIME_PYTHON"
mkdir -p .cache/design .cache/slidebuild .cache/slideout
unzip -p ../delivery/第11组课堂展示.pptx ppt/media/image.png > .cache/design/image.png
test -L .cache/slidebuild/node_modules || ln -s "$RUNTIME_NODE_MODULES" .cache/slidebuild/node_modules
cp report/slides.mjs .cache/slidebuild/
"$RUNTIME_NODE" .cache/slidebuild/slides.mjs
