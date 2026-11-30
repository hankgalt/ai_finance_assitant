"""Persistence for Application Principals and revocation state."""

from __future__ import annotations

from datetime import UTC, datetime

from ai_finance_assistant.identity.models import (
    ApplicationPrincipal,
    PrincipalRole,
    PrincipalStatus,
    VerifiedIdentity,
    derive_principal_id,
)
from ai_finance_assistant.persistence.ports import ApplicationDatabase, DatabaseRow


class PrincipalRepository:
    def __init__(self, database: ApplicationDatabase) -> None:
        self._database = database

    def resolve_or_admit(
        self,
        identity: VerifiedIdentity,
        *,
        owner_email: str,
        viewer_emails: frozenset[str],
        now: datetime | None = None,
    ) -> ApplicationPrincipal | None:
        observed = now or datetime.now(UTC)
        if identity.email is None:
            raise ValueError("IAP identity requires display email metadata")
        normalized_email = identity.email.strip().lower()
        with self._database.transaction() as connection:
            row = connection.execute(
                "SELECT * FROM application_principals WHERE issuer = ? AND subject = ?",
                (identity.issuer, identity.subject),
            ).fetchone()
            if row is not None:
                connection.execute(
                    "UPDATE application_principals SET legacy_email = ?, display_email = ?, "
                    "updated_at = ? "
                    "WHERE principal_id = ?",
                    (
                        normalized_email,
                        normalized_email,
                        observed.isoformat(),
                        row["principal_id"],
                    ),
                )
                refreshed = connection.execute(
                    "SELECT * FROM application_principals WHERE principal_id = ?",
                    (row["principal_id"],),
                ).fetchone()
                assert refreshed is not None
                return _principal_from_row(refreshed)

            role: PrincipalRole | None = None
            if normalized_email == owner_email:
                role = PrincipalRole.OWNER
            elif normalized_email in viewer_emails:
                role = PrincipalRole.VIEWER
            if role is None:
                return None
            principal_id = derive_principal_id(identity.issuer, identity.subject)
            try:
                connection.execute(
                    "INSERT INTO application_principals("
                    "principal_id, issuer, subject, legacy_email, display_email, role, status, "
                    "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        principal_id,
                        identity.issuer,
                        identity.subject,
                        normalized_email,
                        normalized_email,
                        role.value,
                        PrincipalStatus.ACTIVE.value,
                        observed.isoformat(),
                        observed.isoformat(),
                    ),
                )
            except BaseException as exc:
                if self._database.is_integrity_error(exc):
                    raise RuntimeError("Application Principal identity collision.") from exc
                raise
            row = connection.execute(
                "SELECT * FROM application_principals WHERE principal_id = ?",
                (principal_id,),
            ).fetchone()
        assert row is not None
        return _principal_from_row(row)

    def ensure(
        self,
        identity: VerifiedIdentity,
        *,
        role: PrincipalRole,
        now: datetime | None = None,
    ) -> ApplicationPrincipal:
        observed = now or datetime.now(UTC)
        if identity.email is None:
            raise ValueError("explicit local identity requires display email metadata")
        principal_id = derive_principal_id(identity.issuer, identity.subject)
        normalized_email = identity.email.strip().lower()
        with self._database.transaction() as connection:
            connection.execute(
                "INSERT INTO application_principals("
                "principal_id, issuer, subject, legacy_email, display_email, role, status, "
                "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(issuer, subject) DO UPDATE SET "
                "legacy_email = excluded.legacy_email, "
                "display_email = excluded.display_email, updated_at = excluded.updated_at",
                (
                    principal_id,
                    identity.issuer,
                    identity.subject,
                    normalized_email,
                    normalized_email,
                    role.value,
                    PrincipalStatus.ACTIVE.value,
                    observed.isoformat(),
                    observed.isoformat(),
                ),
            )
            row = connection.execute(
                "SELECT * FROM application_principals WHERE issuer = ? AND subject = ?",
                (identity.issuer, identity.subject),
            ).fetchone()
        assert row is not None
        return _principal_from_row(row)

    def resolve_platform_identity(
        self,
        identity: VerifiedIdentity,
    ) -> ApplicationPrincipal | None:
        """Resolve one previously provisioned Platform Identity without implicit admission."""

        with self._database.read() as connection:
            row = connection.execute(
                "SELECT * FROM application_principals WHERE issuer = ? AND subject = ?",
                (identity.issuer, identity.subject),
            ).fetchone()
        return None if row is None else _principal_from_row(row)

    def bootstrap_platform_owner(
        self,
        identity: VerifiedIdentity,
        *,
        now: datetime | None = None,
    ) -> ApplicationPrincipal:
        """Atomically create and read back the single initial App Platform owner."""

        observed = now or datetime.now(UTC)
        principal_id = derive_principal_id(identity.issuer, identity.subject)
        display_email = _normalize_display_email(identity.email)
        with self._database.transaction() as connection:
            bootstrap_state = connection.execute(
                "SELECT owner_bootstrap_consumed FROM principal_bootstrap_state WHERE singleton = 1"
            ).fetchone()
            if bootstrap_state is None or int(bootstrap_state["owner_bootstrap_consumed"]) != 0:
                raise RuntimeError("owner bootstrap has already been consumed")
            principal_count = connection.execute(
                "SELECT COUNT(*) AS principal_count FROM application_principals"
            ).fetchone()
            assert principal_count is not None
            if int(principal_count["principal_count"]) != 0:
                raise RuntimeError("owner bootstrap requires an empty Principal store")
            consumed = connection.execute(
                "UPDATE principal_bootstrap_state SET owner_bootstrap_consumed = 1, "
                "consumed_at = ? WHERE singleton = 1 AND owner_bootstrap_consumed = 0",
                (observed.isoformat(),),
            )
            if consumed.rowcount != 1:
                raise RuntimeError("owner bootstrap has already been consumed")
            connection.execute(
                "INSERT INTO application_principals("
                "principal_id, issuer, subject, legacy_email, display_email, role, status, "
                "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    principal_id,
                    identity.issuer,
                    identity.subject,
                    display_email or "",
                    display_email,
                    PrincipalRole.OWNER.value,
                    PrincipalStatus.ACTIVE.value,
                    observed.isoformat(),
                    observed.isoformat(),
                ),
            )
            connection.execute(
                "UPDATE principal_bootstrap_state SET owner_principal_id = ? "
                "WHERE singleton = 1 AND owner_bootstrap_consumed = 1",
                (principal_id,),
            )
            row = connection.execute(
                "SELECT * FROM application_principals WHERE principal_id = ?",
                (principal_id,),
            ).fetchone()
            state = connection.execute(
                "SELECT owner_bootstrap_consumed, owner_principal_id "
                "FROM principal_bootstrap_state WHERE singleton = 1"
            ).fetchone()
            if (
                row is None
                or state is None
                or int(state["owner_bootstrap_consumed"]) != 1
                or state["owner_principal_id"] != principal_id
            ):
                raise RuntimeError("owner bootstrap readback failed")
        return _principal_from_row(row)

    def provision_platform_identity(
        self,
        identity: VerifiedIdentity,
        *,
        role: PrincipalRole,
        display_email: str | None = None,
        now: datetime | None = None,
    ) -> ApplicationPrincipal:
        """Create one later Finance Principal without implicit membership-based admission."""

        observed = now or datetime.now(UTC)
        principal_id = derive_principal_id(identity.issuer, identity.subject)
        normalized_email = _normalize_display_email(display_email)
        try:
            with self._database.transaction() as connection:
                connection.execute(
                    "INSERT INTO application_principals("
                    "principal_id, issuer, subject, legacy_email, display_email, role, status, "
                    "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        principal_id,
                        identity.issuer,
                        identity.subject,
                        normalized_email or "",
                        normalized_email,
                        role.value,
                        PrincipalStatus.ACTIVE.value,
                        observed.isoformat(),
                        observed.isoformat(),
                    ),
                )
                row = connection.execute(
                    "SELECT * FROM application_principals WHERE principal_id = ?",
                    (principal_id,),
                ).fetchone()
        except BaseException as exc:
            if self._database.is_integrity_error(exc):
                raise RuntimeError("Application Principal identity collision.") from exc
            raise
        assert row is not None
        return _principal_from_row(row)

    def get(self, principal_id: str) -> ApplicationPrincipal | None:
        with self._database.read() as connection:
            row = connection.execute(
                "SELECT * FROM application_principals WHERE principal_id = ?",
                (principal_id,),
            ).fetchone()
        return None if row is None else _principal_from_row(row)

    def set_status(
        self,
        principal_id: str,
        status: PrincipalStatus,
        *,
        now: datetime | None = None,
    ) -> ApplicationPrincipal:
        observed = now or datetime.now(UTC)
        with self._database.transaction() as connection:
            cursor = connection.execute(
                "UPDATE application_principals SET status = ?, updated_at = ? "
                "WHERE principal_id = ?",
                (status.value, observed.isoformat(), principal_id),
            )
            if cursor.rowcount != 1:
                raise LookupError("Application Principal was not found.")
            row = connection.execute(
                "SELECT * FROM application_principals WHERE principal_id = ?",
                (principal_id,),
            ).fetchone()
        assert row is not None
        return _principal_from_row(row)


def _principal_from_row(row: DatabaseRow) -> ApplicationPrincipal:
    return ApplicationPrincipal(
        principal_id=row["principal_id"],
        issuer=row["issuer"],
        subject=row["subject"],
        email=row["display_email"],
        role=PrincipalRole(row["role"]),
        status=PrincipalStatus(row["status"]),
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
    )


def _normalize_display_email(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip().lower()
    return normalized or None
