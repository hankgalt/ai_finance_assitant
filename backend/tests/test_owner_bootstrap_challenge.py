"""Runtime-only Secret Manager access for the one-use owner-bootstrap challenge."""

from __future__ import annotations

from collections.abc import Mapping
from types import SimpleNamespace
from typing import Any

import pytest

from ai_finance_assistant.core.diagnostics import UnexpectedApplicationError
from ai_finance_assistant.identity.challenge_secret import (
    OwnerBootstrapChallengeError,
    load_owner_bootstrap_challenge,
)

RESOURCE = (
    "projects/finance-app-staging/secrets/finance-staging-owner-bootstrap-challenge/versions/latest"
)
CHALLENGE = b"bootstrap-token-0123456789abcdefghijklmnop"


class FakeSecretManagerClient:
    """Return one bounded response or raise one injected provider exception."""

    def __init__(self, *, data: bytes = CHALLENGE, checksum: int | None = None) -> None:
        self.data = data
        self.checksum = 3416311567 if checksum is None else checksum
        self.requests: list[tuple[dict[str, str], float]] = []
        self.error: Exception | None = None

    def __enter__(self) -> FakeSecretManagerClient:
        return self

    def __exit__(self, *arguments: object) -> None:
        del arguments

    def access_secret_version(
        self,
        *,
        request: Mapping[str, str],
        timeout: float,
    ) -> Any:
        self.requests.append((dict(request), timeout))
        if self.error is not None:
            raise self.error
        return SimpleNamespace(payload=SimpleNamespace(data=self.data, data_crc32c=self.checksum))


def test_runtime_loader_returns_only_an_integrity_checked_challenge() -> None:
    client = FakeSecretManagerClient()

    challenge = load_owner_bootstrap_challenge(RESOURCE, client_factory=lambda: client)

    assert challenge.get_secret_value() == CHALLENGE.decode("utf-8")
    assert client.requests == [({"name": RESOURCE}, 10.0)]


def test_runtime_loader_rejects_corrupted_secret_payload() -> None:
    client = FakeSecretManagerClient(checksum=1)

    with pytest.raises(OwnerBootstrapChallengeError, match="integrity"):
        load_owner_bootstrap_challenge(RESOURCE, client_factory=lambda: client)


def test_runtime_loader_records_unexpected_provider_errors_once(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("FA_DEBUG", raising=False)
    client = FakeSecretManagerClient()
    client.error = RuntimeError("private provider failure")

    with pytest.raises(UnexpectedApplicationError):
        load_owner_bootstrap_challenge(RESOURCE, client_factory=lambda: client)

    output = capsys.readouterr().err
    assert output.count('"event":"unexpected_error"') == 1
    assert "private provider failure" not in output
