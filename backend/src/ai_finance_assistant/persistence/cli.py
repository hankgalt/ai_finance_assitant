"""Operator commands for application schemas and scheduled retention."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import psycopg
from pydantic import ValidationError

from ai_finance_assistant.core.diagnostics import (
    UnexpectedApplicationError,
    record_unexpected,
)
from ai_finance_assistant.persistence.checkpoints import (
    Closeable,
    create_postgres_checkpointer,
    create_sqlite_checkpointer,
    verify_postgres_checkpoint_schema,
)
from ai_finance_assistant.persistence.config import (
    PersistenceConfiguration,
    PersistenceOperatorSettings,
)
from ai_finance_assistant.persistence.database import MigrationError, SQLiteDatabase
from ai_finance_assistant.persistence.ports import ApplicationDatabase
from ai_finance_assistant.persistence.postgres import PostgresDatabase
from ai_finance_assistant.persistence.privileges import (
    apply_migration_default_privileges,
    apply_owner_bootstrap_table_privileges,
)
from ai_finance_assistant.persistence.repositories import ApplicationRepository
from ai_finance_assistant.providers.durable_cache import HistoricalCacheRepository


class PersistenceOperatorError(RuntimeError):
    """Expected refusal for an unsupported persistence operator configuration."""


def migrate(
    settings: PersistenceConfiguration,
    *,
    bootstrap_role: str | None = None,
    runtime_role: str | None = None,
    retention_role: str | None = None,
    schema: str = "public",
) -> dict[str, Any]:
    """Advance the configured store and checkpoint schema to the required version.

    ``settings`` selects SQLite or PostgreSQL and owns connection configuration. PostgreSQL
    callers may supply the reviewed bootstrap/runtime/retention roles and schema so this operation
    installs only the migration-owned default and owner-bootstrap grants before applying DDL.
    The function opens and closes all database/checkpointer resources, may mutate application and
    checkpoint schemas transactionally, and returns a bounded readiness mapping. Invalid partial
    role selections raise ``ValueError``; database, migration, privilege, or checkpoint failures
    propagate through their domain/adaptor contracts. It does not select a deployment transaction,
    obtain operator approval, or create infrastructure evidence.
    """

    if (runtime_role is None) != (retention_role is None):
        raise ValueError("Runtime and retention roles must be configured together.")
    if bootstrap_role is not None and runtime_role is None:
        raise ValueError("Bootstrap role requires runtime and retention roles.")
    effective_bootstrap_role = bootstrap_role or runtime_role
    database = configured_database(settings)
    checkpoint_resource: Closeable | None = None
    migration_connection: psycopg.Connection[Any] | None = None
    try:
        if settings.storage_backend == "postgres" and runtime_role is not None:
            assert effective_bootstrap_role is not None
            assert retention_role is not None
            assert settings.postgres_dsn is not None
            migration_connection = psycopg.connect(
                settings.postgres_dsn.get_secret_value(),
                autocommit=True,
            )
            apply_migration_default_privileges(
                migration_connection,
                schema=schema,
                runtime_role=runtime_role,
                retention_role=retention_role,
            )
        database.migrate()
        if migration_connection is not None:
            assert effective_bootstrap_role is not None
            apply_owner_bootstrap_table_privileges(
                migration_connection,
                schema=schema,
                bootstrap_role=effective_bootstrap_role,
            )
        if settings.storage_backend == "sqlite":
            assert isinstance(database, SQLiteDatabase)
            _, checkpoint_resource = create_sqlite_checkpointer(database)
        else:
            assert settings.postgres_dsn is not None
            _, checkpoint_resource = create_postgres_checkpointer(
                settings.postgres_dsn.get_secret_value(),
                pool_min_size=settings.postgres_pool_min_size,
                pool_max_size=settings.postgres_pool_max_size,
                timeout_seconds=settings.postgres_connect_timeout_seconds,
                setup=True,
            )
            verify_postgres_checkpoint_schema(database)
        return _status(database, settings, checkpoint_ready=True)
    finally:
        if migration_connection is not None:
            migration_connection.close()
        if checkpoint_resource is not None:
            checkpoint_resource.close()
        database.close()


def status(settings: PersistenceConfiguration) -> dict[str, Any]:
    """Read current application and checkpoint readiness without applying schema changes.

    The function opens the configured database, reads the application schema version, and for
    PostgreSQL verifies the checkpoint schema through its read-only verifier. A missing or
    incompatible checkpoint schema is represented as ``checkpoint_schema_ready=false`` while
    connection and unexpected adapter failures propagate. The opened database is always closed;
    no DDL, privilege, retention, or operator-record mutation occurs.
    """

    database = configured_database(settings)
    try:
        checkpoint_ready = settings.storage_backend == "sqlite"
        if settings.storage_backend == "postgres":
            try:
                verify_postgres_checkpoint_schema(database)
            except MigrationError:
                checkpoint_ready = False
            else:
                checkpoint_ready = True
        return _status(database, settings, checkpoint_ready=checkpoint_ready)
    finally:
        database.close()


def verify(settings: PersistenceConfiguration) -> dict[str, Any]:
    """Require the configured application and checkpoint schemas to be exactly ready.

    This is the read-only Cloud Run reuse probe used by the deployment operator. It delegates to
    :func:`status`, returns the same bounded mapping only when the current and expected application
    versions match and the checkpoint schema is ready, and otherwise raises ``MigrationError``.
    It performs no migration, setup, privilege change, or evidence write; the surrounding
    infrastructure operator owns external-execution approval and immutable provenance.
    """

    result = status(settings)
    if not result["application_schema_ready"] or not result["checkpoint_schema_ready"]:
        raise MigrationError("Managed schema verification failed.")
    return result


def run_retention(
    settings: PersistenceConfiguration,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Delete expired managed-PostgreSQL application and provider-cache records.

    ``settings`` must select PostgreSQL with the approved disabled response cache; ``now`` may
    freeze the observed timestamp for deterministic qualification. The operation requires the
    exact application and checkpoint schemas, deletes expired Session/checkpoint/provider rows,
    returns bounded deletion counts, and closes every resource. Unsupported configuration raises
    ``PersistenceOperatorError`` and storage/checkpoint failures propagate. This scheduled
    lifecycle is unrelated to migration reuse and cannot establish schema evidence.
    """

    if settings.storage_backend != "postgres":
        raise PersistenceOperatorError(
            "Scheduled retention is reserved for managed PostgreSQL storage."
        )
    if settings.response_cache_adapter != "disabled":
        raise PersistenceOperatorError(
            "Managed retention requires the approved disabled response cache."
        )
    database = configured_database(settings)
    checkpoint_resource: Closeable | None = None
    try:
        if database.schema_version() != database.expected_version:
            raise MigrationError("Application schema is not ready for retention.")
        verify_postgres_checkpoint_schema(database)
        assert settings.postgres_dsn is not None
        checkpointer, checkpoint_resource = create_postgres_checkpointer(
            settings.postgres_dsn.get_secret_value(),
            pool_min_size=settings.postgres_pool_min_size,
            pool_max_size=settings.postgres_pool_max_size,
            timeout_seconds=settings.postgres_connect_timeout_seconds,
            setup=False,
        )
        repository = ApplicationRepository(
            database,
            session_retention_days=settings.session_retention_days,
            portfolio_retention_days=settings.portfolio_retention_days,
            run_event_retention_days=settings.run_event_retention_days,
        )
        observed = now or datetime.now(UTC)
        expired_sessions = repository.purge_expired(now=observed)
        for principal_id, session_id in expired_sessions:
            checkpointer.delete_thread(f"{principal_id}:{session_id}:{settings.workflow_id}")
        provider_rows = HistoricalCacheRepository(database).purge_expired(now=observed)
        return {
            "backend": settings.storage_backend,
            "expired_sessions": len(expired_sessions),
            "expired_provider_rows": provider_rows,
        }
    finally:
        if checkpoint_resource is not None:
            checkpoint_resource.close()
        database.close()


def main(argv: Sequence[str] | None = None) -> int:
    """Run one persistence operator command with bounded terminal failure behavior.

    Arguments select ``migrate``, read-only ``status``, strict read-only ``verify``, or
    ``retention``. Environment-backed settings are validated once. Successful output is one JSON
    object. Expected configuration/migration refusals return 2 without a traceback; an already
    recorded unexpected application error or a final unclassified exception returns 1 with one
    safe diagnostic identifier. Interrupt and process-exit signals retain native control flow.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("migrate", "status", "verify", "retention"))
    args = parser.parse_args(argv)
    try:
        settings = PersistenceOperatorSettings()
        if args.command == "migrate":
            result = migrate(
                settings,
                bootstrap_role=settings.postgres_bootstrap_role,
                runtime_role=settings.postgres_runtime_role,
                retention_role=settings.postgres_retention_role,
                schema=settings.postgres_schema,
            )
        elif args.command == "status":
            result = status(settings)
        elif args.command == "verify":
            result = verify(settings)
        else:
            result = run_retention(settings)
    except UnexpectedApplicationError as error:
        print(str(error), file=sys.stderr)
        return 1
    except (MigrationError, PersistenceOperatorError, ValidationError) as error:
        print(f"Finance persistence operation refused: {error}", file=sys.stderr)
        return 2
    except Exception as error:
        unexpected = record_unexpected(
            error,
            component="persistence-operator",
            operation="entrypoint",
        )
        print(str(unexpected), file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


def configured_database(settings: PersistenceConfiguration) -> ApplicationDatabase:
    """Open the validated SQLite or PostgreSQL adapter selected by ``settings``.

    The returned adapter owns a live database connection and must be closed by the caller.
    PostgreSQL receives only the validated secret DSN and pool/timeout bounds; this function does
    not migrate, verify, log, or persist those values. Configuration invariants are expected to
    have been enforced by the settings model, while connection failures propagate from the
    selected adapter.
    """

    if settings.storage_backend == "sqlite":
        return SQLiteDatabase(
            settings.storage_path,
            expected_version=settings.storage_expected_schema_version,
        )
    assert settings.postgres_dsn is not None
    return PostgresDatabase(
        settings.postgres_dsn.get_secret_value(),
        expected_version=settings.storage_expected_schema_version,
        pool_min_size=settings.postgres_pool_min_size,
        pool_max_size=settings.postgres_pool_max_size,
        timeout_seconds=settings.postgres_connect_timeout_seconds,
    )


def _status(
    database: ApplicationDatabase,
    settings: PersistenceConfiguration,
    *,
    checkpoint_ready: bool,
) -> dict[str, Any]:
    """Return the bounded readiness projection for one already-open database.

    The function reads the current schema version, compares it with the adapter's expected
    version, and combines that result with the caller-provided checkpoint readiness. It performs no
    connection management or mutation and returns no DSN, identity, schema contents, or other
    protected value. Database read failures propagate unchanged.
    """

    current = database.schema_version()
    return {
        "backend": settings.storage_backend,
        "application_schema_version": current,
        "expected_application_schema_version": database.expected_version,
        "application_schema_ready": current == database.expected_version,
        "checkpoint_schema_ready": checkpoint_ready,
    }


if __name__ == "__main__":
    raise SystemExit(main())
