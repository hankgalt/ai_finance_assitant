"""Read-only App Platform Candidate registration verification tests."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from io import StringIO
from pathlib import Path
from typing import Any, cast

import pytest

from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.integration_input import document_digest
from finance_assistant_infrastructure.operator_diagnostics import OperatorDiagnostics
from finance_assistant_infrastructure.operator_records import (
    OperatorRecordStore,
    RepositoryState,
    build_deployment_intent,
    build_runtime_profile,
)
from finance_assistant_infrastructure.platform_inputs import persist_platform_projection
from finance_assistant_infrastructure.registration_verification import (
    RegistrationVerificationError,
    _read_external_object,
    verify_platform_registration,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE_ROOT = REPO_ROOT / "backend/data/qualification/deployment/app-platform"
REVISION = "7" * 40
PROJECT_ID = "finance-app-staging"
PROJECT_NUMBER = "123456789012"
BUNDLE_DIGEST = "sha256:e9c0eb6534f62aaef2ad043e88f861d0d8de6c0d4745680ccdd492e9c1c50e03"
HANDOFF_DIGEST = "sha256:" + "f" * 64
GENERATION_DIGEST = "sha256:" + "8" * 64
NOW = datetime(2026, 12, 4, 18, 0, tzinfo=UTC)


def _object(path: Path) -> dict[str, Any]:
    return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))


def _json(path: Path, document: object, *, private: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if private:
        path.chmod(0o600)


def _finance_transaction(tmp_path: Path) -> tuple[OperatorRecordStore, Path, dict[str, Any]]:
    profile = build_runtime_profile(qualification_kind="candidate", runtime_overrides={})
    intent = build_deployment_intent(
        qualification_kind="candidate",
        repository_state=RepositoryState(
            revision=REVISION,
            branch="feat/platform-application-attachments",
            clean=True,
            pushed=True,
        ),
        project_id=PROJECT_ID,
        project_number=PROJECT_NUMBER,
        authenticated_gcloud_account="finance-operator@example.com",
        previous_attachment_revision=None,
        runtime_profile=profile,
        approved_at=NOW,
    )
    store = OperatorRecordStore(tmp_path / ".operator-records")
    directory = store.write_intent(intent, profile)
    integration = _object(
        FIXTURE_ROOT / "finance-infrastructure-integration-input.staging.synthetic.v1.json"
    )
    persist_platform_projection(
        store=store,
        deployment_directory=directory,
        bundle_bytes=(
            FIXTURE_ROOT / "platform-integration-bundle.staging.synthetic.v3.json"
        ).read_bytes(),
        integration_document=integration,
        integration_bundle_digest=BUNDLE_DIGEST,
        imported_at=NOW,
    )
    request = {
        "additional_attachments": [
            {
                "attachment_id": "api",
                "forwarding_mode": "strip_application_prefix",
                "mount_path": "/api",
                "resource_reference": (
                    "urn:comfforts:app-platform:gcp:cloud-run:123456789012:us-west1:finance-backend"
                ),
            }
        ],
        "application_id": "finance-assistant",
        "application_source_revision": REVISION,
        "attachment_revision": 1,
        "catalogue_summary": ("Private multi-agent financial education and portfolio analysis."),
        "catalogue_title": "Finance Assistant",
        "catalogue_visibility": "unlisted",
        "contract_version": 1,
        "document_kind": "application-handoff-request",
        "environment": "staging",
        "root_attachment": {
            "attachment_id": "web",
            "forwarding_mode": "preserve",
            "mount_path": "/",
            "resource_reference": (
                "urn:comfforts:app-platform:gcp:cloud-run:123456789012:us-west1:finance-frontend"
            ),
        },
    }
    _json(directory / "handoff/application-handoff-request.v1.json", request, private=True)
    return store, directory, request


def _platform_repository(tmp_path: Path, deployment_id: str, request: dict[str, Any]) -> Path:
    repository = (tmp_path / "apps-platform").resolve()
    state = repository / ".platform-operator/environments/staging"
    application = state / "applications/finance-assistant"
    family = application / "handoff-families" / HANDOFF_DIGEST.removeprefix("sha256:")
    target_common = {
        "adapter_kind": "gcp-cloud-run-v1",
        "application_project_id": PROJECT_ID,
        "audience": "urn:comfforts:app-platform:audience:finance-assistant",
        "caller_grant": (
            "serviceAccount:apps-platform-edge@platform-staging.iam.gserviceaccount.com"
        ),
        "egress_mode": "all-traffic",
        "ingress_mode": "shared_edge_only",
        "network_reference": "projects/platform-staging/global/networks/app-platform-shared",
        "owner_application_id": "finance-assistant",
        "subnetwork_reference": (
            "projects/platform-staging/regions/us-west1/subnetworks/app-platform-applications"
        ),
    }
    attachment_bundle = {
        "additional_attachments": [
            {
                "attachment_id": "api",
                "target": {
                    **target_common,
                    "resource_reference": request["additional_attachments"][0][
                        "resource_reference"
                    ],
                },
            }
        ],
        "application_id": "finance-assistant",
        "application_source_revision": REVISION,
        "attachment_revision": 1,
        "contract_version": 3,
        "document_kind": "application-attachment-bundle",
        "environment": "staging",
        "platform_integration_bundle_digest": BUNDLE_DIGEST,
        "target": {
            **target_common,
            "resource_reference": request["root_attachment"]["resource_reference"],
        },
    }
    registration_intent = {
        "access_mode": "restricted",
        "additional_attachment_bindings": [
            {
                "attachment_id": "api",
                "forwarding_mode": "strip_application_prefix",
                "mount_path": "/api",
            }
        ],
        "application_id": "finance-assistant",
        "attachment_id": "web",
        "catalogue_summary": request["catalogue_summary"],
        "catalogue_title": request["catalogue_title"],
        "catalogue_visibility": "unlisted",
        "contract_version": 3,
        "document_kind": "registration-intent",
        "forwarding_mode": "preserve",
        "identity_delivery": "required",
        "mount_path": "/",
    }
    family_manifest = {
        "application_id": "finance-assistant",
        "attachment_bundle_digest": document_digest(attachment_bundle),
        "contract_version": 3,
        "environment": "staging",
        "format_version": 1,
        "handoff_digest": HANDOFF_DIGEST,
        "integration_bundle_digest": BUNDLE_DIGEST,
        "registration_intent_digest": document_digest(registration_intent),
        "request_digest": document_digest(request),
    }
    _json(
        application / "deployments" / deployment_id / "application-handoff-request.v1.json",
        request,
    )
    _json(application / "handoff-families/current.v1.json", family_manifest)
    _json(family / "handoff.v1.json", family_manifest)
    _json(family / "application-attachment-bundle.v3.json", attachment_bundle)
    _json(family / "registration-intent.v3.json", registration_intent)
    generation = 9
    generation_key = GENERATION_DIGEST.removeprefix("sha256:")
    revision_name = f"app-platform-edge-g{generation}-{generation_key[:12]}"
    _json(
        application / "handoffs" / f"{generation_key}.1.v1.json",
        {
            "application_id": "finance-assistant",
            "application_source_revision": REVISION,
            "attachment_bundle_digest": document_digest(attachment_bundle),
            "attachment_revision": 1,
            "environment": "staging",
            "integration_bundle_digest": BUNDLE_DIGEST,
            "registration_generation": generation,
            "registration_generation_digest": GENERATION_DIGEST,
        },
    )
    _json(
        state / "generations/current.v1.json",
        {"generation_digest": GENERATION_DIGEST, "revision_name": revision_name},
    )
    _json(
        state / "generations" / f"{generation_key}.provider.v1.json",
        {
            "generation_digest": GENERATION_DIGEST,
            "object_generation": 123456,
            "revision_name": revision_name,
        },
    )
    compiled_attachments = [
        {
            "adapter_kind": "gcp-cloud-run-v1",
            "attachment_id": "api",
            "audience": target_common["audience"],
            "contract_version": 2,
            "forwarding_mode": "strip_application_prefix",
            "identity_requirement": "verified",
            "ingress_mode": "shared_edge_only",
            "mount_path": "/api",
            "owner_application_id": "finance-assistant",
            "resource_reference": request["additional_attachments"][0]["resource_reference"],
        },
        {
            "adapter_kind": "gcp-cloud-run-v1",
            "attachment_id": "web",
            "audience": target_common["audience"],
            "contract_version": 2,
            "forwarding_mode": "preserve",
            "identity_requirement": "verified",
            "ingress_mode": "shared_edge_only",
            "mount_path": "/",
            "owner_application_id": "finance-assistant",
            "resource_reference": request["root_attachment"]["resource_reference"],
        },
    ]
    _json(
        state / "generations" / f"{generation_key}.proposal.v1.json",
        {
            "compiled_configuration": {
                "admission_policies": [
                    {
                        "admission_mode": "restricted",
                        "application_id": "finance-assistant",
                        "identity_delivery": "required",
                    }
                ],
                "application_states": [
                    {
                        "application_id": "finance-assistant",
                        "lifecycle": "active",
                        "route_prefix": "/finance_assistant",
                    }
                ],
                "generation": generation,
                "generation_digest": GENERATION_DIGEST,
                "routes": [
                    {
                        "application_id": "finance-assistant",
                        "attachments": compiled_attachments,
                        "route_prefix": "/finance_assistant",
                    }
                ],
            },
            "generation_digest": GENERATION_DIGEST,
            "registration_set": {
                "registrations": [
                    {
                        "application_id": "finance-assistant",
                        "attachments": compiled_attachments,
                        "lifecycle": "active",
                        "route_prefix": "/finance_assistant",
                    }
                ]
            },
        },
    )
    return repository


def test_registration_verification_reads_platform_state_without_finance_writes(
    tmp_path: Path,
) -> None:
    store, directory, request = _finance_transaction(tmp_path)
    deployment_id = store.load_intent(directory).deployment_id
    platform = _platform_repository(tmp_path, deployment_id, request)
    before = {
        path.relative_to(directory): path.read_bytes()
        for path in directory.rglob("*")
        if path.is_file()
    }

    result = verify_platform_registration(
        store=store,
        deployment_id=deployment_id,
        apps_platform_repository=platform,
        diagnostics=OperatorDiagnostics("registration-verify"),
    )

    after = {
        path.relative_to(directory): path.read_bytes()
        for path in directory.rglob("*")
        if path.is_file()
    }
    assert result.generation == 9
    assert result.generation_digest == GENERATION_DIGEST
    assert result.handoff_digest == HANDOFF_DIGEST
    assert after == before


def test_registration_verification_rejects_a_noncurrent_registration(tmp_path: Path) -> None:
    store, directory, request = _finance_transaction(tmp_path)
    deployment_id = store.load_intent(directory).deployment_id
    platform = _platform_repository(tmp_path, deployment_id, request)
    current = platform / ".platform-operator/environments/staging/generations/current.v1.json"
    value = _object(current)
    value["revision_name"] = "app-platform-edge-g10-" + "8" * 12
    _json(current, value)

    with pytest.raises(RegistrationVerificationError, match="active revision"):
        verify_platform_registration(
            store=store,
            deployment_id=deployment_id,
            apps_platform_repository=platform,
            diagnostics=OperatorDiagnostics("registration-verify"),
        )


def test_platform_state_reader_records_unexpected_boundary_error_once(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    selected = (tmp_path / "platform-state.json").resolve()
    _json(selected, {"generation_digest": GENERATION_DIGEST})
    output = StringIO()
    diagnostics = OperatorDiagnostics(
        "registration-verify",
        output=output,
        diagnostic_id_factory=lambda: "6" * 32,
    )

    def fail(_path: Path) -> bytes:
        raise RuntimeError("private Platform state failure")

    monkeypatch.setattr(Path, "read_bytes", fail)
    with pytest.raises(UnexpectedInfrastructureError):
        _read_external_object(selected, "App Platform state", diagnostics)

    assert output.getvalue().count("event=unexpected-error") == 1
    assert "private Platform state failure" not in output.getvalue()


def test_make_interface_verifies_without_import_paths_or_platform_mutation() -> None:
    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    target = makefile.split("app-platform-registration-verify:", maxsplit=1)[1].split(
        "\n\n", maxsplit=1
    )[0]

    assert 'test -n "$(DEPLOYMENT_ID)"' in target
    assert 'test -n "$(APPS_PLATFORM_REPOSITORY)"' in target
    assert "finance_assistant_infrastructure.registration_verification" in target
    assert "PLATFORM_HANDOFF_RESULT" not in target
    assert "PLATFORM_REGISTRATION_RESULT" not in target
    assert "platform-register" not in target
    assert "app-platform-source-check" not in target
