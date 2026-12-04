"""Explicit operator entry point for browser-authenticated initial-owner bootstrap."""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import Field, SecretStr

from ai_finance_assistant.core.diagnostics import (
    UnexpectedApplicationError,
    record_unexpected,
)
from ai_finance_assistant.identity.challenge_secret import (
    OwnerBootstrapChallengeError,
    load_owner_bootstrap_challenge,
)
from ai_finance_assistant.identity.models import PrincipalRole, PrincipalStatus
from ai_finance_assistant.identity.repositories import PrincipalRepository
from ai_finance_assistant.persistence.cli import configured_database
from ai_finance_assistant.persistence.config import PersistenceOperatorSettings
from ai_finance_assistant.persistence.database import MigrationError


class DeployedPrincipalBootstrapSettings(PersistenceOperatorSettings):
    """Managed-state inputs injected only into the in-network bootstrap job."""

    app_platform_integration_bundle_digest: str = Field(
        min_length=71,
        max_length=71,
        pattern=r"^sha256:[0-9a-f]{64}$",
    )
    owner_bootstrap_challenge_secret_resource: str = Field(
        pattern=(
            r"^projects/[a-z][a-z0-9-]{4,28}[a-z0-9]/secrets/"
            r"finance-staging-owner-bootstrap-challenge/versions/latest$"
        )
    )


def _owner_readback(
    repository: PrincipalRepository,
    *,
    backend: str,
    expected_bundle_digest: str,
) -> dict[str, Any] | None:
    """Return bounded consumed-owner state or ``None`` while bootstrap is pending."""

    readback = repository.owner_bootstrap_readback()
    if readback is None:
        return None
    if readback.platform_integration_bundle_digest != expected_bundle_digest:
        raise RuntimeError("owner bootstrap bundle readback mismatch")
    principal = repository.get(readback.owner_principal_id)
    if (
        principal is None
        or principal.role != PrincipalRole.OWNER
        or principal.status != PrincipalStatus.ACTIVE
    ):
        raise RuntimeError("owner bootstrap Principal readback failed")
    return {
        "backend": backend,
        "bootstrap": "consumed",
        "bootstrap_method": readback.bootstrap_method,
        "consumed_at": readback.consumed_at.isoformat(),
        "display_email_present": principal.email is not None,
        "identity_contract_version": readback.identity_contract_version,
        "platform_integration_bundle_digest": readback.platform_integration_bundle_digest,
        "principal_id": principal.principal_id,
        "role": principal.role.value,
        "status": principal.status.value,
    }


def bootstrap_owner_deployed(
    settings: DeployedPrincipalBootstrapSettings,
    *,
    now: datetime | None = None,
    on_armed: Callable[[], None] = lambda: None,
    challenge_loader: Callable[[str], SecretStr] = load_owner_bootstrap_challenge,
    sleep: Callable[[float], None] = time.sleep,
    monotonic: Callable[[], float] = time.monotonic,
    wait_timeout_seconds: float = 600.0,
) -> dict[str, Any]:
    """Arm and observe the owner bootstrap from the deployed database network."""

    if wait_timeout_seconds <= 0 or wait_timeout_seconds > 600:
        raise ValueError("owner bootstrap wait timeout must be between 0 and 600 seconds")
    expected_bundle_digest = settings.app_platform_integration_bundle_digest
    observed = now or datetime.now(UTC)
    database = configured_database(settings)
    try:
        if database.schema_version() != database.expected_version:
            raise MigrationError("Application schema is not ready for owner bootstrap.")
        repository = PrincipalRepository(database)
        existing = _owner_readback(
            repository,
            backend=settings.storage_backend,
            expected_bundle_digest=expected_bundle_digest,
        )
        if existing is not None:
            return existing
        challenge = challenge_loader(
            settings.owner_bootstrap_challenge_secret_resource
        ).get_secret_value()
        repository.begin_platform_owner_bootstrap(
            challenge=challenge,
            integration_bundle_digest=expected_bundle_digest,
            expires_at=observed + timedelta(minutes=10),
            now=observed,
        )
        on_armed()
        deadline = monotonic() + wait_timeout_seconds
        while True:
            result = _owner_readback(
                repository,
                backend=settings.storage_backend,
                expected_bundle_digest=expected_bundle_digest,
            )
            if result is not None:
                return result
            if monotonic() >= deadline:
                raise TimeoutError("owner bootstrap browser confirmation timed out")
            sleep(0.25)
    finally:
        database.close()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("deployed-bootstrap-owner",))
    parser.add_argument("--wait-timeout-seconds", type=float, default=600.0)
    arguments = parser.parse_args(argv)
    try:
        result = bootstrap_owner_deployed(
            DeployedPrincipalBootstrapSettings(),
            wait_timeout_seconds=arguments.wait_timeout_seconds,
            on_armed=lambda: print("FINANCE_OWNER_BOOTSTRAP_ARMED", flush=True),
        )
    except OwnerBootstrapChallengeError as error:
        print(f"Finance owner bootstrap refused: {error}", file=sys.stderr)
        return 2
    except UnexpectedApplicationError as error:
        print(str(error), file=sys.stderr)
        return 3
    except Exception as error:
        unexpected = record_unexpected(
            error,
            component="deployed-owner-bootstrap",
            operation="entrypoint",
        )
        print(str(unexpected), file=sys.stderr)
        return 3
    print("FINANCE_OWNER_BOOTSTRAP_RESULT " + json.dumps(result, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
