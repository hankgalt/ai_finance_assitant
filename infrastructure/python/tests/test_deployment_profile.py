"""Deployment profile precedence and closed live-requirements contract tests."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from finance_assistant_infrastructure.deployment_profile import (
    DeploymentProfileError,
    LiveProviderConfiguration,
    LiveProviderRequirements,
    ResolvedDeploymentProfile,
    resolve_deployment_profile,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]


def _resolve(
    *,
    environment: dict[str, str] | None = None,
    answers: tuple[str, ...] = ("",),
) -> tuple[ResolvedDeploymentProfile, list[str]]:
    """Resolve one synthetic profile without filesystem or provider access."""

    prompts: list[str] = []
    responses = iter(answers)

    def prompt(message: str) -> str:
        prompts.append(message)
        return next(responses, "")

    result = resolve_deployment_profile(
        environment=environment or {},
        prompt=prompt,
    )
    return result, prompts


def _live_requirements() -> dict[str, object]:
    """Return one complete non-secret live-provider requirements document."""

    return {
        "contract_version": 1,
        "document_kind": "finance-live-provider-requirements",
        "provider_policy_version": "provider-policy-v6",
        "rights_reviewed_at": datetime(2026, 12, 6, 12, 0, tzinfo=UTC).isoformat(),
        "rights_currently_confirmed": True,
        "provider_mode": "live",
        "model_mode": "openai_live",
        "model": {
            "provider": "openai",
            "model_mode": "openai_live",
            "model": "gpt-6.1-sol",
            "account_reference": "owner-openai-project",
            "usage_tier": "Build",
            "terms_approved": True,
            "intended_use": "owner_only",
            "real_application_prompts_allowed": True,
            "retrieved_finance_tax_context_allowed": True,
            "portfolio_goal_facts_allowed": True,
            "provider_storage_enabled": False,
            "api_training_opt_in_approved": False,
            "default_abuse_monitoring_retention_accepted": True,
            "outbound_data_policy": "approved_finance_context_only",
            "request_budget_per_run": 10,
            "monthly_usd_hard_limit": 20,
            "provider_hard_limit_attested": True,
            "secret": {"secret_id": "aifa-staging-openai-api-key", "version": "1"},
        },
        "market": {
            "provider": "massive",
            "account_reference": "owner-massive-account",
            "plan": "Stocks Basic",
            "entitlement": "owner-only end-of-day data",
            "terms_approved": True,
            "intended_use": "owner_only",
            "display_policy": "owner_only_no_redistribution",
            "retention_policy": "process_local_cache_only",
            "redistribution_allowed": False,
            "durable_provider_cache_allowed": False,
            "outbound_data_policy": "public_symbols_and_date_ranges_only",
            "request_budget_per_operation": 5,
            "requests_per_minute": 5,
            "monthly_usd_hard_limit": 0,
            "overage_enabled": False,
            "secret": {"secret_id": "aifa-staging-massive-api-key", "version": "2"},
        },
        "news": {
            "provider": "tavily",
            "account_reference": "owner-tavily-account",
            "plan": "Researcher",
            "entitlement": "owner-only public news discovery",
            "terms_approved": True,
            "intended_use": "owner_only",
            "display_policy": "owner_only_attributed_links_and_bounded_snippets",
            "retention_policy": "process_local_cache_only",
            "personal_financial_context_allowed": False,
            "generated_answers_enabled": False,
            "raw_content_enabled": False,
            "durable_cache_allowed": False,
            "outbound_data_policy": "public_topics_and_security_symbols_only",
            "source_rights_remain_separate": True,
            "request_budget_per_run": 5,
            "requests_per_minute": 10,
            "monthly_credits": 1000,
            "monthly_usd_hard_limit": 0,
            "pay_as_you_go_enabled": False,
            "secret": {"secret_id": "aifa-staging-tavily-api-key", "version": "3"},
        },
        "run_deadline_seconds": 180,
        "automatic_fallback_allowed": False,
        "feature_entitlement_status": "not_implemented_out_of_scope",
        "secret_payloads_recorded": False,
    }


def test_omitted_mode_uses_only_the_explicit_negative_prompt_default() -> None:
    """Choose credential-free only after an empty or negative live-mode answer."""

    for answer in ("", "n", "No"):
        result, prompts = _resolve(answers=(answer,))
        assert result.provider_mode == "credential_free"
        assert result.model_mode == "credential_free"
        assert result.resolution_source == "prompt"
        assert len(prompts) == 1


def test_finance_environment_resolves_a_complete_live_profile_without_make_inputs() -> None:
    """Take provider and model selectors only from the strict Finance environment profile."""

    result, prompts = _resolve(
        environment={
            "AIFA_PROVIDER_MODE": "live",
            "AIFA_MODEL_PROVIDER": "openai",
            "AIFA_MODEL_MODE": "openai_live",
            "AIFA_MODEL": "gpt-6.1-sol",
        },
    )
    assert result.provider_mode == "live"
    assert result.model_provider == "openai"
    assert result.model_mode == "openai_live"
    assert result.model == "gpt-6.1-sol"
    assert result.resolution_source == "environment"
    assert prompts == []


def test_live_prompt_accepts_the_displayed_supported_model_default() -> None:
    """Resolve an empty live-model answer to the only displayed supported model mode."""

    for answer in ("", "openai_live"):
        result, prompts = _resolve(
            answers=("yes", answer),
        )
        assert result.provider_mode == "live"
        assert result.model_mode == "openai_live"
        assert result.resolution_source == "prompt"
        assert prompts == [
            "Configure this deployment in live-provider mode? [y/N] ",
            "Select live model mode (openai_live): ",
        ]

    with pytest.raises(DeploymentProfileError, match="supported model mode"):
        _resolve(answers=("yes", "unsupported_live"))
    with pytest.raises(DeploymentProfileError, match="requires yes or no"):
        _resolve(answers=("later",))


def test_credential_free_rejects_a_live_model_selector() -> None:
    """Keep model mode consistent with credential-free selection."""

    with pytest.raises(DeploymentProfileError, match="AIFA_MODEL_MODE=credential_free"):
        _resolve(
            environment={
                "AIFA_PROVIDER_MODE": "credential_free",
                "AIFA_MODEL_MODE": "openai_live",
            }
        )

    with pytest.raises(DeploymentProfileError, match="cannot select a live model"):
        _resolve(
            environment={
                "AIFA_PROVIDER_MODE": "credential_free",
                "AIFA_MODEL_MODE": "credential_free",
                "AIFA_MODEL_PROVIDER": "openai",
                "AIFA_MODEL": "gpt-6.1-sol",
            }
        )


def test_complete_live_requirements_forbid_partial_rights_and_secret_versions() -> None:
    """Require all providers, affirmative rights, limits, and positive numeric versions."""

    document = _live_requirements()
    requirements = LiveProviderRequirements.model_validate(document)
    assert requirements.market.provider == "massive"
    assert requirements.news.pay_as_you_go_enabled is False

    incomplete = _live_requirements()
    del incomplete["news"]
    with pytest.raises(ValidationError):
        LiveProviderRequirements.model_validate(incomplete)

    invalid_version = _live_requirements()
    invalid_version["model"]["secret"]["version"] = "latest"  # type: ignore[index]
    with pytest.raises(ValidationError):
        LiveProviderRequirements.model_validate(invalid_version)

    unapproved_terms = _live_requirements()
    unapproved_terms["market"]["terms_approved"] = False  # type: ignore[index]
    with pytest.raises(ValidationError):
        LiveProviderRequirements.model_validate(unapproved_terms)


def test_live_provider_configuration_is_closed_and_carries_no_current_proof() -> None:
    """Keep reusable configuration separate from current rights, qualification, and cloud state."""

    configuration = LiveProviderConfiguration.model_validate(
        {
            "provider_policy": {
                "path": "docs/policies/provider_activation.md",
                "version": "provider-policy-v6",
                "digest": "sha256:" + "a" * 64,
            },
            "selection": {
                "model": "gpt-6.1-sol",
                "market_provider": "massive",
            },
            "model": {
                "account_reference": "owner-selected API project",
                "usage_tier": "Build",
                "terms_confirmation_required": True,
                "intended_use": "owner_only",
                "real_application_prompts_allowed": True,
                "retrieved_finance_tax_context_allowed": True,
                "portfolio_goal_facts_allowed": True,
                "provider_storage_enabled": False,
                "api_training_opt_in_approved": False,
                "default_abuse_monitoring_retention_accepted": True,
                "outbound_data_policy": "approved_finance_context_only",
                "provider_hard_limit_attestation_required": True,
            },
            "market": {
                "provider": "massive",
                "account_reference": "massive:personal",
                "plan": "Stocks Basic",
                "entitlement": "owner-only end-of-day market data",
                "terms_confirmation_required": True,
                "intended_use": "owner_only",
                "display_policy": "owner_only_no_redistribution",
                "retention_policy": "process_local_cache_only",
                "redistribution_allowed": False,
                "durable_provider_cache_allowed": False,
                "outbound_data_policy": "public_symbols_and_date_ranges_only",
                "overage_enabled": False,
            },
            "news": {
                "account_reference": "tavily:Researcher",
                "plan": "Researcher",
                "entitlement": "owner-only public finance-news discovery",
                "terms_confirmation_required": True,
                "intended_use": "owner_only",
                "display_policy": "owner_only_attributed_links_and_bounded_snippets",
                "retention_policy": "process_local_cache_only",
                "personal_financial_context_allowed": False,
                "generated_answers_enabled": False,
                "raw_content_enabled": False,
                "durable_cache_allowed": False,
                "outbound_data_policy": "public_topics_and_security_symbols_only",
                "source_rights_remain_separate": True,
                "pay_as_you_go_enabled": False,
            },
            "operational_limits": {
                "model_requests_per_run": 10,
                "market_requests_per_operation": 5,
                "market_requests_per_minute": 5,
                "news_requests_per_run": 5,
                "news_requests_per_minute": 10,
                "run_deadline_seconds": 180,
                "model_monthly_usd_hard_limit": 20,
                "market_monthly_usd_hard_limit": 0,
                "news_monthly_credits": 1000,
                "news_monthly_usd_hard_limit": 0,
            },
            "secrets": {
                "metadata_owner": "foundation",
                "payload_owner": "operator",
                "model_secret_id": "aifa-staging-openai-api-key",
                "market_secret_id": "aifa-staging-massive-api-key",
                "news_secret_id": "aifa-staging-tavily-api-key",
            },
            "safety": {
                "current_rights_confirmation_required": True,
                "automatic_fallback_allowed": False,
                "feature_entitlement_status": "not_implemented_out_of_scope",
                "qualification_inherited": False,
                "cloud_state_inherited": False,
            },
            "extraction": {
                "source_path": "contracts/providers/live-mode.v1.json",
                "source_digest": "sha256:" + "b" * 64,
                "scope": "configuration_only",
            },
        }
    )

    assert configuration.selection.market_provider == "massive"
    assert configuration.safety.qualification_inherited is False
    assert "target_environment" not in configuration.model_dump(mode="json")
    assert "replication_region" not in configuration.secrets.model_dump(mode="json")
    with pytest.raises(ValidationError):
        LiveProviderConfiguration.model_validate(
            {**configuration.model_dump(mode="json"), "qualification_status": "qualified"}
        )


def test_committed_live_provider_configuration_matches_the_closed_contract() -> None:
    """Keep the reusable configuration checked and version-controlled with deployment contracts."""

    path = REPOSITORY_ROOT / "contracts/deployment/live-provider-configuration.v1.json"
    configuration = LiveProviderConfiguration.model_validate_json(path.read_text(encoding="utf-8"))

    assert configuration.selection.model_provider == "openai"
    assert "target_environment" not in configuration.model_dump(mode="json")
    assert "replication_region" not in configuration.secrets.model_dump(mode="json")
    with pytest.raises(ValidationError):
        LiveProviderConfiguration.model_validate(
            {**configuration.model_dump(mode="json"), "target_environment": "staging"}
        )
    with pytest.raises(ValidationError):
        LiveProviderConfiguration.model_validate(
            {
                **configuration.model_dump(mode="json"),
                "secrets": {
                    **configuration.secrets.model_dump(mode="json"),
                    "replication_region": "us-west1",
                },
            }
        )
