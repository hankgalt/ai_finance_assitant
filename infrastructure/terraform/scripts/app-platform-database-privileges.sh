#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)
RECORDS_ROOT="$REPO_ROOT/.operator-records"
DEPLOYMENT_ID=""

warn() { printf 'Finance database privilege operation refused: %s\n' "$*" >&2; }

while (($#)); do
  case "$1" in
    --deployment-id)
      (($# >= 2)) || { warn "--deployment-id requires a value"; exit 2; }
      DEPLOYMENT_ID="$2"
      shift 2
      ;;
    *)
      warn "unsupported argument"
      exit 2
      ;;
  esac
done

[[ "$DEPLOYMENT_ID" =~ ^[0-9]{8}T[0-9]{6}Z-[0-9a-f]{12}-r[1-9][0-9]*$ ]] || {
  warn "deployment ID is invalid"
  exit 2
}
command -v jq >/dev/null 2>&1 || { warn "jq is unavailable"; exit 2; }
command -v uv >/dev/null 2>&1 || { warn "uv is unavailable"; exit 2; }

shopt -s nullglob
TRANSACTIONS=("$RECORDS_ROOT"/staging/*/"$DEPLOYMENT_ID")
shopt -u nullglob
(( ${#TRANSACTIONS[@]} == 1 )) || {
  warn "exactly one deployment transaction is required"
  exit 2
}
TRANSACTION="${TRANSACTIONS[0]}"
FOUNDATION="$TRANSACTION/terraform/foundation/output.json"
INTENT="$TRANSACTION/records/deployment-intent.v1.json"
[[ -f "$FOUNDATION" && ! -L "$FOUNDATION" ]] || {
  warn "foundation Terraform output is unavailable"
  exit 2
}
[[ -f "$INTENT" && ! -L "$INTENT" ]] || {
  warn "deployment intent is unavailable"
  exit 2
}

INTENT_REVISION=$(jq -er '.application_source_revision' "$INTENT")
CURRENT_REVISION=$(git -C "$REPO_ROOT" rev-parse HEAD)
UPSTREAM_REVISION=$(git -C "$REPO_ROOT" rev-parse '@{upstream}')
[[ "$CURRENT_REVISION" == "$INTENT_REVISION" && "$UPSTREAM_REVISION" == "$INTENT_REVISION" ]] || {
  warn "repository HEAD and upstream must equal the deployment source revision"
  exit 2
}
while IFS= read -r status_line; do
  [[ -z "$status_line" ]] && continue
  status_path="${status_line:3}"
  case "$status_path" in
    backend/artifacts/knowledge/*) ;;
    *)
      warn "repository changes outside generated knowledge evidence are not allowed"
      exit 2
      ;;
  esac
done < <(git -C "$REPO_ROOT" status --porcelain --untracked-files=all)

read_foundation() {
  local expression="$1"
  jq -er ".foundation | select(.sensitive == false) | .value | $expression" "$FOUNDATION"
}

INSTANCE=$(read_foundation '.managed_state.instance_name')
DATABASE=$(read_foundation '.managed_state.database_name')
MIGRATION_ROLE=$(read_foundation '.service_account_emails.migration')
RUNTIME_ROLE=$(read_foundation '.service_account_emails.runtime')
RETENTION_ROLE=$(read_foundation '.service_account_emails.retention')
[[ "$INSTANCE" == "aifa-staging-postgres" && "$DATABASE" == "aifa" ]] || {
  warn "foundation managed-state interface is invalid"
  exit 2
}

TEMP_DIR=$(mktemp -d "${TMPDIR:-/tmp}/aifa-database-privileges.XXXXXX")
chmod 700 "$TEMP_DIR"
cleanup() { rm -f "$TEMP_DIR/policy.sql" "$TEMP_DIR/verification.sql"; rmdir "$TEMP_DIR" 2>/dev/null || true; }
trap cleanup EXIT
POLICY_FILE="$TEMP_DIR/policy.sql"
VERIFICATION_FILE="$TEMP_DIR/verification.sql"

render_policy() {
  local mode="$1" destination="$2"
  (
    umask 077
    cd "$REPO_ROOT/backend"
    uv run python -m ai_finance_assistant.persistence.privileges \
      --database="$DATABASE" \
      --schema=public \
      --migration-role="$MIGRATION_ROLE" \
      --runtime-role="$RUNTIME_ROLE" \
      --retention-role="$RETENTION_ROLE" \
      --mode="$mode" > "$destination"
  )
}

render_policy apply "$POLICY_FILE"
render_policy verify "$VERIFICATION_FILE"
chmod 600 "$POLICY_FILE" "$VERIFICATION_FILE"

cd "$REPO_ROOT/infrastructure/python"
uv run python -m finance_assistant_infrastructure.database_privileges_operator \
  --deployment-id "$DEPLOYMENT_ID" \
  --policy-file "$POLICY_FILE" \
  --verification-file "$VERIFICATION_FILE"
