"""Application-to-infrastructure Platform input persistence tests."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import pytest

from finance_assistant_infrastructure.integration_input import document_digest
from finance_assistant_infrastructure.operator_records import (
    INTEGRATION_INPUT_RELATIVE_PATH,
    PLATFORM_BUNDLE_RELATIVE_PATH,
    OperatorRecordError,
    OperatorRecordStore,
    RepositoryState,
    build_deployment_intent,
    build_runtime_profile,
)
from finance_assistant_infrastructure.platform_inputs import persist_platform_projection

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE_ROOT = REPO_ROOT / "backend/data/qualification/deployment/app-platform"
REVISION = "5" * 40


def _fixture(name: str) -> dict[str, Any]:
    return cast(dict[str, Any], json.loads((FIXTURE_ROOT / name).read_text(encoding="utf-8")))


def _transaction(
    tmp_path: Path, *, qualification_kind: str = "candidate"
) -> tuple[OperatorRecordStore, Path]:
    kind = cast(Any, qualification_kind)
    profile = build_runtime_profile(qualification_kind=kind, runtime_overrides={})
    intent = build_deployment_intent(
        qualification_kind=kind,
        repository_state=RepositoryState(
            revision=REVISION,
            branch="feat/app-platform-migration" if kind == "candidate" else "main",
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
    store = OperatorRecordStore(tmp_path / ".operator-records")
    return store, store.write_intent(intent, profile)


def test_validated_projection_is_private_immutable_and_project_bound(tmp_path: Path) -> None:
    """Persist only the exact application-projected bundle values selected by the intent."""

    store, directory = _transaction(tmp_path)
    integration = _fixture("finance-infrastructure-integration-input.staging.synthetic.v1.json")
    bundle_digest = cast(str, integration["integration_bundle_digest"])

    record = persist_platform_projection(
        store=store,
        deployment_directory=directory,
        bundle_bytes=b'{"application_validated":true}',
        integration_document=integration,
        integration_bundle_digest=bundle_digest,
        imported_at=datetime(2026, 12, 1, 21, 1, tzinfo=UTC),
    )

    assert record.infrastructure_input_digest == document_digest(integration)
    for path in (
        directory / PLATFORM_BUNDLE_RELATIVE_PATH,
        directory / INTEGRATION_INPUT_RELATIVE_PATH,
        directory / "records/platform-integration.v1.json",
    ):
        assert path.stat().st_mode & 0o777 == 0o600
    with pytest.raises(OperatorRecordError, match="could not be created"):
        persist_platform_projection(
            store=store,
            deployment_directory=directory,
            bundle_bytes=b"{}",
            integration_document=integration,
            integration_bundle_digest=bundle_digest,
        )


def test_projection_rejects_a_project_other_than_the_deployment_intent(tmp_path: Path) -> None:
    """Fail before writing either private input when the Platform bundle names another project."""

    store, directory = _transaction(tmp_path)
    integration = _fixture("finance-infrastructure-integration-input.staging.synthetic.v1.json")
    integration["application_project"] = {
        "project_id": "another-finance-project",
        "project_number": "999999999999",
    }

    with pytest.raises(OperatorRecordError, match="project"):
        persist_platform_projection(
            store=store,
            deployment_directory=directory,
            bundle_bytes=b"{}",
            integration_document=integration,
            integration_bundle_digest=cast(str, integration["integration_bundle_digest"]),
        )
    assert not (directory / PLATFORM_BUNDLE_RELATIVE_PATH).exists()


def test_candidate_projection_retains_unqualified_candidate_platform_posture(
    tmp_path: Path,
) -> None:
    """Persist the exact posture needed for joint Candidate qualification."""

    store, directory = _transaction(tmp_path)
    integration = _fixture("finance-infrastructure-integration-input.staging.synthetic.v1.json")
    integration["platform_source_authority"] = "candidate"
    integration["qualification_status"] = "unqualified"

    record = persist_platform_projection(
        store=store,
        deployment_directory=directory,
        bundle_bytes=b'{"candidate":true}',
        integration_document=integration,
        integration_bundle_digest=cast(str, integration["integration_bundle_digest"]),
    )

    assert record.platform_source_authority == "candidate"
    assert record.qualification_status == "unqualified"


def test_release_projection_refuses_unqualified_candidate_platform_posture(tmp_path: Path) -> None:
    """Recheck Release admission at the infrastructure persistence seam."""

    store, directory = _transaction(tmp_path, qualification_kind="release")
    integration = _fixture("finance-infrastructure-integration-input.staging.synthetic.v1.json")
    integration["platform_source_authority"] = "candidate"
    integration["qualification_status"] = "unqualified"

    with pytest.raises(OperatorRecordError, match="Release deployment requires"):
        persist_platform_projection(
            store=store,
            deployment_directory=directory,
            bundle_bytes=b'{"candidate":true}',
            integration_document=integration,
            integration_bundle_digest=cast(str, integration["integration_bundle_digest"]),
        )
    assert not (directory / PLATFORM_BUNDLE_RELATIVE_PATH).exists()
