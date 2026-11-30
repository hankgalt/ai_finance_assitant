"""Explicit operator entry point for browser-authenticated initial-owner bootstrap."""

from __future__ import annotations

import argparse
import json
import secrets
import time
import webbrowser
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode

from ai_finance_assistant.deployment.app_platform import consume_platform_integration_bundle
from ai_finance_assistant.identity.models import PrincipalRole, PrincipalStatus
from ai_finance_assistant.identity.repositories import PrincipalRepository
from ai_finance_assistant.persistence.cli import configured_database
from ai_finance_assistant.persistence.config import PersistenceOperatorSettings
from ai_finance_assistant.persistence.database import MigrationError

_BOOTSTRAP_ROUTE_SUFFIX = "/api/v1/identity/bootstrap-owner"


class PrincipalBootstrapSettings(PersistenceOperatorSettings):
    """Persistence configuration for the deliberate initial-owner operation."""


def bootstrap_owner(
    settings: PrincipalBootstrapSettings,
    *,
    integration_bundle: Path,
    expected_bundle_digest: str,
    now: datetime | None = None,
    challenge: str | None = None,
    open_browser: Callable[[str], bool] = webbrowser.open,
    sleep: Callable[[float], None] = time.sleep,
    monotonic: Callable[[], float] = time.monotonic,
    wait_timeout_seconds: float = 600.0,
) -> dict[str, Any]:
    """Open the one-use login journey and return only bounded durable readback."""

    if wait_timeout_seconds <= 0 or wait_timeout_seconds > 600:
        raise ValueError("owner bootstrap wait timeout must be between 0 and 600 seconds")
    document = json.loads(integration_bundle.read_text(encoding="utf-8"))
    bundle = consume_platform_integration_bundle(
        document,
        expected_digest=expected_bundle_digest,
    )
    observed = now or datetime.now(UTC)
    bootstrap_challenge = challenge or secrets.token_urlsafe(32)
    expires_at = observed + timedelta(minutes=10)
    database = configured_database(settings)
    try:
        if database.schema_version() != database.expected_version:
            raise MigrationError("Application schema is not ready for owner bootstrap.")
        repository = PrincipalRepository(database)
        repository.begin_platform_owner_bootstrap(
            challenge=bootstrap_challenge,
            integration_bundle_digest=expected_bundle_digest,
            expires_at=expires_at,
            now=observed,
        )
        bootstrap_path = f"{bundle.route_intent}{_BOOTSTRAP_ROUTE_SUFFIX}"
        return_to = f"{bootstrap_path}?{urlencode({'bootstrap_token': bootstrap_challenge})}"
        logout_url = (
            f"{bundle.endpoints.external_origin}/_platform/logout?"
            f"return_to={quote(return_to, safe='')}"
        )
        if not open_browser(logout_url):
            raise RuntimeError("owner bootstrap browser could not be opened")

        deadline = monotonic() + wait_timeout_seconds
        while True:
            readback = repository.owner_bootstrap_readback()
            if readback is not None:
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
                    "backend": settings.storage_backend,
                    "bootstrap": "consumed",
                    "bootstrap_method": readback.bootstrap_method,
                    "consumed_at": readback.consumed_at.isoformat(),
                    "display_email_present": principal.email is not None,
                    "identity_contract_version": readback.identity_contract_version,
                    "platform_integration_bundle_digest": (
                        readback.platform_integration_bundle_digest
                    ),
                    "principal_id": principal.principal_id,
                    "role": principal.role.value,
                    "status": principal.status.value,
                }
            if monotonic() >= deadline:
                raise TimeoutError("owner bootstrap browser confirmation timed out")
            sleep(0.25)
    finally:
        database.close()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("bootstrap-owner",))
    parser.add_argument("--integration-bundle", required=True, type=Path)
    parser.add_argument("--expected-bundle-digest", required=True)
    parser.add_argument("--wait-timeout-seconds", type=float, default=600.0)
    arguments = parser.parse_args(argv)
    result = bootstrap_owner(
        PrincipalBootstrapSettings(),
        integration_bundle=arguments.integration_bundle,
        expected_bundle_digest=arguments.expected_bundle_digest,
        wait_timeout_seconds=arguments.wait_timeout_seconds,
    )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
