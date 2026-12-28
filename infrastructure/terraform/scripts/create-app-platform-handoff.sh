#!/usr/bin/env bash

set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "usage: [CATALOGUE_VISIBILITY=listed|unlisted] create-app-platform-handoff.sh DEPLOYMENT_ID" >&2
  exit 2
fi

DEPLOYMENT_ID=$1
if [[ ! "$DEPLOYMENT_ID" =~ ^[0-9]{8}T[0-9]{6}Z-[0-9a-f]{12}-r[1-9][0-9]*$ ]]; then
  echo "Finance handoff creation refused: deployment ID is invalid" >&2
  exit 2
fi

CATALOGUE_VISIBILITY=${CATALOGUE_VISIBILITY:-}
case "$CATALOGUE_VISIBILITY" in
  ""|listed|unlisted) ;;
  *) echo "Finance handoff creation refused: CATALOGUE_VISIBILITY must be listed or unlisted" >&2; exit 2 ;;
esac

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO_ROOT=$(cd "$SCRIPT_DIR/../../.." && pwd)
RECORDS_ROOT=${FA_OPERATOR_RECORDS_ROOT:-$REPO_ROOT/.operator-records}

if [[ "$RECORDS_ROOT" != /* ]]; then
  echo "Finance handoff creation refused: operator-record root must be absolute" >&2
  exit 2
fi
for command in jq uv cmp ln stat; do
  if ! command -v "$command" >/dev/null 2>&1; then
    echo "Finance handoff creation refused: required command is unavailable: $command" >&2
    exit 2
  fi
done

file_mode() {
  if [[ "$(uname -s)" == "Darwin" ]]; then
    stat -f '%Lp' "$1"
  else
    stat -c '%a' "$1"
  fi
}

INTENT_PATH=""
QUALIFICATION_DIRECTORY=""
for qualification_kind in candidate release dirty; do
  candidate="$RECORDS_ROOT/staging/$qualification_kind/$DEPLOYMENT_ID/records/deployment-intent.v1.json"
  if [[ -f "$candidate" && ! -L "$candidate" ]]; then
    if [[ -n "$INTENT_PATH" ]]; then
      echo "Finance handoff creation refused: deployment transaction is ambiguous" >&2
      exit 2
    fi
    INTENT_PATH=$candidate
    QUALIFICATION_DIRECTORY=$qualification_kind
  fi
done
if [[ -z "$INTENT_PATH" ]]; then
  echo "Finance handoff creation refused: deployment intent is unavailable" >&2
  exit 2
fi

TRANSACTION="$RECORDS_ROOT/staging/$QUALIFICATION_DIRECTORY/$DEPLOYMENT_ID"
PLATFORM_RECORD="$TRANSACTION/records/platform-integration.v1.json"
BUNDLE_PATH="$TRANSACTION/inputs/platform-integration-bundle.v3.json"
READBACK_PATH="$TRANSACTION/attachments/readback.v1.json"
HANDOFF_DIRECTORY="$TRANSACTION/handoff"
HANDOFF_PATH="$HANDOFF_DIRECTORY/application-handoff-request.v1.json"

for input in "$INTENT_PATH" "$PLATFORM_RECORD" "$BUNDLE_PATH" "$READBACK_PATH"; do
  if [[ ! -f "$input" || -L "$input" || "$(file_mode "$input")" != "600" ]]; then
    echo "Finance handoff creation refused: required immutable input is unavailable" >&2
    exit 2
  fi
done
if [[ ! -d "$HANDOFF_DIRECTORY" || -L "$HANDOFF_DIRECTORY" ]] ||
  [[ "$(file_mode "$HANDOFF_DIRECTORY")" != "700" ]]; then
  echo "Finance handoff creation refused: handoff directory is unavailable" >&2
  exit 2
fi

# On a replay without a new selection, use the visibility already bound to the immutable request.
if [[ -z "$CATALOGUE_VISIBILITY" && -f "$HANDOFF_PATH" && ! -L "$HANDOFF_PATH" ]] &&
  [[ "$(file_mode "$HANDOFF_PATH")" == "600" ]]; then
  CATALOGUE_VISIBILITY=$(jq -er '.catalogue_visibility | select(. == "listed" or . == "unlisted")' \
    "$HANDOFF_PATH" 2>/dev/null) || {
    echo "Finance handoff creation refused: existing handoff request disagrees" >&2
    exit 2
  }
fi
CATALOGUE_VISIBILITY=${CATALOGUE_VISIBILITY:-unlisted}

INTENT_SUMMARY=$(jq -er --arg deployment_id "$DEPLOYMENT_ID" '
  select(
    .contract_version == 1 and
    .document_kind == "finance-deployment-intent" and
    .deployment_id == $deployment_id and
    .application_id == "finance-assistant" and
    .target_environment == "staging" and
    (.qualification_kind == "candidate" or .qualification_kind == "release" or
      .qualification_kind == "dirty") and
    (.deployment_stage == "qualification" or .deployment_stage == "staging") and
    (.application_source_revision | type == "string") and
    (.attachment_revision | type == "number")
  ) |
  [.qualification_kind, .deployment_stage, .application_source_revision, (.attachment_revision | tostring)] |
  @tsv
' "$INTENT_PATH") || {
  echo "Finance handoff creation refused: deployment intent is invalid" >&2
  exit 2
}
IFS=$'\t' read -r QUALIFICATION_KIND DEPLOYMENT_STAGE SOURCE_REVISION ATTACHMENT_REVISION \
  <<< "$INTENT_SUMMARY"
EXPECTED_DEPLOYMENT_STAGE="qualification"
if [[ "$QUALIFICATION_KIND" == "release" ]]; then
  EXPECTED_DEPLOYMENT_STAGE="staging"
fi
if [[ "$QUALIFICATION_KIND" != "$QUALIFICATION_DIRECTORY" ]] ||
  [[ ! "$SOURCE_REVISION" =~ ^[0-9a-f]{40}$ ]] ||
  [[ ! "$ATTACHMENT_REVISION" =~ ^[1-9][0-9]*$ ]] ||
  [[ "$DEPLOYMENT_STAGE" != "$EXPECTED_DEPLOYMENT_STAGE" ]]; then
  echo "Finance handoff creation refused: deployment intent is inconsistent" >&2
  exit 2
fi

PLATFORM_SUMMARY=$(jq -er --arg deployment_id "$DEPLOYMENT_ID" '
  select(
    .contract_version == 1 and
    .document_kind == "finance-platform-integration" and
    .deployment_id == $deployment_id and
    .application_id == "finance-assistant" and
    .environment == "staging" and
    (.platform_source_authority == "accepted" or .platform_source_authority == "candidate") and
    (.qualification_status == "qualified" or .qualification_status == "unqualified") and
    (.generation | type == "number") and
    (.integration_bundle_digest | type == "string")
  ) |
  [
    .platform_source_authority,
    .qualification_status,
    (.generation | tostring),
    .integration_bundle_digest
  ] |
  @tsv
' "$PLATFORM_RECORD") || {
  echo "Finance handoff creation refused: Platform integration record is invalid" >&2
  exit 2
}
IFS=$'\t' read -r PLATFORM_SOURCE_AUTHORITY PLATFORM_QUALIFICATION_STATUS \
  PLATFORM_GENERATION BUNDLE_DIGEST <<< "$PLATFORM_SUMMARY"
if [[ ! "$PLATFORM_GENERATION" =~ ^[1-9][0-9]*$ ]] ||
  [[ ! "$BUNDLE_DIGEST" =~ ^sha256:[0-9a-f]{64}$ ]] ||
  [[ "$QUALIFICATION_KIND" == "release" && "$PLATFORM_SOURCE_AUTHORITY" != "accepted" ]] ||
  [[ "$QUALIFICATION_KIND" == "release" && "$PLATFORM_QUALIFICATION_STATUS" != "qualified" ]]; then
  echo "Finance handoff creation refused: Platform integration posture is inconsistent" >&2
  exit 2
fi

READBACK_DIGEST=$(
  cd "$REPO_ROOT/backend"
  uv run python -m ai_finance_assistant.platform_integration.operator_cli \
    document-digest --document "$READBACK_PATH"
)

TEMPORARY_DIRECTORY=$(mktemp -d "$HANDOFF_DIRECTORY/.handoff-create.XXXXXX")
chmod 0700 "$TEMPORARY_DIRECTORY"
TEMPORARY_REQUEST="$TEMPORARY_DIRECTORY/application-handoff-request.v1.json"

cleanup_handoff() {
  rm -f "$TEMPORARY_REQUEST"
  rmdir "$TEMPORARY_DIRECTORY" 2>/dev/null || true
}
trap cleanup_handoff EXIT

(
  cd "$REPO_ROOT/backend"
  uv run python -m ai_finance_assistant.platform_integration.operator_cli compile-handoff \
    --bundle "$BUNDLE_PATH" \
    --bundle-digest "$BUNDLE_DIGEST" \
    --deployment-intent "$INTENT_PATH" \
    --catalogue-visibility "$CATALOGUE_VISIBILITY" \
    --readback "$READBACK_PATH" \
    --readback-digest "$READBACK_DIGEST" \
    --output "$TEMPORARY_REQUEST" >/dev/null
)
HANDOFF_DIGEST=$(
  cd "$REPO_ROOT/backend"
  uv run python -m ai_finance_assistant.platform_integration.operator_cli \
    document-digest --document "$TEMPORARY_REQUEST"
)

if [[ -e "$HANDOFF_PATH" || -L "$HANDOFF_PATH" ]]; then
  if [[ -f "$HANDOFF_PATH" && ! -L "$HANDOFF_PATH" ]] &&
    [[ "$(file_mode "$HANDOFF_PATH")" == "600" ]] &&
    cmp -s "$TEMPORARY_REQUEST" "$HANDOFF_PATH"; then
    printf '{"deployment_id":"%s","handoff_digest":"%s","operation":"app-platform-handoff-create","status":"unchanged"}\n' \
      "$DEPLOYMENT_ID" "$HANDOFF_DIGEST"
    exit 0
  fi
  echo "Finance handoff creation refused: existing handoff request disagrees" >&2
  exit 2
fi

cat >&2 <<EOF
APPLICATION HANDOFF REQUEST
Deployment ID: $DEPLOYMENT_ID
Qualification kind: $QUALIFICATION_KIND
Deployment stage: $DEPLOYMENT_STAGE
Finance source revision: $SOURCE_REVISION
Attachment revision: $ATTACHMENT_REVISION
Catalogue visibility: $CATALOGUE_VISIBILITY
Platform source authority: $PLATFORM_SOURCE_AUTHORITY
Platform qualification status: $PLATFORM_QUALIFICATION_STATUS
Platform generation: $PLATFORM_GENERATION
Integration bundle digest: $BUNDLE_DIGEST
Attachment readback digest: $READBACK_DIGEST
Handoff request digest: $HANDOFF_DIGEST

This creates one owner-private immutable local Application Handoff Request from the exact complete
api/web readback. It does not register the application, activate a route, or mutate cloud or App
Platform state.
EOF
printf '\nCreate this immutable Application Handoff Request? [y/N] ' >&2
reply=""
read -r reply || true
printf '\n' >&2
if [[ ! "$reply" =~ ^[Yy]$ ]]; then
  echo "Finance handoff creation cancelled; no request was created" >&2
  exit 1
fi

if ! ln "$TEMPORARY_REQUEST" "$HANDOFF_PATH" 2>/dev/null; then
  if [[ -f "$HANDOFF_PATH" && ! -L "$HANDOFF_PATH" ]] &&
    [[ "$(file_mode "$HANDOFF_PATH")" == "600" ]] &&
    cmp -s "$TEMPORARY_REQUEST" "$HANDOFF_PATH"; then
    status="unchanged"
  else
    echo "Finance handoff creation refused: immutable request could not be created" >&2
    exit 2
  fi
else
  status="created"
fi
printf '{"deployment_id":"%s","handoff_digest":"%s","operation":"app-platform-handoff-create","status":"%s"}\n' \
  "$DEPLOYMENT_ID" "$HANDOFF_DIGEST" "$status"
