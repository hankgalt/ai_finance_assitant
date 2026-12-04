#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)
RECORDS_ROOT="$REPO_ROOT/.operator-records"
DEPLOYMENT_ID=""
OPERATION="base"

warn() { printf 'Finance database privilege operation refused: %s\n' "$*" >&2; }

while (($#)); do
  case "$1" in
    --deployment-id)
      (($# >= 2)) || { warn "--deployment-id requires a value"; exit 2; }
      DEPLOYMENT_ID="$2"
      shift 2
      ;;
    --operation)
      (($# >= 2)) || { warn "--operation requires a value"; exit 2; }
      OPERATION="$2"
      shift 2
      ;;
    *)
      warn "unsupported argument"
      exit 2
      ;;
  esac
done

[[ "$OPERATION" == "base" || "$OPERATION" == "owner-bootstrap-schema-read-amendment" ]] || {
  warn "operation is invalid"
  exit 2
}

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

if [[ "$OPERATION" == "base" ]]; then
  (
    cd "$REPO_ROOT/infrastructure/python"
    uv run python -m finance_assistant_infrastructure.source_check \
      --deployment-id "$DEPLOYMENT_ID" >/dev/null
  ) || {
    warn "repository source does not match the deployment intent"
    exit 2
  }
fi

read_foundation() {
  local expression="$1"
  jq -er ".foundation | select(.sensitive == false) | .value | $expression" "$FOUNDATION"
}

INSTANCE=$(read_foundation '.managed_state.instance_name')
DATABASE=$(read_foundation '.managed_state.database_name')
MIGRATION_EMAIL=$(read_foundation '.service_account_emails.migration')
BOOTSTRAP_EMAIL=$(read_foundation '.service_account_emails.owner_bootstrap')
RUNTIME_EMAIL=$(read_foundation '.service_account_emails.runtime')
RETENTION_EMAIL=$(read_foundation '.service_account_emails.retention')
[[ "$INSTANCE" == "aifa-staging-postgres" && "$DATABASE" == "aifa" ]] || {
  warn "foundation managed-state interface is invalid"
  exit 2
}
for service_account_email in "$MIGRATION_EMAIL" "$BOOTSTRAP_EMAIL" "$RUNTIME_EMAIL" "$RETENTION_EMAIL"; do
  [[ "$service_account_email" == *.gserviceaccount.com ]] || {
    warn "foundation database service-account identity is invalid"
    exit 2
  }
done
MIGRATION_ROLE=${MIGRATION_EMAIL%.gserviceaccount.com}
BOOTSTRAP_ROLE=${BOOTSTRAP_EMAIL%.gserviceaccount.com}
RUNTIME_ROLE=${RUNTIME_EMAIL%.gserviceaccount.com}
RETENTION_ROLE=${RETENTION_EMAIL%.gserviceaccount.com}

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
      --bootstrap-role="$BOOTSTRAP_ROLE" \
      --runtime-role="$RUNTIME_ROLE" \
      --retention-role="$RETENTION_ROLE" \
      --mode="$mode" > "$destination"
  )
}

if [[ "$OPERATION" == "base" ]]; then
  render_policy apply "$POLICY_FILE"
  render_policy verify "$VERIFICATION_FILE"
  OPERATOR_MODULE="finance_assistant_infrastructure.database_privileges_operator"
else
  render_policy owner-bootstrap-schema-read-amendment "$POLICY_FILE"
  render_policy verify-owner-bootstrap-schema-read-amendment "$VERIFICATION_FILE"
  OPERATOR_MODULE="finance_assistant_infrastructure.database_privilege_amendment"
fi
chmod 600 "$POLICY_FILE" "$VERIFICATION_FILE"

cd "$REPO_ROOT/infrastructure/python"
uv run python -m "$OPERATOR_MODULE" \
  --deployment-id "$DEPLOYMENT_ID" \
  --policy-file "$POLICY_FILE" \
  --verification-file "$VERIFICATION_FILE"
