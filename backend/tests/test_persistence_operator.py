"""Persistence operator entry-point and diagnostic behavior."""

from __future__ import annotations

from pathlib import Path

import pytest

from ai_finance_assistant.persistence import cli
from ai_finance_assistant.persistence.config import PersistenceOperatorSettings


def test_verify_refusal_is_bounded_and_expected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Return the documented expected code without an unexpected diagnostic or traceback."""

    settings = PersistenceOperatorSettings(storage_path=tmp_path / "unready.sqlite3")
    monkeypatch.setattr(cli, "PersistenceOperatorSettings", lambda: settings)

    assert cli.main(["verify"]) == 2

    error = capsys.readouterr().err
    assert "Managed schema verification failed" in error
    assert "unexpected_error" not in error
    assert "Traceback" not in error


def test_verify_unexpected_failure_is_recorded_once_without_raw_detail(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Classify an unowned adapter exception at the entry point with one safe diagnostic."""

    settings = PersistenceOperatorSettings(storage_path=tmp_path / "unexpected.sqlite3")
    monkeypatch.setattr(cli, "PersistenceOperatorSettings", lambda: settings)

    def fail_database(_settings: object) -> object:
        """Raise one synthetic unexpected adapter error without external access."""

        raise RuntimeError("raw-private-database-detail")

    monkeypatch.setattr(cli, "configured_database", fail_database)
    monkeypatch.delenv("FA_DEBUG", raising=False)

    assert cli.main(["verify"]) == 1

    error = capsys.readouterr().err
    assert error.count('"event":"unexpected_error"') == 1
    assert "diagnostic_id=" in error
    assert "raw-private-database-detail" not in error
    assert "Traceback" not in error
