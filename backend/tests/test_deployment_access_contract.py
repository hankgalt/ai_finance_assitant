import json
from pathlib import Path

from ai_finance_assistant.api.app import create_app
from ai_finance_assistant.core.config import Settings
from ai_finance_assistant.identity.models import (
    LOOPBACK_EMAIL,
    LOOPBACK_ISSUER,
    LOOPBACK_SUBJECT,
)
from ai_finance_assistant.persistence.database import APPLICATION_SCHEMA_VERSION


def test_application_access_manifest_matches_runtime_and_frontend_contracts() -> None:
    root = Path(__file__).parents[2]
    manifest = json.loads(
        (root / "contracts/deployment/application-access.v2.json").read_text(encoding="utf-8")
    )
    settings = Settings(mode="test")
    openapi = create_app(settings).openapi()
    vite_config = (root / "frontend/vite.config.ts").read_text(encoding="utf-8")
    session_hook = (root / "frontend/src/hooks/useSession.ts").read_text(encoding="utf-8")

    assert manifest["external_base_path"] == settings.base_path
    assert openapi["servers"] == [{"url": manifest["external_base_path"]}]
    assert 'base: "/finance_assistant/"' in vite_config
    assert "aifa.session.${principalId}" in session_hook
    assert manifest["schema_version"] == "2"
    assert manifest["app_platform"]["principal_claims"] == ["issuer", "subject"]
    assert manifest["app_platform"]["context_contract_version"] == 2
    assert manifest["app_platform"]["context_schema_sha256"] == (
        "76627ccf5c30b4aacfa2fce38b9a369bc46ea418a1ee457b2e53e7a8fad04f53"
    )
    assert manifest["app_platform"]["platform_member_required"] is True
    assert manifest["finance_principals"]["owner_bootstrap"] == {
        "atomic": True,
        "application_handoff_request_requires_readback": False,
        "browser_authenticated_login_required": True,
        "candidate_qualification_requires_readback": True,
        "empty_principal_store_required": True,
        "logout_before_bootstrap": True,
        "maximum_challenge_lifetime_seconds": 600,
        "must_follow_candidate_route_activation": True,
        "one_time_challenge_required": True,
        "operator_command_required": True,
        "provenance": [
            "owner_principal_id",
            "consumed_at",
            "bootstrap_method",
            "platform_integration_bundle_digest",
            "identity_contract_version",
        ],
        "readback_required": True,
        "runtime_request_bootstrap": False,
        "single_use": True,
    }
    assert manifest["historical_iap_compatibility"]["contract"] == (
        "contracts/deployment/application-access.v1.json"
    )
    assert manifest["historical_iap_compatibility"]["runtime_adapter_retained"] is True
    assert manifest["local_development"] == {
        "mode": "loopback_development",
        "allowed_hosts": ["127.0.0.1", "::1", "localhost"],
        "issuer": LOOPBACK_ISSUER,
        "subject": LOOPBACK_SUBJECT,
        "email": LOOPBACK_EMAIL,
        "role": "owner",
        "external_base_path": settings.base_path,
    }
    assert manifest["authoritative_schema_version"] == APPLICATION_SCHEMA_VERSION
    assert manifest["deployed_store_initialization"] == "empty"
