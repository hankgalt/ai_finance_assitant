"""Resolve generated foundation, knowledge, image, and migration values for attachments."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, cast

from finance_assistant_infrastructure.attachments import FinanceMigrationReadback
from finance_assistant_infrastructure.deployment_profile import LiveProviderRequirements
from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.gcp_project import (
    GcloudCommandRunner,
    ProjectOperationError,
    secret_manager_resource_names,
)
from finance_assistant_infrastructure.integration_input import (
    consume_infrastructure_integration_input,
    document_digest,
)
from finance_assistant_infrastructure.operator_diagnostics import (
    OperatorDiagnostics,
    OperatorDiagnosticsError,
    debug_enabled,
)
from finance_assistant_infrastructure.operator_records import (
    DEFAULT_OPERATOR_RECORDS_ROOT,
    IMAGE_PUBLICATION_RELATIVE_PATH,
    INTEGRATION_INPUT_RELATIVE_PATH,
    KNOWLEDGE_CONTRACT_RELATIVE_PATH,
    KNOWLEDGE_EVIDENCE_RELATIVE_PATH,
    KNOWLEDGE_OPERATION_RELATIVE_PATH,
    MIGRATION_READBACK_RELATIVE_PATH,
    RESOLUTION_RELATIVE_PATH,
    AttachmentResolution,
    DeploymentIntent,
    ImagePublicationRecord,
    KnowledgeReleaseOperationRecord,
    LiveProviderCapabilityActivationRecord,
    LiveProviderRuntimeProjection,
    OperatorRecordError,
    OperatorRecordStore,
    PlatformIntegrationRecord,
    ProviderSecretMetadata,
    QualifiedKnowledgeReleaseSource,
    RuntimeSecretBinding,
    read_attachment_resolution,
    read_private_json,
)

RUNTIME_SECRET_ID = "finance-staging-qdrant-runtime-api-key"
RELEASE_SECRET_ID = "finance-staging-qdrant-release-api-key"


class ResolutionError(ValueError):
    """Raised when generated records cannot form one closed attachment resolution."""


def _foundation_value(directory: Path) -> Mapping[str, Any]:
    document = read_private_json(
        directory / "terraform/foundation/output.json",
        "foundation Terraform output",
    )
    entry = document.get("foundation")
    if not isinstance(entry, Mapping) or entry.get("sensitive") is not False:
        raise ResolutionError("foundation Terraform output is invalid")
    value = entry.get("value")
    if not isinstance(value, Mapping):
        raise ResolutionError("foundation Terraform output is invalid")
    return cast(Mapping[str, Any], value)


def _provider_secret_metadata(
    foundation: Mapping[str, Any],
    *,
    project_id: str,
    project_number: str,
    region: str,
) -> ProviderSecretMetadata:
    """Validate and return the three foundation-owned provider secret container IDs.

    The non-sensitive foundation output, selected Finance project ID/number, and deployment region
    are the only inputs. The function accepts exactly the model/market/news metadata set, allows
    either intent-bound GCP project selector in otherwise exact resource names, requires the
    selected replication region, and returns IDs only. It performs no file, provider, payload,
    Terraform, or mutation operation and raises ``ResolutionError`` before any attachment record
    can be built when output is partial, extra, version-bearing, foreign-project, or inconsistent.
    """

    raw = foundation.get("live_provider_secrets")
    if not isinstance(raw, Mapping) or set(raw) != {"model", "market", "news"}:
        raise ResolutionError("foundation provider secret metadata is incomplete")
    identifiers: dict[str, str] = {}
    for role in ("model", "market", "news"):
        metadata = raw.get(role)
        if not isinstance(metadata, Mapping) or set(metadata) != {
            "replication_region",
            "resource_name",
            "secret_id",
        }:
            raise ResolutionError("foundation provider secret metadata is invalid")
        secret_id = metadata.get("secret_id")
        expected_names = (
            secret_manager_resource_names(
                project_id=project_id,
                project_number=project_number,
                secret_id=secret_id,
            )
            if isinstance(secret_id, str)
            else frozenset()
        )
        if (
            not isinstance(secret_id, str)
            or metadata.get("resource_name") not in expected_names
            or metadata.get("replication_region") != region
        ):
            raise ResolutionError("foundation provider secret metadata disagrees")
        identifiers[role] = secret_id
    try:
        return ProviderSecretMetadata.model_validate(identifiers)
    except ValueError as error:
        raise ResolutionError("foundation provider secret metadata is invalid") from error


def _live_runtime_projection(
    *,
    requirements: LiveProviderRequirements,
    activation: LiveProviderCapabilityActivationRecord,
) -> LiveProviderRuntimeProjection:
    """Project validated live requirements and activation selectors into backend runtime input.

    ``requirements`` is the closed transaction-copied live requirement document and ``activation``
    is the store-revalidated immutable capability record. The returned projection contains only
    selected runtime settings and exact numeric Secret Manager selectors; account references,
    cost attestations, payloads, and provider responses are intentionally excluded. The pure
    transformation performs no external access or mutation and refuses any selector disagreement.
    """

    bindings = {
        "model": activation.model_secret.id == requirements.model.secret.secret_id,
        "market": activation.market_secret.id == requirements.market.secret.secret_id,
        "news": activation.news_secret.id == requirements.news.secret.secret_id,
        "model selection": activation.model == requirements.model.model,
        "market selection": activation.market_provider == requirements.market.provider,
    }
    failures = sorted(name for name, valid in bindings.items() if not valid)
    if failures:
        raise ResolutionError(
            "live-provider capability disagrees with runtime requirements: " + ", ".join(failures)
        )
    market_environment = {
        "alpha_vantage": "AIFA_ALPHA_VANTAGE_API_KEY",
        "massive": "AIFA_MASSIVE_API_KEY",
    }[requirements.market.provider]
    try:
        return LiveProviderRuntimeProjection(
            model=requirements.model.model,
            market_provider=requirements.market.provider,
            model_request_budget=requirements.model.request_budget_per_run,
            market_request_budget=requirements.market.request_budget_per_operation,
            market_requests_per_minute=requirements.market.requests_per_minute,
            news_request_budget=requirements.news.request_budget_per_run,
            news_requests_per_minute=requirements.news.requests_per_minute,
            run_deadline_seconds=requirements.run_deadline_seconds,
            market_entitlement=requirements.market.entitlement,
            news_entitlement=requirements.news.entitlement,
            model_secret=RuntimeSecretBinding(
                environment_variable="AIFA_OPENAI_API_KEY",
                id=activation.model_secret.id,
                version=activation.model_secret.version,
            ),
            market_secret=RuntimeSecretBinding(
                environment_variable=market_environment,
                id=activation.market_secret.id,
                version=activation.market_secret.version,
            ),
            news_secret=RuntimeSecretBinding(
                environment_variable="AIFA_TAVILY_API_KEY",
                id=activation.news_secret.id,
                version=activation.news_secret.version,
            ),
            automatic_fallback_allowed=requirements.automatic_fallback_allowed,
            feature_entitlement_status=requirements.feature_entitlement_status,
        )
    except ValueError as error:
        raise ResolutionError("live-provider runtime projection is invalid") from error


def _knowledge_binding(
    directory: Path,
    intent: DeploymentIntent,
) -> tuple[dict[str, Any], str, str]:
    contract_path = directory / KNOWLEDGE_CONTRACT_RELATIVE_PATH
    contract = read_private_json(contract_path, "knowledge-release contract")
    evidence = read_private_json(
        directory / KNOWLEDGE_EVIDENCE_RELATIVE_PATH,
        "knowledge-release evidence",
    )
    operation = KnowledgeReleaseOperationRecord.model_validate(
        read_private_json(
            directory / KNOWLEDGE_OPERATION_RELATIVE_PATH,
            "knowledge-release operation record",
        )
    )
    credentials = contract.get("credentials")
    target = contract.get("target")
    if not isinstance(credentials, Mapping) or not isinstance(target, Mapping):
        raise ResolutionError("knowledge-release contract is invalid")
    runtime = credentials.get("runtime")
    release = credentials.get("release")
    if (
        not isinstance(runtime, Mapping)
        or not isinstance(release, Mapping)
        or runtime.get("secret_id") != RUNTIME_SECRET_ID
        or release.get("secret_id") != RELEASE_SECRET_ID
    ):
        raise ResolutionError("knowledge-release credential contract is invalid")
    endpoint = target.get("endpoint")
    contract_digest = hashlib.sha256(contract_path.read_bytes()).hexdigest()
    evidence_target = evidence.get("target")
    release_key = evidence.get("release_key")
    runtime_permission = evidence.get("runtime_permission")
    provider_boundary = evidence.get("provider_boundary")
    approved_boundary = evidence.get("approved_provider_boundary")
    knowledge_artifact_digest = contract.get("knowledge_artifact_digest")
    evidence_release_mode = evidence.get("release_mode")
    evidence_source_release = evidence.get("source_release")
    reuse_validation = evidence.get("reuse_validation")
    legacy_release = operation.release_mode is None
    reused_release = operation.release_mode == "reused"
    parsed_evidence_source = None
    if isinstance(evidence_source_release, Mapping):
        try:
            parsed_evidence_source = QualifiedKnowledgeReleaseSource.model_validate(
                evidence_source_release
            )
        except ValueError:
            parsed_evidence_source = None
    reuse_source_matches = not reused_release or (
        operation.source_release is not None
        and parsed_evidence_source == operation.source_release
        and isinstance(reuse_validation, Mapping)
        and reuse_validation.get("passed") is True
    )
    checks = {
        "operation deployment": operation.deployment_id == intent.deployment_id,
        "operation qualification": operation.qualification_kind == intent.qualification_kind
        and operation.deployment_stage == intent.deployment_stage,
        "operation source": operation.application_source_revision
        == intent.application_source_revision,
        "operation project": operation.project_id == intent.project_id,
        "operation contract": operation.knowledge_contract_sha256 == f"sha256:{contract_digest}",
        "artifact digest": (
            legacy_release
            and operation.knowledge_artifact_digest is None
            and knowledge_artifact_digest is None
            and evidence.get("knowledge_artifact_digest") is None
        )
        or (
            isinstance(knowledge_artifact_digest, str)
            and operation.knowledge_artifact_digest == knowledge_artifact_digest
            and evidence.get("knowledge_artifact_digest") == knowledge_artifact_digest
        ),
        "release mode": legacy_release or evidence_release_mode == operation.release_mode,
        "reuse source": reuse_source_matches,
        "operation runtime secret": operation.runtime_secret.id == RUNTIME_SECRET_ID,
        "operation release secret": operation.release_secret.id == RELEASE_SECRET_ID,
        "status": evidence.get("status") == "qualified",
        "source revision": evidence.get("revision") == intent.application_source_revision,
        "contract digest": evidence.get("contract_sha256") == contract_digest,
        "target": isinstance(endpoint, str)
        and endpoint.startswith("https://")
        and isinstance(evidence_target, Mapping)
        and str(evidence_target.get("endpoint")).rstrip("/") == endpoint.rstrip("/"),
        "runtime permission": isinstance(runtime_permission, Mapping)
        and runtime_permission.get("passed") is True,
        "release cleanup": isinstance(release_key, Mapping)
        and release_key.get("qdrant_revoked") is True
        and release_key.get("secret_version_destroyed") is True,
        "provider contract": isinstance(provider_boundary, Mapping)
        and provider_boundary.get("provider_mode") == "credential_free"
        and provider_boundary.get("model_mode") == "credential_free",
        "approved boundary": isinstance(approved_boundary, Mapping)
        and approved_boundary.get("passed") is True,
        "secret payloads": evidence.get("secret_payloads_recorded") is False,
    }
    failures = sorted(name for name, valid in checks.items() if not valid)
    if failures:
        raise ResolutionError(f"knowledge-release evidence disagrees: {', '.join(failures)}")
    return evidence, cast(str, endpoint).rstrip("/"), operation.runtime_secret.version


def build_resolution(
    *,
    store: OperatorRecordStore,
    directory: Path,
    resolved_at: datetime | None = None,
) -> AttachmentResolution:
    """Build one attachment resolution from exact immutable local records."""

    intent = store.load_intent(directory)
    profile = store.load_runtime_profile(directory)
    provider_mode = intent.provider_mode or profile.provider_mode
    model_mode = intent.model_mode or profile.model_mode
    activation = None
    requirements = None
    if provider_mode == "live":
        try:
            activation = store.load_live_provider_capability_activation(directory)
            requirements = store.load_preflight_result(directory).live_requirements
        except OperatorRecordError as error:
            raise ResolutionError(
                "live-provider capability activation is required before attachment resolution"
            ) from error
        if requirements is None:
            raise ResolutionError("live-provider requirements are unavailable")
    integration = read_private_json(
        directory / INTEGRATION_INPUT_RELATIVE_PATH,
        "Finance infrastructure integration input",
    )
    platform_record = PlatformIntegrationRecord.model_validate(
        read_private_json(
            directory / "records/platform-integration.v1.json",
            "Platform integration record",
        )
    )
    try:
        platform_input = consume_infrastructure_integration_input(
            integration,
            expected_digest=platform_record.infrastructure_input_digest,
        )
    except ValueError as error:
        raise ResolutionError("Platform integration input is invalid") from error
    if (
        platform_record.deployment_id != intent.deployment_id
        or platform_record.project_id != intent.project_id
        or platform_record.project_number != intent.project_number
        or platform_input.integration_bundle_digest != platform_record.integration_bundle_digest
        or platform_input.platform_source_revision != platform_record.platform_source_revision
        or platform_input.generation != platform_record.generation
    ):
        raise ResolutionError("Platform integration does not match the deployment intent")
    knowledge, qdrant_url, qdrant_secret_version = _knowledge_binding(directory, intent)
    migration_document = read_private_json(
        directory / MIGRATION_READBACK_RELATIVE_PATH, "Finance migration readback"
    )
    migration = FinanceMigrationReadback.model_validate(migration_document)
    images = ImagePublicationRecord.model_validate(
        read_private_json(directory / IMAGE_PUBLICATION_RELATIVE_PATH, "image publication")
    )
    foundation = _foundation_value(directory)
    service_accounts = foundation.get("service_account_emails")
    managed_state = foundation.get("managed_state")
    if not isinstance(service_accounts, Mapping) or not isinstance(managed_state, Mapping):
        raise ResolutionError("foundation output interfaces are invalid")
    backend_email = service_accounts.get("runtime")
    frontend_email = service_accounts.get("frontend")
    instance = managed_state.get("instance_connection_name")
    database = managed_state.get("database_name")
    if not all(
        isinstance(value, str) and value
        for value in (backend_email, frontend_email, instance, database)
    ):
        raise ResolutionError("foundation output values are invalid")
    if any(
        (
            migration.project_id != intent.project_id,
            migration.project_number != intent.project_number,
            migration.region != images.region,
            migration.region != platform_input.network.region,
            migration.deployment_stage != intent.deployment_stage,
            migration.application_source_revision != intent.application_source_revision,
            migration.backend_image != images.backend_image,
            migration.job_name != "aifa-staging-migrate",
        )
    ):
        raise ResolutionError("migration readback does not match the deployment intent")
    provider_secret_metadata = _provider_secret_metadata(
        foundation,
        project_id=intent.project_id,
        project_number=intent.project_number,
        region=migration.region,
    )
    live_runtime = None
    activation_digest = None
    if activation is not None and requirements is not None:
        live_runtime = _live_runtime_projection(
            requirements=requirements,
            activation=activation,
        )
        activation_digest = document_digest(activation)
    return AttachmentResolution(
        deployment_id=intent.deployment_id,
        intent_digest=document_digest(intent),
        runtime_profile_digest=document_digest(profile),
        integration_input_digest=platform_record.infrastructure_input_digest,
        knowledge_release_evidence_digest=document_digest(knowledge),
        migration_readback_digest=document_digest(migration_document),
        backend_image=images.backend_image,
        frontend_image=images.frontend_image,
        cloud_sql_proxy_image=images.cloud_sql_proxy_image,
        backend_service_account_email=cast(str, backend_email),
        frontend_service_account_email=cast(str, frontend_email),
        instance_connection_name=cast(str, instance),
        database_name=cast(str, database),
        qdrant_url=qdrant_url,
        qdrant_secret_id=RUNTIME_SECRET_ID,
        qdrant_secret_version=qdrant_secret_version,
        provider_mode=provider_mode,
        model_mode=model_mode,
        provider_secret_metadata=provider_secret_metadata,
        live_provider_capability_activation_digest=activation_digest,
        live_provider_runtime=live_runtime,
        resolved_at=resolved_at or datetime.now(UTC),
    )


def _success_document(
    resolution: AttachmentResolution,
    status: Literal["created", "unchanged"] = "created",
) -> dict[str, object]:
    """Return the least-data terminal result without reflecting Secret Manager selectors.

    ``resolution`` is the already persisted immutable record. The returned mapping identifies the
    deployment and successful operation only; it deliberately omits the secret resource ID and
    numeric version, both of which remain available in the owner-only transaction record. The pure
    transformation performs no provider access, persistence, logging, or state transition.
    """

    return {
        "deployment_id": resolution.deployment_id,
        "operation": "attachment-resolution",
        "status": status,
    }


def _runtime_secret_versions(
    resolution: AttachmentResolution,
) -> tuple[tuple[str, str], ...]:
    """Return every exact Secret Manager selector that must remain enabled before persistence.

    The immutable local resolution is the only input. Credential-free mode returns only the Qdrant
    runtime selector; live mode adds the model, selected-market, and news bindings in canonical
    order. The pure helper returns IDs and positive numeric versions only, never payloads, and
    performs no provider access or mutation.
    """

    selectors: list[tuple[str, str]] = [
        (resolution.qdrant_secret_id, resolution.qdrant_secret_version)
    ]
    runtime = resolution.live_provider_runtime
    if runtime is not None:
        selectors.extend(
            (binding.id, binding.version)
            for binding in (runtime.model_secret, runtime.market_secret, runtime.news_secret)
        )
    return tuple(selectors)


def main(arguments: Sequence[str] | None = None) -> int:
    """Validate and persist one exact attachment resolution with bounded terminal output.

    ``arguments`` selects an immutable deployment and optional private records root. The command
    derives the positive runtime-key version from the transaction-bound knowledge operation record,
    asks gcloud only whether that exact Secret Manager version is enabled, derives the closed
    resolution, and writes it once. Invalid input, missing or disabled provider state,
    inconsistent records, or persistence failure prints a generic refusal and returns two; an
    unexpected boundary error is recorded once and returns one; success prints only deployment and
    operation status and returns zero. Normal mode never reflects raw provider output, while
    explicit development debug may print the original failed gcloud channel. It never reads or
    prints a secret payload, applies Terraform, or changes cloud or App Platform state.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deployment-id", required=True)
    parser.add_argument("--records-root", type=Path, default=DEFAULT_OPERATOR_RECORDS_ROOT)
    parser.add_argument(
        "--debug",
        action="store_true",
        help="emit unsanitized development diagnostics, including failed provider output",
    )
    selected = parser.parse_args(arguments)
    try:
        debug = debug_enabled(selected.debug, os.environ)
    except OperatorDiagnosticsError as error:
        print(f"Finance attachment resolution refused: {error}", file=sys.stderr)
        return 2
    entry_diagnostics = OperatorDiagnostics("attachment-resolution", debug=debug)
    try:
        store = OperatorRecordStore(selected.records_root)
        directory = store.find_deployment(selected.deployment_id)
        intent = store.load_intent(directory)
        resolution_path = directory / RESOLUTION_RELATIVE_PATH
        existing_resolution = (
            read_attachment_resolution(directory)
            if resolution_path.exists() or resolution_path.is_symlink()
            else None
        )
        resolution = build_resolution(
            store=store,
            directory=directory,
            resolved_at=(
                existing_resolution.resolved_at if existing_resolution is not None else None
            ),
        )
        if existing_resolution is not None and resolution != existing_resolution:
            raise ResolutionError(
                "existing attachment resolution disagrees with current transaction records"
            )
        runner = GcloudCommandRunner(diagnostics=OperatorDiagnostics("gcloud-cli", debug=debug))
        for secret_id, version in _runtime_secret_versions(resolution):
            result = runner.run(
                [
                    "secrets",
                    "versions",
                    "describe",
                    version,
                    f"--secret={secret_id}",
                    f"--project={intent.project_id}",
                    "--format=value(state)",
                ]
            )
            if result.returncode != 0 or result.stdout.strip() != "ENABLED":
                raise ResolutionError("required runtime secret version is not enabled")
        status: Literal["created", "unchanged"] = "unchanged"
        if existing_resolution is None:
            store.write_attachment_resolution(directory, resolution)
            status = "created"
    except (
        OperatorDiagnosticsError,
        OperatorRecordError,
        ProjectOperationError,
        ResolutionError,
        ValueError,
    ) as error:
        print(f"Finance attachment resolution refused: {error}", file=sys.stderr)
        return 2
    except UnexpectedInfrastructureError as error:
        print(f"Finance attachment resolution failed: {error}", file=sys.stderr)
        return 1
    except Exception as error:
        unexpected = entry_diagnostics.unexpected("entry-point", error)
        print(f"Finance attachment resolution failed: {unexpected}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            _success_document(resolution, status),
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
