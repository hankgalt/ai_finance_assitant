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
INFRASTRUCTURE_PYTHON="${AIFA_INFRASTRUCTURE_PYTHON:-$REPO_ROOT/infrastructure/python/.venv/bin/python}"

if [[ ! -x "$INFRASTRUCTURE_PYTHON" ]]; then
  printf 'detachment evidence refused before mutation: infrastructure Python is unavailable\n' >&2
  exit 2
fi

exec "$INFRASTRUCTURE_PYTHON" -m finance_assistant_infrastructure.detachment_cli \
  --evidence "$1" \
  --expectation "$2"
