#!/usr/bin/env bash

# Shared fail-closed project context for Finance-owned GCP operator scripts.
# Sourcing this file performs no provider access. Call load first, then verify
# after gcloud and jq have passed the caller's dependency preflight.

load_finance_project_context() {
  PROJECT_ID="${FA_GCP_PROJECT_ID:-}"
  PROJECT_NUMBER="${FA_GCP_PROJECT_NUMBER:-}"

  [[ "$PROJECT_ID" =~ ^[a-z][a-z0-9-]{4,28}[a-z0-9]$ ]] || {
    printf 'ERROR: FA_GCP_PROJECT_ID is required and must be an exact GCP project ID.\n' >&2
    return 2
  }
  [[ "$PROJECT_NUMBER" =~ ^[1-9][0-9]{5,18}$ ]] || {
    printf 'ERROR: FA_GCP_PROJECT_NUMBER is required and must contain only decimal digits.\n' >&2
    return 2
  }
  export TF_VAR_project_id="$PROJECT_ID"
  export TF_VAR_project_number="$PROJECT_NUMBER"
}

load_finance_cloud_sql_proxy_image() {
  local expected_prefix

  expected_prefix="${REGION}-docker.pkg.dev/${PROJECT_ID}/aifa-containers/cloud-sql-proxy@sha256:"
  CLOUD_SQL_PROXY_IMAGE="${FA_CLOUD_SQL_PROXY_IMAGE:-}"
  [[ "$CLOUD_SQL_PROXY_IMAGE" == "$expected_prefix"* ]] &&
    [[ "$CLOUD_SQL_PROXY_IMAGE" =~ @sha256:[0-9a-f]{64}$ ]] || {
      printf 'ERROR: FA_CLOUD_SQL_PROXY_IMAGE must be the digest-pinned proxy mirror in the selected Finance registry.\n' >&2
      return 2
    }
  export TF_VAR_cloud_sql_proxy_image="$CLOUD_SQL_PROXY_IMAGE"
}

verify_finance_project_context() {
  local project_json actual_id actual_number lifecycle_state

  command -v gcloud >/dev/null 2>&1 || {
    printf 'ERROR: gcloud is required to verify the Finance project context.\n' >&2
    return 2
  }
  command -v jq >/dev/null 2>&1 || {
    printf 'ERROR: jq is required to verify the Finance project context.\n' >&2
    return 2
  }
  project_json=$(gcloud projects describe "$PROJECT_ID" --format=json 2>/dev/null) || {
    printf 'ERROR: could not read back FA_GCP_PROJECT_ID.\n' >&2
    return 2
  }
  actual_id=$(jq -er '.projectId | strings' <<<"$project_json") || return 2
  actual_number=$(jq -er '.projectNumber | strings' <<<"$project_json") || return 2
  lifecycle_state=$(jq -er '.lifecycleState | strings' <<<"$project_json") || return 2
  [[ "$actual_id" == "$PROJECT_ID" ]] || {
    printf 'ERROR: Finance project ID readback mismatch.\n' >&2
    return 2
  }
  [[ "$actual_number" == "$PROJECT_NUMBER" ]] || {
    printf 'ERROR: Finance project number readback mismatch.\n' >&2
    return 2
  }
  [[ "$lifecycle_state" == "ACTIVE" ]] || {
    printf 'ERROR: Finance project is not ACTIVE.\n' >&2
    return 2
  }
}
