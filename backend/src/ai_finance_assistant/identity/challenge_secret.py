"""Retrieve the one-use owner-bootstrap challenge from Secret Manager at job runtime."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from typing import Any, Protocol, Self, cast

import google_crc32c
from google.api_core.exceptions import GoogleAPICallError
from google.cloud import secretmanager
from pydantic import SecretStr

from ai_finance_assistant.core.diagnostics import (
    UnexpectedApplicationError,
    record_unexpected,
)

_RESOURCE_PATTERN = re.compile(
    r"^projects/[a-z][a-z0-9-]{4,28}[a-z0-9]/secrets/"
    r"finance-staging-owner-bootstrap-challenge/versions/latest$"
)
_CHALLENGE_PATTERN = re.compile(r"^[A-Za-z0-9._~-]{32,512}$")


class OwnerBootstrapChallengeError(RuntimeError):
    """The exact temporary owner-bootstrap challenge could not be retrieved safely."""


class SecretManagerClient(Protocol):
    """Narrow generated-client interface used by the one-shot bootstrap job."""

    def __enter__(self) -> Self: ...

    def __exit__(self, *arguments: object) -> object: ...

    def access_secret_version(
        self,
        *,
        request: Mapping[str, str],
        timeout: float,
    ) -> Any: ...


class Crc32cChecksum(Protocol):
    """Typed projection of the extension module's checksum object."""

    def update(self, value: bytes) -> None: ...

    def hexdigest(self) -> bytes: ...


def _client() -> SecretManagerClient:
    return cast(SecretManagerClient, secretmanager.SecretManagerServiceClient())


def load_owner_bootstrap_challenge(
    resource: str,
    *,
    client_factory: Callable[[], SecretManagerClient] = _client,
) -> SecretStr:
    """Access, integrity-check, and constrain the exact latest temporary challenge."""

    if _RESOURCE_PATTERN.fullmatch(resource) is None:
        raise OwnerBootstrapChallengeError("owner-bootstrap challenge resource is invalid")
    try:
        with client_factory() as client:
            response = client.access_secret_version(
                request={"name": resource},
                timeout=10.0,
            )
    except OwnerBootstrapChallengeError:
        raise
    except GoogleAPICallError as error:
        raise OwnerBootstrapChallengeError(
            "owner-bootstrap challenge version is unavailable"
        ) from error
    except UnexpectedApplicationError:
        raise
    except Exception as error:
        unexpected = record_unexpected(
            error,
            component="owner-bootstrap-challenge",
            operation="access-secret-version",
        )
        raise unexpected from error

    try:
        payload = response.payload
        data = payload.data
        expected_checksum = payload.data_crc32c
    except (AttributeError, TypeError) as error:
        raise OwnerBootstrapChallengeError(
            "owner-bootstrap challenge response is invalid"
        ) from error
    if (
        not isinstance(data, bytes)
        or isinstance(expected_checksum, bool)
        or not isinstance(expected_checksum, int)
        or not 32 <= len(data) <= 512
    ):
        raise OwnerBootstrapChallengeError("owner-bootstrap challenge response is invalid")
    checksum_factory = cast(Callable[[], Crc32cChecksum], google_crc32c.Checksum)
    checksum = checksum_factory()
    checksum.update(data)
    if int(checksum.hexdigest(), 16) != expected_checksum:
        raise OwnerBootstrapChallengeError("owner-bootstrap challenge integrity check failed")
    try:
        challenge = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise OwnerBootstrapChallengeError(
            "owner-bootstrap challenge response is invalid"
        ) from error
    if _CHALLENGE_PATTERN.fullmatch(challenge) is None:
        raise OwnerBootstrapChallengeError("owner-bootstrap challenge response is invalid")
    return SecretStr(challenge)
