"""M12 owner-only credential-free/live Candidate and dirty qualification tests."""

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
    record_application_activation,
)
from finance_assistant_infrastructure.attachments import (
    AttachmentProviderSecretReadback,
    FinanceAttachmentReadback,
)
from finance_assistant_infrastructure.cloud_run_readback import (
    CompleteAttachmentPosture,
    ProviderTargetDocuments,
)
from finance_assistant_infrastructure.deployment_profile import (
    ApplicationActivationRecord,
    DeploymentProfilePreflightResult,
    LiveProviderRequirements,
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
    RELEASE_QUALIFICATION_RESULT_RELATIVE_PATH,
    CandidateQualificationOutcome,
    CandidateQualificationResult,
    ImagePublicationRecord,
    LiveProviderCapabilityActivationRecord,
    OperatorRecordStore,
    PlatformIntegrationRecord,
    ReleaseQualificationResult,
    RepositoryState,
    SecretVersionBinding,
    build_deployment_intent,
    build_runtime_profile,
    file_digest,
)
from finance_assistant_infrastructure.registration_verification import RegistrationVerification

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE_ROOT = REPO_ROOT / "backend/data/qualification/deployment/app-platform"
REVISION = "7" * 40
NOW = datetime(2026, 12, 4, 20, 0, tzinfo=UTC)


def _live_requirements() -> LiveProviderRequirements:
    """Return one complete non-secret live-provider requirement set for orchestration tests."""

    return LiveProviderRequirements.model_validate(
        {
            "automatic_fallback_allowed": False,
            "feature_entitlement_status": "not_implemented_out_of_scope",
            "market": {
                "account_reference": "massive:personal",
                "display_policy": "owner_only_no_redistribution",
                "durable_provider_cache_allowed": False,
                "entitlement": "owner-only end-of-day market data",
                "monthly_usd_hard_limit": 0,
                "outbound_data_policy": "public_symbols_and_date_ranges_only",
                "overage_enabled": False,
                "plan": "Stocks Basic",
                "provider": "massive",
                "redistribution_allowed": False,
                "request_budget_per_operation": 5,
                "requests_per_minute": 5,
                "retention_policy": "process_local_cache_only",
                "secret": {
                    "secret_id": "aifa-staging-massive-api-key",
                    "version": "2",
                },
                "terms_approved": True,
            },
            "model": {
                "account_reference": "owner-selected API project",
                "api_training_opt_in_approved": False,
                "default_abuse_monitoring_retention_accepted": True,
                "model": "gpt-6.1-sol",
                "monthly_usd_hard_limit": 20,
                "outbound_data_policy": "approved_finance_context_only",
                "portfolio_goal_facts_allowed": True,
                "provider": "openai",
                "provider_hard_limit_attested": True,
                "provider_storage_enabled": False,
                "real_application_prompts_allowed": True,
                "request_budget_per_run": 10,
                "retrieved_finance_tax_context_allowed": True,
                "secret": {
                    "secret_id": "aifa-staging-openai-api-key",
                    "version": "1",
                },
                "terms_approved": True,
                "usage_tier": "Build",
            },
            "news": {
                "account_reference": "tavily:Researcher",
                "display_policy": "owner_only_attributed_links_and_bounded_snippets",
                "durable_cache_allowed": False,
                "entitlement": "owner-only public finance-news discovery",
                "generated_answers_enabled": False,
                "monthly_credits": 1000,
                "monthly_usd_hard_limit": 0,
                "outbound_data_policy": "public_topics_and_security_symbols_only",
                "pay_as_you_go_enabled": False,
                "personal_financial_context_allowed": False,
                "plan": "Researcher",
                "raw_content_enabled": False,
                "request_budget_per_run": 5,
                "requests_per_minute": 10,
                "retention_policy": "process_local_cache_only",
                "secret": {
                    "secret_id": "aifa-staging-tavily-api-key",
                    "version": "3",
                },
                "source_rights_remain_separate": True,
                "terms_approved": True,
            },
            "provider_policy_version": "provider-policy-v6",
            "rights_currently_confirmed": True,
            "rights_reviewed_at": NOW.isoformat(),
            "run_deadline_seconds": 180,
            "secret_payloads_recorded": False,
        }
    )


def _live_preflight(qualification_kind: str) -> DeploymentProfilePreflightResult:
    """Build one exact live Stage 1 result for a Candidate or dirty transaction."""

    snapshot = "sha256:" + "e" * 64 if qualification_kind == "dirty" else None
    requirements = _live_requirements()
    return DeploymentProfilePreflightResult.model_validate(
        {
            "application_source_revision": REVISION,
            "effects": {
                "backend_secret_accessor_iam": "grant_three_selected_secrets",
                "foundation_secret_metadata": "create_or_reuse_three_provider_secrets",
                "provider_runtime_configuration": "complete_live",
                "runtime_secret_bindings": "attach_three_exact_numeric_versions",
            },
            "live_provider_configuration_digest": "sha256:" + "c" * 64,
            "live_requirements": requirements.model_dump(mode="json"),
            "model_mode": "openai_live",
            "predecessor_activation_digest": "sha256:" + "d" * 64,
            "predecessor_deployment_id": "20261203T200000Z-666666666666-r1",
            "predecessor_source_revision": "6" * 40,
            "project_id": "finance-app-staging",
            "project_number": "123456789012",
            "provider_mode": "live",
            "provider_policy_digest": "sha256:" + "b" * 64,
            "qualification_kind": qualification_kind,
            "resolution_source": "prompt",
            "resolved_at": NOW.isoformat(),
            "secret_version_checks": [
                {
                    "provider": "openai",
                    "secret_id": requirements.model.secret.secret_id,
                    "status": "enabled",
                    "version": "1",
                },
                {
                    "provider": "massive",
                    "secret_id": requirements.market.secret.secret_id,
                    "status": "enabled",
                    "version": "2",
                },
                {
                    "provider": "tavily",
                    "secret_id": requirements.news.secret.secret_id,
                    "status": "enabled",
                    "version": "3",
                },
            ],
            "source_snapshot_digest": snapshot,
        }
    )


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
        self.written: CandidateQualificationResult | ReleaseQualificationResult | None = None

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
        assert isinstance(self.written, CandidateQualificationResult)
        return self.written

    def write_release_qualification(
        self,
        directory: Path,
        result: ReleaseQualificationResult,
    ) -> Path:
        """Capture the exact Release result without bypassing its closed contract."""

        assert directory == self.directory
        self.written = result
        return directory / RELEASE_QUALIFICATION_RESULT_RELATIVE_PATH

    def load_release_qualification(self, directory: Path) -> ReleaseQualificationResult:
        """Return a captured Release result for idempotent replay."""

        assert directory == self.directory
        assert isinstance(self.written, ReleaseQualificationResult)
        return self.written


class _LiveStore(_Store):
    """Deterministic complete-live record seam for Candidate and dirty journeys."""

    def __init__(self, root: Path, directory: Path, *, qualification_kind: str) -> None:
        """Replace the credential-free defaults with one bound live transaction."""

        super().__init__(root, directory)
        self.preflight = _live_preflight(qualification_kind)
        self.profile = build_runtime_profile(
            qualification_kind=cast(Any, qualification_kind),
            runtime_overrides={},
            preflight_result=self.preflight,
            preflight_result_digest=document_digest(self.preflight),
        )
        snapshot = self.preflight.source_snapshot_digest
        self.intent = build_deployment_intent(
            qualification_kind=cast(Any, qualification_kind),
            repository_state=RepositoryState(
                revision=REVISION,
                branch="main"
                if qualification_kind == "release"
                else "feat/platform-adoption-qualification",
                clean=qualification_kind != "dirty",
                pushed=qualification_kind != "dirty",
                source_snapshot_digest=snapshot,
            ),
            project_id="finance-app-staging",
            project_number="123456789012",
            authenticated_gcloud_account="finance-operator@example.com",
            previous_attachment_revision=None,
            runtime_profile=self.profile,
            approved_at=NOW,
            preflight_result=self.preflight,
        )
        requirements = cast(LiveProviderRequirements, self.preflight.live_requirements)
        self.capability = LiveProviderCapabilityActivationRecord(
            deployment_id=self.intent.deployment_id,
            application_source_revision=REVISION,
            qualification_kind=cast(Any, qualification_kind),
            project_id=self.intent.project_id,
            project_number=self.intent.project_number,
            model=requirements.model.model,
            market_provider=requirements.market.provider,
            intent_digest=document_digest(self.intent),
            runtime_profile_digest=document_digest(self.profile),
            preflight_result_digest=document_digest(self.preflight),
            live_requirements_digest=document_digest(requirements),
            provider_policy_digest=self.preflight.provider_policy_digest,
            live_provider_configuration_digest=cast(
                str, self.preflight.live_provider_configuration_digest
            ),
            foundation_output_record_digest="sha256:" + "1" * 64,
            foundation_output_digest="sha256:" + "2" * 64,
            migration_readback_digest="sha256:" + "3" * 64,
            model_secret=SecretVersionBinding(
                id=requirements.model.secret.secret_id,
                version="1",
            ),
            market_secret=SecretVersionBinding(
                id=requirements.market.secret.secret_id,
                version="2",
            ),
            news_secret=SecretVersionBinding(
                id=requirements.news.secret.secret_id,
                version="3",
            ),
            rights_reconfirmed_at=NOW,
            activated_at=NOW,
        )

    def load_preflight_result(self, directory: Path) -> DeploymentProfilePreflightResult:
        """Return the exact live Stage 1 result."""

        assert directory == self.directory
        return self.preflight

    def load_live_provider_capability_activation(
        self,
        directory: Path,
    ) -> LiveProviderCapabilityActivationRecord:
        """Return the exact successful capability record."""

        assert directory == self.directory
        return self.capability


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
                        "spec": {
                            "template": {
                                "spec": {
                                    "containers": [
                                        {
                                            "name": "operator",
                                            "image": (
                                                "us-west1-docker.pkg.dev/finance-app-staging/"
                                                "finance-containers/finance-assistant-backend"
                                                "@sha256:" + "1" * 64
                                            ),
                                            "args": [
                                                "-m",
                                                "ai_finance_assistant.persistence.cli",
                                                "migrate",
                                            ],
                                        }
                                    ]
                                }
                            }
                        },
                        "status": {
                            "conditions": [{"type": "Completed", "status": "True"}],
                            "failedCount": 0,
                        },
                    }
                ),
                "",
            )
        raise AssertionError(f"unexpected gcloud command: {arguments[:4]}")


class _LiveGcloud(_Gcloud):
    """Return enabled state for all provider versions plus the inherited runtime checks."""

    def run(self, arguments: list[str]) -> CommandResult:
        """Distinguish provider containers from alternating Qdrant runtime/release reads."""

        if arguments[:3] == ["secrets", "versions", "describe"] and any(
            provider in arguments
            for provider in (
                "--secret=aifa-staging-openai-api-key",
                "--secret=aifa-staging-massive-api-key",
                "--secret=aifa-staging-tavily-api-key",
            )
        ):
            return CommandResult(0, "ENABLED\n", "")
        return super().run(arguments)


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
        provider_mode: str,
        model_mode: str,
        market_provider: str | None,
        result_path: Path,
    ) -> None:
        """Write a complete private result with no owner or application values."""

        profile_journeys = (
            {"credential_free_market_provenance": "passed"}
            if provider_mode == "credential_free"
            else {
                "live_market_provenance": "passed",
                "live_model_usage": "passed_measured",
                "live_news_attribution": "passed",
                "live_provider_readiness": "passed",
                "log_and_trace_redaction": "passed",
            }
        )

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
                    "goal_projection": "passed",
                    "history_archive_and_delete": "passed",
                    "inspector_run_event_reconciliation": "passed",
                    "managed_readiness_and_active_knowledge": "passed",
                    "owner_app_platform_identity": "passed",
                    "portfolio_import_snapshot_and_context": "passed",
                    "synthetic_state_cleanup": "passed",
                    **profile_journeys,
                },
                "provider_boundary": {
                    "live_provider_secrets_present": provider_mode == "live",
                    "market_provider": market_provider,
                    "model_mode": model_mode,
                    "model_provider": "openai" if provider_mode == "live" else None,
                    "news_provider": "tavily" if provider_mode == "live" else None,
                    "provider_mode": provider_mode,
                },
                "qualification_revision": revision,
                "route_intent": "/finance_assistant",
                "schema_version": "3",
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
    _private_json(
        directory / "records/application-activation.v1.json",
        {
            "activated_at": NOW.isoformat(),
            "application_source_revision": REVISION,
            "attachment_readback_digest": file_digest(
                directory / ATTACHMENT_READBACK_RELATIVE_PATH,
                "Finance attachment readback",
            ),
            "contract_version": 1,
            "deployment_id": directory.name,
            "document_kind": "finance-application-activation",
            "handoff_digest": "sha256:" + "4" * 64,
            "intent_digest": document_digest(_Store(root, directory).intent),
            "model_mode": "credential_free",
            "project_id": "finance-app-staging",
            "project_number": "123456789012",
            "provider_mode": "credential_free",
            "qualification_kind": "candidate",
            "registration_generation": 9,
            "registration_generation_digest": "sha256:" + "5" * 64,
            "registration_status": "validated",
            "runtime_profile_digest": document_digest(_Store(root, directory).profile),
            "secret_payloads_recorded": False,
            "status": "succeeded",
            "target_environment": "staging",
            "target_validation_status": "validated",
        },
    )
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


def _live_transaction(
    tmp_path: Path,
    *,
    qualification_kind: str = "candidate",
) -> tuple[_LiveStore, FinanceAttachmentReadback]:
    """Upgrade the deterministic transaction to a complete live transaction profile."""

    base_store, credential_free_readback = _transaction(tmp_path)
    store = _LiveStore(
        base_store.root,
        base_store.directory,
        qualification_kind=qualification_kind,
    )
    readback = credential_free_readback.model_copy(
        update={
            "application_source_revision": store.intent.application_source_revision,
            "live_provider_capability_activation_digest": document_digest(store.capability),
            "model_mode": "openai_live",
            "provider_mode": "live",
            "provider_secret_bindings": (
                AttachmentProviderSecretReadback(
                    role="model",
                    secret_id=store.capability.model_secret.id,
                    environment_variable="AIFA_OPENAI_API_KEY",
                    version="1",
                    backend_secret_accessor=True,
                ),
                AttachmentProviderSecretReadback(
                    role="market",
                    secret_id=store.capability.market_secret.id,
                    environment_variable="AIFA_MASSIVE_API_KEY",
                    version="2",
                    backend_secret_accessor=True,
                ),
                AttachmentProviderSecretReadback(
                    role="news",
                    secret_id=store.capability.news_secret.id,
                    environment_variable="AIFA_TAVILY_API_KEY",
                    version="3",
                    backend_secret_accessor=True,
                ),
            ),
        }
    )
    _private_json(
        store.directory / ATTACHMENT_READBACK_RELATIVE_PATH,
        readback.model_dump(mode="json"),
    )
    knowledge_operation_path = store.directory / KNOWLEDGE_OPERATION_RELATIVE_PATH
    knowledge_operation = json.loads(knowledge_operation_path.read_text(encoding="utf-8"))
    knowledge_operation["qualification_kind"] = qualification_kind
    knowledge_operation["deployment_stage"] = (
        "staging" if qualification_kind == "release" else "qualification"
    )
    _private_json(knowledge_operation_path, knowledge_operation)
    migration_path = store.directory / MIGRATION_READBACK_RELATIVE_PATH
    migration_readback = json.loads(migration_path.read_text(encoding="utf-8"))
    migration_readback["deployment_stage"] = (
        "staging" if qualification_kind == "release" else "qualification"
    )
    _private_json(migration_path, migration_readback)
    activation_path = store.directory / "records/application-activation.v1.json"
    if qualification_kind in {"candidate", "release"}:
        activation = ApplicationActivationRecord(
            deployment_id=store.intent.deployment_id,
            application_source_revision=store.intent.application_source_revision,
            qualification_kind=cast(Any, qualification_kind),
            project_id=store.intent.project_id,
            project_number=store.intent.project_number,
            provider_mode="live",
            model_mode="openai_live",
            intent_digest=document_digest(store.intent),
            runtime_profile_digest=document_digest(store.profile),
            attachment_readback_digest=file_digest(
                store.directory / ATTACHMENT_READBACK_RELATIVE_PATH,
                "Finance attachment readback",
            ),
            handoff_digest="sha256:" + "4" * 64,
            registration_generation=9,
            registration_generation_digest="sha256:" + "5" * 64,
            activated_at=NOW,
        )
        _private_json(activation_path, activation.model_dump(mode="json"))
    else:
        activation_path.unlink()
    return store, readback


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


def _stub_qualification_dependencies(
    monkeypatch: pytest.MonkeyPatch,
    readback: FinanceAttachmentReadback,
    *,
    clean: bool = True,
    branch: str = "feat/platform-adoption-qualification",
) -> None:
    """Replace every external read with stable deterministic transaction-bound state."""

    resolution = SimpleNamespace(resolved_at=NOW)
    monkeypatch.setattr(
        qualification,
        "verify_repository_source",
        lambda *_args, **_kwargs: RepositoryState(
            revision=REVISION,
            branch=branch,
            clean=clean,
            pushed=clean,
            source_snapshot_digest=None if clean else "sha256:" + "e" * 64,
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
        provider_mode="credential_free",
        model_mode="credential_free",
        market_provider=None,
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


def test_live_candidate_qualification_binds_all_provider_outcomes_and_activation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A complete live Candidate writes one profile-specific least-data baseline."""

    store, readback = _live_transaction(tmp_path)
    _stub_qualification_dependencies(monkeypatch, readback)

    execution = qualification.qualify_candidate(
        store=cast(OperatorRecordStore, store),
        deployment_id=store.intent.deployment_id,
        apps_platform_repository=(tmp_path / "apps-platform").resolve(),
        approved=True,
        diagnostics=OperatorDiagnostics("candidate-qualification"),
        cloud_run_provider=cast(Any, object()),
        gcloud=cast(Any, _LiveGcloud()),
        http_probe=_Probe(),
        browser=_Browser(),
        repository_root=REPO_ROOT,
        clock=lambda: NOW,
    )

    assert execution.persistence == "created"
    assert execution.result.provider_mode == "live"
    assert execution.result.model_mode == "openai_live"
    assert execution.result.status == "qualified"
    assert store.written == execution.result
    assert execution.result.application_activation_digest is not None
    assert execution.result.live_provider_capability_activation_digest == document_digest(
        store.capability
    )
    assert execution.result.limitations[-1] == (
        "App Platform whole-generation rollback and restoration are deferred to M13.1"
    )
    assert [outcome.name for outcome in execution.result.outcomes][5:12] == [
        "live_provider_capability",
        "live_provider_rights_and_budgets",
        "live_provider_readiness",
        "live_model_usage",
        "live_market_provenance",
        "live_news_attribution",
        "log_and_trace_redaction",
    ]
    rendered = execution.result.model_dump_json()
    assert "owner-selected API project" not in rendered
    assert "aifa-staging-openai-api-key" not in rendered
    legacy_document = execution.result.model_dump(mode="json")
    legacy_document["limitations"][-1] = (
        "whole-generation rollback and restoration are deferred to the M12-W6 entry gate"
    )
    legacy = CandidateQualificationResult.model_validate(legacy_document)
    assert legacy.status == "qualified"
    previous_document = execution.result.model_dump(mode="json")
    previous_document["limitations"][-1] = (
        "App Platform whole-generation rollback and restoration are deferred to M14"
    )
    previous = CandidateQualificationResult.model_validate(previous_document)
    assert previous.status == "qualified"


def test_live_release_qualification_writes_distinct_result_without_platform_mutation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Qualify exact-main live evidence without reading or inheriting the Candidate result."""

    store, readback = _live_transaction(tmp_path, qualification_kind="release")
    _stub_qualification_dependencies(monkeypatch, readback, branch="main")

    execution = qualification.qualify_release(
        store=cast(OperatorRecordStore, store),
        deployment_id=store.intent.deployment_id,
        apps_platform_repository=(tmp_path / "apps-platform").resolve(),
        approved=True,
        diagnostics=OperatorDiagnostics("release-qualification"),
        cloud_run_provider=cast(Any, object()),
        gcloud=cast(Any, _LiveGcloud()),
        http_probe=_Probe(),
        browser=_Browser(),
        repository_root=REPO_ROOT,
        clock=lambda: NOW,
    )

    assert execution.persistence == "created"
    assert execution.result.qualification_kind == "release"
    assert execution.result.document_kind == "finance-app-platform-release-qualification"
    assert execution.result.provider_mode == "live"
    assert execution.result.model_mode == "openai_live"
    assert store.written == execution.result
    assert execution.result.application_activation_digest is not None
    assert execution.result.live_provider_capability_activation_digest == document_digest(
        store.capability
    )
    assert execution.result.limitations[-2:] == (
        "App Platform whole-generation rollback and restoration are deferred to M13.1",
        "staging Release qualification does not qualify production activation",
    )
    previous_document = execution.result.model_dump(mode="json")
    previous_document["limitations"][-2] = (
        "App Platform whole-generation rollback and restoration are deferred to M14"
    )
    previous = ReleaseQualificationResult.model_validate(previous_document)
    assert previous.status == "qualified"
    assert not (store.directory / QUALIFICATION_RESULT_RELATIVE_PATH).exists()
    rendered = execution.result.model_dump_json()
    assert "owner-selected API project" not in rendered
    assert "aifa-staging-openai-api-key" not in rendered


def test_release_qualification_refuses_candidate_transactions(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep Release authority out of a successful live Candidate transaction."""

    candidate_store, candidate_readback = _live_transaction(tmp_path)
    _stub_qualification_dependencies(monkeypatch, candidate_readback)
    with pytest.raises(
        qualification.CandidateQualificationError,
        match="release qualification does not accept a candidate transaction",
    ):
        qualification.qualify_release(
            store=cast(OperatorRecordStore, candidate_store),
            deployment_id=candidate_store.intent.deployment_id,
            apps_platform_repository=(tmp_path / "apps-platform").resolve(),
            approved=True,
            diagnostics=OperatorDiagnostics("release-qualification"),
            repository_root=REPO_ROOT,
            clock=lambda: NOW,
        )


def test_registration_verification_records_the_live_release_profile(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The shared activation schema records live registration without implying qualification."""

    store, _readback = _live_transaction(tmp_path)
    (store.directory / APPLICATION_ACTIVATION_RELATIVE_PATH).unlink()
    monkeypatch.setattr(
        "finance_assistant_infrastructure.application_activation.verify_platform_registration",
        lambda **_kwargs: _registration(),
    )

    result = record_application_activation(
        store=cast(OperatorRecordStore, store),
        deployment_id=store.intent.deployment_id,
        apps_platform_repository=(tmp_path / "apps-platform").resolve(),
        diagnostics=OperatorDiagnostics("application-activation"),
        clock=lambda: NOW,
    )

    assert result.status == "created"
    assert result.record.provider_mode == "live"
    assert result.record.model_mode == "openai_live"
    assert result.record.registration_status == "validated"
    assert result.record.target_validation_status == "validated"
    assert not (store.directory / QUALIFICATION_RESULT_RELATIVE_PATH).exists()


def test_dirty_live_qualification_runs_same_journey_without_recording_baseline(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Dirty success is explicitly diagnostic and never crosses the persistence seam."""

    store, readback = _live_transaction(tmp_path, qualification_kind="dirty")
    _stub_qualification_dependencies(monkeypatch, readback, clean=False)

    execution = qualification.qualify_candidate(
        store=cast(OperatorRecordStore, store),
        deployment_id=store.intent.deployment_id,
        apps_platform_repository=(tmp_path / "apps-platform").resolve(),
        approved=True,
        diagnostics=OperatorDiagnostics("candidate-qualification"),
        cloud_run_provider=cast(Any, object()),
        gcloud=cast(Any, _LiveGcloud()),
        http_probe=_Probe(),
        browser=_Browser(),
        repository_root=REPO_ROOT,
        clock=lambda: NOW,
    )

    assert execution.persistence == "not_persisted"
    assert execution.result.status == "diagnostic_passed"
    assert execution.result.provider_mode == "live"
    assert store.written is None
    assert not (store.directory / QUALIFICATION_RESULT_RELATIVE_PATH).exists()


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

    release_target = makefile.split("app-platform-release-qualify:", maxsplit=1)[1].split(
        "\n\n", maxsplit=1
    )[0]
    assert 'test -n "$(DEPLOYMENT_ID)"' in release_target
    assert 'test -n "$(APPS_PLATFORM_REPOSITORY)"' in release_target
    assert "finance_assistant_infrastructure.release_qualification" in release_target
    for excluded in (
        "platform-qualify",
        "platform-register",
        "app-platform-candidate",
        "app-platform-registration-verify",
        "app-platform-layer-apply",
        "bootstrap-owner",
    ):
        assert excluded not in release_target

    journey = (REPO_ROOT / "frontend/e2e/deployment/private-demo.spec.ts").read_text(
        encoding="utf-8"
    )
    assert "AIFA_APP_PLATFORM_CANDIDATE_QUALIFICATION" in journey
    assert 'schema_version: "3"' in journey
    assert 'identity_mode: "app_platform"' in journey
    assert "identity_values_recorded: false" in journey
    assert "browser_state_recorded: false" in journey
    assert "response.text()" not in journey
    assert 'import { formatPrincipalLabel } from "../../src/app/identityPresentation";' in journey
    assert 'import type { PrincipalView } from "../../src/types/contracts";' in journey
    assert "formatPrincipalLabel(identity)" in journey
    assert "AIFA_DEPLOYMENT_MARKET_START_DATE" in journey
    assert "AIFA_DEPLOYMENT_MARKET_END_DATE" in journey
    assert "AIFA_DEPLOYMENT_PROVIDER_MODE" in journey
    assert "AIFA_DEPLOYMENT_MODEL_MODE" in journey
    assert "AIFA_DEPLOYMENT_MARKET_PROVIDER" in journey
    assert 'live_model_usage: "passed_measured"' in journey
    assert 'live_market_provenance: "passed"' in journey
    assert 'live_news_attribution: "passed"' in journey
    assert "containsSensitiveTelemetryKey(eventHistory.events)" in journey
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
