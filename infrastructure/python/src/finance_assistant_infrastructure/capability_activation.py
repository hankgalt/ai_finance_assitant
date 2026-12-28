"""Activate and record the durable owner-only staging live-provider capability.

This post-migration, pre-attachment operator boundary verifies the exact live transaction,
repository policy and configuration, foundation credential-container readback, successful
migration, and positive enabled Secret Manager versions. A first install may pause while the owner
approves opening the exact provider-specific Google Secret Manager page and enters a payload there;
this process never accepts, reads, logs, or stores that payload. It writes one immutable private
non-payload capability record and creates no runtime binding, runtime IAM grant, attachment,
registration, or qualification result.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import webbrowser
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol, cast
from urllib.parse import quote, urlencode

from pydantic import ValidationError

from finance_assistant_infrastructure.attachments import FinanceMigrationReadback
from finance_assistant_infrastructure.deployment_profile import (
    LiveProviderConfiguration,
    LiveProviderRequirements,
    SecretVersionSelection,
)
from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.gcp_project import (
    CommandResult,
    GcloudCommandRunner,
    ProjectOperationError,
    secret_manager_resource_names,
)
from finance_assistant_infrastructure.integration_input import document_digest
from finance_assistant_infrastructure.operator_diagnostics import (
    OperatorDiagnostics,
    OperatorDiagnosticsError,
    debug_enabled,
    read_approval,
)
from finance_assistant_infrastructure.operator_records import (
    DEFAULT_OPERATOR_RECORDS_ROOT,
    LIVE_PROVIDER_CAPABILITY_ACTIVATION_RELATIVE_PATH,
    MIGRATION_READBACK_RELATIVE_PATH,
    REPO_ROOT,
    DeploymentIntent,
    LiveProviderCapabilityActivationRecord,
    OperatorRecordError,
    OperatorRecordStore,
    RuntimeProfile,
    SecretVersionBinding,
    TerraformOutputRecord,
    file_digest,
    read_private_json,
)
from finance_assistant_infrastructure.terraform_operator import (
    TerraformOperatorError,
    validate_output_document,
)

DEFAULT_PROVIDER_POLICY_FILE = REPO_ROOT / "docs/policies/provider_activation.md"
DEFAULT_LIVE_PROVIDER_CONFIGURATION_FILE = (
    REPO_ROOT / "contracts/deployment/live-provider-configuration.v1.json"
)

ProviderName = Literal["openai", "alpha_vantage", "massive", "tavily"]
ActivationOutcome = Literal["created", "unchanged", "skipped"]


class CapabilityActivationError(RuntimeError):
    """Raised when durable live capability cannot be proven without reading payloads."""


class MetadataRunner(Protocol):
    """Execute bounded read-only Secret Manager metadata commands."""

    def run(self, arguments: Sequence[str]) -> CommandResult:
        """Return one captured metadata-only gcloud result without shell expansion."""


@dataclass(frozen=True, slots=True)
class CapabilityActivationContext:
    """Validated immutable inputs required to create one capability activation record."""

    directory: Path
    intent: DeploymentIntent
    profile: RuntimeProfile
    requirements: LiveProviderRequirements
    preflight_digest: str
    foundation_output_record: TerraformOutputRecord
    foundation_output_digest: str
    migration_digest: str


@dataclass(frozen=True, slots=True)
class CapabilityActivationResult:
    """Bounded result returned by one activation or credential-free no-op."""

    deployment_id: str
    outcome: ActivationOutcome
    record: LiveProviderCapabilityActivationRecord | None = None


def _secret_manager_console_url(*, secret_id: str, project_id: str) -> str:
    """Return the exact browser URL for one intent-bound Secret Manager versions page.

    The validated stable secret ID and GCP project ID are encoded into a local operator-console
    URL. The function has no external interaction or mutation and never emits either protected
    selector. Validation remains owned by the immutable deployment inputs and foundation readback.
    """

    encoded_secret_id = quote(secret_id, safe="")
    query = urlencode({"project": project_id})
    return (
        "https://console.cloud.google.com/security/secret-manager/secret/"
        f"{encoded_secret_id}/versions?{query}"
    )


def _open_browser(url: str, diagnostics: OperatorDiagnostics) -> bool:
    """Open one approved operator-console URL through the local default browser.

    The already constructed URL and bounded diagnostics are inputs. The function performs only the
    local browser-launch side effect and returns the browser adapter's success flag. An unforeseen
    browser dependency exception is recorded once and raised as the canonical unexpected error;
    the URL is never reflected in diagnostics.
    """

    try:
        return webbrowser.open(url)
    except Exception as error:
        raise diagnostics.unexpected("open-secret-manager-console", error) from error


def _public_file_digest(
    path: Path,
    description: str,
    diagnostics: OperatorDiagnostics,
) -> str:
    """Digest one fixed repository file without reflecting its path or content.

    The absolute repository path, safe description, and diagnostics are inputs. The SHA-256 digest
    of exact bytes is returned without provider access or mutation. Missing, symbolic, unreadable,
    or oversized input raises ``CapabilityActivationError``; an unforeseen filesystem exception is
    recorded once and raised as the canonical unexpected error.
    """

    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024 * 1024:
            raise CapabilityActivationError(f"{description} is unavailable")
        contents = path.read_bytes()
    except CapabilityActivationError:
        raise
    except (FileNotFoundError, PermissionError, OSError) as error:
        raise CapabilityActivationError(f"{description} could not be read") from error
    except Exception as error:
        raise diagnostics.unexpected("read-repository-file", error) from error
    return f"sha256:{hashlib.sha256(contents).hexdigest()}"


def _public_document(
    path: Path,
    description: str,
    diagnostics: OperatorDiagnostics,
) -> tuple[dict[str, Any], str]:
    """Read, parse, and digest one fixed repository document without reflecting its content.

    The absolute repository path and safe description are inputs. The validated JSON object and
    SHA-256 digest of its exact bytes are returned. The function performs no provider access or
    mutation. Missing, symbolic, unreadable, non-UTF-8, malformed, oversized, or non-object input
    raises ``CapabilityActivationError``; an unforeseen filesystem/parser exception is recorded
    once through the supplied diagnostics and raised as the canonical unexpected error.
    """

    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024 * 1024:
            raise CapabilityActivationError(f"{description} is unavailable")
        contents = path.read_bytes()
        value = json.loads(contents.decode("utf-8"))
    except CapabilityActivationError:
        raise
    except (FileNotFoundError, PermissionError, UnicodeError, json.JSONDecodeError) as error:
        raise CapabilityActivationError(f"{description} is unavailable or invalid") from error
    except OSError as error:
        raise CapabilityActivationError(f"{description} could not be read") from error
    except Exception as error:
        raise diagnostics.unexpected("read-repository-contract", error) from error
    if not isinstance(value, dict):
        raise CapabilityActivationError(f"{description} must be one JSON object")
    digest = f"sha256:{hashlib.sha256(contents).hexdigest()}"
    return cast(dict[str, Any], value), digest


def _provider_json_array(
    result: CommandResult,
    description: str,
    *,
    operation: str,
    diagnostics: OperatorDiagnostics,
) -> list[object]:
    """Decode one successful provider metadata array without reflecting its content."""

    diagnostics.provider_result(
        operation,
        returncode=result.returncode,
        stdout=result.stdout,
        stderr=result.stderr,
    )
    if result.returncode != 0:
        raise CapabilityActivationError(f"{description} readback failed")
    try:
        value = json.loads(result.stdout)
    except (json.JSONDecodeError, TypeError) as error:
        raise CapabilityActivationError(f"{description} readback is invalid") from error
    if not isinstance(value, list):
        raise CapabilityActivationError(f"{description} readback is invalid")
    diagnostics.response_shape(operation, value)
    return cast(list[object], value)


def _provider_json_object(
    result: CommandResult,
    description: str,
    *,
    operation: str,
    diagnostics: OperatorDiagnostics,
) -> dict[str, Any]:
    """Decode one successful provider metadata object without reflecting its content."""

    diagnostics.provider_result(
        operation,
        returncode=result.returncode,
        stdout=result.stdout,
        stderr=result.stderr,
    )
    if result.returncode != 0:
        raise CapabilityActivationError(f"{description} readback failed")
    try:
        value = json.loads(result.stdout)
    except (json.JSONDecodeError, TypeError) as error:
        raise CapabilityActivationError(f"{description} readback is invalid") from error
    if not isinstance(value, dict):
        raise CapabilityActivationError(f"{description} readback is invalid")
    diagnostics.response_shape(operation, value)
    return cast(dict[str, Any], value)


def _positive_version(secret_id: str, value: str, description: str) -> str:
    """Validate one non-secret positive Secret Manager version selector."""

    try:
        version = SecretVersionSelection(secret_id=secret_id, version=value.strip()).version
    except ValidationError as error:
        raise CapabilityActivationError(
            f"{description} secret version must be a positive integer"
        ) from error
    if version is None:
        raise CapabilityActivationError(f"{description} secret version must be a positive integer")
    return version


def enabled_secret_versions(
    *,
    provider: ProviderName,
    secret_id: str,
    project_id: str,
    project_number: str,
    runner: MetadataRunner,
    diagnostics: OperatorDiagnostics,
) -> tuple[str, ...]:
    """Return exact positive enabled versions for one secret without reading any payload.

    Provider, stable secret ID, intent-bound project ID/number, metadata runner, and bounded
    diagnostics are inputs. The function issues only ``gcloud secrets versions list`` with an
    enabled-state filter and returns a numerically ordered tuple. GCP may identify the project by
    either bound selector. It performs no mutation and never invokes version access. A failed,
    malformed, duplicated, foreign-project, non-enabled, or non-numeric provider result raises
    ``CapabilityActivationError`` without reflecting provider output.
    """

    result = runner.run(
        [
            "secrets",
            "versions",
            "list",
            secret_id,
            "--project",
            project_id,
            "--filter=state=ENABLED",
            "--format=json",
        ]
    )
    prefixes = tuple(
        f"{name}/versions/"
        for name in secret_manager_resource_names(
            project_id=project_id,
            project_number=project_number,
            secret_id=secret_id,
        )
    )
    versions: list[str] = []
    for item in _provider_json_array(
        result,
        f"{provider} Secret Manager versions",
        operation=f"list-{provider}-versions",
        diagnostics=diagnostics,
    ):
        if not isinstance(item, Mapping) or item.get("state") != "ENABLED":
            raise CapabilityActivationError("Secret Manager version readback is invalid")
        name = item.get("name")
        prefix = next(
            (
                candidate
                for candidate in prefixes
                if isinstance(name, str) and name.startswith(candidate)
            ),
            None,
        )
        if prefix is None or not isinstance(name, str):
            raise CapabilityActivationError("Secret Manager version readback is invalid")
        versions.append(_positive_version(secret_id, name.removeprefix(prefix), f"{provider}"))
    if len(versions) != len(set(versions)):
        raise CapabilityActivationError("Secret Manager version readback is ambiguous")
    return tuple(sorted(versions, key=int))


def verify_enabled_secret_version(
    *,
    provider: ProviderName,
    secret_id: str,
    version: str,
    project_id: str,
    project_number: str,
    runner: MetadataRunner,
    diagnostics: OperatorDiagnostics,
) -> None:
    """Require one exact selected version to remain enabled without accessing its payload."""

    selected = _positive_version(secret_id, version, provider)
    result = runner.run(
        [
            "secrets",
            "versions",
            "describe",
            selected,
            "--secret",
            secret_id,
            "--project",
            project_id,
            "--format=json",
        ]
    )
    document = _provider_json_object(
        result,
        f"{provider} Secret Manager version",
        operation=f"describe-{provider}-version",
        diagnostics=diagnostics,
    )
    expected_names = secret_manager_resource_names(
        project_id=project_id,
        project_number=project_number,
        secret_id=secret_id,
        version=selected,
    )
    if document.get("name") not in expected_names or document.get("state") != "ENABLED":
        raise CapabilityActivationError("selected Secret Manager version is not enabled")


def resolve_enabled_secret_version(
    *,
    provider: ProviderName,
    secret_id: str,
    preselected_version: str | None,
    project_id: str,
    project_number: str,
    runner: MetadataRunner,
    prompt: Callable[[str], str],
    open_browser: Callable[[str], bool],
    diagnostics: OperatorDiagnostics,
) -> str:
    """Select and verify one enabled version, pausing once for direct payload entry if absent.

    The immutable provider/secret selection, optional Stage 1 version, intent-bound project pair,
    metadata runner, prompt and browser adapters, and diagnostics are inputs. A Stage 1 version
    must remain enabled; one newly materialized version is derived; multiple versions require an
    exact positive operator choice. When none exist, the operator must approve opening the exact
    Secret Manager versions page, enter the payload there, and separately approve one metadata
    recheck. The prompts never accept a payload. The function returns the exact verified numeric
    selector, performs no cloud mutation, and raises on refusal, browser-open failure, ambiguity,
    absence, drift, foreign-project, or malformed provider metadata.
    """

    versions = enabled_secret_versions(
        provider=provider,
        secret_id=secret_id,
        project_id=project_id,
        project_number=project_number,
        runner=runner,
        diagnostics=diagnostics,
    )
    if not versions:
        print(
            f"No enabled {provider} provider-credential version exists.",
            file=sys.stderr,
        )
        print(
            "The provider payload must be entered directly in Google Secret Manager; do not paste "
            "it into this process or store it in the repository, Terraform, or GitHub.",
            file=sys.stderr,
        )
        browser_approval = read_approval(
            f"Open the exact {provider} GCP Secret Manager versions page in your browser? [y/N] ",
            read=prompt,
        )
        if browser_approval.strip().lower() not in {"y", "yes"}:
            raise CapabilityActivationError(
                f"{provider} Secret Manager console opening was not approved"
            )
        console_url = _secret_manager_console_url(secret_id=secret_id, project_id=project_id)
        if not open_browser(console_url):
            raise CapabilityActivationError(
                f"{provider} Secret Manager console could not be opened"
            )
        print(
            f"Create one enabled {provider} provider-credential version in the opened page.",
            file=sys.stderr,
        )
        answer = read_approval(
            f"Continue after creating an enabled {provider} Secret Manager version? [y/N] ",
            read=prompt,
        )
        if answer.strip().lower() not in {"y", "yes"}:
            raise CapabilityActivationError("provider secret materialization was not approved")
        versions = enabled_secret_versions(
            provider=provider,
            secret_id=secret_id,
            project_id=project_id,
            project_number=project_number,
            runner=runner,
            diagnostics=diagnostics,
        )
        if not versions:
            raise CapabilityActivationError("provider secret has no enabled numeric version")
    selected = preselected_version
    if selected is None and len(versions) == 1:
        selected = versions[0]
    elif selected is None:
        choices = ", ".join(versions)
        selected = _positive_version(
            secret_id,
            prompt(f"Select enabled {provider} secret version ({choices}): "),
            provider,
        )
    else:
        selected = _positive_version(secret_id, selected, provider)
    if selected not in versions:
        raise CapabilityActivationError("selected Secret Manager version is not enabled")
    verify_enabled_secret_version(
        provider=provider,
        secret_id=secret_id,
        version=selected,
        project_id=project_id,
        project_number=project_number,
        runner=runner,
        diagnostics=diagnostics,
    )
    return selected


def _foundation_metadata(
    document: Mapping[str, Any],
    *,
    intent: DeploymentIntent,
    requirements: LiveProviderRequirements,
    migration: FinanceMigrationReadback,
) -> None:
    """Validate exact contract-derived foundation secret metadata and deployment region."""

    try:
        validate_output_document(
            document,
            "foundation",
            require_live_provider_metadata=True,
        )
    except TerraformOperatorError as error:
        raise CapabilityActivationError("foundation secret metadata is invalid") from error
    entry = document["foundation"]
    value = cast(Mapping[str, Any], cast(Mapping[str, Any], entry)["value"])
    secrets = cast(Mapping[str, Any], value["live_provider_secrets"])
    expected_ids = {
        "model": requirements.model.secret.secret_id,
        "market": requirements.market.secret.secret_id,
        "news": requirements.news.secret.secret_id,
    }
    for role, secret_id in expected_ids.items():
        metadata = secrets.get(role)
        expected_names = secret_manager_resource_names(
            project_id=intent.project_id,
            project_number=intent.project_number,
            secret_id=secret_id,
        )
        if (
            not isinstance(metadata, Mapping)
            or metadata.get("secret_id") != secret_id
            or metadata.get("resource_name") not in expected_names
            or metadata.get("replication_region") != migration.region
        ):
            raise CapabilityActivationError(
                "foundation secret metadata disagrees with the live transaction"
            )


def load_activation_context(
    *,
    store: OperatorRecordStore,
    directory: Path,
    provider_policy_file: Path = DEFAULT_PROVIDER_POLICY_FILE,
    configuration_file: Path = DEFAULT_LIVE_PROVIDER_CONFIGURATION_FILE,
    diagnostics: OperatorDiagnostics,
) -> CapabilityActivationContext:
    """Load and validate every local prerequisite for live-provider capability activation.

    The exact private transaction, fixed repository policy/configuration paths, and diagnostics are
    inputs. The function returns one immutable context after validating live intent/profile,
    current repository digests, copied requirements, foundation output record and metadata, and
    successful schema-v6 migration bindings. It performs no provider access or mutation. Missing,
    stale, credential-free, malformed, payload-bearing, or contradictory input raises a bounded
    activation refusal; unforeseen repository-read failures are recorded once.
    """

    intent = store.load_intent(directory)
    profile = store.load_runtime_profile(directory)
    preflight = store.load_preflight_result(directory)
    requirements = preflight.live_requirements
    if (
        intent.provider_mode != "live"
        or profile.provider_mode != "live"
        or intent.model_mode != "openai_live"
        or profile.model_mode != "openai_live"
        or requirements is None
    ):
        raise CapabilityActivationError("capability activation requires an exact live intent")
    provider_policy_digest = _public_file_digest(
        provider_policy_file,
        "provider activation policy",
        diagnostics,
    )
    configuration_document, configuration_digest = _public_document(
        configuration_file,
        "live-provider configuration",
        diagnostics,
    )
    try:
        configuration = LiveProviderConfiguration.model_validate(configuration_document)
    except ValidationError as error:
        raise CapabilityActivationError(
            "live-provider configuration contract is invalid"
        ) from error
    if (
        provider_policy_digest != intent.provider_policy_digest
        or provider_policy_digest != preflight.provider_policy_digest
        or configuration.provider_policy.digest != provider_policy_digest
    ):
        raise CapabilityActivationError("provider activation policy digest disagrees")
    if (
        configuration_digest != intent.live_provider_configuration_digest
        or configuration_digest != preflight.live_provider_configuration_digest
    ):
        raise CapabilityActivationError("live-provider configuration digest disagrees")
    foundation_output_path = directory / "terraform/foundation/output.json"
    foundation_output = read_private_json(
        foundation_output_path,
        "foundation Terraform output",
    )
    try:
        foundation_record = TerraformOutputRecord.model_validate(
            read_private_json(
                directory / "records/foundation-output.v1.json",
                "foundation Terraform output record",
            )
        )
    except ValidationError as error:
        raise CapabilityActivationError("foundation Terraform output record is invalid") from error
    foundation_digest = file_digest(foundation_output_path, "foundation Terraform output")
    if (
        foundation_record.deployment_id != intent.deployment_id
        or foundation_record.plan_kind != "foundation"
        or foundation_record.output_digest != foundation_digest
    ):
        raise CapabilityActivationError("foundation Terraform output record disagrees")
    migration_document = read_private_json(
        directory / MIGRATION_READBACK_RELATIVE_PATH,
        "Finance migration readback",
    )
    try:
        migration = FinanceMigrationReadback.model_validate(migration_document)
    except ValidationError as error:
        raise CapabilityActivationError("migration readback is invalid") from error
    if (
        migration.project_id != intent.project_id
        or migration.project_number != intent.project_number
        or migration.deployment_stage != intent.deployment_stage
        or migration.application_source_revision != intent.application_source_revision
        or migration.schema_version != 6
        or migration.status != "succeeded"
    ):
        raise CapabilityActivationError("migration readback disagrees with the live transaction")
    _foundation_metadata(
        foundation_output,
        intent=intent,
        requirements=requirements,
        migration=migration,
    )
    return CapabilityActivationContext(
        directory=directory,
        intent=intent,
        profile=profile,
        requirements=requirements,
        preflight_digest=document_digest(preflight),
        foundation_output_record=foundation_record,
        foundation_output_digest=foundation_digest,
        migration_digest=document_digest(migration_document),
    )


def _confirm_current_requirements(
    requirements: LiveProviderRequirements,
    prompt: Callable[[str], str],
) -> None:
    """Display protected-value-free provider policies and require three attestations.

    Provider, model, plan, entitlement, request, and cost posture remain visible. Account
    references stay in the private requirements record and are represented only as configured and
    redacted. The function prompts exactly once per provider and performs no provider read or
    mutation.
    """

    print("LIVE PROVIDER CAPABILITY REVIEW", file=sys.stderr)
    print(
        f"OpenAI: model={requirements.model.model}; "
        "account=[configured; redacted]; "
        f"tier={requirements.model.usage_tier}; "
        f"requests={requirements.model.request_budget_per_run}/run; "
        f"monthly hard limit=${requirements.model.monthly_usd_hard_limit}",
        file=sys.stderr,
    )
    if read_approval(
        "Confirm current OpenAI terms, permitted application data, storage/training posture, "
        "and provider-side cost ceiling? [y/N] ",
        read=prompt,
    ).strip().lower() not in {"y", "yes"}:
        raise CapabilityActivationError("current OpenAI requirements were not confirmed")
    print(
        f"Market: provider={requirements.market.provider}; "
        f"account=[configured; redacted]; plan={requirements.market.plan}; "
        f"rights={requirements.market.entitlement}; requests="
        f"{requirements.market.request_budget_per_operation}/operation and "
        f"{requirements.market.requests_per_minute}/minute; monthly hard limit="
        f"${requirements.market.monthly_usd_hard_limit}; no overage",
        file=sys.stderr,
    )
    if read_approval(
        "Confirm current market-data owner-only rights, display/retention restrictions, request "
        "limits, and no-overage posture? [y/N] ",
        read=prompt,
    ).strip().lower() not in {"y", "yes"}:
        raise CapabilityActivationError("current market-data requirements were not confirmed")
    print(
        f"Tavily: account=[configured; redacted]; plan={requirements.news.plan}; "
        f"rights={requirements.news.entitlement}; "
        f"requests={requirements.news.request_budget_per_run}/run "
        f"and {requirements.news.requests_per_minute}/minute; monthly credits="
        f"{requirements.news.monthly_credits}; monthly hard limit="
        f"${requirements.news.monthly_usd_hard_limit}; no pay-as-you-go",
        file=sys.stderr,
    )
    if read_approval(
        "Confirm current Tavily attribution/retention restrictions, prohibition on personal "
        "context, credits, and no-pay-as-you-go posture? [y/N] ",
        read=prompt,
    ).strip().lower() not in {"y", "yes"}:
        raise CapabilityActivationError("current Tavily requirements were not confirmed")


def _aware_now(clock: Callable[[], datetime]) -> datetime:
    """Return one aware operator timestamp or refuse an invalid injected clock."""

    value = clock()
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise CapabilityActivationError("capability activation clock must return an aware datetime")
    return value


def _build_activation_record(
    *,
    context: CapabilityActivationContext,
    model_version: str,
    market_version: str,
    news_version: str,
    activated_at: datetime,
) -> LiveProviderCapabilityActivationRecord:
    """Build the closed private non-payload record from validated inputs and versions."""

    requirements = context.requirements
    return LiveProviderCapabilityActivationRecord(
        deployment_id=context.intent.deployment_id,
        application_source_revision=context.intent.application_source_revision,
        qualification_kind=context.intent.qualification_kind,
        project_id=context.intent.project_id,
        project_number=context.intent.project_number,
        model=requirements.model.model,
        market_provider=requirements.market.provider,
        intent_digest=document_digest(context.intent),
        runtime_profile_digest=document_digest(context.profile),
        preflight_result_digest=context.preflight_digest,
        live_requirements_digest=document_digest(requirements),
        provider_policy_digest=cast(str, context.intent.provider_policy_digest),
        live_provider_configuration_digest=cast(
            str, context.intent.live_provider_configuration_digest
        ),
        foundation_output_record_digest=document_digest(context.foundation_output_record),
        foundation_output_digest=context.foundation_output_digest,
        migration_readback_digest=context.migration_digest,
        model_secret=SecretVersionBinding(
            id=requirements.model.secret.secret_id,
            version=model_version,
        ),
        market_secret=SecretVersionBinding(
            id=requirements.market.secret.secret_id,
            version=market_version,
        ),
        news_secret=SecretVersionBinding(
            id=requirements.news.secret.secret_id,
            version=news_version,
        ),
        rights_reconfirmed_at=activated_at,
        activated_at=activated_at,
        feature_entitlement_status=requirements.feature_entitlement_status,
        automatic_fallback_allowed=requirements.automatic_fallback_allowed,
    )


def _activation_review_document(
    record: LiveProviderCapabilityActivationRecord,
) -> dict[str, object]:
    """Return a terminal-safe projection of one complete private activation record.

    The projection retains source, project, profile, provider, dependency-digest, rights,
    activation, and negative-effect facts needed for final approval. Secret Manager resource IDs
    and exact numeric selectors remain only in the mode-0600 private record; their three validated
    bindings are represented as configured and redacted. This pure transformation performs no I/O,
    mutation, provider access, or record creation and cannot satisfy an attachment prerequisite.
    """

    return {
        "activated_at": record.activated_at.isoformat(),
        "application_source_revision": record.application_source_revision,
        "automatic_fallback_allowed": record.automatic_fallback_allowed,
        "contract_version": record.contract_version,
        "deployment_id": record.deployment_id,
        "dependency_digests": {
            "foundation_output": record.foundation_output_digest,
            "foundation_output_record": record.foundation_output_record_digest,
            "intent": record.intent_digest,
            "live_provider_configuration": record.live_provider_configuration_digest,
            "live_requirements": record.live_requirements_digest,
            "migration_readback": record.migration_readback_digest,
            "preflight_result": record.preflight_result_digest,
            "provider_policy": record.provider_policy_digest,
            "runtime_profile": record.runtime_profile_digest,
        },
        "document_kind": record.document_kind,
        "feature_entitlement_status": record.feature_entitlement_status,
        "market_provider": record.market_provider,
        "model": record.model,
        "model_mode": record.model_mode,
        "model_provider": record.model_provider,
        "news_provider": record.news_provider,
        "payload_values_recorded": False,
        "project_id": record.project_id,
        "project_number": record.project_number,
        "protected_provider_bindings": [
            "model (enabled; exact selector private)",
            "market (enabled; exact selector private)",
            "news (enabled; exact selector private)",
        ],
        "provider_mode": record.provider_mode,
        "qualification_kind": record.qualification_kind,
        "rights_reconfirmed_at": record.rights_reconfirmed_at.isoformat(),
        "runtime_bindings_created": record.runtime_bindings_created,
        "runtime_iam_grants_created": record.runtime_iam_grants_created,
        "status": record.status,
        "target_environment": record.target_environment,
    }


def activate_live_provider_capability(
    *,
    store: OperatorRecordStore,
    deployment_id: str,
    runner: MetadataRunner,
    prompt: Callable[[str], str],
    diagnostics: OperatorDiagnostics,
    open_browser: Callable[[str], bool] | None = None,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    provider_policy_file: Path = DEFAULT_PROVIDER_POLICY_FILE,
    configuration_file: Path = DEFAULT_LIVE_PROVIDER_CONFIGURATION_FILE,
) -> CapabilityActivationResult:
    """Create, verify, or skip one transaction's live-provider capability activation.

    The exact record store/deployment ID, metadata-only runner, prompt adapter, diagnostics,
    optional browser adapter, clock, and fixed repository contracts are inputs. Credential-free
    transactions return a no-record ``skipped`` result. Live transactions require every local
    checkpoint-1-through-3 and migration binding, resolve and describe three enabled numeric
    versions without payload access, collect provider-specific current-rights attestations,
    display a terminal-safe projection of the complete private record, and require final approval
    before an immutable mode-0600 write. A missing version requires separate approval before the
    exact GCP console page is opened and before metadata is rechecked. An existing exact record is
    revalidated against local dependencies and current enabled-version metadata and returned
    ``unchanged``. No cloud mutation, runtime binding, IAM grant, attachment, registration, or
    qualification is performed. Expected refusal raises ``CapabilityActivationError`` or
    ``OperatorRecordError``.
    """

    diagnostics.phase("load-transaction", "reading immutable deployment inputs")
    directory = store.find_deployment(deployment_id)
    intent = store.load_intent(directory)
    if intent.provider_mode != "live":
        return CapabilityActivationResult(
            deployment_id=intent.deployment_id,
            outcome="skipped",
        )
    diagnostics.phase("validate-prerequisites", "binding foundation and migration evidence")
    context = load_activation_context(
        store=store,
        directory=directory,
        provider_policy_file=provider_policy_file,
        configuration_file=configuration_file,
        diagnostics=diagnostics,
    )
    activation_path = directory / LIVE_PROVIDER_CAPABILITY_ACTIVATION_RELATIVE_PATH
    if activation_path.exists() or activation_path.is_symlink():
        diagnostics.phase("verify-existing-record", "checking immutable activation evidence")
        existing = store.load_live_provider_capability_activation(directory)
        existing_bindings: tuple[tuple[ProviderName, SecretVersionBinding], ...] = (
            ("openai", existing.model_secret),
            (existing.market_provider, existing.market_secret),
            ("tavily", existing.news_secret),
        )
        for provider, binding in existing_bindings:
            verify_enabled_secret_version(
                provider=provider,
                secret_id=binding.id,
                version=binding.version,
                project_id=intent.project_id,
                project_number=intent.project_number,
                runner=runner,
                diagnostics=diagnostics,
            )
        return CapabilityActivationResult(
            deployment_id=intent.deployment_id,
            outcome="unchanged",
            record=existing,
        )
    requirements = context.requirements
    browser_opener = (
        open_browser if open_browser is not None else lambda url: _open_browser(url, diagnostics)
    )
    diagnostics.phase("resolve-versions", "checking enabled provider secret metadata")
    model_version = resolve_enabled_secret_version(
        provider="openai",
        secret_id=requirements.model.secret.secret_id,
        preselected_version=requirements.model.secret.version,
        project_id=intent.project_id,
        project_number=intent.project_number,
        runner=runner,
        prompt=prompt,
        open_browser=browser_opener,
        diagnostics=diagnostics,
    )
    market_version = resolve_enabled_secret_version(
        provider=cast(ProviderName, requirements.market.provider),
        secret_id=requirements.market.secret.secret_id,
        preselected_version=requirements.market.secret.version,
        project_id=intent.project_id,
        project_number=intent.project_number,
        runner=runner,
        prompt=prompt,
        open_browser=browser_opener,
        diagnostics=diagnostics,
    )
    news_version = resolve_enabled_secret_version(
        provider="tavily",
        secret_id=requirements.news.secret.secret_id,
        preselected_version=requirements.news.secret.version,
        project_id=intent.project_id,
        project_number=intent.project_number,
        runner=runner,
        prompt=prompt,
        open_browser=browser_opener,
        diagnostics=diagnostics,
    )
    diagnostics.phase("confirm-rights", "collecting current provider-specific attestations")
    _confirm_current_requirements(requirements, prompt)
    activated_at = _aware_now(clock)
    record = _build_activation_record(
        context=context,
        model_version=model_version,
        market_version=market_version,
        news_version=news_version,
        activated_at=activated_at,
    )
    print(
        "LIVE PROVIDER CAPABILITY ACTIVATION REVIEW (PROTECTED VALUES REDACTED)",
        file=sys.stderr,
    )
    print(json.dumps(_activation_review_document(record), indent=2), file=sys.stderr)
    if read_approval(
        "Create this live-provider capability activation record? [y/N] ",
        read=prompt,
    ).strip().lower() not in {
        "y",
        "yes",
    }:
        raise CapabilityActivationError("capability activation record was not approved")
    diagnostics.phase("write-record", "recording immutable private capability evidence")
    store.write_live_provider_capability_activation(directory, record)
    return CapabilityActivationResult(
        deployment_id=intent.deployment_id,
        outcome="created",
        record=record,
    )


def _summary(result: CapabilityActivationResult) -> dict[str, object]:
    """Return the bounded machine-readable CLI result without identities or payloads."""

    document: dict[str, object] = {
        "deployment_id": result.deployment_id,
        "operation": "live-provider-capability-activation",
        "outcome": result.outcome,
    }
    if result.record is not None:
        document.update(
            {
                "activation_digest": document_digest(result.record),
                "status": result.record.status,
            }
        )
    else:
        document["status"] = "not_applicable"
    return document


def main(arguments: Sequence[str] | None = None) -> int:
    """Run the post-migration capability activation with bounded diagnostics and output."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deployment-id", required=True)
    parser.add_argument("--records-root", type=Path, default=DEFAULT_OPERATOR_RECORDS_ROOT)
    parser.add_argument(
        "--debug",
        action="store_true",
        help="emit bounded provider metadata diagnostics without payloads or identities",
    )
    selected = parser.parse_args(arguments)
    try:
        debug = debug_enabled(selected.debug, os.environ)
    except OperatorDiagnosticsError as error:
        print(f"Finance live-provider capability activation refused: {error}", file=sys.stderr)
        return 2
    diagnostics = OperatorDiagnostics("capability-activation", debug=debug)
    try:
        result = activate_live_provider_capability(
            store=OperatorRecordStore(selected.records_root),
            deployment_id=selected.deployment_id,
            runner=GcloudCommandRunner(diagnostics=OperatorDiagnostics("gcloud-cli", debug=debug)),
            prompt=input,
            diagnostics=diagnostics,
        )
    except (
        CapabilityActivationError,
        OperatorDiagnosticsError,
        OperatorRecordError,
        ProjectOperationError,
        ValueError,
    ) as error:
        print(f"Finance live-provider capability activation refused: {error}", file=sys.stderr)
        return 2
    except UnexpectedInfrastructureError as error:
        print(f"Finance live-provider capability activation failed: {error}", file=sys.stderr)
        return 1
    except Exception as error:
        unexpected = diagnostics.unexpected("entry-point", error)
        print(f"Finance live-provider capability activation failed: {unexpected}", file=sys.stderr)
        return 1
    print(json.dumps(_summary(result), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
