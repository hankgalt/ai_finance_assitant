"""M12 temporary Data API database-privilege transaction tests."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from types import SimpleNamespace

import pytest

from finance_assistant_infrastructure import database_privileges_operator
from finance_assistant_infrastructure.database_privileges_operator import (
    TEMPORARY_OWNER_VERIFICATION_SQL,
    DatabasePrivilegeOperatorError,
    _cleanup,
    _ensure_temporary_owner_capability,
    _execute_sql,
    data_api_enabled,
    database_context,
    temporary_owner_verified,
    validate_qualification_privilege_cleanup,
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


def test_candidate_cleanup_rejects_any_human_iam_database_user_or_data_api() -> None:
    """Qualification permits durable service accounts but no temporary human capability."""

    class Runner:
        """Return one user-list and one instance readback for each validation."""

        def __init__(self, users: list[dict[str, str]], data_api: str) -> None:
            self._responses = iter(
                [
                    CommandResult(0, json.dumps(users), ""),
                    CommandResult(
                        0,
                        json.dumps(
                            {
                                "name": "aifa-staging-postgres",
                                "settings": {"dataApiAccess": data_api},
                            }
                        ),
                        "",
                    ),
                ]
            )

        def run(self, _arguments: Sequence[str]) -> CommandResult:
            """Return the next deterministic read-only provider response."""

            return next(self._responses)

    durable = [
        {
            "name": "finance-backend@finance-app-staging.iam",
            "type": "CLOUD_IAM_SERVICE_ACCOUNT",
        }
    ]
    validate_qualification_privilege_cleanup(
        Runner(durable, "DISALLOW_DATA_API"),  # type: ignore[arg-type]
        project="finance-app-staging",
        instance="aifa-staging-postgres",
    )
    with pytest.raises(DatabasePrivilegeOperatorError, match="capability residue"):
        validate_qualification_privilege_cleanup(
            Runner(
                [*durable, {"name": "operator@example.com", "type": "CLOUD_IAM_USER"}],
                "DISALLOW_DATA_API",
            ),  # type: ignore[arg-type]
            project="finance-app-staging",
            instance="aifa-staging-postgres",
        )
    with pytest.raises(DatabasePrivilegeOperatorError, match="capability residue"):
        validate_qualification_privilege_cleanup(
            Runner(durable, "ALLOW_DATA_API"),  # type: ignore[arg-type]
            project="finance-app-staging",
            instance="aifa-staging-postgres",
        )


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


@pytest.mark.parametrize(
    (
        "data_api_present",
        "user_present",
        "user_roles_valid",
        "expected_allow",
        "expected_create",
        "expected_deletes",
    ),
    [
        (True, False, True, False, True, 1),
        (False, True, True, True, False, 1),
        (True, True, True, False, False, 1),
        (True, True, False, False, True, 2),
    ],
)
def test_temporary_capability_reuses_residue_and_always_cleans_it(
    data_api_present: bool,
    user_present: bool,
    user_roles_valid: bool,
    expected_allow: bool,
    expected_create: bool,
    expected_deletes: int,
) -> None:
    account = "finance-operator@example.com"

    class ResidueRunner(GcloudCommandRunner):
        def __init__(self) -> None:
            self.data_api = data_api_present
            self.user = user_present
            self.user_roles_valid = user_roles_valid
            self.calls: list[tuple[str, ...]] = []

        def run(self, arguments: Sequence[str]) -> CommandResult:
            command = tuple(arguments)
            self.calls.append(command)
            if command[:3] == ("sql", "instances", "describe"):
                access = "ALLOW_DATA_API" if self.data_api else "DISALLOW_DATA_API"
                return CommandResult(
                    0,
                    json.dumps(
                        {
                            "name": "aifa-staging-postgres",
                            "settings": {"dataApiAccess": access},
                        }
                    ),
                    "",
                )
            if command[:3] == ("sql", "instances", "patch"):
                self.data_api = "--data-api-access=ALLOW_DATA_API" in command
                return CommandResult(0, "", "")
            if command[:3] == ("sql", "users", "list"):
                users = [{"name": account, "type": "CLOUD_IAM_USER"}] if self.user else []
                return CommandResult(0, json.dumps(users), "")
            if command[:3] == ("sql", "users", "create"):
                self.user = True
                self.user_roles_valid = True
                return CommandResult(0, "", "")
            if command[:3] == ("sql", "users", "delete"):
                self.user = False
                self.user_roles_valid = False
                return CommandResult(0, "", "")
            if command[:3] == ("sql", "instances", "execute-sql"):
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
                                                {"value": str(self.user_roles_valid).lower()},
                                            ]
                                        }
                                    ]
                                }
                            ]
                        }
                    ),
                    "",
                )
            raise AssertionError(f"unexpected command: {command}")

    runner = ResidueRunner()
    context = database_context(_foundation())

    _ensure_temporary_owner_capability(
        runner,
        project="finance-app-staging",
        context=context,
        account=account,
        required_roles=("cloudsqlsuperuser",),
    )
    _cleanup(
        runner,
        project="finance-app-staging",
        instance=context.instance_name,
        operator_account=account,
    )

    allow_calls = [
        call
        for call in runner.calls
        if call[:3] == ("sql", "instances", "patch") and "--data-api-access=ALLOW_DATA_API" in call
    ]
    create_calls = [call for call in runner.calls if call[:3] == ("sql", "users", "create")]
    delete_calls = [call for call in runner.calls if call[:3] == ("sql", "users", "delete")]
    assert bool(allow_calls) is expected_allow
    assert bool(create_calls) is expected_create
    assert len(delete_calls) == expected_deletes
    assert runner.data_api is False
    assert runner.user is False


def test_database_privilege_cli_reuses_enabled_data_api_for_a_new_operation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    account = "finance-operator@example.com"
    directory = tmp_path / "staging/candidate/20261205T023810Z-ae1c9447385f-r29"
    directory.mkdir(parents=True)

    class ReuseRunner(GcloudCommandRunner):
        def __init__(self) -> None:
            self.data_api = True
            self.user = False
            self.calls: list[tuple[str, ...]] = []

        def run(self, arguments: Sequence[str]) -> CommandResult:
            command = tuple(arguments)
            self.calls.append(command)
            if command[:2] == ("auth", "list"):
                return CommandResult(0, account + "\n", "")
            if command[:3] == ("sql", "instances", "describe"):
                access = "ALLOW_DATA_API" if self.data_api else "DISALLOW_DATA_API"
                return CommandResult(
                    0,
                    json.dumps(
                        {
                            "name": "aifa-staging-postgres",
                            "settings": {"dataApiAccess": access},
                        }
                    ),
                    "",
                )
            if command[:3] == ("sql", "instances", "patch"):
                self.data_api = "--data-api-access=ALLOW_DATA_API" in command
                return CommandResult(0, "", "")
            if command[:3] == ("sql", "users", "list"):
                users = [{"name": account, "type": "CLOUD_IAM_USER"}] if self.user else []
                return CommandResult(0, json.dumps(users), "")
            if command[:3] == ("sql", "users", "create"):
                self.user = True
                return CommandResult(0, "", "")
            if command[:3] == ("sql", "users", "delete"):
                self.user = False
                return CommandResult(0, "", "")
            if command[:3] == ("sql", "instances", "execute-sql"):
                sql_argument = next(value for value in command if value.startswith("--sql="))
                if sql_argument.startswith("--sql=SELECT current_user"):
                    document: object = {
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
                else:
                    document = {
                        "results": [
                            {
                                "rows": [
                                    {
                                        "values": [
                                            {"value": ("finance_database_role_policy_verified")}
                                        ]
                                    }
                                ]
                            }
                        ]
                    }
                return CommandResult(0, json.dumps(document), "")
            raise AssertionError(f"unexpected command: {command}")

    class RecordStore:
        def __init__(self) -> None:
            self.operation: object | None = None
            self.result: object | None = None

        def find_deployment(self, _deployment_id: str) -> Path:
            return directory

        def load_intent(self, _directory: Path) -> SimpleNamespace:
            return SimpleNamespace(
                deployment_id="20261205T023810Z-ae1c9447385f-r29",
                application_source_revision="a" * 40,
                project_id="finance-app-staging",
                project_number="123456789012",
                authenticated_gcloud_account=account,
            )

        def load_image_publication(self, _directory: Path) -> SimpleNamespace:
            return SimpleNamespace(region="us-west1")

        def find_latest_incomplete_owner_bootstrap_operation(self, **_kwargs: object) -> None:
            return None

        def write_database_privilege_operation(self, _directory: Path, operation: object) -> None:
            self.operation = operation

        def write_database_privilege_result(self, _directory: Path, result: object) -> None:
            self.result = result

    runner = ReuseRunner()
    store = RecordStore()
    approvals = iter(("y", "y"))
    monkeypatch.setattr(database_privileges_operator, "OperatorRecordStore", lambda _root: store)
    monkeypatch.setattr(database_privileges_operator, "GcloudCommandRunner", lambda: runner)
    monkeypatch.setattr(
        database_privileges_operator, "_foundation_value", lambda _path: _foundation()
    )
    monkeypatch.setattr(database_privileges_operator, "_read_policy", lambda *_args: "SELECT 1;\n")
    monkeypatch.setattr(
        database_privileges_operator, "_write_or_validate_text", lambda *_args: None
    )
    monkeypatch.setattr(
        database_privileges_operator,
        "file_digest",
        lambda *_args: "sha256:" + "b" * 64,
    )
    monkeypatch.setattr(
        database_privileges_operator,
        "document_digest",
        lambda _document: "sha256:" + "a" * 64,
    )
    monkeypatch.setattr("builtins.input", lambda _prompt: next(approvals))

    exit_code = database_privileges_operator.main(
        [
            "--deployment-id",
            "20261205T023810Z-ae1c9447385f-r29",
            "--policy-file",
            str(tmp_path / "policy.sql"),
            "--verification-file",
            str(tmp_path / "verification.sql"),
            "--records-root",
            str(tmp_path),
        ]
    )

    output = capsys.readouterr()
    allow_calls = [
        call
        for call in runner.calls
        if call[:3] == ("sql", "instances", "patch") and "--data-api-access=ALLOW_DATA_API" in call
    ]
    assert exit_code == 0
    assert store.operation is not None
    assert store.result is not None
    assert allow_calls == []
    assert runner.data_api is False
    assert runner.user is False
    assert "Existing Data API access will be reused: true" in output.err
    assert "must be disabled before a new operation" not in output.err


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
