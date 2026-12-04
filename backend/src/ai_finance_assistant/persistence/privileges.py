"""Least-privilege PostgreSQL role policy for managed application state."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from typing import Any

import psycopg


def database_role_policy_statements(
    *,
    database: str,
    schema: str,
    migration_role: str,
    bootstrap_role: str,
    runtime_role: str,
    retention_role: str,
) -> tuple[str, ...]:
    """Render the reviewable SQL used by both tests and the Cloud SQL Data API."""

    database_identifier = _quote_identifier(database)
    schema_identifier = _quote_identifier(schema)
    migration_identifier = _quote_identifier(migration_role)
    bootstrap_identifier = _quote_identifier(bootstrap_role)
    runtime_identifier = _quote_identifier(runtime_role)
    retention_identifier = _quote_identifier(retention_role)
    statements = [f"REVOKE CREATE ON SCHEMA {schema_identifier} FROM PUBLIC;"]
    for role in (
        migration_identifier,
        bootstrap_identifier,
        runtime_identifier,
        retention_identifier,
    ):
        statements.extend(
            (
                f"GRANT CONNECT ON DATABASE {database_identifier} TO {role};",
                f"ALTER ROLE {role} IN DATABASE {database_identifier} "
                f"SET search_path TO {schema_identifier}, pg_catalog;",
            )
        )
    statements.extend(
        (
            f"GRANT USAGE, CREATE ON SCHEMA {schema_identifier} TO {migration_identifier};",
            f"GRANT USAGE ON SCHEMA {schema_identifier} TO {bootstrap_identifier};",
            f"GRANT USAGE ON SCHEMA {schema_identifier} TO {runtime_identifier};",
            f"GRANT USAGE ON SCHEMA {schema_identifier} TO {retention_identifier};",
        )
    )
    return tuple(statements)


def migration_default_privilege_statements(
    *,
    schema: str,
    runtime_role: str,
    retention_role: str,
) -> tuple[str, ...]:
    """Render grants that the migration role must install for its own future objects."""

    schema_identifier = _quote_identifier(schema)
    runtime_identifier = _quote_identifier(runtime_role)
    retention_identifier = _quote_identifier(retention_role)
    return (
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA {schema_identifier} "
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {runtime_identifier};",
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA {schema_identifier} "
        f"GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO {runtime_identifier};",
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA {schema_identifier} "
        f"GRANT SELECT, DELETE ON TABLES TO {retention_identifier};",
    )


def owner_bootstrap_table_privilege_statements(
    *,
    schema: str,
    bootstrap_role: str,
) -> tuple[str, ...]:
    """Grant bootstrap mutations only on its two tables plus schema-version readback."""

    schema_identifier = _quote_identifier(schema)
    bootstrap_identifier = _quote_identifier(bootstrap_role)
    mutable_table_grants = tuple(
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE "
        f"{schema_identifier}.{_quote_identifier(table)} TO {bootstrap_identifier};"
        for table in ("application_principals", "principal_bootstrap_state")
    )
    return (
        *mutable_table_grants,
        *owner_bootstrap_schema_read_amendment_statements(
            schema=schema,
            bootstrap_role=bootstrap_role,
        ),
    )


def owner_bootstrap_schema_read_amendment_statements(
    *,
    schema: str,
    bootstrap_role: str,
) -> tuple[str, ...]:
    """Grant only the schema-version read required by the deployed bootstrap job."""

    schema_identifier = _quote_identifier(schema)
    bootstrap_identifier = _quote_identifier(bootstrap_role)
    return (
        f"GRANT SELECT ON TABLE {schema_identifier}.{_quote_identifier('schema_migrations')} "
        f"TO {bootstrap_identifier};",
    )


def owner_bootstrap_schema_read_verification_statements(
    *,
    schema: str,
    bootstrap_role: str,
) -> tuple[str, ...]:
    """Verify the additive schema read and the unchanged bootstrap-table boundary."""

    bootstrap_literal = _quote_literal(bootstrap_role)
    schema_migrations = _quote_literal(f"{schema}.schema_migrations")
    mutable_tables = tuple(
        _quote_literal(f"{schema}.{table}")
        for table in ("application_principals", "principal_bootstrap_state")
    )
    required = [
        f"has_table_privilege({bootstrap_literal}, {schema_migrations}, 'SELECT')",
    ]
    required.extend(
        f"NOT has_table_privilege({bootstrap_literal}, {schema_migrations}, '{privilege}')"
        for privilege in ("INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER")
    )
    required.extend(
        f"has_table_privilege({bootstrap_literal}, {table}, '{privilege}')"
        for table in mutable_tables
        for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE")
    )
    condition = "\n    AND ".join(required)
    return (
        "DO $finance_owner_bootstrap_schema_read$\n"
        "BEGIN\n"
        f"  IF NOT ({condition}) THEN\n"
        "    RAISE EXCEPTION 'Finance owner-bootstrap schema-read verification failed';\n"
        "  END IF;\n"
        "END\n"
        "$finance_owner_bootstrap_schema_read$;",
        "SELECT 'finance_owner_bootstrap_schema_read_verified' AS verification;",
    )


def database_role_policy_verification_statements(
    *,
    database: str,
    schema: str,
    migration_role: str,
    bootstrap_role: str,
    runtime_role: str,
    retention_role: str,
) -> tuple[str, ...]:
    """Render read-only assertions for the durable base-role policy."""

    database_literal = _quote_literal(database)
    schema_literal = _quote_literal(schema)
    migration_literal = _quote_literal(migration_role)
    bootstrap_literal = _quote_literal(bootstrap_role)
    runtime_literal = _quote_literal(runtime_role)
    retention_literal = _quote_literal(retention_role)
    expected_search_path = _quote_literal(f"search_path={schema}, pg_catalog")
    policy_checks = (
        f"has_database_privilege({migration_literal}, {database_literal}, 'CONNECT')",
        f"has_database_privilege({bootstrap_literal}, {database_literal}, 'CONNECT')",
        f"has_database_privilege({runtime_literal}, {database_literal}, 'CONNECT')",
        f"has_database_privilege({retention_literal}, {database_literal}, 'CONNECT')",
        f"has_schema_privilege({migration_literal}, {schema_literal}, 'USAGE')",
        f"has_schema_privilege({migration_literal}, {schema_literal}, 'CREATE')",
        f"has_schema_privilege({bootstrap_literal}, {schema_literal}, 'USAGE')",
        f"NOT has_schema_privilege({bootstrap_literal}, {schema_literal}, 'CREATE')",
        f"has_schema_privilege({runtime_literal}, {schema_literal}, 'USAGE')",
        f"NOT has_schema_privilege({runtime_literal}, {schema_literal}, 'CREATE')",
        f"has_schema_privilege({retention_literal}, {schema_literal}, 'USAGE')",
        f"NOT has_schema_privilege({retention_literal}, {schema_literal}, 'CREATE')",
    )
    search_path_checks = tuple(
        "EXISTS (SELECT 1 FROM pg_db_role_setting AS settings "
        "JOIN pg_roles AS roles ON roles.oid = settings.setrole "
        "JOIN pg_database AS databases ON databases.oid = settings.setdatabase "
        f"WHERE roles.rolname = {role} AND databases.datname = {database_literal} "
        f"AND {expected_search_path} = ANY(settings.setconfig))"
        for role in (
            migration_literal,
            bootstrap_literal,
            runtime_literal,
            retention_literal,
        )
    )
    condition = "\n    AND ".join((*policy_checks, *search_path_checks))
    return (
        "DO $finance_role_policy$\n"
        "BEGIN\n"
        f"  IF NOT ({condition}) THEN\n"
        "    RAISE EXCEPTION 'Finance database role policy verification failed';\n"
        "  END IF;\n"
        "END\n"
        "$finance_role_policy$;",
        "SELECT 'finance_database_role_policy_verified' AS verification;",
    )


def apply_database_role_policy(
    connection: psycopg.Connection[Any],
    *,
    database: str,
    schema: str,
    migration_role: str,
    bootstrap_role: str,
    runtime_role: str,
    retention_role: str,
) -> None:
    """Apply the durable migration/runtime/retention privilege boundary."""

    for statement in database_role_policy_statements(
        database=database,
        schema=schema,
        migration_role=migration_role,
        bootstrap_role=bootstrap_role,
        runtime_role=runtime_role,
        retention_role=retention_role,
    ):
        connection.execute(statement)


def apply_migration_default_privileges(
    connection: psycopg.Connection[Any],
    *,
    schema: str,
    runtime_role: str,
    retention_role: str,
) -> None:
    """Set future-object grants as the role that will own migrated objects."""

    for statement in migration_default_privilege_statements(
        schema=schema,
        runtime_role=runtime_role,
        retention_role=retention_role,
    ):
        connection.execute(statement)


def apply_owner_bootstrap_table_privileges(
    connection: psycopg.Connection[Any],
    *,
    schema: str,
    bootstrap_role: str,
) -> None:
    """Grant only the existing Principal tables after schema migration."""

    for statement in owner_bootstrap_table_privilege_statements(
        schema=schema,
        bootstrap_role=bootstrap_role,
    ):
        connection.execute(statement)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True)
    parser.add_argument("--schema", required=True)
    parser.add_argument("--migration-role", required=True)
    parser.add_argument(
        "--bootstrap-role",
        help="Dedicated M12 owner-bootstrap role; defaults to runtime for retained M11 workflows.",
    )
    parser.add_argument("--runtime-role", required=True)
    parser.add_argument("--retention-role", required=True)
    parser.add_argument(
        "--mode",
        choices=(
            "apply",
            "verify",
            "owner-bootstrap-schema-read-amendment",
            "verify-owner-bootstrap-schema-read-amendment",
        ),
        default="apply",
    )
    args = parser.parse_args(argv)
    if args.mode == "owner-bootstrap-schema-read-amendment":
        statements = owner_bootstrap_schema_read_amendment_statements(
            schema=args.schema,
            bootstrap_role=args.bootstrap_role or args.runtime_role,
        )
    elif args.mode == "verify-owner-bootstrap-schema-read-amendment":
        statements = owner_bootstrap_schema_read_verification_statements(
            schema=args.schema,
            bootstrap_role=args.bootstrap_role or args.runtime_role,
        )
    else:
        renderer = (
            database_role_policy_statements
            if args.mode == "apply"
            else database_role_policy_verification_statements
        )
        statements = renderer(
            database=args.database,
            schema=args.schema,
            migration_role=args.migration_role,
            bootstrap_role=args.bootstrap_role or args.runtime_role,
            runtime_role=args.runtime_role,
            retention_role=args.retention_role,
        )
    print("\n".join(statements))
    return 0


def _quote_identifier(value: str) -> str:
    if not value or "\x00" in value:
        raise ValueError("PostgreSQL identifiers must be non-empty and contain no NUL bytes.")
    return '"' + value.replace('"', '""') + '"'


def _quote_literal(value: str) -> str:
    if "\x00" in value:
        raise ValueError("PostgreSQL literals must not contain NUL bytes.")
    return "'" + value.replace("'", "''") + "'"


if __name__ == "__main__":
    raise SystemExit(main())
