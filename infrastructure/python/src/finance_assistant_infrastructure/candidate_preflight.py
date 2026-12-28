"""Resolve one deployment profile, normalize eligible history, then run Finance preflight."""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol, TypeVar, cast

from pydantic import BaseModel, TypeAdapter, ValidationError

from finance_assistant_infrastructure.application_activation import (
    ApplicationActivationError,
    ApplicationActivationResult,
    normalize_application_activation_from_candidate_qualification,
)
from finance_assistant_infrastructure.deployment_profile import (
    ApplicationActivationRecord,
    DeploymentProfileEffects,
    DeploymentProfileError,
    DeploymentProfilePreflightResult,
    LiveProviderConfiguration,
    LiveProviderRequirements,
    ResolvedDeploymentProfile,
    SecretVersionCheck,
    SecretVersionSelection,
    deployment_profile_effects_review,
    provider_credential_metadata_review,
    resolve_deployment_profile,
)
from finance_assistant_infrastructure.environment import (
    FinanceEnvironmentError,
    load_finance_environment,
)
from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.gcp_project import (
    CommandResult,
    GcloudCommandRunner,
    GcpProjectLifecycle,
    ProjectConfiguration,
    ProjectConfigurationError,
    ProjectOperationError,
    load_project_environment,
    secret_manager_resource_names,
)
from finance_assistant_infrastructure.gcp_project import (
    CommandRunner as GcpCommandRunner,
)
from finance_assistant_infrastructure.operator_diagnostics import (
    OperatorDiagnostics,
    OperatorDiagnosticsError,
    debug_enabled,
    read_approval,
)
from finance_assistant_infrastructure.operator_records import (
    DEFAULT_OPERATOR_RECORDS_ROOT,
    REPO_ROOT,
    DeploymentId,
    GitRunner,
    OperatorRecordError,
    OperatorRecordStore,
    QualificationKind,
    RepositoryState,
    SubprocessGitRunner,
    file_digest,
    inspect_repository_state,
)

DEFAULT_PROJECT_ENVIRONMENT_FILE = REPO_ROOT / ".env" / ".gcp.env"
DEFAULT_FINANCE_ENVIRONMENT_FILE = REPO_ROOT / ".env" / ".finance.env"
APPLICATION_ACTIVATION_RELATIVE_PATH = Path("records/application-activation.v1.json")
DEFAULT_PROVIDER_POLICY_FILE = REPO_ROOT / "docs" / "policies" / "provider_activation.md"
DEFAULT_LIVE_PROVIDER_CONFIGURATION_FILE = (
    REPO_ROOT / "contracts" / "deployment" / "live-provider-configuration.v1.json"
)
LIVE_SECRET_VERSION_ENVIRONMENT_KEYS = {
    "openai": "AIFA_OPENAI_SECRET_VERSION",
    "market": "AIFA_MARKET_SECRET_VERSION",
    "news": "AIFA_NEWS_SECRET_VERSION",
}
PREDECESSOR_DEPLOYMENT_ID_ENVIRONMENT_KEY = "AIFA_PREDECESSOR_DEPLOYMENT_ID"
_MAXIMUM_PRIVATE_DOCUMENT_BYTES = 1024 * 1024
_PrivateModel = TypeVar("_PrivateModel", bound=BaseModel)
_DEPLOYMENT_ID_ADAPTER = TypeAdapter(DeploymentId)


class CandidatePreflightError(RuntimeError):
    """Raised when an exact-source deployment prerequisite is not satisfied."""


class GitHubRunner(Protocol):
    """Execute one bounded GitHub CLI authentication check."""

    def run(self, arguments: Sequence[str]) -> CommandResult:
        """Return the captured result without printing identity or provider output."""


class SourceRevisionVerifier(Protocol):
    """Verify that one exact predecessor revision exists as a local Git commit."""

    def exists(self, revision: str, *, cwd: Path) -> bool:
        """Return whether the exact commit object exists without changing repository state."""


class ApplicationActivationRecorder(Protocol):
    """Normalize one missing activation from an already successful local Candidate result."""

    def __call__(
        self,
        *,
        store: OperatorRecordStore,
        deployment_id: str,
        expected_project_id: str,
        expected_project_number: str,
        diagnostics: OperatorDiagnostics,
    ) -> ApplicationActivationResult:
        """Append or exactly reuse one local activation record without external mutation."""


class GhCommandRunner:
    """Run only the non-mutating GitHub CLI authentication status command."""

    def __init__(self, diagnostics: OperatorDiagnostics | None = None) -> None:
        """Select the shared unexpected-error recorder without external access."""

        self._diagnostics = diagnostics or OperatorDiagnostics("github-cli")

    def run(self, arguments: Sequence[str]) -> CommandResult:
        """Capture one allow-listed GitHub CLI command without shell expansion."""

        if tuple(arguments) != ("auth", "status"):
            raise CandidatePreflightError("GitHub preflight command is not allowed")
        try:
            completed = subprocess.run(
                ["gh", *arguments],
                check=False,
                capture_output=True,
                text=True,
                timeout=30,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise self._diagnostics.unexpected("authentication-status", error) from error
        except Exception as error:
            raise self._diagnostics.unexpected("authentication-status", error) from error
        return CommandResult(completed.returncode, completed.stdout, completed.stderr)


class SubprocessSourceRevisionVerifier:
    """Read one validated predecessor commit from the local Git object database."""

    def __init__(self, diagnostics: OperatorDiagnostics | None = None) -> None:
        """Select the shared unexpected-error recorder without inspecting Git."""

        self._diagnostics = diagnostics or OperatorDiagnostics("git-source-cli")

    def exists(self, revision: str, *, cwd: Path) -> bool:
        """Run only ``git cat-file -e`` for one already validated full commit SHA.

        The method performs a read-only subprocess call with no shell expansion. A nonzero Git
        result is the expected ``False`` outcome and its output is never reflected. Process launch,
        timeout, and unforeseen dependency failures are recorded once and raised as the canonical
        unexpected infrastructure error. Interrupts retain native control flow.
        """

        if len(revision) != 40 or any(
            character not in "0123456789abcdef" for character in revision
        ):
            raise CandidatePreflightError("predecessor source revision is invalid")
        try:
            completed = subprocess.run(
                ["git", "cat-file", "-e", f"{revision}^{{commit}}"],
                cwd=cwd,
                check=False,
                capture_output=True,
                text=True,
                timeout=30,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise self._diagnostics.unexpected("verify-predecessor-source", error) from error
        except Exception as error:
            raise self._diagnostics.unexpected("verify-predecessor-source", error) from error
        return completed.returncode == 0


@dataclass(frozen=True, slots=True)
class CandidatePreflightResult:
    """Non-secret facts and the private profile result proven before deployment starts."""

    qualification_kind: QualificationKind
    repository: RepositoryState
    project_id: str
    project_number: str
    profile: DeploymentProfilePreflightResult


def _read_private_model(
    path_value: str,
    model: type[_PrivateModel],
    description: str,
    diagnostics: OperatorDiagnostics,
) -> _PrivateModel:
    """Read one bounded owner-private JSON model without reflecting path or content.

    The selector must be an absolute regular file, not a symlink, no larger than one MiB, and have
    no group/other permission bits. Missing, unreadable, malformed, or contract-invalid inputs are
    expected preflight refusals. Unforeseen filesystem or parser exceptions are recorded once at
    this external boundary. The function never logs or returns the original JSON mapping.
    """

    path = Path(path_value)
    if not path.is_absolute():
        raise CandidatePreflightError(f"{description} path must be absolute")
    try:
        if path.is_symlink():
            raise CandidatePreflightError(f"{description} cannot be a symbolic link")
        metadata = path.stat()
        if not path.is_file() or metadata.st_size > _MAXIMUM_PRIVATE_DOCUMENT_BYTES:
            raise CandidatePreflightError(f"{description} is unavailable or too large")
        if metadata.st_mode & 0o077:
            raise CandidatePreflightError(f"{description} is not owner-private")
        value = json.loads(path.read_text(encoding="utf-8"))
    except CandidatePreflightError:
        raise
    except (FileNotFoundError, PermissionError, UnicodeError, json.JSONDecodeError) as error:
        raise CandidatePreflightError(f"{description} is unavailable or invalid") from error
    except OSError as error:
        raise CandidatePreflightError(f"{description} could not be read") from error
    except Exception as error:
        raise diagnostics.unexpected("read-private-profile-input", error) from error
    if not isinstance(value, dict):
        raise CandidatePreflightError(f"{description} must be one JSON object")
    try:
        return model.model_validate(value)
    except ValidationError as error:
        raise CandidatePreflightError(f"{description} contract is invalid") from error


def _public_file_digest(path: Path, diagnostics: OperatorDiagnostics) -> str:
    """Digest one repository policy without reflecting its path or content on failure."""

    try:
        if path.is_symlink() or not path.is_file():
            raise CandidatePreflightError("provider activation policy is unavailable")
        contents = path.read_bytes()
    except CandidatePreflightError:
        raise
    except (FileNotFoundError, PermissionError, OSError) as error:
        raise CandidatePreflightError("provider activation policy could not be read") from error
    except Exception as error:
        raise diagnostics.unexpected("read-provider-policy", error) from error
    return f"sha256:{hashlib.sha256(contents).hexdigest()}"


def _read_public_model(
    path: Path,
    model: type[_PrivateModel],
    description: str,
    diagnostics: OperatorDiagnostics,
) -> tuple[_PrivateModel, str]:
    """Read, validate, and digest a repository contract without weakening private readers.

    The selector must be an absolute regular file, not a symlink, and no larger than one MiB.
    Repository contracts may have normal read permissions, unlike activation and preflight records,
    whose separate loader still requires owner-private permissions. Missing, unreadable, malformed,
    or contract-invalid input is an expected preflight refusal. Unforeseen filesystem or parser
    failures are recorded once without reflecting the path or document content.
    """

    if not path.is_absolute():
        raise CandidatePreflightError(f"{description} path must be absolute")
    try:
        if path.is_symlink():
            raise CandidatePreflightError(f"{description} cannot be a symbolic link")
        metadata = path.stat()
        if not path.is_file() or metadata.st_size > _MAXIMUM_PRIVATE_DOCUMENT_BYTES:
            raise CandidatePreflightError(f"{description} is unavailable or too large")
        contents = path.read_bytes()
        value = json.loads(contents.decode("utf-8"))
    except CandidatePreflightError:
        raise
    except (FileNotFoundError, PermissionError, UnicodeError, json.JSONDecodeError) as error:
        raise CandidatePreflightError(f"{description} is unavailable or invalid") from error
    except OSError as error:
        raise CandidatePreflightError(f"{description} could not be read") from error
    except Exception as error:
        raise diagnostics.unexpected("read-repository-contract", error) from error
    if not isinstance(value, dict):
        raise CandidatePreflightError(f"{description} must be one JSON object")
    try:
        validated = model.model_validate(value)
    except ValidationError as error:
        raise CandidatePreflightError(f"{description} contract is invalid") from error
    return validated, f"sha256:{hashlib.sha256(contents).hexdigest()}"


def _deployment_id_or_none(value: str | None) -> str | None:
    """Return one normalized deployment ID or ``None`` for absent/malformed selector input."""

    if value is None:
        return None
    try:
        return _DEPLOYMENT_ID_ADAPTER.validate_python(value.strip())
    except ValidationError:
        return None


def _selected_activation_record(
    *,
    records_root: Path,
    deployment_id: str,
    project_id: str,
    project_number: str,
    diagnostics: OperatorDiagnostics,
) -> tuple[Path, ApplicationActivationRecord] | None:
    """Load one exact successful activation selected by deployment ID, when present and eligible.

    Candidate and Release are the only qualifying namespaces. The function derives both possible
    paths, rejects symlinked or ambiguous transaction ownership, and validates an existing record
    through the closed owner-private contract. Absence or a different Finance project returns
    ``None`` so the caller can fall back from an invalid environment selector to an operator
    prompt. A live activation is likewise ineligible as the one-time credential-free predecessor.
    A present malformed record remains a hard refusal rather than being bypassed.
    """

    matches: list[tuple[Path, str]] = []
    for qualification_kind in ("candidate", "release"):
        qualification_root = records_root / "staging" / qualification_kind
        if qualification_root.exists() and (
            qualification_root.is_symlink() or not qualification_root.is_dir()
        ):
            raise CandidatePreflightError("activation record parent is not a safe directory")
        deployment_root = qualification_root / deployment_id
        if deployment_root.exists() and (
            deployment_root.is_symlink() or not deployment_root.is_dir()
        ):
            raise CandidatePreflightError("activation record transaction is not a safe directory")
        activation_path = deployment_root / APPLICATION_ACTIVATION_RELATIVE_PATH
        if activation_path.exists() or activation_path.is_symlink():
            matches.append((activation_path, qualification_kind))
    if not matches:
        return None
    if len(matches) != 1:
        raise CandidatePreflightError("selected predecessor activation record is ambiguous")
    activation_path, qualification_kind = matches[0]
    activation = _read_private_model(
        str(activation_path),
        ApplicationActivationRecord,
        "predecessor activation record",
        diagnostics,
    )
    if (
        activation.deployment_id != deployment_id
        or activation.qualification_kind != qualification_kind
    ):
        raise CandidatePreflightError("predecessor activation record disagrees with its location")
    if activation.project_id != project_id or activation.project_number != project_number:
        return None
    if activation.provider_mode != "credential_free" or activation.model_mode != "credential_free":
        return None
    return activation_path, activation


def _verify_predecessor_activation(
    *,
    environment: Mapping[str, str],
    records_root: Path,
    project_id: str,
    project_number: str,
    repository_root: Path,
    source_verifier: SourceRevisionVerifier,
    activation_recorder: ApplicationActivationRecorder,
    diagnostics: OperatorDiagnostics,
    prompt: Callable[[str], str],
) -> tuple[ApplicationActivationRecord, str]:
    """Resolve one exact predecessor ID and validate its successful activation and source.

    A valid `.finance.env` selector whose deterministic Candidate or Release path contains a
    successful activation is used without prompting. An absent, malformed, record-missing, or
    wrong-project selector causes one exact deployment-ID prompt. A prompted transaction with an
    existing activation uses it unchanged. When that file is absent, the recorder may normalize
    one from the transaction's already successful credential-free Candidate qualification and
    exact local bindings. The operation accepts no record path, never chooses a newest transaction
    implicitly, reads no payload, and performs no external mutation.
    """

    if not records_root.is_absolute():
        raise CandidatePreflightError("operator records root must be absolute")
    configured_id = _deployment_id_or_none(
        environment.get(PREDECESSOR_DEPLOYMENT_ID_ENVIRONMENT_KEY)
    )
    selected = (
        _selected_activation_record(
            records_root=records_root,
            deployment_id=configured_id,
            project_id=project_id,
            project_number=project_number,
            diagnostics=diagnostics,
        )
        if configured_id is not None
        else None
    )
    if selected is None:
        prompted_id = _deployment_id_or_none(
            prompt("Select credential-free predecessor deployment ID: ")
        )
        if prompted_id is None:
            raise CandidatePreflightError("credential-free predecessor deployment ID is invalid")
        selected = _selected_activation_record(
            records_root=records_root,
            deployment_id=prompted_id,
            project_id=project_id,
            project_number=project_number,
            diagnostics=diagnostics,
        )
        if selected is None:
            try:
                activation_recorder(
                    store=OperatorRecordStore(records_root),
                    deployment_id=prompted_id,
                    expected_project_id=project_id,
                    expected_project_number=project_number,
                    diagnostics=diagnostics,
                )
            except (ApplicationActivationError, OperatorRecordError) as error:
                raise CandidatePreflightError(
                    "selected credential-free predecessor cannot create an Application "
                    f"Activation Record: {error}"
                ) from error
            selected = _selected_activation_record(
                records_root=records_root,
                deployment_id=prompted_id,
                project_id=project_id,
                project_number=project_number,
                diagnostics=diagnostics,
            )
    if selected is None:
        raise CandidatePreflightError(
            "selected credential-free predecessor has no usable Application Activation Record"
        )
    activation_path, activation = selected
    if not source_verifier.exists(
        activation.application_source_revision,
        cwd=repository_root,
    ):
        raise CandidatePreflightError(
            "predecessor activation source revision does not exist in this repository"
        )
    return activation, file_digest(activation_path, "predecessor activation record")


def _parse_json_object(result: CommandResult, description: str) -> dict[str, Any]:
    """Decode one successful bounded provider response without reflecting its payload."""

    if result.returncode != 0:
        raise CandidatePreflightError(f"{description} provider readback failed")
    try:
        value = json.loads(result.stdout)
    except (json.JSONDecodeError, TypeError) as error:
        raise CandidatePreflightError(f"{description} provider readback is invalid") from error
    if not isinstance(value, dict):
        raise CandidatePreflightError(f"{description} provider readback is invalid")
    return cast(dict[str, Any], value)


def _json_array(result: CommandResult, description: str) -> list[object]:
    """Decode one successful bounded provider list response without reflecting its payload."""

    if result.returncode != 0:
        raise CandidatePreflightError(f"{description} provider readback failed")
    try:
        value = json.loads(result.stdout)
    except (json.JSONDecodeError, TypeError) as error:
        raise CandidatePreflightError(f"{description} provider readback is invalid") from error
    if not isinstance(value, list):
        raise CandidatePreflightError(f"{description} provider readback is invalid")
    return cast(list[object], value)


def _positive_secret_version(secret_id: str, value: str, description: str) -> str:
    """Validate one non-secret positive numeric Secret Manager version selector."""

    try:
        return cast(
            str,
            SecretVersionSelection(secret_id=secret_id, version=value.strip()).version,
        )
    except ValidationError as error:
        raise CandidatePreflightError(
            f"{description} secret version must be a positive integer"
        ) from error


def _resolve_secret_version(
    *,
    provider: str,
    secret_id: str,
    environment_key: str,
    environment: Mapping[str, str],
    project_id: str,
    project_number: str,
    runner: GcpCommandRunner,
    prompt: Callable[[str], str],
) -> tuple[SecretVersionSelection, SecretVersionCheck]:
    """Derive or prompt for one exact version and verify only Secret Manager metadata.

    A `.finance.env` selector wins when present. Otherwise one unambiguous enabled version is
    derived from existing metadata and multiple enabled versions require an explicit operator
    choice. GCP may use the already validated project ID or project number in a resource name; no
    other project selector is accepted. An absent container or a container without an enabled
    version is recorded as ``not_materialized``; Stage 1 never invents a planned version. No
    payload-access command is issued and no provider output is reflected.
    """

    list_result = runner.run(
        [
            "secrets",
            "list",
            "--project",
            project_id,
            "--filter",
            f"name={secret_id}",
            "--format=value(name)",
        ]
    )
    if list_result.returncode != 0:
        raise CandidatePreflightError("Secret Manager metadata readback failed")
    names = [line.strip() for line in list_result.stdout.splitlines() if line.strip()]
    accepted_names = {
        secret_id,
        *secret_manager_resource_names(
            project_id=project_id,
            project_number=project_number,
            secret_id=secret_id,
        ),
    }
    configured_version = environment.get(environment_key)
    if configured_version is not None:
        configured_version = _positive_secret_version(
            secret_id,
            configured_version,
            provider,
        )
    if not names:
        if configured_version is not None:
            raise CandidatePreflightError(
                "configured Secret Manager version cannot be verified before foundation"
            )
        selection = SecretVersionSelection(secret_id=secret_id)
        return selection, SecretVersionCheck(
            provider=cast(Any, provider),
            secret_id=secret_id,
            status="not_materialized",
        )
    if len(names) != 1 or names[0] not in accepted_names:
        raise CandidatePreflightError("Secret Manager metadata readback is ambiguous")
    versions_result = runner.run(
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
    enabled_versions: list[str] = []
    for item in _json_array(versions_result, "Secret Manager versions"):
        if not isinstance(item, dict) or item.get("state") != "ENABLED":
            continue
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
            raise CandidatePreflightError("Secret Manager version readback is invalid")
        enabled_versions.append(
            _positive_secret_version(secret_id, name.removeprefix(prefix), provider)
        )
    enabled_versions = sorted(set(enabled_versions), key=int)
    if not enabled_versions:
        if configured_version is not None:
            raise CandidatePreflightError("selected Secret Manager version is not enabled")
        selection = SecretVersionSelection(secret_id=secret_id)
        return selection, SecretVersionCheck(
            provider=cast(Any, provider),
            secret_id=secret_id,
            status="not_materialized",
        )
    version = configured_version
    if version is None and len(enabled_versions) == 1:
        version = enabled_versions[0]
    elif version is None:
        choices = ", ".join(enabled_versions)
        version = _positive_secret_version(
            secret_id,
            prompt(f"Select enabled {provider} secret version ({choices}): "),
            provider,
        )
    if version not in enabled_versions:
        raise CandidatePreflightError("selected Secret Manager version is not enabled")
    version_result = runner.run(
        [
            "secrets",
            "versions",
            "describe",
            version,
            "--secret",
            secret_id,
            "--project",
            project_id,
            "--format=json",
        ]
    )
    version_document = _parse_json_object(version_result, "Secret Manager version")
    expected_names = secret_manager_resource_names(
        project_id=project_id,
        project_number=project_number,
        secret_id=secret_id,
        version=version,
    )
    if (
        version_document.get("name") not in expected_names
        or version_document.get("state") != "ENABLED"
    ):
        raise CandidatePreflightError("selected Secret Manager version is not enabled")
    selection = SecretVersionSelection(secret_id=secret_id, version=version)
    return selection, SecretVersionCheck(
        provider=cast(Any, provider),
        secret_id=secret_id,
        version=version,
        status="enabled",
    )


def _requirements_from_configuration(
    *,
    configuration: LiveProviderConfiguration,
    reviewed_at: datetime,
    model_secret: SecretVersionSelection,
    market_secret: SecretVersionSelection,
    news_secret: SecretVersionSelection,
) -> LiveProviderRequirements:
    """Combine the configuration baseline with current approval and cloud metadata."""

    try:
        if (
            model_secret.secret_id != configuration.secrets.model_secret_id
            or market_secret.secret_id != configuration.secrets.market_secret_id
            or news_secret.secret_id != configuration.secrets.news_secret_id
        ):
            raise CandidatePreflightError("resolved secret identifiers disagree with configuration")
        return LiveProviderRequirements(
            provider_policy_version=configuration.provider_policy.version,
            rights_reviewed_at=reviewed_at,
            rights_currently_confirmed=True,
            model_mode=configuration.selection.model_mode,
            model={
                "provider": configuration.selection.model_provider,
                "model": configuration.selection.model,
                "account_reference": configuration.model.account_reference,
                "usage_tier": configuration.model.usage_tier,
                "terms_approved": True,
                "real_application_prompts_allowed": (
                    configuration.model.real_application_prompts_allowed
                ),
                "retrieved_finance_tax_context_allowed": (
                    configuration.model.retrieved_finance_tax_context_allowed
                ),
                "portfolio_goal_facts_allowed": configuration.model.portfolio_goal_facts_allowed,
                "provider_storage_enabled": configuration.model.provider_storage_enabled,
                "api_training_opt_in_approved": configuration.model.api_training_opt_in_approved,
                "default_abuse_monitoring_retention_accepted": (
                    configuration.model.default_abuse_monitoring_retention_accepted
                ),
                "outbound_data_policy": configuration.model.outbound_data_policy,
                "request_budget_per_run": configuration.operational_limits.model_requests_per_run,
                "monthly_usd_hard_limit": (
                    configuration.operational_limits.model_monthly_usd_hard_limit
                ),
                "provider_hard_limit_attested": True,
                "secret": model_secret,
            },
            market={
                "provider": configuration.market.provider,
                "account_reference": configuration.market.account_reference,
                "plan": configuration.market.plan,
                "entitlement": configuration.market.entitlement,
                "terms_approved": True,
                "display_policy": configuration.market.display_policy,
                "retention_policy": configuration.market.retention_policy,
                "redistribution_allowed": configuration.market.redistribution_allowed,
                "durable_provider_cache_allowed": (
                    configuration.market.durable_provider_cache_allowed
                ),
                "outbound_data_policy": configuration.market.outbound_data_policy,
                "request_budget_per_operation": (
                    configuration.operational_limits.market_requests_per_operation
                ),
                "requests_per_minute": (
                    configuration.operational_limits.market_requests_per_minute
                ),
                "monthly_usd_hard_limit": (
                    configuration.operational_limits.market_monthly_usd_hard_limit
                ),
                "overage_enabled": configuration.market.overage_enabled,
                "secret": market_secret,
            },
            news={
                "account_reference": configuration.news.account_reference,
                "plan": configuration.news.plan,
                "entitlement": configuration.news.entitlement,
                "terms_approved": True,
                "display_policy": configuration.news.display_policy,
                "retention_policy": configuration.news.retention_policy,
                "personal_financial_context_allowed": (
                    configuration.news.personal_financial_context_allowed
                ),
                "generated_answers_enabled": configuration.news.generated_answers_enabled,
                "raw_content_enabled": configuration.news.raw_content_enabled,
                "durable_cache_allowed": configuration.news.durable_cache_allowed,
                "outbound_data_policy": configuration.news.outbound_data_policy,
                "source_rights_remain_separate": (configuration.news.source_rights_remain_separate),
                "request_budget_per_run": (configuration.operational_limits.news_requests_per_run),
                "requests_per_minute": (configuration.operational_limits.news_requests_per_minute),
                "monthly_credits": configuration.operational_limits.news_monthly_credits,
                "monthly_usd_hard_limit": (
                    configuration.operational_limits.news_monthly_usd_hard_limit
                ),
                "pay_as_you_go_enabled": configuration.news.pay_as_you_go_enabled,
                "secret": news_secret,
            },
            run_deadline_seconds=configuration.operational_limits.run_deadline_seconds,
            automatic_fallback_allowed=configuration.safety.automatic_fallback_allowed,
            feature_entitlement_status=configuration.safety.feature_entitlement_status,
        )
    except CandidatePreflightError:
        raise
    except ValidationError as error:
        raise CandidatePreflightError(
            "live-provider configuration is incomplete or invalid"
        ) from error


def _apply_live_model_selection(
    configuration: LiveProviderConfiguration,
    profile: ResolvedDeploymentProfile,
) -> LiveProviderConfiguration:
    """Overlay resolved Finance-environment model selectors on the private baseline.

    The configuration contract remains the fallback for omitted model-provider and model values.
    The model mode always comes from the already resolved deployment profile, whether it originated
    in `.finance.env` or the profile prompt. The returned closed model is fully revalidated; no
    source document, environment mapping, cloud state, or secret payload is mutated.
    """

    selection = configuration.selection.model_dump(mode="python")
    selection["model_mode"] = profile.model_mode
    if profile.model_provider is not None:
        selection["model_provider"] = profile.model_provider
    if profile.model is not None:
        selection["model"] = profile.model
    document = configuration.model_dump(mode="python")
    document["selection"] = selection
    try:
        return LiveProviderConfiguration.model_validate(document)
    except ValidationError as error:
        raise CandidatePreflightError(
            "resolved model selection is incompatible with live-provider configuration"
        ) from error


def _approve_live_requirements(
    configuration: LiveProviderConfiguration,
    prompt: Callable[[str], str],
) -> None:
    """Display a protected-value-free review and require current-rights attestation.

    Provider selection, plan, policy, budgets, and cost limits remain visible for the operator's
    decision. Account references are owner-private configuration and are represented only as
    configured and redacted. The function reads no provider state and performs no mutation.
    """

    print("LIVE PROVIDER CONFIGURATION REVIEW", file=sys.stderr)
    print(
        f"Model: {configuration.selection.model_provider} / {configuration.selection.model} / "
        f"account [configured; redacted] / tier {configuration.model.usage_tier}",
        file=sys.stderr,
    )
    print(
        f"Market: {configuration.market.provider} / account [configured; redacted] / plan "
        f"{configuration.market.plan}",
        file=sys.stderr,
    )
    print(
        f"News: tavily / account [configured; redacted] / plan {configuration.news.plan}",
        file=sys.stderr,
    )
    print(
        "Policies: owner-only; no redistribution; process-local provider cache only; "
        "approved bounded outbound fields",
        file=sys.stderr,
    )
    print(
        "Budgets: "
        f"model={configuration.operational_limits.model_requests_per_run}/run, "
        f"market={configuration.operational_limits.market_requests_per_operation}/operation and "
        f"{configuration.operational_limits.market_requests_per_minute}/minute, "
        f"news={configuration.operational_limits.news_requests_per_run}/run and "
        f"{configuration.operational_limits.news_requests_per_minute}/minute",
        file=sys.stderr,
    )
    print(
        "Cost limits: "
        f"model=${configuration.operational_limits.model_monthly_usd_hard_limit}/month, "
        f"market=${configuration.operational_limits.market_monthly_usd_hard_limit}/month, "
        f"news=${configuration.operational_limits.news_monthly_usd_hard_limit}/month",
        file=sys.stderr,
    )
    answer = prompt(
        "Confirm these provider accounts, current rights, terms, policies, budgets, and cost "
        "limits? [y/N] "
    )
    if answer.strip().lower() not in {"y", "yes"}:
        raise CandidatePreflightError("live-provider configuration was not approved")


def _verify_live_profile(
    *,
    profile: ResolvedDeploymentProfile,
    environment: Mapping[str, str],
    project_id: str,
    project_number: str,
    repository_root: Path,
    records_root: Path,
    configuration_file: Path,
    source_verifier: SourceRevisionVerifier,
    activation_recorder: ApplicationActivationRecorder,
    gcloud_runner: GcpCommandRunner,
    diagnostics: OperatorDiagnostics,
    prompt: Callable[[str], str],
    clock: Callable[[], datetime],
    provider_policy_digest: str,
) -> tuple[
    LiveProviderRequirements,
    ApplicationActivationRecord,
    str,
    tuple[SecretVersionCheck, ...],
    str,
    datetime,
]:
    """Derive and validate live requirements, predecessor lineage, and secret metadata posture."""

    configuration, configuration_digest = _read_public_model(
        configuration_file,
        LiveProviderConfiguration,
        "live-provider configuration",
        diagnostics,
    )
    configuration = _apply_live_model_selection(configuration, profile)
    if configuration.provider_policy.digest != provider_policy_digest:
        raise CandidatePreflightError(
            "live-provider configuration does not bind the current provider policy"
        )
    market_provider = configuration.selection.market_provider
    activation, activation_digest = _verify_predecessor_activation(
        environment=environment,
        records_root=records_root,
        project_id=project_id,
        project_number=project_number,
        repository_root=repository_root,
        source_verifier=source_verifier,
        activation_recorder=activation_recorder,
        diagnostics=diagnostics,
        prompt=prompt,
    )
    model_secret, model_check = _resolve_secret_version(
        provider="openai",
        secret_id=configuration.secrets.model_secret_id,
        environment_key=LIVE_SECRET_VERSION_ENVIRONMENT_KEYS["openai"],
        environment=environment,
        project_id=project_id,
        project_number=project_number,
        runner=gcloud_runner,
        prompt=prompt,
    )
    market_secret, market_check = _resolve_secret_version(
        provider=market_provider,
        secret_id=configuration.secrets.market_secret_id,
        environment_key=LIVE_SECRET_VERSION_ENVIRONMENT_KEYS["market"],
        environment=environment,
        project_id=project_id,
        project_number=project_number,
        runner=gcloud_runner,
        prompt=prompt,
    )
    news_secret, news_check = _resolve_secret_version(
        provider="tavily",
        secret_id=configuration.secrets.news_secret_id,
        environment_key=LIVE_SECRET_VERSION_ENVIRONMENT_KEYS["news"],
        environment=environment,
        project_id=project_id,
        project_number=project_number,
        runner=gcloud_runner,
        prompt=prompt,
    )
    _approve_live_requirements(configuration, prompt)
    reviewed_at = clock()
    if (
        not isinstance(reviewed_at, datetime)
        or reviewed_at.tzinfo is None
        or reviewed_at.utcoffset() is None
    ):
        raise CandidatePreflightError("preflight clock must return an aware datetime")
    requirements = _requirements_from_configuration(
        configuration=configuration,
        reviewed_at=reviewed_at,
        model_secret=model_secret,
        market_secret=market_secret,
        news_secret=news_secret,
    )
    if requirements.model_mode != profile.model_mode:
        raise CandidatePreflightError(
            "resolved model mode disagrees with configured live-provider profile"
        )
    checks = (model_check, market_check, news_check)
    return (
        requirements,
        activation,
        activation_digest,
        checks,
        configuration_digest,
        reviewed_at,
    )


def _validate_source_branch(
    repository: RepositoryState,
    qualification_kind: QualificationKind,
) -> None:
    """Require only qualifying Candidate/Release work on their authoritative branches."""

    if qualification_kind == "candidate" and repository.branch == "main":
        raise CandidatePreflightError("Candidate qualification requires a non-main branch")
    if qualification_kind == "release" and repository.branch != "main":
        raise CandidatePreflightError("Release qualification requires the main branch")


def _verify_github_authentication(runner: GitHubRunner) -> None:
    """Require the GitHub CLI to validate its configured authentication."""

    result = runner.run(["auth", "status"])
    if result.returncode != 0:
        raise CandidatePreflightError("GitHub CLI authentication is not ready")


def _verify_gcp_authentication(
    runner: GcpCommandRunner,
    *,
    expected_project_id: str,
) -> None:
    """Require authenticated gcloud identities and the exact configured Finance project."""

    accounts_result = runner.run(["auth", "list", "--filter=status:ACTIVE", "--format=json"])
    adc_result = runner.run(["auth", "application-default", "print-access-token"])
    active_project_result = runner.run(["config", "get-value", "project"])
    if (
        accounts_result.returncode != 0
        or adc_result.returncode != 0
        or active_project_result.returncode != 0
    ):
        raise CandidatePreflightError(
            "active gcloud CLI, project configuration, and application-default authentication "
            "are required"
        )
    try:
        account_documents = json.loads(accounts_result.stdout)
        active_accounts = [
            item.get("account")
            for item in account_documents
            if isinstance(item, dict)
            and item.get("status") == "ACTIVE"
            and isinstance(item.get("account"), str)
            and item.get("account", "").strip()
        ]
    except (json.JSONDecodeError, TypeError) as error:
        raise CandidatePreflightError("active gcloud account readback failed") from error
    if len(active_accounts) != 1 or not adc_result.stdout.strip():
        raise CandidatePreflightError(
            "exactly one active gcloud account and valid application-default credentials "
            "are required"
        )
    if active_project_result.stdout.strip() != expected_project_id:
        raise CandidatePreflightError(
            "active gcloud project does not match FA_GCP_PROJECT_ID; run "
            f"gcloud config set project {expected_project_id}"
        )


def run_candidate_preflight(
    *,
    qualification_kind: QualificationKind,
    resolved_profile: ResolvedDeploymentProfile,
    project_environment: Mapping[str, str],
    deployment_environment: Mapping[str, str] | None = None,
    repository_root: Path = REPO_ROOT,
    records_root: Path = DEFAULT_OPERATOR_RECORDS_ROOT,
    provider_policy_file: Path = DEFAULT_PROVIDER_POLICY_FILE,
    live_provider_configuration_file: Path = DEFAULT_LIVE_PROVIDER_CONFIGURATION_FILE,
    git_runner: GitRunner | None = None,
    source_verifier: SourceRevisionVerifier | None = None,
    activation_recorder: ApplicationActivationRecorder = (
        normalize_application_activation_from_candidate_qualification
    ),
    github_runner: GitHubRunner | None = None,
    gcloud_runner: GcpCommandRunner | None = None,
    diagnostics: OperatorDiagnostics | None = None,
    prompt: Callable[[str], str] | None = None,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> CandidatePreflightResult:
    """Verify one resolved profile, exact source, authenticated CLIs, and Finance project.

    Profile selection must be completed by ``resolve_deployment_profile`` before this function is
    called. Credential-free execution retains the existing source/authentication/project gate. A
    live selection additionally loads the closed version-controlled configuration baseline,
    resolves the exact eligible predecessor activation, proves that predecessor commit exists,
    inspects only Secret Manager metadata, and requires current operator rights confirmation.
    Missing enabled versions remain explicit post-foundation prerequisites; selected existing
    versions must be enabled. If the operator selects a successfully qualified historical
    Candidate that predates the normalized activation contract, the function appends that one
    local immutable record and continues. No external mutation, secret payload access, or provider
    API call occurs.
    Expected failures raise bounded domain errors; adapter-level unexpected failures retain their
    single diagnostic record.
    """

    active_diagnostics = diagnostics or OperatorDiagnostics("candidate-preflight")
    project = ProjectConfiguration.from_environment(
        project_environment,
        require_number=True,
        require_name=False,
    )
    repository = inspect_repository_state(
        git_runner,
        repository_root=repository_root,
        allow_dirty=qualification_kind == "dirty",
    )
    _validate_source_branch(repository, qualification_kind)
    _verify_github_authentication(github_runner or GhCommandRunner())
    gcloud = gcloud_runner or GcloudCommandRunner()
    _verify_gcp_authentication(gcloud, expected_project_id=project.project_id)
    project_result = GcpProjectLifecycle(gcloud).check(project)
    provider_policy_digest = _public_file_digest(provider_policy_file, active_diagnostics)
    live_requirements: LiveProviderRequirements | None = None
    predecessor: ApplicationActivationRecord | None = None
    predecessor_digest: str | None = None
    secret_checks: tuple[SecretVersionCheck, ...] = ()
    configuration_digest: str | None = None
    if resolved_profile.provider_mode == "live":
        if prompt is None:
            raise CandidatePreflightError("live preflight requires an operator prompt adapter")
        (
            live_requirements,
            predecessor,
            predecessor_digest,
            secret_checks,
            configuration_digest,
            resolved_at,
        ) = _verify_live_profile(
            profile=resolved_profile,
            environment=deployment_environment or {},
            project_id=project_result.readback.project_id,
            project_number=project_result.readback.project_number,
            repository_root=repository_root,
            records_root=records_root,
            configuration_file=live_provider_configuration_file,
            source_verifier=source_verifier
            or SubprocessSourceRevisionVerifier(
                OperatorDiagnostics("git-source-cli", debug=active_diagnostics.debug)
            ),
            activation_recorder=activation_recorder,
            gcloud_runner=gcloud,
            diagnostics=active_diagnostics,
            prompt=prompt,
            clock=clock,
            provider_policy_digest=provider_policy_digest,
        )
    else:
        resolved_at = clock()
        if (
            not isinstance(resolved_at, datetime)
            or resolved_at.tzinfo is None
            or resolved_at.utcoffset() is None
        ):
            raise CandidatePreflightError("preflight clock must return an aware datetime")
    effects = DeploymentProfileEffects(
        foundation_secret_metadata="create_or_reuse_three_provider_secrets",
        runtime_secret_bindings=(
            "attach_three_exact_numeric_versions"
            if resolved_profile.provider_mode == "live"
            else "none"
        ),
        backend_secret_accessor_iam=(
            "grant_three_selected_secrets" if resolved_profile.provider_mode == "live" else "none"
        ),
        provider_runtime_configuration=(
            "complete_live" if resolved_profile.provider_mode == "live" else "credential_free"
        ),
    )
    profile_result = DeploymentProfilePreflightResult(
        qualification_kind=qualification_kind,
        application_source_revision=repository.revision,
        source_snapshot_digest=repository.source_snapshot_digest,
        project_id=project_result.readback.project_id,
        project_number=project_result.readback.project_number,
        provider_mode=resolved_profile.provider_mode,
        model_mode=resolved_profile.model_mode,
        resolution_source=resolved_profile.resolution_source,
        live_requirements=live_requirements,
        predecessor_activation_digest=predecessor_digest,
        predecessor_deployment_id=(predecessor.deployment_id if predecessor is not None else None),
        predecessor_source_revision=(
            predecessor.application_source_revision if predecessor is not None else None
        ),
        secret_version_checks=secret_checks,
        effects=effects,
        provider_policy_digest=provider_policy_digest,
        live_provider_configuration_digest=configuration_digest,
        resolved_at=resolved_at,
    )
    return CandidatePreflightResult(
        qualification_kind=qualification_kind,
        repository=repository,
        project_id=project_result.readback.project_id,
        project_number=project_result.readback.project_number,
        profile=profile_result,
    )


def _success_document(
    result: CandidatePreflightResult,
    *,
    preflight_record_path: Path | None,
    records_root: Path,
) -> dict[str, object]:
    """Return a bounded summary that excludes authenticated identities and provider output."""

    document: dict[str, object] = {
        "active_gcloud_project": result.project_id,
        "exact_head_pushed": result.repository.pushed,
        "gcp_authentication": "verified",
        "github_authentication": "verified",
        "operation": "app-platform-candidate-preflight",
        "project_id": result.project_id,
        "project_number": result.project_number,
        "provider_mode": result.profile.provider_mode,
        "model_mode": result.profile.model_mode,
        "profile_resolution_source": result.profile.resolution_source,
        "qualification_kind": result.qualification_kind,
        "source_branch": result.repository.branch,
        "source_revision": result.repository.revision,
        "source_snapshot_digest": result.repository.source_snapshot_digest,
        "status": "profile-source-and-provider-checks-passed",
        "worktree_clean": result.repository.clean,
    }
    if preflight_record_path is None:
        document["preflight_record_status"] = "declined"
    else:
        document["preflight_record_status"] = "recorded"
        document["preflight_record"] = str(preflight_record_path.relative_to(records_root))
    return document


def _preflight_record_path(
    records_root: Path,
    result: DeploymentProfilePreflightResult,
) -> Path:
    """Derive one immutable staging preflight record path from its resolved timestamp and source.

    The caller must provide an absolute owner-private operator-record root. The result timestamp and
    source revision form a non-secret unique run identifier; dirty source differences remain bound
    inside the document's snapshot digest. This function performs no filesystem or external access.
    """

    try:
        return OperatorRecordStore(records_root).preflight_record_path(result)
    except OperatorRecordError as error:
        raise CandidatePreflightError(str(error)) from error


def _ensure_private_record_directory(path: Path, records_root: Path) -> None:
    """Create one exact mode-0700 operator-record directory without accepting unsafe parents.

    Existing directories must be real, owner-private directories rather than symbolic links. New
    descendants are created with owner-only permissions. Expected path and permission failures are
    bounded preflight refusals. The function does not remove, replace, or mutate an existing file.
    """

    try:
        path.relative_to(records_root)
    except ValueError as error:
        raise CandidatePreflightError(
            "preflight record must remain under operator records"
        ) from error
    directories = [records_root]
    current = records_root
    for part in path.relative_to(records_root).parts:
        current /= part
        directories.append(current)
    for directory in directories:
        if not directory.exists():
            try:
                directory.mkdir(mode=0o700, parents=directory == records_root)
            except OSError as error:
                raise CandidatePreflightError(
                    "preflight operator record directory could not be created"
                ) from error
        if directory.is_symlink() or not directory.is_dir():
            raise CandidatePreflightError("operator record parent is not a safe directory")
        try:
            if directory.stat().st_mode & 0o077:
                raise CandidatePreflightError("operator record directory must be owner-private")
        except OSError as error:
            raise CandidatePreflightError(
                "preflight operator record directory could not be inspected"
            ) from error


def _approve_preflight_record(path: Path, records_root: Path) -> bool:
    """Display the bounded relative destination and accept only an explicit yes response."""

    relative_path = path.relative_to(records_root)
    print(f"Historical preflight record: {relative_path}", file=sys.stderr)
    try:
        answer = read_approval("Create this preflight operator record? [y/N] ")
    except EOFError:
        return False
    return answer.strip().lower() in {"y", "yes"}


def _write_result_file(
    path: Path,
    result: DeploymentProfilePreflightResult,
    diagnostics: OperatorDiagnostics,
) -> None:
    """Write one no-overwrite absolute mode-0600 durable Stage 1 result.

    The private non-payload result contains the complete resolved profile, predecessor digest,
    protected Secret Manager identifiers/version selectors, metadata-check outcomes, and effects
    for Stage 3.1. It excludes secret values, provider payloads, authenticated identities, prompt
    text, and raw command output. Expected filesystem failures become bounded preflight refusals;
    unforeseen failures are recorded once at this external boundary. A partial file is removed on
    failure.
    """

    if not path.is_absolute():
        raise CandidatePreflightError("preflight result file path must be absolute")
    rendered = json.dumps(result.model_dump(mode="json"), indent=2, sort_keys=True) + "\n"
    descriptor: int | None = None
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            descriptor = None
            output.write(rendered)
    except FileExistsError as error:
        raise CandidatePreflightError("preflight result file already exists") from error
    except OSError as error:
        with contextlib.suppress(OSError):
            path.unlink(missing_ok=True)
        raise CandidatePreflightError("preflight result file could not be created") from error
    except Exception as error:
        with contextlib.suppress(OSError):
            path.unlink(missing_ok=True)
        raise diagnostics.unexpected("write-result-file", error) from error
    finally:
        if descriptor is not None:
            with contextlib.suppress(OSError):
                os.close(descriptor)


def _operator_review_document(result: DeploymentProfilePreflightResult) -> dict[str, object]:
    """Build a terminal-safe review projection of one complete private Stage 1 record.

    The projection preserves source, project, profile, provider selection, current rights, policy,
    budget, cost, predecessor, materialization status, and expected-effect facts needed for
    approval. Provider account references, Secret Manager identifiers, and exact numeric selectors
    remain only in the mode-0600 private record. This pure transformation performs no I/O,
    mutation, provider access, or record creation and is not valid as a Stage 3.1 input.
    """

    document: dict[str, object] = {
        "application_source_revision": result.application_source_revision,
        "contract_version": result.contract_version,
        "document_kind": result.document_kind,
        "effects": deployment_profile_effects_review(result.provider_mode),
        "live_provider_configuration_digest": result.live_provider_configuration_digest,
        "model_mode": result.model_mode,
        "predecessor_activation_digest": result.predecessor_activation_digest,
        "predecessor_deployment_id": result.predecessor_deployment_id,
        "predecessor_source_revision": result.predecessor_source_revision,
        "project_id": result.project_id,
        "project_number": result.project_number,
        "provider_credential_metadata": [
            provider_credential_metadata_review(check) for check in result.secret_version_checks
        ],
        "provider_mode": result.provider_mode,
        "provider_policy_digest": result.provider_policy_digest,
        "qualification_kind": result.qualification_kind,
        "resolution_source": result.resolution_source,
        "resolved_at": result.resolved_at.isoformat(),
        "source_snapshot_digest": result.source_snapshot_digest,
    }
    if result.live_requirements is not None:
        requirements = result.live_requirements
        document["live_requirements"] = {
            "account_references": "configured; terminal-redacted",
            "automatic_fallback_allowed": requirements.automatic_fallback_allowed,
            "feature_entitlement_status": requirements.feature_entitlement_status,
            "market": {
                "display_policy": requirements.market.display_policy,
                "entitlement": requirements.market.entitlement,
                "monthly_usd_hard_limit": requirements.market.monthly_usd_hard_limit,
                "outbound_data_policy": requirements.market.outbound_data_policy,
                "plan": requirements.market.plan,
                "provider": requirements.market.provider,
                "request_budget_per_operation": (requirements.market.request_budget_per_operation),
                "requests_per_minute": requirements.market.requests_per_minute,
                "retention_policy": requirements.market.retention_policy,
                "terms_approved": requirements.market.terms_approved,
            },
            "model": {
                "model": requirements.model.model,
                "monthly_usd_hard_limit": requirements.model.monthly_usd_hard_limit,
                "outbound_data_policy": requirements.model.outbound_data_policy,
                "provider": requirements.model.provider,
                "request_budget_per_run": requirements.model.request_budget_per_run,
                "terms_approved": requirements.model.terms_approved,
                "usage_tier": requirements.model.usage_tier,
            },
            "news": {
                "display_policy": requirements.news.display_policy,
                "entitlement": requirements.news.entitlement,
                "monthly_credits": requirements.news.monthly_credits,
                "monthly_usd_hard_limit": requirements.news.monthly_usd_hard_limit,
                "outbound_data_policy": requirements.news.outbound_data_policy,
                "plan": requirements.news.plan,
                "provider": requirements.news.provider,
                "request_budget_per_run": requirements.news.request_budget_per_run,
                "requests_per_minute": requirements.news.requests_per_minute,
                "retention_policy": requirements.news.retention_policy,
                "terms_approved": requirements.news.terms_approved,
            },
            "provider_policy_version": requirements.provider_policy_version,
            "rights_currently_confirmed": requirements.rights_currently_confirmed,
            "rights_reviewed_at": requirements.rights_reviewed_at.isoformat(),
            "run_deadline_seconds": requirements.run_deadline_seconds,
        }
    return document


def _display_profile(result: DeploymentProfilePreflightResult) -> None:
    """Display a complete terminal-safe review before private-record preservation approval.

    The private record remains unchanged and complete. Terminal output is limited to the redacted
    projection returned by :func:`_operator_review_document`; no account reference, Secret Manager
    identifier, exact numeric selector, credential, provider payload, or raw external output is
    emitted. The function performs no mutation or external access.
    """

    print("FINANCE DEPLOYMENT PROFILE PREFLIGHT", file=sys.stderr)
    print(f"Provider mode: {result.provider_mode}", file=sys.stderr)
    print(f"Model mode: {result.model_mode}", file=sys.stderr)
    print(f"Resolution source: {result.resolution_source}", file=sys.stderr)
    for check in result.secret_version_checks:
        print(
            "Provider credential metadata: " + provider_credential_metadata_review(check),
            file=sys.stderr,
        )
    print("PREFLIGHT OPERATOR REVIEW (PROTECTED VALUES REDACTED)", file=sys.stderr)
    print(
        json.dumps(_operator_review_document(result), indent=2, sort_keys=True),
        file=sys.stderr,
    )


def _profile_prompt(message: str) -> str:
    """Read one deployment-profile decision while preserving interrupts as native control flow."""

    try:
        return read_approval(message) if message.rstrip().endswith("[y/N]") else input(message)
    except EOFError as error:
        raise DeploymentProfileError(
            "deployment profile is unresolved; provide an explicit mode or answer the prompt"
        ) from error


def main(arguments: Sequence[str] | None = None) -> int:
    """Run preflight with one safe presentation boundary for expected and unexpected failures."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--qualification-kind",
        choices=("candidate", "release", "dirty"),
        required=True,
    )
    parser.add_argument(
        "--project-environment-file",
        type=Path,
        default=DEFAULT_PROJECT_ENVIRONMENT_FILE,
    )
    parser.add_argument(
        "--finance-environment-file",
        type=Path,
        default=DEFAULT_FINANCE_ENVIRONMENT_FILE,
        help="Strict non-secret Finance profile containing optional provider/model selectors.",
    )
    parser.add_argument(
        "--records-root",
        type=Path,
        default=DEFAULT_OPERATOR_RECORDS_ROOT,
        help="Absolute owner-private root for durable historical preflight records.",
    )
    parser.add_argument(
        "--result-write-approved",
        action="store_true",
        help="Internal enclosing-wizard approval to write the displayed preflight record.",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="emit unsanitized development diagnostics, including failed provider output",
    )
    selected = parser.parse_args(arguments)
    try:
        debug = debug_enabled(selected.debug, os.environ)
    except OperatorDiagnosticsError as error:
        print(f"Finance App Platform preflight refused: {error}", file=sys.stderr)
        return 2
    entry_diagnostics = OperatorDiagnostics("candidate-preflight", debug=debug)
    try:
        finance_environment = load_finance_environment(
            os.environ,
            selected.finance_environment_file,
        )
        resolved_profile = resolve_deployment_profile(
            environment=finance_environment,
            prompt=_profile_prompt,
        )
        project_environment = load_project_environment(
            os.environ,
            selected.project_environment_file,
            diagnostics=OperatorDiagnostics("project-environment", debug=debug),
        )
        result = run_candidate_preflight(
            qualification_kind=cast(QualificationKind, selected.qualification_kind),
            resolved_profile=resolved_profile,
            project_environment=project_environment,
            deployment_environment=finance_environment,
            records_root=selected.records_root,
            live_provider_configuration_file=DEFAULT_LIVE_PROVIDER_CONFIGURATION_FILE,
            git_runner=SubprocessGitRunner(OperatorDiagnostics("git-cli", debug=debug)),
            source_verifier=SubprocessSourceRevisionVerifier(
                OperatorDiagnostics("git-source-cli", debug=debug)
            ),
            github_runner=GhCommandRunner(OperatorDiagnostics("github-cli", debug=debug)),
            gcloud_runner=GcloudCommandRunner(
                diagnostics=OperatorDiagnostics("gcloud-cli", debug=debug)
            ),
            diagnostics=entry_diagnostics,
            prompt=_profile_prompt,
        )
        _display_profile(result.profile)
        preflight_record_path = _preflight_record_path(selected.records_root, result.profile)
        write_approved = selected.result_write_approved or _approve_preflight_record(
            preflight_record_path,
            selected.records_root,
        )
        recorded_path: Path | None = None
        if write_approved:
            _ensure_private_record_directory(
                preflight_record_path.parent,
                selected.records_root,
            )
            _write_result_file(preflight_record_path, result.profile, entry_diagnostics)
            recorded_path = preflight_record_path
        print(
            json.dumps(
                _success_document(
                    result,
                    preflight_record_path=recorded_path,
                    records_root=selected.records_root,
                ),
                indent=2,
                sort_keys=True,
            )
        )
    except (
        CandidatePreflightError,
        DeploymentProfileError,
        FinanceEnvironmentError,
        OperatorRecordError,
        OperatorDiagnosticsError,
        ProjectConfigurationError,
        ProjectOperationError,
    ) as error:
        print(f"Finance App Platform preflight refused: {error}", file=sys.stderr)
        return 2
    except UnexpectedInfrastructureError as error:
        print(f"Finance App Platform preflight failed: {error}", file=sys.stderr)
        return 1
    except Exception as error:
        unexpected = entry_diagnostics.unexpected("entry-point", error)
        print(f"Finance App Platform preflight failed: {unexpected}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
