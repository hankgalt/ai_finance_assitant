"""Finance-owned Application Principal operator behavior."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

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
INTEGRATION_BUNDLE = (
    REPO_ROOT
    / "backend/data/qualification/deployment/app-platform"
    / "platform-integration-bundle.staging.synthetic.v3.json"
)
INTEGRATION_BUNDLE_DIGEST = (
    "sha256:e9c0eb6534f62aaef2ad043e88f861d0d8de6c0d4745680ccdd492e9c1c50e03"
)
BOOTSTRAP_TOKEN = "bootstrap-token-0123456789abcdefghijklmnop"


def test_explicit_operator_opens_browser_bootstrap_and_returns_bounded_readback(
    tmp_path: Path,
) -> None:
    path = tmp_path / "operator-bootstrap.sqlite3"
    database = SQLiteDatabase(path)
    database.migrate()
    database.close()
    settings = PrincipalBootstrapSettings(storage_path=path)
    opened: list[str] = []

    def complete_from_browser(url: str) -> bool:
        opened.append(url)
        parsed = urlsplit(url)
        return_to = parse_qs(parsed.query)["return_to"][0]
        bootstrap_token = parse_qs(urlsplit(return_to).query)["bootstrap_token"][0]
        browser_database = SQLiteDatabase(path)
        PrincipalRepository(browser_database).bootstrap_platform_owner(
            VerifiedIdentity(issuer=ISSUER, subject=SUBJECT),
            challenge=bootstrap_token,
            now=NOW + timedelta(seconds=1),
        )
        browser_database.close()
        return True

    result = bootstrap_owner(
        settings,
        integration_bundle=INTEGRATION_BUNDLE,
        expected_bundle_digest=INTEGRATION_BUNDLE_DIGEST,
        now=NOW,
        challenge=BOOTSTRAP_TOKEN,
        open_browser=complete_from_browser,
    )

    assert len(opened) == 1
    parsed = urlsplit(opened[0])
    assert f"{parsed.scheme}://{parsed.netloc}{parsed.path}" == (
        "https://apps-staging.comfforts.com/_platform/logout"
    )
    return_to = parse_qs(parsed.query)["return_to"][0]
    assert urlsplit(return_to).path == "/finance_assistant/api/v1/identity/bootstrap-owner"
    assert parse_qs(urlsplit(return_to).query) == {"bootstrap_token": [BOOTSTRAP_TOKEN]}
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


def test_explicit_operator_refuses_replay_after_marker_is_consumed(tmp_path: Path) -> None:
    path = tmp_path / "operator-replay.sqlite3"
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
    settings = PrincipalBootstrapSettings(storage_path=path)

    with pytest.raises(RuntimeError, match="already been consumed"):
        bootstrap_owner(
            settings,
            integration_bundle=INTEGRATION_BUNDLE,
            expected_bundle_digest=INTEGRATION_BUNDLE_DIGEST,
            now=NOW + timedelta(seconds=2),
            challenge="replacement-token-0123456789abcdefghijklmnop",
            open_browser=lambda _: True,
        )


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
    settings = PrincipalBootstrapSettings(storage_path=path)

    with pytest.raises(RuntimeError, match="requires an empty Principal store"):
        bootstrap_owner(
            settings,
            integration_bundle=INTEGRATION_BUNDLE,
            expected_bundle_digest=INTEGRATION_BUNDLE_DIGEST,
            now=NOW,
            challenge=BOOTSTRAP_TOKEN,
            open_browser=lambda _: True,
        )


def test_explicit_operator_rejects_an_unbounded_wait_before_arming_state(
    tmp_path: Path,
) -> None:
    path = tmp_path / "operator-timeout.sqlite3"
    database = SQLiteDatabase(path)
    database.migrate()
    database.close()

    with pytest.raises(ValueError, match="wait timeout"):
        bootstrap_owner(
            PrincipalBootstrapSettings(storage_path=path),
            integration_bundle=INTEGRATION_BUNDLE,
            expected_bundle_digest=INTEGRATION_BUNDLE_DIGEST,
            wait_timeout_seconds=601,
            open_browser=lambda _: True,
        )

    database = SQLiteDatabase(path)
    assert PrincipalRepository(database).owner_bootstrap_readback() is None
    with database.read() as connection:
        state = connection.execute(
            "SELECT challenge_digest FROM principal_bootstrap_state WHERE singleton = 1"
        ).fetchone()
    database.close()
    assert state is not None
    assert state["challenge_digest"] is None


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
    assert "uv run python -m ai_finance_assistant.identity.operator bootstrap-owner" in makefile
    assert '--integration-bundle "$(INTEGRATION_BUNDLE)"' in makefile
    assert '--expected-bundle-digest "$(INTEGRATION_BUNDLE_DIGEST)"' in makefile
    assert "principal-add:" not in makefile


def test_bootstrap_owner_cli_emits_bounded_readback_without_subject(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = tmp_path / "operator-cli.sqlite3"
    monkeypatch.setenv("AIFA_STORAGE_PATH", str(path))
    observed: dict[str, object] = {}
    expected = {
        "backend": "sqlite",
        "bootstrap": "consumed",
        "bootstrap_method": "app_platform_authenticated_login",
        "consumed_at": NOW.isoformat(),
        "display_email_present": False,
        "identity_contract_version": 2,
        "platform_integration_bundle_digest": INTEGRATION_BUNDLE_DIGEST,
        "principal_id": derive_principal_id(ISSUER, SUBJECT),
        "role": "owner",
        "status": "active",
    }

    def fake_bootstrap(
        settings: PrincipalBootstrapSettings,
        **kwargs: object,
    ) -> dict[str, object]:
        observed["storage_path"] = settings.storage_path
        observed.update(kwargs)
        return expected

    monkeypatch.setattr(
        "ai_finance_assistant.identity.operator.bootstrap_owner",
        fake_bootstrap,
    )

    assert (
        main(
            [
                "bootstrap-owner",
                "--integration-bundle",
                str(INTEGRATION_BUNDLE),
                "--expected-bundle-digest",
                INTEGRATION_BUNDLE_DIGEST,
            ]
        )
        == 0
    )

    output = capsys.readouterr().out
    assert SUBJECT not in output
    assert json.loads(output) == expected
    assert observed["storage_path"] == path
    assert observed["integration_bundle"] == INTEGRATION_BUNDLE
    assert observed["expected_bundle_digest"] == INTEGRATION_BUNDLE_DIGEST
    assert "app_platform_owner_subject" not in PrincipalBootstrapSettings.model_fields
    assert "app_platform_owner_display_email" not in PrincipalBootstrapSettings.model_fields
