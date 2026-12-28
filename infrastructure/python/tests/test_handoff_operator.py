"""Standalone Application Handoff Request operator-flow tests."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
HANDOFF_WRAPPER = REPO_ROOT / "infrastructure/terraform/scripts/create-app-platform-handoff.sh"
DEPLOYMENT_ID = "20261202T120000Z-555555555555-r1"
DIGEST = f"sha256:{'a' * 64}"


def _write(path: Path, value: object) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.write_text(json.dumps(value, sort_keys=True) + "\n", encoding="utf-8")
    path.chmod(0o600)


def _transaction(tmp_path: Path) -> tuple[Path, Path]:
    records_root = tmp_path / ".operator-records"
    transaction = records_root / "staging/candidate" / DEPLOYMENT_ID
    _write(
        transaction / "records/deployment-intent.v1.json",
        {
            "application_id": "finance-assistant",
            "application_source_revision": "5" * 40,
            "attachment_revision": 1,
            "contract_version": 1,
            "deployment_id": DEPLOYMENT_ID,
            "deployment_stage": "qualification",
            "document_kind": "finance-deployment-intent",
            "qualification_kind": "candidate",
            "target_environment": "staging",
        },
    )
    _write(
        transaction / "records/platform-integration.v1.json",
        {
            "application_id": "finance-assistant",
            "contract_version": 1,
            "deployment_id": DEPLOYMENT_ID,
            "document_kind": "finance-platform-integration",
            "environment": "staging",
            "generation": 3,
            "integration_bundle_digest": DIGEST,
            "platform_source_authority": "candidate",
            "qualification_status": "unqualified",
        },
    )
    _write(transaction / "inputs/platform-integration-bundle.v3.json", {})
    _write(transaction / "attachments/readback.v1.json", {})
    (transaction / "handoff").mkdir(mode=0o700)
    return records_root, transaction


def _environment(tmp_path: Path, records_root: Path) -> tuple[dict[str, str], Path]:
    """Create a fake backend CLI and an environment isolated from local handoff preferences."""

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_uv = fake_bin / "uv"
    fake_uv.write_text(
        """#!/usr/bin/env bash
set -euo pipefail
printf '%s\n' "$*" >> "$FA_HANDOFF_TEST_LOG"
if [[ "$*" == *" document-digest "* ]]; then
  printf 'sha256:%064d\n' 0
elif [[ "$*" == *" compile-handoff "* ]]; then
  output=""
  visibility=""
  while (( $# )); do
    case "$1" in
      --output) output=$2; shift ;;
      --catalogue-visibility) visibility=$2; shift ;;
    esac
    shift
  done
  [[ -n "$output" && ( "$visibility" == "listed" || "$visibility" == "unlisted" ) ]]
  (umask 077 && printf '{"catalogue_visibility":"%s"}\n' "$visibility" > "$output")
  printf '{"status":"created"}\n'
else
  exit 91
fi
""",
        encoding="utf-8",
    )
    fake_uv.chmod(0o755)
    log_path = tmp_path / "calls.log"
    environment = os.environ.copy()
    environment.pop("CATALOGUE_VISIBILITY", None)
    environment["PATH"] = f"{fake_bin}{os.pathsep}{environment['PATH']}"
    environment["FA_HANDOFF_TEST_LOG"] = str(log_path)
    environment["FA_OPERATOR_RECORDS_ROOT"] = str(records_root)
    return environment, log_path


def _run(environment: dict[str, str], reply: str) -> subprocess.CompletedProcess[str]:
    """Run the wrapper with the test environment and approval response, capturing both streams."""

    return subprocess.run(
        [str(HANDOFF_WRAPPER), DEPLOYMENT_ID],
        input=reply,
        check=False,
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        env=environment,
    )


def test_handoff_creation_requires_approval_and_uses_transaction_inputs(tmp_path: Path) -> None:
    """Display exact local intent and refuse creation until the operator approves it."""

    records_root, transaction = _transaction(tmp_path)
    environment, log_path = _environment(tmp_path, records_root)
    output = transaction / "handoff/application-handoff-request.v1.json"

    declined = _run(environment, "n\n")

    assert declined.returncode == 1
    assert "\n\nCreate this immutable Application Handoff Request? [y/N] \n" in declined.stderr
    assert "Platform source authority: candidate" in declined.stderr
    assert "Platform qualification status: unqualified" in declined.stderr
    assert "Catalogue visibility: unlisted" in declined.stderr
    assert not output.exists()

    approved = _run(environment, "y\n")

    assert approved.returncode == 0, approved.stderr
    result = json.loads(approved.stdout)
    assert result["status"] == "created"
    assert result["deployment_id"] == DEPLOYMENT_ID
    assert json.loads(output.read_text(encoding="utf-8"))["catalogue_visibility"] == "unlisted"
    assert output.stat().st_mode & 0o777 == 0o600
    calls = log_path.read_text(encoding="utf-8")
    assert f"--deployment-intent {transaction}/records/deployment-intent.v1.json" in calls
    assert f"--bundle {transaction}/inputs/platform-integration-bundle.v3.json" in calls
    assert f"--readback {transaction}/attachments/readback.v1.json" in calls


def test_handoff_creation_is_content_idempotent_and_never_overwrites(tmp_path: Path) -> None:
    """Return unchanged for the same request and reject conflicting durable content."""

    records_root, transaction = _transaction(tmp_path)
    environment, _ = _environment(tmp_path, records_root)
    output = transaction / "handoff/application-handoff-request.v1.json"
    created = _run(environment, "y\n")
    assert created.returncode == 0, created.stderr
    inode = output.stat().st_ino
    modified_at = output.stat().st_mtime_ns

    unchanged = _run(environment, "")

    assert unchanged.returncode == 0, unchanged.stderr
    assert json.loads(unchanged.stdout)["status"] == "unchanged"
    assert "Create this immutable" not in unchanged.stderr
    assert output.stat().st_ino == inode
    assert output.stat().st_mtime_ns == modified_at

    output.write_text('{"conflicting":true}\n', encoding="utf-8")
    output.chmod(0o600)
    conflicting = _run(environment, "y\n")

    assert conflicting.returncode == 2
    assert "existing handoff request disagrees" in conflicting.stderr
    assert output.read_text(encoding="utf-8") == '{"conflicting":true}\n'


def test_make_creates_and_reuses_listed_handoff(tmp_path: Path) -> None:
    """Forward the Make selection, persist it after approval, and refuse a conflicting replay."""

    records_root, transaction = _transaction(tmp_path)
    environment, _ = _environment(tmp_path, records_root)
    output = transaction / "handoff/application-handoff-request.v1.json"
    created = subprocess.run(
        [
            "make",
            "--silent",
            "--no-print-directory",
            "app-platform-handoff-create",
            f"DEPLOYMENT_ID={DEPLOYMENT_ID}",
            "CATALOGUE_VISIBILITY=listed",
            "MAKE=true",
        ],
        input="y\n",
        check=False,
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        env=environment,
    )
    assert created.returncode == 0, created.stderr
    assert "Catalogue visibility: listed" in created.stderr
    approved = output.read_bytes()
    assert json.loads(approved)["catalogue_visibility"] == "listed"

    rerun = _run(environment, "")
    assert rerun.returncode == 0, rerun.stderr
    assert json.loads(rerun.stdout)["status"] == "unchanged"

    conflict = _run({**environment, "CATALOGUE_VISIBILITY": "unlisted"}, "y\n")
    assert conflict.returncode == 2
    assert "existing handoff request disagrees" in conflict.stderr
    assert output.read_bytes() == approved


def test_handoff_rejects_an_unsupported_visibility_before_compilation(tmp_path: Path) -> None:
    """Reject unsupported input without asking for approval or invoking the backend compiler."""

    records_root, transaction = _transaction(tmp_path)
    environment, log_path = _environment(tmp_path, records_root)
    result = _run({**environment, "CATALOGUE_VISIBILITY": "public"}, "y\n")

    assert result.returncode == 2
    assert "CATALOGUE_VISIBILITY must be listed or unlisted" in result.stderr
    assert not log_path.exists()
    assert not (transaction / "handoff/application-handoff-request.v1.json").exists()
