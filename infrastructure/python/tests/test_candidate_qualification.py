"""M12 owner-only credential-free App Platform Candidate qualification tests."""

from __future__ import annotations

import json
import subprocess
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from finance_assistant_infrastructure import candidate_qualification as qualification
from finance_assistant_infrastructure.application_activation import (
    APPLICATION_ACTIVATION_RELATIVE_PATH,
    normalize_application_activation_from_candidate_qualification,
)
from finance_assistant_infrastructure.attachments import FinanceAttachmentReadback
from finance_assistant_infrastructure.cloud_run_readback import (
    CompleteAttachmentPosture,
    ProviderTargetDocuments,
)
from finance_assistant_infrastructure.gcp_project import CommandResult
from finance_assistant_infrastructure.integration_input import document_digest
from finance_assistant_infrastructure.operator_diagnostics import OperatorDiagnostics
from finance_assistant_infrastructure.operator_records import (
    ATTACHMENT_READBACK_RELATIVE_PATH,
    DATABASE_PRIVILEGE_RESULT_RELATIVE_PATH,
    KNOWLEDGE_EVIDENCE_RELATIVE_PATH,
    KNOWLEDGE_OPERATION_RELATIVE_PATH,
    MIGRATION_READBACK_RELATIVE_PATH,
    QUALIFICATION_RESULT_RELATIVE_PATH,
    CandidateQualificationOutcome,
    CandidateQualificationResult,
    ImagePublicationRecord,
    OperatorRecordStore,
    PlatformIntegrationRecord,
    RepositoryState,
    build_deployment_intent,
    build_runtime_profile,
    file_digest,
)
from finance_assistant_infrastructure.registration_verification import RegistrationVerification

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE_ROOT = REPO_ROOT / "backend/data/qualification/deployment/app-platform"
REVISION = "7" * 40
NOW = datetime(2026, 12, 4, 20, 0, tzinfo=UTC)


def _private_json(path: Path, document: object) -> None:
    """Create one deterministic owner-private test document."""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    path.chmod(0o600)


class _Store:
    """Minimal deterministic record seam used to exercise qualification orchestration."""

    def __init__(self, root: Path, directory: Path) -> None:
        self.root = root
        self.directory = directory
        profile = build_runtime_profile(qualification_kind="candidate", runtime_overrides={})
        self.intent = build_deployment_intent(
            qualification_kind="candidate",
            repository_state=RepositoryState(
                revision=REVISION,
                branch="feat/platform-application-attachments",
                clean=True,
                pushed=True,
            ),
            project_id="finance-app-staging",
            project_number="123456789012",
            authenticated_gcloud_account="finance-operator@example.com",
            previous_attachment_revision=None,
            runtime_profile=profile,
            approved_at=NOW,
        )
        self.profile = profile
        self.images = ImagePublicationRecord(
            deployment_id=self.intent.deployment_id,
            application_source_revision=REVISION,
            project_id=self.intent.project_id,
            region="us-west1",
            backend_source_image=(
                "ghcr.io/hankgalt/ai-finance-assitant-backend@sha256:" + "1" * 64
            ),
            frontend_source_image=(
                "ghcr.io/hankgalt/ai-finance-assitant-frontend@sha256:" + "2" * 64
            ),
            cloud_sql_proxy_source_image=(
                "gcr.io/cloud-sql-connectors/cloud-sql-proxy@sha256:" + "3" * 64
            ),
            backend_image=(
                "us-west1-docker.pkg.dev/finance-app-staging/finance-containers/"
                "finance-assistant-backend@sha256:" + "1" * 64
            ),
            frontend_image=(
                "us-west1-docker.pkg.dev/finance-app-staging/finance-containers/"
                "finance-assistant-frontend@sha256:" + "2" * 64
            ),
            cloud_sql_proxy_image=(
                "us-west1-docker.pkg.dev/finance-app-staging/finance-containers/"
                "cloud-sql-proxy@sha256:" + "3" * 64
            ),
            published_at=NOW,
        )
        self.written: CandidateQualificationResult | None = None

    def find_deployment(self, deployment_id: str) -> Path:
        """Resolve only the test transaction."""

        assert deployment_id == self.intent.deployment_id
        return self.directory

    def load_intent(self, directory: Path):  # type: ignore[no-untyped-def]
        """Return the immutable test intent."""

        assert directory == self.directory
        return self.intent

    def load_runtime_profile(self, directory: Path):  # type: ignore[no-untyped-def]
        """Return the immutable credential-free test profile."""

        assert directory == self.directory
        return self.profile

    def load_image_publication(self, directory: Path) -> ImagePublicationRecord:
        """Return the exact digest-pinned test images."""

        assert directory == self.directory
        return self.images

    def load_database_privilege_operation(self, directory: Path):  # type: ignore[no-untyped-def]
        """Return the bounded temporary-capability identity used by cleanup readback."""

        assert directory == self.directory
        return SimpleNamespace(
            instance_name="aifa-staging-postgres",
            operator_account="finance-operator@example.com",
        )

    def load_database_privilege_result(self, directory: Path) -> object:
        """Represent one already validated local cleanup result."""

        assert directory == self.directory
        return object()

    def write_candidate_qualification(
        self,
        directory: Path,
        result: CandidateQualificationResult,
    ) -> Path:
        """Capture the exact result without bypassing its closed Pydantic contract."""

        assert directory == self.directory
        self.written = result
        return directory / QUALIFICATION_RESULT_RELATIVE_PATH

    def load_candidate_qualification(self, directory: Path) -> CandidateQualificationResult:
        """Return a captured result for idempotent replay."""

        assert directory == self.directory
        assert self.written is not None
        return self.written


class _QualificationStore(OperatorRecordStore):
    """Real filesystem store with one injected, already validated Platform binding."""

    integration: PlatformIntegrationRecord | None = None

    def load_platform_integration(self, deployment_directory: Path) -> PlatformIntegrationRecord:
        """Return the exact test binding while retaining all other real persistence behavior."""

        self._require_directory(deployment_directory)
        assert self.integration is not None
        return self.integration


class _Gcloud:
    """Return enabled runtime, destroyed release, and successful migration readbacks."""

    def __init__(self) -> None:
        self.secret_reads = 0

    def run(self, arguments: list[str]) -> CommandResult:
        """Return only allow-listed deterministic read-only provider results."""

        if arguments[:3] == ["secrets", "versions", "describe"]:
            state = "ENABLED" if self.secret_reads % 2 == 0 else "DESTROYED"
            self.secret_reads += 1
            return CommandResult(0, f"{state}\n", "")
        if arguments[:4] == ["run", "jobs", "executions", "describe"]:
            name = arguments[4]
            return CommandResult(
                0,
                json.dumps(
                    {
                        "name": name,
                        "status": {
                            "conditions": [{"type": "Completed", "status": "True"}],
                            "failedCount": 0,
                        },
                    }
                ),
                "",
            )
        raise AssertionError(f"unexpected gcloud command: {arguments[:4]}")


class _Probe:
    """Prove edge authentication and inaccessible direct origins."""

    def status(self, url: str) -> int | None:
        """Return redirect for Shared Edge and denial for either direct origin."""

        return 302 if url.startswith(qualification.TARGET_ORIGIN) else 403


class _Browser:
    """Create the exact least-data App Platform browser result."""

    def run(
        self,
        *,
        revision: str,
        backend_image: str,
        frontend_image: str,
        result_path: Path,
    ) -> None:
        """Write a complete private result with no owner or application values."""

        _private_json(
            result_path,
            {
                "access": {
                    "active_owner_verified": True,
                    "anonymous": "denied_by_operator_readback",
                    "direct_origin": "denied_by_operator_readback",
                    "identity_mode": "app_platform",
                },
                "browser_state_recorded": False,
                "cleanup": "passed",
                "deployed_images": {"backend": backend_image, "frontend": frontend_image},
                "generated_at": NOW.isoformat(),
                "identity_values_recorded": False,
                "journeys": {
                    "accessibility_critical_views": ("passed_no_serious_or_critical_axe_findings"),
                    "assistant_run_and_sse_replay": "passed",
                    "credential_free_market_provenance": "passed",
                    "goal_projection": "passed",
                    "history_archive_and_delete": "passed",
                    "inspector_run_event_reconciliation": "passed",
                    "managed_readiness_and_active_knowledge": "passed",
                    "owner_app_platform_identity": "passed",
                    "portfolio_import_snapshot_and_context": "passed",
                    "synthetic_state_cleanup": "passed",
                },
                "provider_boundary": {
                    "live_provider_secrets_present": False,
                    "model_mode": "credential_free",
                    "provider_mode": "credential_free",
                },
                "qualification_revision": revision,
                "route_intent": "/finance_assistant",
                "schema_version": "2",
                "secret_payloads_recorded": False,
                "status": "qualified",
            },
        )


def _registration() -> RegistrationVerification:
    """Return one stable exact Platform registration result."""

    return RegistrationVerification(
        deployment_id="20261204T200000Z-777777777777-r1",
        application_source_revision=REVISION,
        attachment_revision=1,
        handoff_digest="sha256:" + "4" * 64,
        generation=9,
        generation_digest="sha256:" + "5" * 64,
        revision_name="app-platform-edge-g9-555555555555",
    )


def _transaction(tmp_path: Path) -> tuple[_Store, FinanceAttachmentReadback]:
    """Create the minimal private local documents consumed by the operator."""

    root = (tmp_path / ".operator-records").resolve()
    directory = root / "staging/candidate/20261204T200000Z-777777777777-r1"
    (directory / "qualification").mkdir(parents=True)
    readback = FinanceAttachmentReadback.model_validate(
        json.loads(
            (FIXTURE_ROOT / "attachment-readback.staging.expected.v1.json").read_text(
                encoding="utf-8"
            )
        )
    )
    _private_json(directory / ATTACHMENT_READBACK_RELATIVE_PATH, readback.model_dump(mode="json"))
    _private_json(directory / KNOWLEDGE_EVIDENCE_RELATIVE_PATH, {"status": "qualified"})
    _private_json(
        directory / KNOWLEDGE_OPERATION_RELATIVE_PATH,
        {
            "application_source_revision": REVISION,
            "contract_version": 1,
            "created_at": NOW.isoformat(),
            "deployment_id": directory.name,
            "deployment_stage": "qualification",
            "document_kind": "finance-knowledge-release-operation",
            "knowledge_artifact_digest": "sha256:" + "6" * 64,
            "knowledge_contract_sha256": "sha256:" + "7" * 64,
            "project_id": "finance-app-staging",
            "qualification_kind": "candidate",
            "release_mode": "published",
            "release_secret": {
                "id": qualification.RELEASE_SECRET_ID,
                "version": "2",
            },
            "runtime_secret": {
                "id": qualification.RUNTIME_SECRET_ID,
                "version": "1",
            },
            "secret_payloads_recorded": False,
            "source_release": None,
        },
    )
    _private_json(
        directory / MIGRATION_READBACK_RELATIVE_PATH,
        {
            "application_source_revision": REVISION,
            "backend_image": (
                "us-west1-docker.pkg.dev/finance-app-staging/finance-containers/"
                "finance-assistant-backend@sha256:" + "1" * 64
            ),
            "contract_version": 1,
            "database_privilege_result_digest": "sha256:" + "8" * 64,
            "deployment_stage": "qualification",
            "document_kind": "finance-migration-readback",
            "execution_name": "aifa-staging-migrate-abc123",
            "job_name": "aifa-staging-migrate",
            "observed_at": NOW.isoformat(),
            "project_id": "finance-app-staging",
            "project_number": "123456789012",
            "region": "us-west1",
            "schema_version": 6,
            "status": "succeeded",
        },
    )
    _private_json(directory / DATABASE_PRIVILEGE_RESULT_RELATIVE_PATH, {"status": "succeeded"})
    _private_json(
        directory / "handoff/application-handoff-request.v1.json",
        {"application_id": "finance-assistant"},
    )
    return _Store(root, directory), readback


def _posture(readback: FinanceAttachmentReadback) -> CompleteAttachmentPosture:
    """Return a normalized complete target set with ephemeral direct-origin URIs."""

    return CompleteAttachmentPosture(
        readback=readback,
        provider_documents={
            "api": ProviderTargetDocuments(
                service={
                    "template": {"containers": [{"env": [], "name": "backend"}]},
                    "uri": "https://finance-backend-abc-uw.a.run.app",
                },
                iam_policy={},
            ),
            "web": ProviderTargetDocuments(
                service={
                    "template": {"containers": [{"env": [], "name": "frontend"}]},
                    "uri": "https://finance-frontend-abc-uw.a.run.app",
                },
                iam_policy={},
            ),
        },
    )


def test_playwright_runner_pins_the_credential_free_market_fixture_window(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Keep deployed synthetic-history qualification independent of workstation time."""

    captured_environment: dict[str, str] = {}

    def fake_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        """Capture only the subprocess environment and return one successful journey."""

        captured_environment.update(cast(dict[str, str], kwargs["env"]))
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(subprocess, "run", fake_run)
    qualification.PlaywrightQualificationRunner(
        OperatorDiagnostics("candidate-qualification"),
        repository_root=tmp_path,
    ).run(
        revision=REVISION,
        backend_image="backend@sha256:" + "1" * 64,
        frontend_image="frontend@sha256:" + "2" * 64,
        result_path=tmp_path / "candidate-result.json",
    )

    assert captured_environment["AIFA_DEPLOYMENT_MARKET_START_DATE"] == "2026-10-23"
    assert captured_environment["AIFA_DEPLOYMENT_MARKET_END_DATE"] == "2026-10-26"


def test_credential_free_posture_rejects_secret_backed_live_provider_binding() -> None:
    """A live-provider variable name fails even when its Secret Manager value stays unread."""

    readback = FinanceAttachmentReadback.model_validate(
        json.loads(
            (FIXTURE_ROOT / "attachment-readback.staging.expected.v1.json").read_text(
                encoding="utf-8"
            )
        )
    )
    posture = _posture(readback)
    posture.provider_documents["api"].service["template"]["containers"][0]["env"] = [
        {
            "name": "AIFA_OPENAI_API_KEY",
            "valueSource": {
                "secretKeyRef": {"secret": "finance-staging-openai-api-key", "version": "1"}
            },
        }
    ]

    with pytest.raises(
        qualification.CandidateQualificationError,
        match="api target contains a live-provider credential binding",
    ):
        qualification._require_credential_free_environment(posture)


def test_candidate_qualification_composes_live_checks_and_writes_least_data_result(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A stable complete run writes one closed result and removes browser scratch evidence."""

    store, readback = _transaction(tmp_path)
    resolution = SimpleNamespace(resolved_at=NOW)
    monkeypatch.setattr(
        qualification,
        "verify_repository_source",
        lambda *_args, **_kwargs: RepositoryState(
            revision=REVISION,
            branch="feat/platform-application-attachments",
            clean=True,
            pushed=True,
        ),
    )
    monkeypatch.setattr(qualification, "read_attachment_resolution", lambda *_args: resolution)
    monkeypatch.setattr(qualification, "build_resolution", lambda **_kwargs: resolution)
    monkeypatch.setattr(
        qualification,
        "verify_platform_registration",
        lambda **_kwargs: _registration(),
    )
    monkeypatch.setattr(
        qualification,
        "validated_attachment_inputs",
        lambda **_kwargs: (
            object(),
            SimpleNamespace(
                platform_source_revision="a" * 40,
                integration_bundle_digest="sha256:" + "b" * 64,
            ),
            {},
        ),
    )
    monkeypatch.setattr(
        qualification,
        "read_complete_attachment_posture",
        lambda **_kwargs: _posture(readback),
    )
    monkeypatch.setattr(
        qualification,
        "validate_qualification_privilege_cleanup",
        lambda *_args, **_kwargs: None,
    )

    execution = qualification.qualify_candidate(
        store=cast(OperatorRecordStore, store),
        deployment_id=store.intent.deployment_id,
        apps_platform_repository=(tmp_path / "apps-platform").resolve(),
        approved=True,
        diagnostics=OperatorDiagnostics("candidate-qualification"),
        cloud_run_provider=cast(Any, object()),
        gcloud=cast(Any, _Gcloud()),
        http_probe=_Probe(),
        browser=_Browser(),
        repository_root=REPO_ROOT,
        clock=lambda: NOW,
    )

    assert execution.persistence == "created"
    assert store.written == execution.result
    assert execution.result.status == "qualified"
    assert execution.result.cleanup == "passed"
    assert execution.result.failures == execution.result.warnings == execution.result.skips == ()
    assert execution.result.identity_values_recorded is False
    rendered = execution.result.model_dump_json()
    assert "finance-operator@example.com" not in rendered
    assert "run.app" not in rendered
    assert not list((store.directory / "qualification").glob(".candidate-browser.*"))


def test_candidate_qualification_refuses_active_generation_change_without_result(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Registration drift after the browser journey fails before immutable persistence."""

    store, readback = _transaction(tmp_path)
    resolution = SimpleNamespace(resolved_at=NOW)
    registrations = [
        _registration(),
        replace(
            _registration(),
            generation=10,
            generation_digest="sha256:" + "9" * 64,
            revision_name="app-platform-edge-g10-999999999999",
        ),
    ]
    monkeypatch.setattr(
        qualification,
        "verify_repository_source",
        lambda *_args, **_kwargs: RepositoryState(
            revision=REVISION,
            branch="feat/platform-application-attachments",
            clean=True,
            pushed=True,
        ),
    )
    monkeypatch.setattr(qualification, "read_attachment_resolution", lambda *_args: resolution)
    monkeypatch.setattr(qualification, "build_resolution", lambda **_kwargs: resolution)
    monkeypatch.setattr(
        qualification,
        "verify_platform_registration",
        lambda **_kwargs: registrations.pop(0),
    )
    monkeypatch.setattr(
        qualification,
        "validated_attachment_inputs",
        lambda **_kwargs: (
            object(),
            SimpleNamespace(
                platform_source_revision="a" * 40,
                integration_bundle_digest="sha256:" + "b" * 64,
            ),
            {},
        ),
    )
    monkeypatch.setattr(
        qualification,
        "read_complete_attachment_posture",
        lambda **_kwargs: _posture(readback),
    )
    monkeypatch.setattr(
        qualification,
        "validate_qualification_privilege_cleanup",
        lambda *_args, **_kwargs: None,
    )

    with pytest.raises(
        qualification.CandidateQualificationError,
        match="active registration changed",
    ):
        qualification.qualify_candidate(
            store=cast(OperatorRecordStore, store),
            deployment_id=store.intent.deployment_id,
            apps_platform_repository=(tmp_path / "apps-platform").resolve(),
            approved=True,
            diagnostics=OperatorDiagnostics("candidate-qualification"),
            cloud_run_provider=cast(Any, object()),
            gcloud=cast(Any, _Gcloud()),
            http_probe=_Probe(),
            browser=_Browser(),
            repository_root=REPO_ROOT,
            clock=lambda: NOW,
        )

    assert store.written is None


def test_make_target_exposes_only_the_finance_owned_qualification_flow() -> None:
    """Keep Platform mutation, Terraform, owner bootstrap, and profiles outside the target."""

    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    target = makefile.split("app-platform-candidate-qualify:", maxsplit=1)[1].split(
        "\n\n", maxsplit=1
    )[0]

    assert 'test -n "$(DEPLOYMENT_ID)"' in target
    assert 'test -n "$(APPS_PLATFORM_REPOSITORY)"' in target
    assert "finance_assistant_infrastructure.candidate_qualification" in target
    for excluded in (
        "platform-register",
        "app-platform-candidate",
        "app-platform-registration-verify",
        "app-platform-layer-apply",
        "bootstrap-owner",
        "live-providers",
    ):
        assert excluded not in target

    journey = (REPO_ROOT / "frontend/e2e/deployment/private-demo.spec.ts").read_text(
        encoding="utf-8"
    )
    assert "AIFA_APP_PLATFORM_CANDIDATE_QUALIFICATION" in journey
    assert 'schema_version: "2"' in journey
    assert 'identity_mode: "app_platform"' in journey
    assert "identity_values_recorded: false" in journey
    assert "browser_state_recorded: false" in journey
    assert "response.text()" not in journey
    assert 'import { formatPrincipalLabel } from "../../src/app/identityPresentation";' in journey
    assert 'import type { PrincipalView } from "../../src/types/contracts";' in journey
    assert "formatPrincipalLabel(identity)" in journey
    assert "AIFA_DEPLOYMENT_MARKET_START_DATE" in journey
    assert "AIFA_DEPLOYMENT_MARKET_END_DATE" in journey
    normalized_journey = " ".join(journey.split())
    assert 'page.getByRole("region", { name: "Price history", exact: true, })' in (
        normalized_journey
    )
    assert (
        'marketQuery .getByRole("textbox", { name: "From", exact: true }) '
        ".fill(marketHistoryStartDate)"
    ) in normalized_journey
    assert (
        'marketQuery .getByRole("textbox", { name: "To", exact: true }) .fill(marketHistoryEndDate)'
    ) in normalized_journey
    assert 'getByLabel("From")' not in journey
    assert 'getByLabel("To")' not in journey
    assert 'historyTable.getByRole("row")).toHaveCount(3)' in journey


def test_candidate_result_is_mode_0600_immutable_and_rebinds_every_local_digest(
    tmp_path: Path,
) -> None:
    """Persist success once and refuse later transaction-evidence drift on readback."""

    profile = build_runtime_profile(qualification_kind="candidate", runtime_overrides={})
    intent = build_deployment_intent(
        qualification_kind="candidate",
        repository_state=RepositoryState(
            revision=REVISION,
            branch="feat/platform-application-attachments",
            clean=True,
            pushed=True,
        ),
        project_id="finance-app-staging",
        project_number="123456789012",
        authenticated_gcloud_account="finance-operator@example.com",
        previous_attachment_revision=None,
        runtime_profile=profile,
        approved_at=NOW,
    )
    store = _QualificationStore((tmp_path / ".operator-records").resolve())
    directory = store.write_intent(intent, profile)
    images = ImagePublicationRecord(
        deployment_id=intent.deployment_id,
        application_source_revision=REVISION,
        project_id=intent.project_id,
        region="us-west1",
        backend_source_image=("ghcr.io/hankgalt/ai-finance-assitant-backend@sha256:" + "1" * 64),
        frontend_source_image=("ghcr.io/hankgalt/ai-finance-assitant-frontend@sha256:" + "2" * 64),
        cloud_sql_proxy_source_image=(
            "gcr.io/cloud-sql-connectors/cloud-sql-proxy@sha256:" + "3" * 64
        ),
        backend_image=(
            "us-west1-docker.pkg.dev/finance-app-staging/finance-containers/"
            "finance-assistant-backend@sha256:" + "1" * 64
        ),
        frontend_image=(
            "us-west1-docker.pkg.dev/finance-app-staging/finance-containers/"
            "finance-assistant-frontend@sha256:" + "2" * 64
        ),
        cloud_sql_proxy_image=(
            "us-west1-docker.pkg.dev/finance-app-staging/finance-containers/"
            "cloud-sql-proxy@sha256:" + "3" * 64
        ),
        published_at=NOW,
    )
    store.write_image_publication(directory, images)
    integration_record = PlatformIntegrationRecord(
        deployment_id=intent.deployment_id,
        project_id=intent.project_id,
        project_number=intent.project_number,
        platform_source_revision="a" * 40,
        platform_source_authority="candidate",
        qualification_status="unqualified",
        generation=1,
        integration_bundle_digest="sha256:" + "b" * 64,
        integration_bundle_file_digest="sha256:" + "c" * 64,
        infrastructure_input_digest="sha256:" + "d" * 64,
        imported_at=NOW,
    )
    store.integration = integration_record
    handoff = {"application_id": "finance-assistant"}
    _private_json(directory / "handoff/application-handoff-request.v1.json", handoff)
    _private_json(directory / ATTACHMENT_READBACK_RELATIVE_PATH, {"status": "passed"})
    _private_json(directory / KNOWLEDGE_EVIDENCE_RELATIVE_PATH, {"status": "qualified"})
    _private_json(directory / MIGRATION_READBACK_RELATIVE_PATH, {"schema_version": 6})
    _private_json(directory / DATABASE_PRIVILEGE_RESULT_RELATIVE_PATH, {"status": "succeeded"})
    result = CandidateQualificationResult(
        deployment_id=intent.deployment_id,
        application_source_revision=REVISION,
        attachment_revision=1,
        project_id=intent.project_id,
        project_number=intent.project_number,
        platform_source_revision=integration_record.platform_source_revision,
        integration_bundle_digest=integration_record.integration_bundle_digest,
        intent_digest=document_digest(intent),
        runtime_profile_digest=document_digest(profile),
        image_publication_digest=document_digest(images),
        backend_image=images.backend_image,
        frontend_image=images.frontend_image,
        handoff_digest="sha256:" + "4" * 64,
        handoff_request_digest=document_digest(handoff),
        attachment_readback_digest=file_digest(
            directory / ATTACHMENT_READBACK_RELATIVE_PATH,
            "attachment readback",
        ),
        knowledge_release_evidence_digest=file_digest(
            directory / KNOWLEDGE_EVIDENCE_RELATIVE_PATH,
            "knowledge evidence",
        ),
        migration_readback_digest=file_digest(
            directory / MIGRATION_READBACK_RELATIVE_PATH,
            "migration readback",
        ),
        database_privilege_result_digest=file_digest(
            directory / DATABASE_PRIVILEGE_RESULT_RELATIVE_PATH,
            "database privilege result",
        ),
        registration_generation=9,
        registration_generation_digest="sha256:" + "5" * 64,
        active_revision_name="app-platform-edge-g9-555555555555",
        outcomes=tuple(
            CandidateQualificationOutcome(name=cast(Any, name))
            for name in (
                "source_and_transaction",
                "active_registration",
                "attachment_posture",
                "anonymous_and_direct_origin_denial",
                "detachment_refusal",
                "credential_free_runtime",
                "knowledge_and_schema",
                "temporary_capability_cleanup",
                "owner_app_platform_identity",
                "longest_mount_routing",
                "assistant_rag_and_sse",
                "portfolio_market_goals_history_inspector",
                "accessibility",
                "synthetic_state_cleanup",
            )
        ),
        limitations=qualification.QUALIFICATION_LIMITATIONS,
        qualified_at=NOW,
    )

    path = store.write_candidate_qualification(directory, result)

    activation = normalize_application_activation_from_candidate_qualification(
        store=store,
        deployment_id=intent.deployment_id,
        expected_project_id=intent.project_id,
        expected_project_number=intent.project_number,
        diagnostics=OperatorDiagnostics("application-activation"),
    )
    activation_replay = normalize_application_activation_from_candidate_qualification(
        store=store,
        deployment_id=intent.deployment_id,
        expected_project_id=intent.project_id,
        expected_project_number=intent.project_number,
        diagnostics=OperatorDiagnostics("application-activation"),
    )

    assert path.stat().st_mode & 0o777 == 0o600
    assert store.load_candidate_qualification(directory) == result
    assert activation.status == "created"
    assert activation_replay.status == "unchanged"
    assert activation_replay.record == activation.record
    assert activation.record.activated_at == result.qualified_at
    assert activation.record.handoff_digest == result.handoff_digest
    assert activation.record.registration_generation == result.registration_generation
    assert activation.record.registration_generation_digest == result.registration_generation_digest
    assert (directory / APPLICATION_ACTIVATION_RELATIVE_PATH).stat().st_mode & 0o777 == 0o600
    _private_json(directory / KNOWLEDGE_EVIDENCE_RELATIVE_PATH, {"status": "drifted"})
    with pytest.raises(ValueError, match="knowledge evidence"):
        store.load_candidate_qualification(directory)
