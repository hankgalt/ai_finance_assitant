#!/usr/bin/env bash

# Validate an exact, short-lived App Platform detachment readback before a
# Finance-owned target teardown is allowed to reach Terraform or another
# mutation-capable command. This script performs no cloud or platform action.

set -euo pipefail

if [[ "$#" -ne 2 ]]; then
  printf 'Usage: %s DETACHMENT_EVIDENCE DESTRUCTION_EXPECTATION\n' "${0##*/}" >&2
  exit 2
fi

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO_ROOT=$(cd "$SCRIPT_DIR/../../.." && pwd)
BACKEND_PYTHON="${AIFA_BACKEND_PYTHON:-$REPO_ROOT/backend/.venv/bin/python}"

if [[ ! -x "$BACKEND_PYTHON" ]]; then
  printf 'detachment evidence refused before mutation: backend Python is unavailable\n' >&2
  exit 2
fi

exec "$BACKEND_PYTHON" -m ai_finance_assistant.deployment.detachment_cli \
  --evidence "$1" \
  --expectation "$2"
