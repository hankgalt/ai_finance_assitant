"""Finance infrastructure detachment-guard behavior."""

from __future__ import annotations

import json
import os
import subprocess
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import pytest

from finance_assistant_infrastructure.detachment import (
    DestructionExpectation,
    DetachmentRefusal,
    run_guarded_target_destruction,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE_ROOT = REPO_ROOT / "backend/data/qualification/deployment/app-platform"
DETACHMENT_GUARD = REPO_ROOT / "infrastructure/terraform/scripts/require-app-platform-detachment.sh"
DETACHMENT_SCHEMA = (
    REPO_ROOT / "contracts/deployment/app-platform-detachment-evidence.v1.schema.json"
)
DESTRUCTION_EXPECTATION_SCHEMA = (
    REPO_ROOT / "contracts/deployment/app-platform-destruction-expectation.v1.schema.json"
)


def _fixture(name: str) -> dict[str, Any]:
    """Load one committed synthetic object without external access or mutation."""

    return cast(
        dict[str, Any],
        json.loads((FIXTURE_ROOT / name).read_text(encoding="utf-8")),
    )


def _destruction_expectation() -> DestructionExpectation:
    """Return the exact synthetic binding accepted by the detachment guard."""

    return DestructionExpectation(
        environment="staging",
        application_id="finance-assistant",
        platform_source_revision="1111111111111111111111111111111111111111",
        generation=2,
        generation_digest="sha256:" + "6" * 64,
        integration_bundle_digest=(
            "sha256:e9c0eb6534f62aaef2ad043e88f861d0d8de6c0d4745680ccdd492e9c1c50e03"
        ),
        attachments={
            "web": (
                "urn:comfforts:app-platform:gcp:cloud-run:123456789012:us-west1:finance-frontend"
            ),
            "api": (
                "urn:comfforts:app-platform:gcp:cloud-run:123456789012:us-west1:finance-backend"
            ),
        },
    )


def test_current_complete_detachment_evidence_allows_the_guarded_mutation() -> None:
    """Invoke the supplied fake mutation exactly once after complete current evidence passes."""

    evidence = _fixture("detachment-evidence.staging.synthetic.v1.json")
    calls: list[str] = []

    def mutation() -> str:
        """Record the otherwise unreachable test mutation without external interaction."""

        calls.append("terraform-init")
        return "allowed"

    result = run_guarded_target_destruction(
        evidence,
        _destruction_expectation(),
        now=datetime(2026, 11, 30, 0, 5, tzinfo=UTC),
        mutation=mutation,
    )

    assert result == "allowed"
    assert calls == ["terraform-init"]


def test_invalid_detachment_evidence_refuses_before_mutation() -> None:
    """Reject missing, active, stale, partial, or mismatched evidence before the fake mutation."""

    valid = _fixture("detachment-evidence.staging.synthetic.v1.json")
    invalid_documents: list[dict[str, Any]] = [{}]
    changes: tuple[tuple[str, object], ...] = (
        ("registration_lifecycle", "active"),
        ("generation", 1),
        ("integration_bundle_digest", "sha256:" + "9" * 64),
        ("expires_at", "2026-11-30T00:04:00Z"),
    )
    for key, value in changes:
        document = deepcopy(valid)
        document[key] = value
        invalid_documents.append(document)
    partial = deepcopy(valid)
    partial["attachments"] = partial["attachments"][:1]
    invalid_documents.append(partial)
    wrong_target = deepcopy(valid)
    wrong_target["attachments"][0]["resource_reference"] = (
        "urn:comfforts:app-platform:gcp:cloud-run:123456789012:us-west1:wrong-backend"
    )
    invalid_documents.append(wrong_target)
    overlong = deepcopy(valid)
    overlong["expires_at"] = "2026-11-30T00:10:01Z"
    invalid_documents.append(overlong)

    def unexpected_mutation() -> None:
        """Fail the test if invalid evidence crosses the mutation authority seam."""

        raise AssertionError("mutation ran before detachment validation")

    for document in invalid_documents:
        with pytest.raises(DetachmentRefusal):
            run_guarded_target_destruction(
                document,
                _destruction_expectation(),
                now=datetime(2026, 11, 30, 0, 5, tzinfo=UTC),
                mutation=unexpected_mutation,
            )


def test_detachment_guard_refuses_json_type_coercion_before_mutation() -> None:
    """Reject coerced evidence and expectation values before any mutation callback can run."""

    evidence = _fixture("detachment-evidence.staging.synthetic.v1.json")
    evidence["generation"] = "2"

    def unexpected_mutation() -> None:
        """Fail if a coerced document reaches the mutation authority seam."""

        raise AssertionError("mutation ran after a coerced evidence value")

    with pytest.raises(DetachmentRefusal):
        run_guarded_target_destruction(
            evidence,
            _destruction_expectation(),
            now=datetime(2026, 11, 30, 0, 5, tzinfo=UTC),
            mutation=unexpected_mutation,
        )

    expectation = _destruction_expectation().model_dump(mode="json")
    expectation["generation"] = "2"
    with pytest.raises(ValueError):
        DestructionExpectation.model_validate(expectation)


def test_shell_guard_refuses_before_a_substituted_terraform_command(tmp_path: Path) -> None:
    """Keep a substituted Terraform executable unreachable when current routing remains active."""

    evidence = _fixture("detachment-evidence.staging.synthetic.v1.json")
    evidence["registration_lifecycle"] = "active"
    evidence["routing_active"] = True
    evidence_path = tmp_path / "detachment.json"
    evidence_path.write_text(json.dumps(evidence), encoding="utf-8")
    expectation_path = tmp_path / "expectation.json"
    expectation_path.write_text(_destruction_expectation().model_dump_json(), encoding="utf-8")

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    sentinel = tmp_path / "terraform-called"
    terraform = fake_bin / "terraform"
    terraform.write_text('#!/usr/bin/env bash\ntouch "$MUTATION_SENTINEL"\n', encoding="utf-8")
    terraform.chmod(0o755)
    environment = os.environ.copy()
    environment["PATH"] = f"{fake_bin}:{environment['PATH']}"
    environment["MUTATION_SENTINEL"] = str(sentinel)

    completed = subprocess.run(
        [
            "bash",
            "-c",
            '"$1" "$2" "$3" && terraform init',
            "guard-test",
            str(DETACHMENT_GUARD),
            str(evidence_path),
            str(expectation_path),
        ],
        cwd=REPO_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode != 0
    assert "detachment evidence refused before mutation" in completed.stderr
    assert not sentinel.exists()


def test_detachment_evidence_has_closed_finance_owned_machine_contracts() -> None:
    """Keep both detachment documents closed, Finance-owned, and complete for web and API."""

    schema = cast(dict[str, Any], json.loads(DETACHMENT_SCHEMA.read_text(encoding="utf-8")))
    assert schema["additionalProperties"] is False
    assert schema["properties"]["registration_lifecycle"] == {"const": "suspended"}
    assert schema["properties"]["routing_active"] == {"const": False}
    assert [
        item["properties"]["attachment_id"]["const"]
        for item in schema["properties"]["attachments"]["prefixItems"]
    ] == ["api", "web"]

    expectation_schema = cast(
        dict[str, Any],
        json.loads(DESTRUCTION_EXPECTATION_SCHEMA.read_text(encoding="utf-8")),
    )
    assert expectation_schema["additionalProperties"] is False
    assert expectation_schema["properties"]["attachments"]["required"] == ["web", "api"]
    assert expectation_schema["properties"]["attachments"]["additionalProperties"] is False
