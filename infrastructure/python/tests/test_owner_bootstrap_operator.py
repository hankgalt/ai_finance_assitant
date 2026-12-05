"""Standalone one-time Finance owner-bootstrap operator behavior."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from io import StringIO
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.gcp_project import CommandResult
from finance_assistant_infrastructure.integration_input import document_digest
from finance_assistant_infrastructure.operator_diagnostics import OperatorDiagnostics
from finance_assistant_infrastructure.operator_records import (
    OperatorRecordStore,
    OwnerBootstrapCleanupRecoveryRecord,
    OwnerBootstrapOperationRecord,
)
from finance_assistant_infrastructure.owner_bootstrap_operator import (
    _open_browser,
    execute_owner_bootstrap,
    owner_bootstrap_arm_sql,
    owner_bootstrap_cleanup_sql,
)

PROJECT_ID = "finance-app-staging"
PROJECT_NUMBER = "123456789012"
ACCOUNT = "finance-operator@example.com"
PRINCIPAL_ID = "principal-" + "8" * 64
CHALLENGE = "bootstrap_token_0123456789abcdefghijklmnop"
NOW = datetime(2026, 12, 4, 7, 0, tzinfo=UTC)
REPO_ROOT = Path(__file__).resolve().parents[3]


def _environment() -> dict[str, str]:
    return {
        "FA_GCP_PROJECT_ID": PROJECT_ID,
        "FA_GCP_PROJECT_NUMBER": PROJECT_NUMBER,
        "FA_GCP_BILLING_ACCOUNT_ID": "ABCDEF-123456-ABCDEF",
        "FA_GCP_ORGANIZATION_ID": "123456789012",
    }


def _row(marker: str, *, consumed: bool, pending: bool = False) -> dict[str, object]:
    values = [
        marker,
        "6",
        "1" if consumed else "0",
        "1" if consumed else "0",
        PRINCIPAL_ID if consumed else "",
        "2026-12-04T07:02:00+00:00" if consumed else "",
        "app_platform_authenticated_login" if consumed else "",
        "2" if consumed else "",
        "owner" if consumed else "",
        "active" if consumed else "",
        "false",
        (NOW + timedelta(minutes=5)).isoformat() if pending else "",
    ]
    return {"results": [{"rows": [{"values": [{"value": value} for value in values]}]}]}


class BootstrapRunner:
    """Stateful provider seam for one standalone owner-bootstrap operation."""

    def __init__(
        self,
        *,
        initially_consumed: bool = False,
        pending: bool = False,
        data_api_enabled: bool = False,
        temporary_user_exists: bool = False,
        polls_before_consumed: int = 0,
        interrupt_on_result: bool = False,
        bootstrap_protocol_version: str = "2",
    ) -> None:
        self.consumed = initially_consumed
        self.pending = pending
        self.data_api = data_api_enabled
        self.user_exists = temporary_user_exists
        self.polls_before_consumed = polls_before_consumed
        self.interrupt_on_result = interrupt_on_result
        self.bootstrap_protocol_version = bootstrap_protocol_version
        self.result_reads = 0
        self.calls: list[tuple[str, ...]] = []
        self.sql: list[str] = []

    def run(self, arguments: Sequence[str]) -> CommandResult:
        command = tuple(arguments)
        self.calls.append(command)
        if command[:2] == ("projects", "describe"):
            return self._json({"projectId": PROJECT_ID, "projectNumber": PROJECT_NUMBER})
        if command[:2] == ("auth", "list"):
            return CommandResult(0, ACCOUNT + "\n", "")
        if command[:3] == ("run", "services", "describe"):
            return self._json(
                {
                    "latestReadyRevision": "finance-backend-00024-abc",
                    "template": {
                        "serviceAccount": (f"finance-backend@{PROJECT_ID}.iam.gserviceaccount.com"),
                        "containers": [
                            {
                                "name": "backend",
                                "env": [
                                    {
                                        "name": "AIFA_OWNER_BOOTSTRAP_PROTOCOL_VERSION",
                                        "value": self.bootstrap_protocol_version,
                                    },
                                    {"name": "AIFA_IDENTITY_MODE", "value": "app_platform"},
                                    {
                                        "name": "AIFA_APP_PLATFORM_ISSUER",
                                        "value": ("https://apps-staging.comfforts.com/_platform"),
                                    },
                                    {"name": "AIFA_STORAGE_BACKEND", "value": "postgres"},
                                    {
                                        "name": "AIFA_STORAGE_EXPECTED_SCHEMA_VERSION",
                                        "value": "6",
                                    },
                                ],
                            }
                        ],
                    },
                }
            )
        if command[:3] == ("sql", "instances", "describe"):
            access = "ALLOW_DATA_API" if self.data_api else "DISALLOW_DATA_API"
            return self._json(
                {"name": "aifa-staging-postgres", "settings": {"dataApiAccess": access}}
            )
        if command[:3] == ("sql", "users", "list"):
            users = [{"name": ACCOUNT, "type": "CLOUD_IAM_USER"}] if self.user_exists else []
            return self._json(users)
        if command[:3] == ("sql", "instances", "patch"):
            self.data_api = "--data-api-access=ALLOW_DATA_API" in command
            return CommandResult(0, "", "")
        if command[:3] == ("sql", "users", "create"):
            self.user_exists = True
            return CommandResult(0, "", "")
        if command[:3] == ("sql", "users", "delete"):
            self.user_exists = False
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
                                        ]
                                    }
                                ]
                            }
                        ]
                    }
                )
            if "finance_owner_bootstrap_preflight_v1" in sql:
                return self._json(
                    _row(
                        "finance_owner_bootstrap_preflight_v1",
                        consumed=self.consumed,
                        pending=self.pending,
                    )
                )
            if "finance_owner_bootstrap_armed_v1" in sql:
                return self._marker("finance_owner_bootstrap_armed_v1")
            if "finance_owner_bootstrap_result_v1" in sql:
                if self.interrupt_on_result:
                    self.interrupt_on_result = False
                    raise KeyboardInterrupt
                self.result_reads += 1
                if self.result_reads <= self.polls_before_consumed:
                    return self._json(
                        _row("finance_owner_bootstrap_result_v1", consumed=False, pending=True)
                    )
                self.consumed = True
                self.pending = False
                return self._json(_row("finance_owner_bootstrap_result_v1", consumed=True))
            if "finance_owner_bootstrap_challenge_cleanup_v1" in sql:
                self.pending = False
                return self._marker("finance_owner_bootstrap_challenge_cleanup_v1")
        raise AssertionError(f"unexpected command: {command}")

    @staticmethod
    def _json(value: object) -> CommandResult:
        return CommandResult(0, json.dumps(value), "")

    @classmethod
    def _marker(cls, value: str) -> CommandResult:
        return cls._json({"results": [{"rows": [{"values": [{"value": value}]}]}]})


def test_sql_contract_never_contains_the_raw_challenge() -> None:
    digest = "a" * 64
    arm = owner_bootstrap_arm_sql(
        challenge_digest=digest,
        now=NOW,
        expires_at=NOW + timedelta(minutes=10),
    )
    cleanup = owner_bootstrap_cleanup_sql(digest)

    assert CHALLENGE not in arm
    assert CHALLENGE not in cleanup
    assert digest in arm
    assert digest in cleanup
    assert "owner_bootstrap_consumed = 0" in arm
    assert "COUNT(*) FROM application_principals" in arm
    assert "platform_integration_bundle_digest = NULL" in arm


def test_operator_creates_owner_without_a_deployment_transaction(tmp_path: Path) -> None:
    root = tmp_path / ".operator-records"
    runner = BootstrapRunner()
    opened: list[str] = []
    output = StringIO()

    def open_browser(url: str) -> bool:
        opened.append(url)
        return True

    result = execute_owner_bootstrap(
        store=OperatorRecordStore(root),
        project_environment=_environment(),
        runner=runner,  # type: ignore[arg-type]
        diagnostics=OperatorDiagnostics("owner-bootstrap"),
        confirm=lambda _prompt: True,
        open_browser=open_browser,
        challenge_factory=lambda: CHALLENGE,
        operation_nonce_factory=lambda: "a" * 12,
        sleep=lambda _seconds: None,
        clock=lambda: NOW,
        output=output,
    )

    assert result.status == "created"
    assert result.record.principal_id == PRINCIPAL_ID
    directory = root / "staging/owner-bootstrap/20261204T070000Z-aaaaaaaaaaaa"
    assert (directory / "operation.v1.json").is_file()
    assert (directory / "result.v1.json").is_file()
    assert (directory / "cleanup-recovery.v1.json").is_file()
    assert CHALLENGE not in (directory / "operation.v1.json").read_text(encoding="utf-8")
    assert CHALLENGE not in (directory / "result.v1.json").read_text(encoding="utf-8")
    assert all(CHALLENGE not in " ".join(command) for command in runner.calls)
    assert runner.data_api is False
    assert runner.user_exists is False
    assert len(opened) == 1
    assert not any(command[:3] == ("run", "jobs", "describe") for command in runner.calls)
    logout = urlsplit(opened[0])
    assert logout.path == "/_platform/logout"
    return_to = urlsplit(parse_qs(logout.query)["return_to"][0])
    assert return_to.path == "/finance_assistant/api/v1/identity/bootstrap-owner"
    assert parse_qs(return_to.query) == {"bootstrap_token": [CHALLENGE]}
    assert "No deployment transaction, Cloud Run job, or App Platform task" in output.getvalue()


def test_operator_polls_every_three_seconds_with_clear_browser_guidance(tmp_path: Path) -> None:
    runner = BootstrapRunner(polls_before_consumed=2)
    sleeps: list[float] = []
    output = StringIO()

    result = execute_owner_bootstrap(
        store=OperatorRecordStore(tmp_path / ".operator-records"),
        project_environment=_environment(),
        runner=runner,  # type: ignore[arg-type]
        diagnostics=OperatorDiagnostics("owner-bootstrap"),
        confirm=lambda _prompt: True,
        open_browser=lambda _url: True,
        challenge_factory=lambda: CHALLENGE,
        operation_nonce_factory=lambda: "d" * 12,
        sleep=sleeps.append,
        clock=lambda: NOW,
        output=output,
    )

    assert result.status == "created"
    assert sleeps == [3.0, 3.0]
    transcript = output.getvalue()
    assert "there is no second confirmation step" in transcript
    assert "Polling every 3 seconds" in transcript
    assert "next one or two polls" in transcript


def test_interrupt_announces_and_completes_temporary_capability_cleanup(tmp_path: Path) -> None:
    runner = BootstrapRunner(interrupt_on_result=True)
    output = StringIO()

    with pytest.raises(KeyboardInterrupt):
        execute_owner_bootstrap(
            store=OperatorRecordStore(tmp_path / ".operator-records"),
            project_environment=_environment(),
            runner=runner,  # type: ignore[arg-type]
            diagnostics=OperatorDiagnostics("owner-bootstrap"),
            confirm=lambda _prompt: True,
            open_browser=lambda _url: True,
            challenge_factory=lambda: CHALLENGE,
            operation_nonce_factory=lambda: "e" * 12,
            sleep=lambda _seconds: None,
            clock=lambda: NOW,
            output=output,
        )

    assert runner.data_api is False
    assert runner.user_exists is False
    assert runner.pending is False
    operation_directory = (
        tmp_path / ".operator-records/staging/owner-bootstrap/20261204T070000Z-eeeeeeeeeeee"
    )
    assert (operation_directory / "cleanup-recovery.v1.json").is_file()
    assert "Interrupt received" in output.getvalue()
    assert "Temporary database capability removed and Data API disabled" in output.getvalue()


@pytest.mark.parametrize(
    ("data_api_enabled", "temporary_user_exists", "expect_allow_patch", "expect_user_create"),
    [
        (True, False, False, True),
        (False, True, True, False),
        (True, True, False, False),
    ],
)
def test_matching_incomplete_attempt_can_reuse_any_residual_capability_posture(
    tmp_path: Path,
    *,
    data_api_enabled: bool,
    temporary_user_exists: bool,
    expect_allow_patch: bool,
    expect_user_create: bool,
) -> None:
    root = tmp_path / ".operator-records"
    store = OperatorRecordStore(root)
    interrupted_id = "20261204T065900Z-" + "f" * 12
    interrupted_directory = store.create_owner_bootstrap_directory(interrupted_id)
    store.write_owner_bootstrap_operation(
        interrupted_directory,
        OwnerBootstrapOperationRecord(
            operation_id=interrupted_id,
            project_id=PROJECT_ID,
            project_number=PROJECT_NUMBER,
            backend_revision="finance-backend-00023-old",
            operator_account=ACCOUNT,
            temporary_database_roles=(
                "cloudsqlsuperuser",
                f"finance-migration@{PROJECT_ID}.iam",
            ),
            approved_at=NOW - timedelta(minutes=1),
        ),
    )
    runner = BootstrapRunner(
        data_api_enabled=data_api_enabled,
        temporary_user_exists=temporary_user_exists,
    )
    prompts: list[str] = []

    def confirm(prompt: str) -> bool:
        prompts.append(prompt)
        return True

    result = execute_owner_bootstrap(
        store=store,
        project_environment=_environment(),
        runner=runner,  # type: ignore[arg-type]
        diagnostics=OperatorDiagnostics("owner-bootstrap"),
        confirm=confirm,
        open_browser=lambda _url: True,
        challenge_factory=lambda: CHALLENGE,
        operation_nonce_factory=lambda: "1" * 12,
        sleep=lambda _seconds: None,
        clock=lambda: NOW,
    )

    assert result.status == "created"
    assert prompts[0] == "Reuse this capability and guarantee cleanup in this run? [y/N] "
    assert (interrupted_directory / "cleanup-recovery.v1.json").is_file()
    retry_directory = root / "staging/owner-bootstrap/20261204T070000Z-111111111111"
    assert (retry_directory / "cleanup-recovery.v1.json").is_file()
    allow_patches = [
        call
        for call in runner.calls
        if call[:3] == ("sql", "instances", "patch") and "--data-api-access=ALLOW_DATA_API" in call
    ]
    user_creates = [call for call in runner.calls if call[:3] == ("sql", "users", "create")]
    assert bool(allow_patches) is expect_allow_patch
    assert bool(user_creates) is expect_user_create
    assert runner.data_api is False
    assert runner.user_exists is False


def test_unbound_residual_capability_is_reused_and_cleaned(tmp_path: Path) -> None:
    runner = BootstrapRunner(data_api_enabled=True)
    prompts: list[str] = []

    def confirm(prompt: str) -> bool:
        prompts.append(prompt)
        return True

    result = execute_owner_bootstrap(
        store=OperatorRecordStore(tmp_path / ".operator-records"),
        project_environment=_environment(),
        runner=runner,  # type: ignore[arg-type]
        diagnostics=OperatorDiagnostics("owner-bootstrap"),
        confirm=confirm,
        open_browser=lambda _url: True,
        challenge_factory=lambda: CHALLENGE,
        operation_nonce_factory=lambda: "2" * 12,
        sleep=lambda _seconds: None,
        clock=lambda: NOW,
    )

    assert result.status == "created"
    assert prompts[0] == "Reuse this capability and guarantee cleanup in this run? [y/N] "
    assert runner.data_api is False
    assert runner.user_exists is False


def test_cleaned_attempt_is_not_rebound_while_later_residue_is_still_reused(
    tmp_path: Path,
) -> None:
    root = tmp_path / ".operator-records"
    store = OperatorRecordStore(root)
    operation_id = "20261204T065900Z-" + "f" * 12
    operation_directory = store.create_owner_bootstrap_directory(operation_id)
    operation = OwnerBootstrapOperationRecord(
        operation_id=operation_id,
        project_id=PROJECT_ID,
        project_number=PROJECT_NUMBER,
        backend_revision="finance-backend-00023-old",
        operator_account=ACCOUNT,
        temporary_database_roles=(
            "cloudsqlsuperuser",
            f"finance-migration@{PROJECT_ID}.iam",
        ),
        approved_at=NOW - timedelta(minutes=1),
    )
    store.write_owner_bootstrap_operation(operation_directory, operation)
    store.write_owner_bootstrap_cleanup_recovery(
        operation_directory,
        OwnerBootstrapCleanupRecoveryRecord(
            operation_id=operation.operation_id,
            operation_digest=document_digest(operation),
            project_id=operation.project_id,
            project_number=operation.project_number,
            approved_at=operation.approved_at,
            recovered_at=NOW,
        ),
    )
    runner = BootstrapRunner(data_api_enabled=True)

    result = execute_owner_bootstrap(
        store=store,
        project_environment=_environment(),
        runner=runner,  # type: ignore[arg-type]
        diagnostics=OperatorDiagnostics("owner-bootstrap"),
        confirm=lambda _prompt: True,
        open_browser=lambda _url: True,
        challenge_factory=lambda: CHALLENGE,
        operation_nonce_factory=lambda: "3" * 12,
        sleep=lambda _seconds: None,
        clock=lambda: NOW,
    )

    assert result.status == "created"
    assert runner.data_api is False
    assert runner.user_exists is False
    current_directory = root / "staging/owner-bootstrap/20261204T070000Z-333333333333"
    assert (current_directory / "cleanup-recovery.v1.json").is_file()


def test_operator_refuses_backend_without_current_bootstrap_protocol(tmp_path: Path) -> None:
    runner = BootstrapRunner(bootstrap_protocol_version="1")

    with pytest.raises(RuntimeError, match="owner-bootstrap posture is invalid"):
        execute_owner_bootstrap(
            store=OperatorRecordStore(tmp_path / ".operator-records"),
            project_environment=_environment(),
            runner=runner,  # type: ignore[arg-type]
            diagnostics=OperatorDiagnostics("owner-bootstrap"),
            confirm=lambda _prompt: pytest.fail("old backend must refuse before approval"),
            clock=lambda: NOW,
        )

    assert runner.data_api is False
    assert runner.user_exists is False


def test_existing_consumed_state_is_an_idempotent_unchanged_result(tmp_path: Path) -> None:
    runner = BootstrapRunner(initially_consumed=True)
    prompts: list[str] = []

    def confirm(prompt: str) -> bool:
        prompts.append(prompt)
        return True

    result = execute_owner_bootstrap(
        store=OperatorRecordStore(tmp_path / ".operator-records"),
        project_environment=_environment(),
        runner=runner,  # type: ignore[arg-type]
        diagnostics=OperatorDiagnostics("owner-bootstrap"),
        confirm=confirm,
        open_browser=lambda _url: pytest.fail("consumed bootstrap must not open a browser"),
        operation_nonce_factory=lambda: "b" * 12,
        clock=lambda: NOW,
    )

    assert result.status == "unchanged"
    assert len(prompts) == 1
    assert runner.data_api is False
    assert runner.user_exists is False


def test_unexpired_existing_challenge_refuses_and_cleans_temporary_access(
    tmp_path: Path,
) -> None:
    runner = BootstrapRunner(pending=True)

    with pytest.raises(RuntimeError, match="another owner-bootstrap challenge is still pending"):
        execute_owner_bootstrap(
            store=OperatorRecordStore(tmp_path / ".operator-records"),
            project_environment=_environment(),
            runner=runner,  # type: ignore[arg-type]
            diagnostics=OperatorDiagnostics("owner-bootstrap"),
            confirm=lambda _prompt: True,
            operation_nonce_factory=lambda: "c" * 12,
            clock=lambda: NOW,
        )

    assert runner.data_api is False
    assert runner.user_exists is False


def test_make_interface_is_standalone() -> None:
    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    target = makefile.split("bootstrap-owner:", maxsplit=1)[1].split("\n\n", maxsplit=1)[0]

    assert "DEPLOYMENT_ID" not in target
    assert "finance_assistant_infrastructure.owner_bootstrap_operator" in target
    assert "app-platform" not in target


def test_browser_adapter_records_an_unexpected_error_at_its_boundary(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def fail(_url: str) -> bool:
        raise RuntimeError("private browser failure")

    monkeypatch.setattr("webbrowser.open", fail)
    diagnostics = OperatorDiagnostics(
        "owner-bootstrap",
        diagnostic_id_factory=lambda: "7" * 32,
    )

    with pytest.raises(UnexpectedInfrastructureError) as raised:
        _open_browser("https://apps-staging.comfforts.com", diagnostics)

    assert isinstance(raised.value.__cause__, RuntimeError)
    output = capsys.readouterr().err
    assert output.count("event=unexpected-error") == 1
    assert "private browser failure" not in output
