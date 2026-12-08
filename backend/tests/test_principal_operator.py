"""Finance-owned Application Principal operator behavior."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from ai_finance_assistant.identity.models import VerifiedIdentity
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
    target = makefile.split("bootstrap-owner:", maxsplit=1)[1].split("\n\n", maxsplit=1)[0]
    assert "DEPLOYMENT_ID" not in target
    assert "principal-add:" not in makefile


def test_standalone_owner_bootstrap_does_not_require_platform_bundle_provenance(
    tmp_path: Path,
) -> None:
    database = SQLiteDatabase(tmp_path / "standalone-owner.sqlite3")
    database.migrate()
    repository = PrincipalRepository(database)
    repository.begin_platform_owner_bootstrap(
        challenge=BOOTSTRAP_TOKEN,
        expires_at=NOW + timedelta(minutes=5),
        now=NOW,
    )

    principal = repository.bootstrap_platform_owner(
        VerifiedIdentity(issuer=ISSUER, subject=SUBJECT),
        challenge=BOOTSTRAP_TOKEN,
        now=NOW + timedelta(seconds=1),
    )
    readback = repository.owner_bootstrap_readback()
    database.close()

    assert readback is not None
    assert readback.owner_principal_id == principal.principal_id
    assert readback.platform_integration_bundle_digest is None
