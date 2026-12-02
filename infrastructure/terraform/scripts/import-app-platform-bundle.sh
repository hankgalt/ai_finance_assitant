#!/usr/bin/env bash

set -euo pipefail

if [[ $# -ne 3 ]]; then
  echo "usage: import-app-platform-bundle.sh DEPLOYMENT_ID BUNDLE_PATH BUNDLE_DIGEST" >&2
  exit 2
fi

DEPLOYMENT_ID=$1
BUNDLE_PATH=$2
BUNDLE_DIGEST=$3

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO_ROOT=$(cd "$SCRIPT_DIR/../../.." && pwd)

if [[ "$BUNDLE_PATH" != /* ]]; then
  BUNDLE_PATH="$REPO_ROOT/$BUNDLE_PATH"
fi
if [[ ! -f "$BUNDLE_PATH" ]]; then
  echo "Finance Platform import refused: Platform Integration Bundle is unavailable" >&2
  exit 2
fi
if [[ ! "$BUNDLE_DIGEST" =~ ^sha256:[0-9a-f]{64}$ ]]; then
  echo "Finance Platform import refused: Platform Integration Bundle digest is invalid" >&2
  exit 2
fi

PROJECTION_DIRECTORY=$(mktemp -d "${TMPDIR:-/tmp}/aifa-platform-bundle-import.XXXXXX")
chmod 0700 "$PROJECTION_DIRECTORY"
PROJECTION_PATH="$PROJECTION_DIRECTORY/finance-infrastructure-integration-input.v1.json"

cleanup_projection() {
  rm -f "$PROJECTION_PATH"
  rmdir "$PROJECTION_DIRECTORY" 2>/dev/null || true
}
trap cleanup_projection EXIT

(
  cd "$REPO_ROOT/backend"
  uv run python -m ai_finance_assistant.platform_integration.operator_cli project-bundle \
    --bundle "$BUNDLE_PATH" \
    --bundle-digest "$BUNDLE_DIGEST" \
    --output "$PROJECTION_PATH"
)

(
  cd "$REPO_ROOT/infrastructure/python"
  uv run python -m finance_assistant_infrastructure.platform_inputs_cli \
    --deployment-id "$DEPLOYMENT_ID" \
    --bundle "$BUNDLE_PATH" \
    --bundle-digest "$BUNDLE_DIGEST" \
    --integration-input "$PROJECTION_PATH"
)
