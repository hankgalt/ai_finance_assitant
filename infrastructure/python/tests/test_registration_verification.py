"""Read-only App Platform registration and bounded activation tests."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from io import StringIO
from pathlib import Path
from typing import Any, Literal, cast

import pytest

from finance_assistant_infrastructure.application_activation import (
    APPLICATION_ACTIVATION_RELATIVE_PATH,
    ApplicationActivationError,
    _load_existing_record,
    _write_record,
    record_application_activation,
)
from finance_assistant_infrastructure.attachments import (
    AttachmentTargetReadback,
    FinanceAttachmentReadback,
)
from finance_assistant_infrastructure.deployment_profile import ApplicationActivationRecord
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


def _finance_transaction(
    tmp_path: Path,
    *,
    qualification_kind: Literal["candidate", "release", "dirty"] = "candidate",
) -> tuple[OperatorRecordStore, Path, dict[str, Any]]:
    """Create one immutable local Candidate, Release, or dirty transaction fixture.

    The temporary root receives an owner-private operator transaction plus the fixed accepted and
    qualified Platform integration projection; the selected kind determines its truthful source
    branch and deployment stage. The helper returns the store, transaction directory, and handoff
    request document. It performs no cloud, provider, Git, or App Platform interaction, and model
    or filesystem validation failures propagate to the test.
    """

    profile = build_runtime_profile(
        qualification_kind=qualification_kind,
        runtime_overrides={},
    )
    intent = build_deployment_intent(
        qualification_kind=qualification_kind,
        repository_state=RepositoryState(
            revision=REVISION,
            branch=(
                "main"
                if qualification_kind == "release"
                else "feat/platform-application-attachments"
            ),
            clean=qualification_kind != "dirty",
            pushed=qualification_kind != "dirty",
            source_snapshot_digest=(
                "sha256:" + "9" * 64 if qualification_kind == "dirty" else None
            ),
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


def _write_attachment_readback(
    *,
    directory: Path,
    request: dict[str, Any],
    qualification_kind: Literal["candidate", "release"],
) -> None:
    """Write the exact owner-private two-target fixture required by activation tests.

    ``directory`` is the already-created Finance operator transaction, ``request`` supplies the
    immutable target references, and ``qualification_kind`` selects the truthful Cloud Run
    environment label. The helper writes only ``attachments/readback.v1.json`` at mode 0600; it
    performs no external interaction and returns no value. Invalid fixture values fail through the
    production Pydantic models before any file is written.
    """

    common = {
        "owner_application_id": "finance-assistant",
        "adapter_kind": "gcp-cloud-run-v1",
        "application_project_id": PROJECT_ID,
        "network_reference": "projects/platform-staging/global/networks/app-platform-shared",
        "subnetwork_reference": (
            "projects/platform-staging/regions/us-west1/subnetworks/app-platform-applications"
        ),
        "egress_mode": "all-traffic",
        "ingress_mode": "shared_edge_only",
        "caller_grant": (
            "serviceAccount:apps-platform-edge@platform-staging.iam.gserviceaccount.com"
        ),
        "audience": "urn:comfforts:app-platform:audience:finance-assistant",
        "environment_label": ("staging" if qualification_kind == "release" else "qualification"),
        "ready": True,
        "public_invoker": False,
        "image": "us-west1-docker.pkg.dev/finance-app-staging/finance/web@sha256:" + "a" * 64,
    }
    readback = FinanceAttachmentReadback(
        platform_environment="staging",
        application_source_revision=REVISION,
        attachment_revision=1,
        integration_bundle_digest=BUNDLE_DIGEST,
        observed_at=NOW,
        targets=(
            AttachmentTargetReadback(
                attachment_id="api",
                resource_reference=request["additional_attachments"][0]["resource_reference"],
                mount_path="/api",
                forwarding_mode="strip_application_prefix",
                service_account_email="finance-backend@finance-app-staging.iam.gserviceaccount.com",
                latest_ready_revision="finance-backend-00001-abc",
                **common,
            ),
            AttachmentTargetReadback(
                attachment_id="web",
                resource_reference=request["root_attachment"]["resource_reference"],
                mount_path="/",
                forwarding_mode="preserve",
                service_account_email="finance-frontend@finance-app-staging.iam.gserviceaccount.com",
                latest_ready_revision="finance-frontend-00001-def",
                **common,
            ),
        ),
    )
    _json(
        directory / "attachments/readback.v1.json",
        readback.model_dump(mode="json"),
        private=True,
    )


@pytest.mark.parametrize("qualification_kind", ["candidate", "release", "dirty"])
def test_registration_verification_reads_platform_state_without_finance_writes(
    tmp_path: Path,
    qualification_kind: Literal["candidate", "release", "dirty"],
) -> None:
    store, directory, request = _finance_transaction(
        tmp_path,
        qualification_kind=qualification_kind,
    )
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


@pytest.mark.parametrize("qualification_kind", ["candidate", "release"])
def test_application_activation_records_registration_and_target_validation_without_qualification(
    tmp_path: Path,
    qualification_kind: Literal["candidate", "release"],
) -> None:
    """Create and exactly reuse a Candidate or Release activation after validation."""

    store, directory, request = _finance_transaction(
        tmp_path,
        qualification_kind=qualification_kind,
    )
    intent = store.load_intent(directory)
    deployment_id = intent.deployment_id
    platform = _platform_repository(tmp_path, deployment_id, request)
    _write_attachment_readback(
        directory=directory,
        request=request,
        qualification_kind=qualification_kind,
    )

    first = record_application_activation(
        store=store,
        deployment_id=deployment_id,
        apps_platform_repository=platform,
        diagnostics=OperatorDiagnostics("application-activation"),
        clock=lambda: NOW,
    )
    second = record_application_activation(
        store=store,
        deployment_id=deployment_id,
        apps_platform_repository=platform,
        diagnostics=OperatorDiagnostics("application-activation"),
        clock=lambda: datetime(2026, 12, 4, 20, 0, tzinfo=UTC),
    )

    path = directory / APPLICATION_ACTIVATION_RELATIVE_PATH
    assert first.status == "created"
    assert second.status == "unchanged"
    assert second.record == first.record
    assert first.record.application_source_revision == REVISION
    assert first.record.qualification_kind == qualification_kind
    assert first.record.provider_mode == "credential_free"
    assert first.record.registration_status == "validated"
    assert first.record.target_validation_status == "validated"
    assert path.stat().st_mode & 0o777 == 0o600
    assert not (directory / "qualification/candidate-result.v1.json").exists()


def test_application_activation_rejects_a_mismatched_qualification_kind(
    tmp_path: Path,
) -> None:
    """Never reuse Candidate activation evidence for a Release transaction."""

    store, directory, request = _finance_transaction(
        tmp_path,
        qualification_kind="release",
    )
    intent = store.load_intent(directory)
    platform = _platform_repository(tmp_path, intent.deployment_id, request)
    _write_attachment_readback(
        directory=directory,
        request=request,
        qualification_kind="release",
    )
    created = record_application_activation(
        store=store,
        deployment_id=intent.deployment_id,
        apps_platform_repository=platform,
        diagnostics=OperatorDiagnostics("application-activation"),
        clock=lambda: NOW,
    )
    mismatched = created.record.model_copy(update={"qualification_kind": "candidate"})
    _json(
        directory / APPLICATION_ACTIVATION_RELATIVE_PATH,
        mismatched.model_dump(mode="json"),
        private=True,
    )

    with pytest.raises(ApplicationActivationError, match="qualification kind"):
        record_application_activation(
            store=store,
            deployment_id=intent.deployment_id,
            apps_platform_repository=platform,
            diagnostics=OperatorDiagnostics("application-activation"),
            clock=lambda: NOW,
        )


def test_application_activation_refuses_dirty_before_platform_readback(tmp_path: Path) -> None:
    """Keep dirty diagnostics eligible for checks but ineligible for activation records."""

    store, directory, _request = _finance_transaction(
        tmp_path,
        qualification_kind="dirty",
    )
    intent = store.load_intent(directory)

    with pytest.raises(ApplicationActivationError, match="dirty testing"):
        record_application_activation(
            store=store,
            deployment_id=intent.deployment_id,
            apps_platform_repository=(tmp_path / "unread-platform-repository").resolve(),
            diagnostics=OperatorDiagnostics("application-activation"),
            clock=lambda: NOW,
        )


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


def test_make_interface_verifies_and_writes_only_the_local_activation_record() -> None:
    """Expose one idempotent registration-verification and activation-record command."""

    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    target = makefile.split("app-platform-registration-verify:", maxsplit=1)[1].split(
        "\n\n", maxsplit=1
    )[0]

    assert 'test -n "$(DEPLOYMENT_ID)"' in target
    assert 'test -n "$(APPS_PLATFORM_REPOSITORY)"' in target
    assert "finance_assistant_infrastructure.application_activation" in target
    assert "PLATFORM_HANDOFF_RESULT" not in target
    assert "PLATFORM_REGISTRATION_RESULT" not in target
    assert "platform-register" not in target
    assert "app-platform-source-check" not in target
    assert "terraform" not in target
    assert "gcloud" not in target
    assert "app-platform-activation-record:" not in makefile

    schema = _object(
        REPO_ROOT / "contracts/deployment/finance-deployment-operator-records.v1.schema.json"
    )
    assert {"$ref": "#/$defs/application_activation"} in schema["oneOf"]
    activation = schema["$defs"]["application_activation"]
    assert activation["properties"]["registration_status"] == {"const": "validated"}
    assert activation["properties"]["target_validation_status"] == {"const": "validated"}
    assert activation["properties"]["provider_mode"] == {"enum": ["credential_free", "live"]}
    assert activation["properties"]["model_mode"] == {"enum": ["credential_free", "openai_live"]}


def test_activation_file_boundaries_record_unexpected_errors_once(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep unforeseen activation record read/write failures at their first boundary."""

    output = StringIO()
    diagnostics = OperatorDiagnostics(
        "application-activation",
        output=output,
        diagnostic_id_factory=lambda: "4" * 32,
    )
    existing = tmp_path / "existing.json"
    _json(existing, {}, private=True)

    def fail_read(_path: Path, *args: object, **kwargs: object) -> str:
        del _path, args, kwargs
        raise RuntimeError("credential=do-not-log")

    monkeypatch.setattr(Path, "read_text", fail_read)
    with pytest.raises(UnexpectedInfrastructureError) as read_failure:
        _load_existing_record(existing, diagnostics)
    assert isinstance(read_failure.value.__cause__, RuntimeError)
    assert output.getvalue().count("event=unexpected-error") == 1
    assert "credential" not in output.getvalue()

    monkeypatch.undo()
    output.seek(0)
    output.truncate(0)
    record = ApplicationActivationRecord(
        deployment_id="20261205T070416Z-ab52a1bfca82-r35",
        application_source_revision=REVISION,
        qualification_kind="candidate",
        project_id=PROJECT_ID,
        project_number=PROJECT_NUMBER,
        intent_digest="sha256:" + "1" * 64,
        runtime_profile_digest="sha256:" + "2" * 64,
        attachment_readback_digest="sha256:" + "3" * 64,
        handoff_digest="sha256:" + "4" * 64,
        registration_generation=30,
        registration_generation_digest="sha256:" + "5" * 64,
        activated_at=NOW,
    )

    def fail_fdopen(*args: object, **kwargs: object) -> None:
        del args, kwargs
        raise RuntimeError("credential=do-not-log")

    monkeypatch.setattr(
        "finance_assistant_infrastructure.application_activation.os.fdopen",
        fail_fdopen,
    )
    destination = tmp_path / "new.json"
    with pytest.raises(UnexpectedInfrastructureError) as write_failure:
        _write_record(destination, record, diagnostics)
    assert isinstance(write_failure.value.__cause__, RuntimeError)
    assert output.getvalue().count("event=unexpected-error") == 1
    assert "credential" not in output.getvalue()
    assert not destination.exists()
