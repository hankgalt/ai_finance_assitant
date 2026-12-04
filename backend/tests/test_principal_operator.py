"""Finance-owned Application Principal operator behavior."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import SecretStr

from ai_finance_assistant.identity.models import (
    VerifiedIdentity,
    derive_principal_id,
)
from ai_finance_assistant.identity.operator import (
    DeployedPrincipalBootstrapSettings,
    bootstrap_owner_deployed,
)
from ai_finance_assistant.identity.repositories import PrincipalRepository
from ai_finance_assistant.persistence.database import SQLiteDatabase

ISSUER = "https://apps-staging.comfforts.com/_platform"
SUBJECT = "platform-owner-subject"
NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
REPO_ROOT = Path(__file__).resolve().parents[2]
INTEGRATION_BUNDLE_DIGEST = (
    "sha256:e9c0eb6534f62aaef2ad043e88f861d0d8de6c0d4745680ccdd492e9c1c50e03"
)
BOOTSTRAP_TOKEN = "bootstrap-token-0123456789abcdefghijklmnop"
CHALLENGE_RESOURCE = (
    "projects/finance-app-staging/secrets/finance-staging-owner-bootstrap-challenge/versions/latest"
)


def test_deployed_operator_arms_managed_state_and_returns_bounded_readback(
    tmp_path: Path,
) -> None:
    """The in-network job, not the operator laptop, owns the database write and readback."""

    path = tmp_path / "deployed-bootstrap.sqlite3"
    database = SQLiteDatabase(path)
    database.migrate()
    database.close()
    settings = DeployedPrincipalBootstrapSettings(
        storage_path=path,
        app_platform_integration_bundle_digest=INTEGRATION_BUNDLE_DIGEST,
        owner_bootstrap_challenge_secret_resource=CHALLENGE_RESOURCE,
    )
    armed: list[str] = []
    accessed: list[str] = []

    def load_challenge(resource: str) -> SecretStr:
        accessed.append(resource)
        return SecretStr(BOOTSTRAP_TOKEN)

    def complete_after_arm() -> None:
        armed.append("armed")
        browser_database = SQLiteDatabase(path)
        PrincipalRepository(browser_database).bootstrap_platform_owner(
            VerifiedIdentity(issuer=ISSUER, subject=SUBJECT),
            challenge=BOOTSTRAP_TOKEN,
            now=NOW + timedelta(seconds=1),
        )
        browser_database.close()

    result = bootstrap_owner_deployed(
        settings,
        now=NOW,
        on_armed=complete_after_arm,
        challenge_loader=load_challenge,
    )

    assert armed == ["armed"]
    assert accessed == [CHALLENGE_RESOURCE]
    assert result == {
        "backend": "sqlite",
        "bootstrap": "consumed",
        "bootstrap_method": "app_platform_authenticated_login",
        "consumed_at": (NOW + timedelta(seconds=1)).isoformat(),
        "display_email_present": False,
        "identity_contract_version": 2,
        "platform_integration_bundle_digest": INTEGRATION_BUNDLE_DIGEST,
        "principal_id": derive_principal_id(ISSUER, SUBJECT),
        "role": "owner",
        "status": "active",
    }


def test_deployed_operator_replay_reads_consumed_owner_without_rearming(
    tmp_path: Path,
) -> None:
    """A lost local result can recover bounded durable readback without reopening bootstrap."""

    path = tmp_path / "deployed-bootstrap-replay.sqlite3"
    database = SQLiteDatabase(path)
    database.migrate()
    repository = PrincipalRepository(database)
    repository.begin_platform_owner_bootstrap(
        challenge=BOOTSTRAP_TOKEN,
        integration_bundle_digest=INTEGRATION_BUNDLE_DIGEST,
        expires_at=NOW + timedelta(minutes=5),
        now=NOW,
    )
    repository.bootstrap_platform_owner(
        VerifiedIdentity(issuer=ISSUER, subject=SUBJECT),
        challenge=BOOTSTRAP_TOKEN,
        now=NOW + timedelta(seconds=1),
    )
    database.close()
    settings = DeployedPrincipalBootstrapSettings(
        storage_path=path,
        app_platform_integration_bundle_digest=INTEGRATION_BUNDLE_DIGEST,
        owner_bootstrap_challenge_secret_resource=CHALLENGE_RESOURCE,
    )

    result = bootstrap_owner_deployed(
        settings,
        now=NOW + timedelta(seconds=2),
        on_armed=lambda: pytest.fail("a consumed bootstrap must not be armed again"),
        challenge_loader=lambda _resource: pytest.fail(
            "a consumed bootstrap must not access Secret Manager"
        ),
    )

    assert result["principal_id"] == derive_principal_id(ISSUER, SUBJECT)
    assert result["platform_integration_bundle_digest"] == INTEGRATION_BUNDLE_DIGEST


def test_explicit_operator_rolls_back_when_exact_readback_fails(tmp_path: Path) -> None:
    path = tmp_path / "operator-readback.sqlite3"
    database = SQLiteDatabase(path)
    database.migrate()
    with database.transaction() as connection:
        connection.execute(
            "CREATE TRIGGER suppress_owner_readback "
            "BEFORE UPDATE OF owner_principal_id ON principal_bootstrap_state "
            "BEGIN SELECT RAISE(IGNORE); END"
        )
    repository = PrincipalRepository(database)
    repository.begin_platform_owner_bootstrap(
        challenge=BOOTSTRAP_TOKEN,
        integration_bundle_digest=INTEGRATION_BUNDLE_DIGEST,
        expires_at=NOW + timedelta(minutes=5),
        now=NOW,
    )

    with pytest.raises(RuntimeError, match="readback failed"):
        repository.bootstrap_platform_owner(
            VerifiedIdentity(issuer=ISSUER, subject=SUBJECT),
            challenge=BOOTSTRAP_TOKEN,
            now=NOW + timedelta(seconds=1),
        )

    with database.transaction() as connection:
        connection.execute("DROP TRIGGER suppress_owner_readback")
    repository.bootstrap_platform_owner(
        VerifiedIdentity(issuer=ISSUER, subject=SUBJECT),
        challenge=BOOTSTRAP_TOKEN,
        now=NOW + timedelta(seconds=2),
    )
    readback = repository.owner_bootstrap_readback()
    database.close()
    assert readback is not None
    assert readback.bootstrap_method == "app_platform_authenticated_login"


def test_makefile_exposes_only_the_explicit_owner_bootstrap_command() -> None:
    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")

    assert "bootstrap-owner:" in makefile
    assert "finance_assistant_infrastructure.owner_bootstrap_operator" in makefile
    assert '--deployment-id "$(DEPLOYMENT_ID)"' in makefile
    assert "principal-add:" not in makefile
