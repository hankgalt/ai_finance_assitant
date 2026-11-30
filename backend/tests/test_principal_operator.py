"""Finance-owned Application Principal operator behavior."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from ai_finance_assistant.identity.models import (
    PrincipalRole,
    VerifiedIdentity,
    derive_principal_id,
)
from ai_finance_assistant.identity.operator import (
    PrincipalBootstrapSettings,
    bootstrap_owner,
    main,
)
from ai_finance_assistant.identity.repositories import PrincipalRepository
from ai_finance_assistant.persistence.database import SQLiteDatabase

ISSUER = "https://apps-staging.comfforts.com/_platform"
SUBJECT = "platform-owner-subject"
NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
REPO_ROOT = Path(__file__).resolve().parents[2]


def test_explicit_operator_bootstraps_and_reads_back_one_owner(tmp_path: Path) -> None:
    path = tmp_path / "operator-bootstrap.sqlite3"
    database = SQLiteDatabase(path)
    database.migrate()
    database.close()
    settings = PrincipalBootstrapSettings(
        storage_path=path,
        app_platform_issuer=ISSUER,
        app_platform_owner_subject=SUBJECT,
        app_platform_owner_display_email=" Owner@Example.com ",
    )

    result = bootstrap_owner(settings, now=NOW)

    assert result == {
        "backend": "sqlite",
        "bootstrap": "consumed",
        "display_email_present": True,
        "principal_id": derive_principal_id(ISSUER, SUBJECT),
        "role": "owner",
        "status": "active",
    }


def test_explicit_operator_refuses_replay_after_marker_is_consumed(tmp_path: Path) -> None:
    path = tmp_path / "operator-replay.sqlite3"
    database = SQLiteDatabase(path)
    database.migrate()
    database.close()
    settings = PrincipalBootstrapSettings(
        storage_path=path,
        app_platform_issuer=ISSUER,
        app_platform_owner_subject=SUBJECT,
    )
    bootstrap_owner(settings, now=NOW)

    with pytest.raises(RuntimeError, match="already been consumed"):
        bootstrap_owner(settings, now=NOW)


def test_explicit_operator_refuses_a_nonempty_principal_store(tmp_path: Path) -> None:
    path = tmp_path / "operator-nonempty.sqlite3"
    database = SQLiteDatabase(path)
    database.migrate()
    PrincipalRepository(database).provision_platform_identity(
        VerifiedIdentity(issuer=ISSUER, subject="existing-subject"),
        role=PrincipalRole.VIEWER,
        now=NOW,
    )
    database.close()
    settings = PrincipalBootstrapSettings(
        storage_path=path,
        app_platform_issuer=ISSUER,
        app_platform_owner_subject=SUBJECT,
    )

    with pytest.raises(RuntimeError, match="requires an empty Principal store"):
        bootstrap_owner(settings, now=NOW)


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
    database.close()
    settings = PrincipalBootstrapSettings(
        storage_path=path,
        app_platform_issuer=ISSUER,
        app_platform_owner_subject=SUBJECT,
    )

    with pytest.raises(RuntimeError, match="readback failed"):
        bootstrap_owner(settings, now=NOW)

    database = SQLiteDatabase(path)
    with database.transaction() as connection:
        connection.execute("DROP TRIGGER suppress_owner_readback")
    database.close()
    assert bootstrap_owner(settings, now=NOW)["bootstrap"] == "consumed"


def test_makefile_exposes_only_the_explicit_owner_bootstrap_command() -> None:
    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")

    assert "bootstrap-owner:" in makefile
    assert "uv run python -m ai_finance_assistant.identity.operator bootstrap-owner" in makefile
    assert "principal-add:" not in makefile


def test_bootstrap_owner_cli_emits_bounded_readback_without_subject(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = tmp_path / "operator-cli.sqlite3"
    database = SQLiteDatabase(path)
    database.migrate()
    database.close()
    monkeypatch.setenv("AIFA_STORAGE_PATH", str(path))
    monkeypatch.setenv("AIFA_APP_PLATFORM_ISSUER", ISSUER)
    monkeypatch.setenv("AIFA_APP_PLATFORM_OWNER_SUBJECT", SUBJECT)
    monkeypatch.delenv("AIFA_APP_PLATFORM_OWNER_DISPLAY_EMAIL", raising=False)

    assert main(["bootstrap-owner"]) == 0

    output = capsys.readouterr().out
    assert SUBJECT not in output
    assert json.loads(output) == {
        "backend": "sqlite",
        "bootstrap": "consumed",
        "display_email_present": False,
        "principal_id": derive_principal_id(ISSUER, SUBJECT),
        "role": "owner",
        "status": "active",
    }
