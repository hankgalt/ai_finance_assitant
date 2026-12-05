"""Runtime configuration invariants that must fail before service initialization."""

import pytest
from pydantic import SecretStr, ValidationError

from ai_finance_assistant.core.config import Settings
from ai_finance_assistant.frontend_runtime import FrontendRuntimeSettings

PLATFORM_ISSUER = "https://apps-staging.comfforts.com/_platform"
PLATFORM_AUDIENCE = "urn:comfforts:app-platform:audience:finance-assistant"
PLATFORM_JWKS_URI = "https://apps-staging.comfforts.com/.well-known/jwks.json"


def test_runtime_rejects_a_stale_application_schema_pin() -> None:
    with pytest.raises(ValidationError, match="runtime storage schema version must be 6"):
        Settings(storage_expected_schema_version=3)


def test_owner_bootstrap_protocol_marker_loads_from_cloud_run_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AIFA_OWNER_BOOTSTRAP_PROTOCOL_VERSION", "2")

    settings = Settings(
        _env_file=None,
        workflow_id="test",
        otel_service_name="test",
        langsmith_project="test",
    )

    assert settings.owner_bootstrap_protocol_version == "2"


def test_app_platform_identity_requires_exact_finance_origin_and_audience() -> None:
    settings = Settings(
        mode="test",
        identity_mode="app_platform",
        app_platform_issuer=PLATFORM_ISSUER,
        app_platform_audience=PLATFORM_AUDIENCE,
        app_platform_jwks_uri=PLATFORM_JWKS_URI,
    )
    frontend = FrontendRuntimeSettings(
        app_platform_issuer=PLATFORM_ISSUER,
        app_platform_audience=PLATFORM_AUDIENCE,
        app_platform_jwks_uri=PLATFORM_JWKS_URI,
    )

    assert settings.identity_mode == "app_platform"
    assert not hasattr(settings, "app_platform_owner_bootstrap_enabled")
    assert frontend.app_platform_audience == PLATFORM_AUDIENCE


@pytest.mark.parametrize(
    ("override", "message"),
    [
        ({"app_platform_issuer": "http://apps-staging.comfforts.com/_platform"}, "HTTPS"),
        (
            {"app_platform_jwks_uri": "https://keys.example/.well-known/jwks.json"},
            "one exact HTTPS origin",
        ),
        (
            {"app_platform_audience": "urn:comfforts:app-platform:audience:other"},
            "Finance application audience",
        ),
    ],
)
def test_app_platform_identity_rejects_substituted_endpoints_and_audience(
    override: dict[str, object],
    message: str,
) -> None:
    values: dict[str, object] = {
        "mode": "test",
        "identity_mode": "app_platform",
        "app_platform_issuer": PLATFORM_ISSUER,
        "app_platform_audience": PLATFORM_AUDIENCE,
        "app_platform_jwks_uri": PLATFORM_JWKS_URI,
    }
    values.update(override)

    with pytest.raises(ValidationError, match=message):
        Settings.model_validate(values)
    with pytest.raises(ValidationError, match=message):
        FrontendRuntimeSettings.model_validate(values)


def test_production_requires_managed_storage_and_operator_migrations() -> None:
    settings = Settings(
        mode="production",
        host="0.0.0.0",
        identity_mode="iap",
        iap_audience="/projects/123/global/backendServices/456",
        iap_owner_email="owner@example.com",
        storage_backend="postgres",
        postgres_dsn=SecretStr("postgresql://runtime.invalid/application"),
        storage_migration_mode="verify_only",
        retention_execution_mode="scheduled",
        qdrant_url="https://qdrant.invalid",
        qdrant_api_key=SecretStr("not-a-real-key"),
        response_cache_adapter="disabled",
    )

    assert settings.storage_backend == "postgres"
    assert settings.storage_migration_mode == "verify_only"
    assert settings.retention_execution_mode == "scheduled"


@pytest.mark.parametrize(
    ("override", "message"),
    [
        ({"storage_backend": "sqlite", "postgres_dsn": None}, "requires PostgreSQL"),
        ({"storage_migration_mode": "auto"}, "without applying DDL"),
        ({"retention_execution_mode": "startup"}, "scheduled job"),
        ({"response_cache_adapter": "in_memory"}, "response cache is disabled"),
    ],
)
def test_production_rejects_unapproved_runtime_state_modes(
    override: dict[str, object],
    message: str,
) -> None:
    values: dict[str, object] = {
        "mode": "production",
        "host": "0.0.0.0",
        "identity_mode": "iap",
        "iap_audience": "/projects/123/global/backendServices/456",
        "iap_owner_email": "owner@example.com",
        "storage_backend": "postgres",
        "postgres_dsn": SecretStr("postgresql://runtime.invalid/application"),
        "storage_migration_mode": "verify_only",
        "retention_execution_mode": "scheduled",
        "qdrant_url": "https://qdrant.invalid",
        "qdrant_api_key": SecretStr("not-a-real-key"),
        "response_cache_adapter": "disabled",
    }
    values.update(override)

    with pytest.raises(ValidationError, match=message):
        Settings.model_validate(values)
