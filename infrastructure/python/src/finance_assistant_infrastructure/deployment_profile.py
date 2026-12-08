"""Resolve and validate one private, non-payload Finance deployment environment profile.

The module owns the pure profile-selection and closed live-requirements contracts used by M12-W5
Stage 1. It reads no files, environment, provider state, credentials, or secret payloads. Callers
must supply the strict Finance environment values and a prompt adapter, then separately derive
configured live requirements and predecessor activation through their external-boundary adapters.
Private records may retain protected account and Secret Manager metadata; terminal review helpers
expose only fixed-label summaries and never those protected identifiers or numeric selectors.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StringConstraints,
    model_validator,
)

from finance_assistant_infrastructure.operator_records import (
    DeploymentId,
    Digest,
    QualificationKind,
    SourceRevision,
)

ProviderMode = Literal["credential_free", "live"]
ModelMode = Literal["credential_free", "openai_live"]
ModelProvider = Literal["openai"]
ResolutionSource = Literal["environment", "prompt"]
SecretId = Annotated[
    str,
    StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,255}$", min_length=1, max_length=255),
]
PositiveNumericVersion = Annotated[
    str,
    StringConstraints(pattern=r"^[1-9][0-9]*$", min_length=1, max_length=18),
]
AccountReference = Annotated[
    str,
    StringConstraints(
        pattern=r"^[A-Za-z0-9][A-Za-z0-9 ._:/@+-]{2,127}$",
        min_length=3,
        max_length=128,
    ),
]
ModelIdentifier = Annotated[
    str,
    StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$", min_length=1, max_length=128),
]

PROVIDER_MODE_ENVIRONMENT_KEY = "AIFA_PROVIDER_MODE"
MODEL_PROVIDER_ENVIRONMENT_KEY = "AIFA_MODEL_PROVIDER"
MODEL_MODE_ENVIRONMENT_KEY = "AIFA_MODEL_MODE"
MODEL_ENVIRONMENT_KEY = "AIFA_MODEL"
DEFAULT_LIVE_MODEL_MODE: ModelMode = "openai_live"


class DeploymentProfileError(ValueError):
    """Raised when deployment profile input is incomplete or contradictory."""


class _ClosedModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SecretVersionSelection(_ClosedModel):
    """One non-secret Secret Manager container and optional existing numeric version."""

    secret_id: SecretId
    version: PositiveNumericVersion | None = None


class ProviderPolicyReference(_ClosedModel):
    """Exact active repository policy that governs the extracted configuration."""

    path: Literal["docs/policies/provider_activation.md"]
    version: Literal["provider-policy-v6"]
    digest: Digest


class LiveProviderConfigurationSelection(_ClosedModel):
    """Baseline model, market, and news selections for live mode."""

    provider_mode: Literal["live"] = "live"
    model_mode: Literal["openai_live"] = "openai_live"
    model_provider: ModelProvider = "openai"
    model: ModelIdentifier
    market_provider: Literal["alpha_vantage", "massive"]
    news_provider: Literal["tavily"] = "tavily"


class LiveModelConfiguration(_ClosedModel):
    """Configured OpenAI account descriptor and fixed policy requirements."""

    account_reference: AccountReference
    usage_tier: str = Field(min_length=1, max_length=64)
    terms_confirmation_required: Literal[True]
    intended_use: Literal["owner_only"]
    real_application_prompts_allowed: Literal[True]
    retrieved_finance_tax_context_allowed: Literal[True]
    portfolio_goal_facts_allowed: Literal[True]
    provider_storage_enabled: Literal[False]
    api_training_opt_in_approved: Literal[False]
    default_abuse_monitoring_retention_accepted: Literal[True]
    outbound_data_policy: Literal["approved_finance_context_only"]
    provider_hard_limit_attestation_required: Literal[True]


class LiveMarketConfiguration(_ClosedModel):
    """Configured selected-market account descriptor and fixed rights constraints."""

    provider: Literal["alpha_vantage", "massive"]
    account_reference: AccountReference
    plan: str = Field(min_length=1, max_length=128)
    entitlement: str = Field(min_length=1, max_length=512)
    terms_confirmation_required: Literal[True]
    intended_use: Literal["owner_only"]
    display_policy: Literal["owner_only_no_redistribution"]
    retention_policy: Literal["process_local_cache_only"]
    redistribution_allowed: Literal[False]
    durable_provider_cache_allowed: Literal[False]
    outbound_data_policy: Literal["public_symbols_and_date_ranges_only"]
    overage_enabled: Literal[False]


class LiveNewsConfiguration(_ClosedModel):
    """Configured Tavily account descriptor and fixed rights constraints."""

    provider: Literal["tavily"] = "tavily"
    account_reference: AccountReference
    plan: str = Field(min_length=1, max_length=128)
    entitlement: str = Field(min_length=1, max_length=512)
    terms_confirmation_required: Literal[True]
    intended_use: Literal["owner_only"]
    display_policy: Literal["owner_only_attributed_links_and_bounded_snippets"]
    retention_policy: Literal["process_local_cache_only"]
    personal_financial_context_allowed: Literal[False]
    generated_answers_enabled: Literal[False]
    raw_content_enabled: Literal[False]
    durable_cache_allowed: Literal[False]
    outbound_data_policy: Literal["public_topics_and_security_symbols_only"]
    source_rights_remain_separate: Literal[True]
    pay_as_you_go_enabled: Literal[False]


class LiveProviderOperationalLimits(_ClosedModel):
    """Current workload budgets, rate bounds, deadline, and configured cost ceilings."""

    model_requests_per_run: StrictInt = Field(ge=1, le=24)
    market_requests_per_operation: StrictInt = Field(ge=1, le=100)
    market_requests_per_minute: StrictInt = Field(ge=1, le=600)
    news_requests_per_run: StrictInt = Field(ge=1, le=100)
    news_requests_per_minute: StrictInt = Field(ge=1, le=600)
    run_deadline_seconds: StrictInt = Field(ge=5, le=300)
    model_monthly_usd_hard_limit: StrictInt = Field(ge=1, le=100_000)
    market_monthly_usd_hard_limit: StrictInt = Field(ge=0, le=100_000)
    news_monthly_credits: StrictInt = Field(ge=1, le=100_000_000)
    news_monthly_usd_hard_limit: StrictInt = Field(ge=0, le=100_000)


class LiveProviderSecretConfiguration(_ClosedModel):
    """Stable provider secret metadata names without versions or payloads."""

    metadata_owner: Literal["foundation"]
    payload_owner: Literal["operator"]
    model_secret_id: SecretId
    market_secret_id: SecretId
    news_secret_id: SecretId
    payloads_recorded: Literal[False] = False


class LiveProviderConfigurationSafety(_ClosedModel):
    """M12 safety invariants that are requirements rather than current qualification proof."""

    current_rights_confirmation_required: Literal[True]
    automatic_fallback_allowed: Literal[False]
    feature_entitlement_status: Literal["not_implemented_out_of_scope"]
    qualification_inherited: Literal[False]
    cloud_state_inherited: Literal[False]


class LiveProviderConfigurationExtraction(_ClosedModel):
    """Provenance of the one-time configuration-only extraction."""

    source_path: Literal["contracts/providers/live-mode.v1.json"]
    source_digest: Digest
    scope: Literal["configuration_only"]


class LiveProviderConfiguration(_ClosedModel):
    """Version-controlled baseline used to resolve new live-provider requirements."""

    contract_version: Literal[1] = 1
    document_kind: Literal["finance-live-provider-configuration"] = (
        "finance-live-provider-configuration"
    )
    audience: Literal["owner_only"] = "owner_only"
    provider_policy: ProviderPolicyReference
    selection: LiveProviderConfigurationSelection
    model: LiveModelConfiguration
    market: LiveMarketConfiguration
    news: LiveNewsConfiguration
    operational_limits: LiveProviderOperationalLimits
    secrets: LiveProviderSecretConfiguration
    safety: LiveProviderConfigurationSafety
    extraction: LiveProviderConfigurationExtraction

    @model_validator(mode="after")
    def validate_selection(self) -> LiveProviderConfiguration:
        """Keep selected providers aligned with their configuration and distinct secret IDs."""

        if self.selection.market_provider != self.market.provider:
            raise ValueError("selected market provider disagrees with market configuration")
        if (
            len(
                {
                    self.secrets.model_secret_id,
                    self.secrets.market_secret_id,
                    self.secrets.news_secret_id,
                }
            )
            != 3
        ):
            raise ValueError("each live provider requires a distinct Secret Manager resource")
        return self


class ModelProviderRequirements(_ClosedModel):
    """Complete owner-approved OpenAI runtime, rights, budget, and secret selectors."""

    provider: Literal["openai"] = "openai"
    model_mode: Literal["openai_live"] = "openai_live"
    model: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$")
    account_reference: AccountReference
    usage_tier: str = Field(min_length=1, max_length=64)
    terms_approved: Literal[True]
    intended_use: Literal["owner_only"] = "owner_only"
    real_application_prompts_allowed: Literal[True]
    retrieved_finance_tax_context_allowed: Literal[True]
    portfolio_goal_facts_allowed: Literal[True]
    provider_storage_enabled: Literal[False]
    api_training_opt_in_approved: Literal[False]
    default_abuse_monitoring_retention_accepted: Literal[True]
    outbound_data_policy: Literal["approved_finance_context_only"]
    request_budget_per_run: StrictInt = Field(ge=1, le=24)
    monthly_usd_hard_limit: StrictInt = Field(ge=1, le=100_000)
    provider_hard_limit_attested: Literal[True]
    secret: SecretVersionSelection


class MarketProviderRequirements(_ClosedModel):
    """Complete selected-market rights, display/retention, budget, and secret selectors."""

    provider: Literal["alpha_vantage", "massive"]
    account_reference: AccountReference
    plan: str = Field(min_length=1, max_length=128)
    entitlement: str = Field(min_length=1, max_length=512)
    terms_approved: Literal[True]
    intended_use: Literal["owner_only"] = "owner_only"
    display_policy: Literal["owner_only_no_redistribution"]
    retention_policy: Literal["process_local_cache_only"]
    redistribution_allowed: Literal[False]
    durable_provider_cache_allowed: Literal[False]
    outbound_data_policy: Literal["public_symbols_and_date_ranges_only"]
    request_budget_per_operation: StrictInt = Field(ge=1, le=100)
    requests_per_minute: StrictInt = Field(ge=1, le=600)
    monthly_usd_hard_limit: StrictInt = Field(ge=0, le=100_000)
    overage_enabled: Literal[False]
    secret: SecretVersionSelection


class NewsProviderRequirements(_ClosedModel):
    """Complete Tavily rights, attribution/retention, budget, and secret selectors."""

    provider: Literal["tavily"] = "tavily"
    account_reference: AccountReference
    plan: str = Field(min_length=1, max_length=128)
    entitlement: str = Field(min_length=1, max_length=512)
    terms_approved: Literal[True]
    intended_use: Literal["owner_only"] = "owner_only"
    display_policy: Literal["owner_only_attributed_links_and_bounded_snippets"]
    retention_policy: Literal["process_local_cache_only"]
    personal_financial_context_allowed: Literal[False]
    generated_answers_enabled: Literal[False]
    raw_content_enabled: Literal[False]
    durable_cache_allowed: Literal[False]
    outbound_data_policy: Literal["public_topics_and_security_symbols_only"]
    source_rights_remain_separate: Literal[True]
    request_budget_per_run: StrictInt = Field(ge=1, le=100)
    requests_per_minute: StrictInt = Field(ge=1, le=600)
    monthly_credits: StrictInt = Field(ge=1, le=100_000_000)
    monthly_usd_hard_limit: StrictInt = Field(ge=0, le=100_000)
    pay_as_you_go_enabled: Literal[False]
    secret: SecretVersionSelection


class LiveProviderRequirements(_ClosedModel):
    """Owner-private, non-payload requirements for one complete live deployment profile."""

    contract_version: Literal[1] = 1
    document_kind: Literal["finance-live-provider-requirements"] = (
        "finance-live-provider-requirements"
    )
    provider_policy_version: Literal["provider-policy-v6"]
    rights_reviewed_at: AwareDatetime
    rights_currently_confirmed: Literal[True]
    provider_mode: Literal["live"] = "live"
    model_mode: Literal["openai_live"] = "openai_live"
    model: ModelProviderRequirements
    market: MarketProviderRequirements
    news: NewsProviderRequirements
    run_deadline_seconds: StrictInt = Field(ge=5, le=300)
    automatic_fallback_allowed: Literal[False]
    feature_entitlement_status: Literal["not_implemented_out_of_scope"]
    secret_payloads_recorded: Literal[False] = False

    @model_validator(mode="after")
    def validate_model_mode(self) -> LiveProviderRequirements:
        """Keep the top-level live model mode equal to the selected model adapter mode."""

        if self.model.model_mode != self.model_mode:
            raise ValueError("live model mode disagrees with selected model provider")
        secret_ids = (
            self.model.secret.secret_id,
            self.market.secret.secret_id,
            self.news.secret.secret_id,
        )
        if len(set(secret_ids)) != 3:
            raise ValueError("each live provider requires a distinct Secret Manager resource")
        return self


class ApplicationActivationRecord(_ClosedModel):
    """Immutable successful registration and target validation for one Application Release."""

    contract_version: Literal[1] = 1
    document_kind: Literal["finance-application-activation"] = "finance-application-activation"
    deployment_id: DeploymentId
    application_source_revision: SourceRevision
    target_environment: Literal["staging"] = "staging"
    qualification_kind: Literal["candidate", "release"]
    project_id: str = Field(pattern=r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
    project_number: str = Field(pattern=r"^[1-9][0-9]{5,18}$")
    provider_mode: ProviderMode = "credential_free"
    model_mode: ModelMode = "credential_free"
    intent_digest: Digest
    runtime_profile_digest: Digest
    attachment_readback_digest: Digest
    handoff_digest: Digest
    registration_generation: StrictInt = Field(ge=1, le=2_147_483_647)
    registration_generation_digest: Digest
    registration_status: Literal["validated"] = "validated"
    target_validation_status: Literal["validated"] = "validated"
    activated_at: AwareDatetime
    status: Literal["succeeded"] = "succeeded"
    secret_payloads_recorded: Literal[False] = False

    @model_validator(mode="after")
    def validate_profile(self) -> ApplicationActivationRecord:
        """Require one supported credential-free or complete-live profile pair.

        The activation record proves registration and target validation only. It accepts no
        provider payload or partial provider profile, and it does not imply provider qualification.
        """

        if self.provider_mode == "credential_free" and self.model_mode != "credential_free":
            raise ValueError("credential-free activation requires credential-free model mode")
        if self.provider_mode == "live" and self.model_mode != "openai_live":
            raise ValueError("live activation requires the supported live model mode")
        return self


class ResolvedDeploymentProfile(_ClosedModel):
    """Resolved provider/model selectors before profile-specific preflight."""

    provider_mode: ProviderMode
    model_mode: ModelMode
    model_provider: ModelProvider | None = None
    model: ModelIdentifier | None = None
    resolution_source: ResolutionSource

    @model_validator(mode="after")
    def validate_profile(self) -> ResolvedDeploymentProfile:
        """Keep the selected provider and model modes internally consistent."""

        if self.provider_mode == "credential_free":
            if self.model_mode != "credential_free" or any(
                value is not None for value in (self.model_provider, self.model)
            ):
                raise ValueError(
                    "credential-free provider mode cannot contain live model selectors"
                )
        elif self.model_mode == "credential_free":
            raise ValueError("live provider mode requires a supported live model mode")
        return self


class SecretVersionCheck(_ClosedModel):
    """Read-only protected metadata for one provider credential without payload access."""

    provider: Literal["openai", "alpha_vantage", "massive", "tavily"]
    secret_id: SecretId
    version: PositiveNumericVersion | None = None
    status: Literal["enabled", "not_materialized"]


class DeploymentProfileEffects(_ClosedModel):
    """Complete high-level foundation, runtime binding, and IAM effects shown to the operator."""

    foundation_secret_metadata: Literal["none", "create_or_reuse_three_provider_secrets"]
    runtime_secret_bindings: Literal["none", "attach_three_exact_numeric_versions"]
    backend_secret_accessor_iam: Literal["none", "grant_three_selected_secrets"]
    provider_runtime_configuration: Literal["credential_free", "complete_live"]
    automatic_fallback: Literal["disabled"] = "disabled"
    feature_entitlement_change: Literal["none"] = "none"


class DeploymentProfilePreflightResult(_ClosedModel):
    """Bounded private Stage 1 result consumed unchanged by M12-W5 Stage 3.1."""

    contract_version: Literal[1] = 1
    document_kind: Literal["finance-deployment-profile-preflight"] = (
        "finance-deployment-profile-preflight"
    )
    qualification_kind: QualificationKind
    application_source_revision: SourceRevision
    source_snapshot_digest: Digest | None = None
    project_id: str = Field(pattern=r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
    project_number: str = Field(pattern=r"^[1-9][0-9]{5,18}$")
    provider_mode: ProviderMode
    model_mode: ModelMode
    resolution_source: ResolutionSource
    live_requirements: LiveProviderRequirements | None = None
    predecessor_activation_digest: Digest | None = None
    predecessor_deployment_id: DeploymentId | None = None
    predecessor_source_revision: SourceRevision | None = None
    secret_version_checks: tuple[SecretVersionCheck, ...] = ()
    effects: DeploymentProfileEffects
    provider_policy_digest: Digest
    live_provider_configuration_digest: Digest | None = None
    resolved_at: AwareDatetime
    secret_payloads_recorded: Literal[False] = False
    provider_payloads_recorded: Literal[False] = False

    @model_validator(mode="after")
    def validate_result(self) -> DeploymentProfilePreflightResult:
        """Keep live-only evidence complete and credential-free results free of live selectors."""

        live_evidence = (
            self.live_requirements,
            self.predecessor_activation_digest,
            self.predecessor_deployment_id,
            self.predecessor_source_revision,
        )
        if self.provider_mode == "credential_free":
            if self.model_mode != "credential_free" or any(
                value is not None for value in live_evidence
            ):
                raise ValueError("credential-free preflight contains live-only evidence")
            if self.secret_version_checks:
                raise ValueError("credential-free preflight cannot contain provider secret checks")
            if self.live_provider_configuration_digest is not None:
                raise ValueError("credential-free preflight cannot bind live configuration")
        else:
            if self.model_mode == "credential_free" or any(
                value is None for value in live_evidence
            ):
                raise ValueError("live preflight evidence is incomplete")
            if len(self.secret_version_checks) != 3:
                raise ValueError("live preflight requires exactly three provider secret checks")
            if self.live_provider_configuration_digest is None:
                raise ValueError("live preflight must bind its provider configuration")
        return self


def provider_credential_metadata_review(check: SecretVersionCheck) -> str:
    """Return a terminal-safe provider credential-metadata summary.

    The closed check supplies a public provider label and one validated materialization status. The
    summary deliberately omits the protected Secret Manager identifier and exact numeric selector;
    it performs no I/O, mutation, or provider access and cannot be used as deployment input.
    """

    selector_status = {
        "enabled": "configured",
        "not_materialized": "unavailable",
    }[check.status]
    return f"{check.provider} ({check.status}; selector {selector_status})"


def deployment_profile_effects_review(provider_mode: ProviderMode) -> dict[str, str]:
    """Return fixed terminal-safe effect labels for one validated deployment profile.

    These labels describe the expected profile behavior without reflecting protected Secret
    Manager identifiers, numeric selectors, provider payloads, or raw record fields. The function
    performs no I/O or mutation and does not replace the immutable private effects contract.
    """

    live = provider_mode == "live"
    return {
        "foundation_provider_credential_metadata": "create_or_reuse_three_containers",
        "runtime_provider_credential_bindings": (
            "attach_three_exact_selectors" if live else "none"
        ),
        "backend_provider_credential_access": "grant_three_selected_containers" if live else "none",
        "provider_runtime_configuration": "complete_live" if live else "credential_free",
    }


def _explicit_value(value: str | None) -> str | None:
    """Normalize one optional selector while preserving absence separately from empty input."""

    if value is None:
        return None
    normalized = value.strip()
    if not normalized:
        raise DeploymentProfileError("explicit deployment profile selectors cannot be empty")
    return normalized


def resolve_deployment_profile(
    *,
    environment: Mapping[str, str],
    prompt: Callable[[str], str],
) -> ResolvedDeploymentProfile:
    """Resolve one profile from the Finance environment and interactive profile prompts.

    Provider and model selectors may come only from the strict Finance environment profile or this
    resolver. Only a literal ``n``, ``no``, or empty response to the live-mode prompt selects
    credential-free mode. ``y``/``yes`` selects live; when its model-mode selector is absent, the
    next prompt displays the only currently supported live model mode and an empty response accepts
    that default. A non-empty unsupported mode still fails closed. Optional model-provider and
    model identifiers override the version-controlled configuration baseline during live preflight.
    Provider requirements and the eligible predecessor are derived later from repository
    configuration, cloud metadata, operator attestation, and operator records. Any other response,
    EOF translated by the caller, unsupported mode, partial input, or mixed profile raises
    ``DeploymentProfileError`` before provider or repository access.
    """

    provider_mode = _explicit_value(environment.get(PROVIDER_MODE_ENVIRONMENT_KEY))
    source: ResolutionSource | None = "environment" if provider_mode is not None else None
    if provider_mode is None:
        response = prompt("Configure this deployment in live-provider mode? [y/N] ").strip().lower()
        if response in {"y", "yes"}:
            provider_mode = "live"
        elif response in {"", "n", "no"}:
            provider_mode = "credential_free"
        else:
            raise DeploymentProfileError("live-mode prompt requires yes or no")
        source = "prompt"
    if provider_mode not in {"credential_free", "live"}:
        raise DeploymentProfileError("provider mode must be credential_free or live")

    model_mode = _explicit_value(environment.get(MODEL_MODE_ENVIRONMENT_KEY))
    model_provider = _explicit_value(environment.get(MODEL_PROVIDER_ENVIRONMENT_KEY))
    model = _explicit_value(environment.get(MODEL_ENVIRONMENT_KEY))
    if provider_mode == "credential_free":
        if model_mode is None:
            model_mode = "credential_free"
        if model_mode != "credential_free":
            raise DeploymentProfileError(
                "credential-free provider mode requires AIFA_MODEL_MODE=credential_free"
            )
        if model_provider is not None or model is not None:
            raise DeploymentProfileError(
                "credential-free provider mode cannot select a live model provider or model"
            )
    else:
        if model_mode is None:
            model_mode = (
                prompt(f"Select live model mode ({DEFAULT_LIVE_MODEL_MODE}): ").strip()
                or DEFAULT_LIVE_MODEL_MODE
            )
            source = "prompt"
        if model_mode != DEFAULT_LIVE_MODEL_MODE:
            raise DeploymentProfileError(
                "live provider mode requires the supported model mode openai_live"
            )
    try:
        return ResolvedDeploymentProfile(
            provider_mode=provider_mode,
            model_mode=model_mode,
            model_provider=model_provider,
            model=model,
            resolution_source=source,
        )
    except ValueError as error:
        raise DeploymentProfileError("resolved deployment profile is invalid") from error
