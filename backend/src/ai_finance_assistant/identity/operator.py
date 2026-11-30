"""Explicit operator entry point for the one-time App Platform owner bootstrap."""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

from pydantic import Field, model_validator

from ai_finance_assistant.identity.models import VerifiedIdentity
from ai_finance_assistant.identity.repositories import PrincipalRepository
from ai_finance_assistant.persistence.cli import configured_database
from ai_finance_assistant.persistence.config import PersistenceOperatorSettings
from ai_finance_assistant.persistence.database import MigrationError


class PrincipalBootstrapSettings(PersistenceOperatorSettings):
    """Non-runtime configuration for the deliberate initial-owner operation."""

    app_platform_issuer: str = Field(min_length=1, max_length=512)
    app_platform_owner_subject: str = Field(
        min_length=1,
        max_length=255,
        pattern=r"^[^\s\x00-\x1F\x7F]+$",
    )
    app_platform_owner_display_email: str | None = Field(
        default=None,
        min_length=3,
        max_length=320,
    )

    @model_validator(mode="after")
    def validate_platform_issuer(self) -> PrincipalBootstrapSettings:
        issuer = urlsplit(self.app_platform_issuer)
        if (
            issuer.scheme != "https"
            or not issuer.netloc
            or issuer.username is not None
            or issuer.password is not None
            or issuer.path != "/_platform"
            or issuer.query
            or issuer.fragment
        ):
            raise ValueError("App Platform issuer must be an exact HTTPS platform endpoint")
        return self


def bootstrap_owner(
    settings: PrincipalBootstrapSettings,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Create the initial owner exactly once and return a bounded readback result."""

    database = configured_database(settings)
    try:
        if database.schema_version() != database.expected_version:
            raise MigrationError("Application schema is not ready for owner bootstrap.")
        principal = PrincipalRepository(database).bootstrap_platform_owner(
            VerifiedIdentity(
                issuer=settings.app_platform_issuer,
                subject=settings.app_platform_owner_subject,
                email=settings.app_platform_owner_display_email,
            ),
            now=now,
        )
        return {
            "backend": settings.storage_backend,
            "bootstrap": "consumed",
            "display_email_present": principal.email is not None,
            "principal_id": principal.principal_id,
            "role": principal.role.value,
            "status": principal.status.value,
        }
    finally:
        database.close()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("bootstrap-owner",))
    parser.parse_args(argv)
    result = bootstrap_owner(PrincipalBootstrapSettings())
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
