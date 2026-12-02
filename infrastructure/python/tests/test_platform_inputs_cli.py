"""Platform projection import CLI tests."""

from __future__ import annotations

import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from finance_assistant_infrastructure.integration_input import document_digest
from finance_assistant_infrastructure.operator_records import (
    OperatorRecordStore,
    RepositoryState,
    build_deployment_intent,
    build_runtime_profile,
)
from finance_assistant_infrastructure.platform_inputs_cli import main

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE_ROOT = REPO_ROOT / "backend/data/qualification/deployment/app-platform"
IMPORT_WRAPPER = REPO_ROOT / "infrastructure/terraform/scripts/import-app-platform-bundle.sh"


def _fixture(name: str) -> dict[str, Any]:
    return cast(dict[str, Any], json.loads((FIXTURE_ROOT / name).read_text(encoding="utf-8")))


def test_cli_imports_projection_into_exact_transaction(tmp_path: Path) -> None:
    """Persist both application-produced inputs without importing application code."""

    bundle = _fixture("platform-integration-bundle.staging.synthetic.v3.json")
    projection = _fixture("finance-infrastructure-integration-input.staging.synthetic.v1.json")
    bundle_path = tmp_path / "bundle.json"
    projection_path = tmp_path / "projection.json"
    bundle_path.write_text(json.dumps(bundle), encoding="utf-8")
    projection_path.write_text(json.dumps(projection), encoding="utf-8")
    profile = build_runtime_profile(qualification_kind="candidate", runtime_overrides={})
    intent = build_deployment_intent(
        qualification_kind="candidate",
        repository_state=RepositoryState(
            revision="5" * 40,
            branch="feat/platform-application-attachments",
            clean=True,
            pushed=True,
        ),
        project_id="finance-app-staging",
        project_number="123456789012",
        authenticated_gcloud_account="finance-operator@example.com",
        previous_attachment_revision=None,
        runtime_profile=profile,
        approved_at=datetime(2026, 12, 1, 21, 0, tzinfo=UTC),
    )
    records_root = tmp_path / ".operator-records"
    OperatorRecordStore(records_root).write_intent(intent, profile)

    result = main(
        [
            "--deployment-id",
            intent.deployment_id,
            "--bundle",
            str(bundle_path),
            "--bundle-digest",
            document_digest(bundle),
            "--integration-input",
            str(projection_path),
            "--records-root",
            str(records_root),
        ]
    )

    assert result == 0
    directory = records_root / "staging/candidate" / intent.deployment_id
    assert (directory / "records/platform-integration.v1.json").is_file()
    record = json.loads(
        (directory / "records/platform-integration.v1.json").read_text(encoding="utf-8")
    )
    assert record["platform_source_authority"] == "accepted"
    assert record["qualification_status"] == "qualified"
    assert (
        directory / "inputs/platform-integration-bundle.v3.json"
    ).stat().st_mode & 0o777 == 0o600


def test_operator_wrapper_generates_and_removes_internal_projection(tmp_path: Path) -> None:
    """Hide the generated projection path behind the operator wrapper interface."""

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_uv = fake_bin / "uv"
    fake_uv.write_text(
        """#!/usr/bin/env bash
set -euo pipefail
if [[ "$*" == *"ai_finance_assistant.platform_integration.operator_cli project-bundle"* ]]; then
  printf 'project_args=%s\n' "$*" >> "$FA_IMPORT_TEST_LOG"
  output=""
  while (( $# )); do
    if [[ "$1" == "--output" ]]; then
      shift
      output=$1
      break
    fi
    shift
  done
  [[ -n "$output" ]]
  (umask 077 && printf '{"generated":true}\n' > "$output")
  printf 'project=%s\n' "$output" >> "$FA_IMPORT_TEST_LOG"
elif [[ "$*" == *"finance_assistant_infrastructure.platform_inputs_cli"* ]]; then
  input=""
  while (( $# )); do
    if [[ "$1" == "--integration-input" ]]; then
      shift
      input=$1
      break
    fi
    shift
  done
  [[ -f "$input" ]]
  printf 'import=%s\n' "$input" >> "$FA_IMPORT_TEST_LOG"
  if [[ "$(uname -s)" == "Darwin" ]]; then
    printf 'directory_mode=%s\n' "$(stat -f '%Lp' "$(dirname "$input")")" >> "$FA_IMPORT_TEST_LOG"
    printf 'input_mode=%s\n' "$(stat -f '%Lp' "$input")" >> "$FA_IMPORT_TEST_LOG"
  else
    printf 'directory_mode=%s\n' "$(stat -c '%a' "$(dirname "$input")")" >> "$FA_IMPORT_TEST_LOG"
    printf 'input_mode=%s\n' "$(stat -c '%a' "$input")" >> "$FA_IMPORT_TEST_LOG"
  fi
  [[ "${FA_IMPORT_TEST_FAIL_IMPORT:-}" != "1" ]] || exit 92
  printf '{"status":"created"}\n'
else
  exit 91
fi
""",
        encoding="utf-8",
    )
    fake_uv.chmod(0o755)
    log_path = tmp_path / "calls.log"
    records_root = tmp_path / ".operator-records"
    deployment_id = "20261202T120000Z-555555555555-candidate"
    intent_path = (
        records_root / "staging/candidate" / deployment_id / "records/deployment-intent.v1.json"
    )
    intent_path.parent.mkdir(parents=True)
    intent_path.write_text("{}\n", encoding="utf-8")
    bundle_path = tmp_path / "platform-integration-bundle.v3.json"
    bundle_path.write_text("{}\n", encoding="utf-8")
    environment = os.environ.copy()
    environment["PATH"] = f"{fake_bin}{os.pathsep}{environment['PATH']}"
    environment["FA_IMPORT_TEST_LOG"] = str(log_path)
    environment["FA_OPERATOR_RECORDS_ROOT"] = str(records_root)

    completed = subprocess.run(
        [
            str(IMPORT_WRAPPER),
            deployment_id,
            str(bundle_path),
            f"sha256:{'a' * 64}",
        ],
        check=False,
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        env=environment,
    )

    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout) == {"status": "created"}
    calls = dict(line.split("=", maxsplit=1) for line in log_path.read_text().splitlines())
    assert calls["project"] == calls["import"]
    assert f"--deployment-intent {intent_path}" in calls["project_args"]
    assert calls["directory_mode"] == "700"
    assert calls["input_mode"] == "600"
    projection_path = Path(calls["project"])
    assert projection_path.name == "finance-infrastructure-integration-input.v1.json"
    assert not projection_path.exists()
    assert not projection_path.parent.exists()

    failure_log = tmp_path / "failure-calls.log"
    environment["FA_IMPORT_TEST_LOG"] = str(failure_log)
    environment["FA_IMPORT_TEST_FAIL_IMPORT"] = "1"
    failed = subprocess.run(
        [
            str(IMPORT_WRAPPER),
            deployment_id,
            str(bundle_path),
            f"sha256:{'a' * 64}",
        ],
        check=False,
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        env=environment,
    )

    assert failed.returncode == 92
    failure_calls = dict(
        line.split("=", maxsplit=1) for line in failure_log.read_text().splitlines()
    )
    failed_projection = Path(failure_calls["project"])
    assert failed_projection == Path(failure_calls["import"])
    assert not failed_projection.exists()
    assert not failed_projection.parent.exists()
