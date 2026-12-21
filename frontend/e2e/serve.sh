#!/usr/bin/env bash
# Start Folianto for the end-to-end test: reset the e2e database, write the sample library,
# migrate, then run the worker in the background and the server in the foreground.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../../backend"
uv run python ../frontend/e2e/prepare.py
uv run folianto migrate
uv run folianto worker &
worker=$!
trap 'kill "$worker" 2>/dev/null || true' EXIT
uv run folianto serve
