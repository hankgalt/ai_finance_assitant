"""M12 temporary Data API database-privilege transaction tests."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

import pytest

from finance_assistant_infrastructure.database_privileges_operator import (
    TEMPORARY_OWNER_VERIFICATION_SQL,
    DatabasePrivilegeOperatorError,
    _execute_sql,
    data_api_enabled,
    database_context,
    temporary_owner_verified,
    validate_role_policy_readback,
    verify_temporary_owner,
    wait_for_temporary_owner,
)
from finance_assistant_infrastructure.gcp_project import CommandResult, GcloudCommandRunner
from finance_assistant_infrastructure.operator_diagnostics import OperatorDiagnostics


def _foundation() -> dict[str, object]:
    return {
        "service_account_emails": {
            "migration": "finance-migration@finance-app-staging.iam.gserviceaccount.com",
            "runtime": "finance-backend@finance-app-staging.iam.gserviceaccount.com",
            "retention": "finance-retention@finance-app-staging.iam.gserviceaccount.com",
        },
        "managed_state": {
            "instance_name": "aifa-staging-postgres",
            "database_name": "aifa",
        },
    }


def test_database_context_is_derived_only_from_foundation_output() -> None:
    context = database_context(_foundation())

    assert context.instance_name == "aifa-staging-postgres"
    assert context.database_name == "aifa"
    assert context.schema_name == "public"
    assert context.migration_role == "finance-migration@finance-app-staging.iam"
    assert context.bootstrap_role == "finance-backend@finance-app-staging.iam"
    assert context.runtime_role == "finance-backend@finance-app-staging.iam"
    assert context.retention_role == "finance-retention@finance-app-staging.iam"


def test_database_context_rejects_missing_or_unexpected_foundation_values() -> None:
    document = _foundation()
    document["managed_state"] = {
        "instance_name": "another-instance",
        "database_name": "aifa",
    }
    with pytest.raises(DatabasePrivilegeOperatorError, match="managed-state interface"):
        database_context(document)


def test_temporary_owner_data_api_verification_is_exact() -> None:
    account = "finance-operator@example.com"
    instance = {"settings": {"dataApiAccess": "ALLOW_DATA_API"}}
    verified = {
        "results": [
            {
                "rows": [
                    {
                        "values": [
                            {"value": account},
                            {"value": "true"},
                        ]
                    }
                ]
            }
        ]
    }

    assert data_api_enabled(instance)
    assert temporary_owner_verified(verified, account)
    unverified = {
        "results": [
            {
                "rows": [
                    {
                        "values": [
                            {"value": account},
                            {"value": "false"},
                        ]
                    }
                ]
            }
        ]
    }
    assert not temporary_owner_verified(unverified, account)


def test_temporary_owner_requires_table_owner_membership_for_legacy_amendment() -> None:
    account = "finance-operator@example.com"
    migration_role = "finance-migration@finance-app-staging.iam"
    required_roles = ("cloudsqlsuperuser", migration_role)
    verified = {
        "results": [
            {
                "rows": [
                    {
                        "values": [
                            {"value": account},
                            {"value": "true"},
                            {"value": "true"},
                        ]
                    }
                ]
            }
        ]
    }

    assert temporary_owner_verified(verified, account, required_roles=required_roles)
    verified["results"][0]["rows"][0]["values"][2]["value"] = "false"
    assert not temporary_owner_verified(verified, account, required_roles=required_roles)


def test_temporary_owner_readback_retries_until_database_role_is_usable() -> None:
    account = "finance-operator@example.com"
    readbacks: list[dict[str, object]] = [
        {"results": []},
        {
            "results": [
                {
                    "rows": [
                        {
                            "values": [
                                {"value": account},
                                {"value": "true"},
                            ]
                        }
                    ]
                }
            ]
        },
    ]
    delays: list[float] = []

    assert wait_for_temporary_owner(
        lambda: readbacks.pop(0),
        account,
        attempts=2,
        delay_seconds=0.25,
        sleep=delays.append,
    )
    assert delays == [0.25]


def test_temporary_owner_readback_stays_bounded_and_exact() -> None:
    account = "finance-operator@example.com"
    calls = 0
    delays: list[float] = []

    def read_owner() -> dict[str, object]:
        nonlocal calls
        calls += 1
        return {"results": []}

    assert not wait_for_temporary_owner(
        read_owner,
        account,
        attempts=3,
        delay_seconds=0.25,
        sleep=delays.append,
    )
    assert calls == 3
    assert delays == [0.25, 0.25]


def test_temporary_owner_is_verified_through_iam_authenticated_data_api(
    capsys: pytest.CaptureFixture[str],
) -> None:
    account = "finance-operator@example.com"

    class DataApiRunner(GcloudCommandRunner):
        def __init__(self) -> None:
            self.calls: list[tuple[str, ...]] = []

        def run(self, arguments: Sequence[str]) -> CommandResult:
            self.calls.append(tuple(arguments))
            return CommandResult(
                0,
                json.dumps(
                    {
                        "results": [
                            {
                                "rows": [
                                    {
                                        "values": [
                                            {"value": account},
                                            {"value": "true"},
                                        ]
                                    }
                                ]
                            }
                        ]
                    }
                ),
                "",
            )

    runner = DataApiRunner()
    context = database_context(_foundation())

    assert verify_temporary_owner(
        runner,
        project="finance-app-staging",
        context=context,
        account=account,
        attempts=1,
        delay_seconds=0,
        diagnostics=OperatorDiagnostics("database-privileges", debug=True),
    )
    assert runner.calls == [
        (
            "sql",
            "instances",
            "execute-sql",
            "aifa-staging-postgres",
            "--project=finance-app-staging",
            "--database=aifa",
            f"--sql={TEMPORARY_OWNER_VERIFICATION_SQL}",
            "--partial-result-mode=FAIL_PARTIAL_RESULT",
            "--format=json",
        )
    ]
    diagnostic = capsys.readouterr().err
    assert "operation=temporary-database-owner-verification exit=0" in diagnostic
    assert "phase=verify-temporary-owner attempt=1/1 result=verified" in diagnostic
    assert account not in diagnostic
    assert TEMPORARY_OWNER_VERIFICATION_SQL not in diagnostic


def test_database_privilege_debug_reports_only_safe_provider_error_metadata(
    capsys: pytest.CaptureFixture[str],
) -> None:
    account = "finance-operator@example.com"

    class RefusedDataApiRunner(GcloudCommandRunner):
        def run(self, arguments: Sequence[str]) -> CommandResult:
            del arguments
            return CommandResult(
                1,
                "",
                f"PERMISSION_DENIED for {account}; credential=do-not-log",
            )

    assert not verify_temporary_owner(
        RefusedDataApiRunner(),
        project="finance-app-staging",
        context=database_context(_foundation()),
        account=account,
        attempts=1,
        delay_seconds=0,
        diagnostics=OperatorDiagnostics("database-privileges", debug=True),
    )
    diagnostic = capsys.readouterr().err
    assert "provider_codes=PERMISSION_DENIED" in diagnostic
    assert "result=provider-refused" in diagnostic
    assert account not in diagnostic
    assert "do-not-log" not in diagnostic


def test_role_policy_readback_requires_all_least_privilege_assertions() -> None:
    document = {
        "results": [{"rows": [{"values": [{"value": "finance_database_role_policy_verified"}]}]}]
    }
    validate_role_policy_readback(document)

    with pytest.raises(DatabasePrivilegeOperatorError, match="verification readback"):
        validate_role_policy_readback({"rows": []})


def test_sql_execution_rejects_embedded_database_error_when_gcloud_exits_zero(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    class DatabaseErrorRunner(GcloudCommandRunner):
        def run(self, arguments: Sequence[str]) -> CommandResult:
            del arguments
            return CommandResult(
                0,
                json.dumps(
                    {
                        "metadata": {"sqlStatementExecutionTime": "0.01s"},
                        "status": {
                            "code": 3,
                            "message": "role finance-migration@example does not exist",
                        },
                    }
                ),
                "",
            )

    sql_path = tmp_path / "verification.sql"
    sql_path.write_text("SELECT 1;\n", encoding="utf-8")

    with pytest.raises(
        DatabasePrivilegeOperatorError,
        match="database role-policy verification failed with database status code 3",
    ):
        _execute_sql(
            DatabaseErrorRunner(),
            project="finance-app-staging",
            context=database_context(_foundation()),
            path=sql_path,
            description="database role-policy verification",
        )
    assert "role finance-migration@example does not exist" not in capsys.readouterr().err


def test_sql_execution_exposes_embedded_database_error_only_in_debug(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    private_error = "permission denied for table private_table"

    class DatabaseErrorRunner(GcloudCommandRunner):
        def run(self, arguments: Sequence[str]) -> CommandResult:
            del arguments
            return CommandResult(
                0,
                json.dumps({"status": {"code": 3, "message": private_error}}),
                "",
            )

    sql_path = tmp_path / "verification.sql"
    sql_path.write_text("SELECT 1;\n", encoding="utf-8")
    with pytest.raises(DatabasePrivilegeOperatorError):
        _execute_sql(
            DatabaseErrorRunner(),
            project="finance-app-staging",
            context=database_context(_foundation()),
            path=sql_path,
            description="database role-policy verification",
            diagnostics=OperatorDiagnostics("database-privileges", debug=True),
        )

    output = capsys.readouterr().err
    assert "unsanitized=true" in output
    assert private_error in output
