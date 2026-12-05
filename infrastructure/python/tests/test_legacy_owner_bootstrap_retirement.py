"""One-time legacy owner-bootstrap database-role retirement tests."""

from __future__ import annotations

import json
from collections.abc import Sequence
from io import StringIO

import pytest

from finance_assistant_infrastructure.gcp_project import CommandResult
from finance_assistant_infrastructure.legacy_owner_bootstrap_retirement import (
    LEGACY_RETIREMENT_MARKER,
    LegacyOwnerBootstrapRetirementError,
    legacy_owner_bootstrap_retirement_sql,
    prepare_legacy_owner_bootstrap_database_retirement,
)
from finance_assistant_infrastructure.operator_diagnostics import OperatorDiagnostics

PROJECT_ID = "finance-app-staging"
PROJECT_NUMBER = "123456789012"
ACCOUNT = "finance-operator@example.com"
INSTANCE = "aifa-staging-postgres"
LEGACY_ROLE = f"finance-owner-bootstrap@{PROJECT_ID}.iam"
LEGACY_USER = LEGACY_ROLE
MIGRATION_ROLE = f"finance-migration@{PROJECT_ID}.iam"


class RetirementRunner:
    """Stateful Cloud SQL seam for one exact retirement preparation."""

    def __init__(self, *, ownership_blocker: bool = False) -> None:
        self.data_api = False
        self.temporary_user = False
        self.ownership_blocker = ownership_blocker
        self.calls: list[tuple[str, ...]] = []
        self.sql: list[str] = []

    def run(self, arguments: Sequence[str]) -> CommandResult:
        command = tuple(arguments)
        self.calls.append(command)
        if command[:3] == ("sql", "instances", "describe"):
            access = "ALLOW_DATA_API" if self.data_api else "DISALLOW_DATA_API"
            return self._json({"name": INSTANCE, "settings": {"dataApiAccess": access}})
        if command[:3] == ("sql", "users", "list"):
            users: list[dict[str, str]] = [
                {"name": LEGACY_USER, "type": "CLOUD_IAM_SERVICE_ACCOUNT"}
            ]
            if self.temporary_user:
                users.append({"name": ACCOUNT, "type": "CLOUD_IAM_USER"})
            return self._json(users)
        if command[:3] == ("sql", "instances", "patch"):
            self.data_api = "--data-api-access=ALLOW_DATA_API" in command
            return CommandResult(0, "", "")
        if command[:3] == ("sql", "users", "create"):
            self.temporary_user = True
            return CommandResult(0, "", "")
        if command[:3] == ("sql", "users", "delete"):
            self.temporary_user = False
            return CommandResult(0, "", "")
        if command[:3] == ("sql", "instances", "execute-sql"):
            sql = next(
                value.removeprefix("--sql=") for value in command if value.startswith("--sql=")
            )
            self.sql.append(sql)
            if "pg_has_role" in sql:
                return self._json(
                    {
                        "results": [
                            {
                                "rows": [
                                    {
                                        "values": [
                                            {"value": ACCOUNT},
                                            {"value": "true"},
                                            {"value": "true"},
                                            {"value": "true"},
                                        ]
                                    }
                                ]
                            }
                        ]
                    }
                )
            if LEGACY_RETIREMENT_MARKER in sql:
                if self.ownership_blocker:
                    return self._json({"status": {"code": 3, "message": "owned objects"}})
                return self._json(
                    {
                        "results": [
                            {
                                "rows": [
                                    {
                                        "values": [
                                            {"value": LEGACY_RETIREMENT_MARKER},
                                            {"value": "0"},
                                            {"value": "0"},
                                        ]
                                    }
                                ]
                            }
                        ]
                    }
                )
        raise AssertionError(f"unexpected command: {command}")

    @staticmethod
    def _json(value: object) -> CommandResult:
        return CommandResult(0, json.dumps(value), "")


def test_retirement_sql_refuses_ownership_before_revoking_all_grants() -> None:
    sql = legacy_owner_bootstrap_retirement_sql(
        database_name="aifa",
        legacy_role=LEGACY_ROLE,
    )

    assert "legacy owner-bootstrap role owns database objects" in sql
    assert f'DROP OWNED BY "{LEGACY_ROLE}"' in sql
    assert f'ALTER ROLE "{LEGACY_ROLE}" IN DATABASE "aifa" RESET ALL' in sql
    assert sql.index("owns database objects") < sql.index("DROP OWNED BY")
    assert LEGACY_RETIREMENT_MARKER in sql


def test_retirement_prepares_database_then_removes_all_temporary_access() -> None:
    runner = RetirementRunner()
    output = StringIO()

    prepare_legacy_owner_bootstrap_database_retirement(
        project_id=PROJECT_ID,
        project_number=PROJECT_NUMBER,
        operator_account=ACCOUNT,
        runner=runner,
        diagnostics=OperatorDiagnostics("legacy-retirement"),
        output=output,
    )

    assert not runner.data_api
    assert not runner.temporary_user
    create = next(command for command in runner.calls if command[:3] == ("sql", "users", "create"))
    assert f"--database-roles=cloudsqlsuperuser,{MIGRATION_ROLE},{LEGACY_ROLE}" in create
    assert any("DROP OWNED BY" in statement for statement in runner.sql)
    assert "Terraform will delete the remaining legacy Cloud SQL user" in output.getvalue()


def test_retirement_refuses_owned_objects_and_still_removes_temporary_access() -> None:
    runner = RetirementRunner(ownership_blocker=True)

    with pytest.raises(LegacyOwnerBootstrapRetirementError, match="database cleanup failed"):
        prepare_legacy_owner_bootstrap_database_retirement(
            project_id=PROJECT_ID,
            project_number=PROJECT_NUMBER,
            operator_account=ACCOUNT,
            runner=runner,
            diagnostics=OperatorDiagnostics("legacy-retirement"),
            output=StringIO(),
        )

    assert not runner.data_api
    assert not runner.temporary_user
