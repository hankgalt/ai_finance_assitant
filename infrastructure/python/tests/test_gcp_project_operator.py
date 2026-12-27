"""Finance application-project operator and exact-readback tests."""

from __future__ import annotations

import io
import json
import subprocess
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path

import pytest

from finance_assistant_infrastructure import gcp_project_cli
from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.gcp_project import (
    BOOTSTRAP_SERVICES,
    PROJECT_ENVIRONMENT_KEYS,
    CommandResult,
    GcloudCommandRunner,
    GcpProjectLifecycle,
    PlatformConnectPreview,
    ProjectBootstrapPreview,
    ProjectConfiguration,
    ProjectConfigurationError,
    ProjectOperationError,
    _provider_failure_message,
    cloud_run_service_agent_email,
    load_project_environment,
)
from finance_assistant_infrastructure.gcp_project_cli import (
    DEFAULT_PROJECT_ENVIRONMENT_FILE,
    _confirm,
)
from finance_assistant_infrastructure.operator_diagnostics import OperatorDiagnostics

PROJECT_ID = "finance-assistant-staging"
PROJECT_NUMBER = "123456789012"
BILLING_ACCOUNT = "ABCDEF-123456-ABCDEF"
PARENT_ID = "123456789012"
ACTIVE_ACCOUNT = "finance-operator@example.com"
REPO_ROOT = Path(__file__).resolve().parents[3]


def _environment(**overrides: str) -> dict[str, str]:
    """Return synthetic operator selections with test-only overrides and no external access."""

    values = {
        "FA_GCP_PROJECT_ID": PROJECT_ID,
        "FA_GCP_PROJECT_NUMBER": PROJECT_NUMBER,
        "FA_GCP_PROJECT_NAME": "Finance Assistant Staging",
        "FA_GCP_BILLING_ACCOUNT_ID": BILLING_ACCOUNT,
        "FA_GCP_FOLDER_ID": PARENT_ID,
    }
    values.update(overrides)
    return values


def _local_project_environment_file(tmp_path: Path) -> Path:
    """Create an isolated configuration directory and return its not-yet-written file path."""

    environment_directory = tmp_path / ".env"
    environment_directory.mkdir()
    return environment_directory / ".gcp.env"


def _set_project_environment(
    monkeypatch: pytest.MonkeyPatch,
    **overrides: str,
) -> None:
    """Replace allow-listed process values for one test without reading provider state."""

    for key in PROJECT_ENVIRONMENT_KEYS:
        monkeypatch.delenv(key, raising=False)
    for key, value in _environment(**overrides).items():
        monkeypatch.setenv(key, value)


def test_unrecognized_provider_failure_does_not_reflect_sensitive_output() -> None:
    """Unknown provider errors collapse to the safe operation label."""

    result = CommandResult(
        1,
        "",
        "ERROR: billingAccounts/ABCDEF-123456-ABCDEF failed for private@example.com",
    )

    assert _provider_failure_message("billing link", result) == "billing link failed"


class FakeGcloudRunner:
    """Stateful provider double for project lifecycle behavior."""

    def __init__(
        self,
        *,
        exists: bool = True,
        project_number: str = PROJECT_NUMBER,
        parent: str = f"folders/{PARENT_ID}",
        billing_account: str | None = f"billingAccounts/{BILLING_ACCOUNT}",
        billing_enabled: bool = True,
        services: frozenset[str] = BOOTSTRAP_SERVICES,
        parent_display_name: str = "Finance Applications",
        parent_state: str = "ACTIVE",
        billing_display_name: str = "Finance Billing",
        billing_open: bool = True,
        active_account: str = ACTIVE_ACCOUNT,
        ambiguous_missing_project: bool = False,
        project_create_fails: bool = False,
        billing_link_fails_with_quota: bool = False,
        service_agent_role_granted: bool = True,
    ) -> None:
        """Store deterministic provider posture and failure selections without external access."""

        self.exists = exists
        self.project_number = project_number
        self.parent = parent
        self.billing_account = billing_account
        self.billing_enabled = billing_enabled
        self.services = services
        self.parent_display_name = parent_display_name
        self.parent_state = parent_state
        self.billing_display_name = billing_display_name
        self.billing_open = billing_open
        self.active_account = active_account
        self.ambiguous_missing_project = ambiguous_missing_project
        self.project_create_fails = project_create_fails
        self.billing_link_fails_with_quota = billing_link_fails_with_quota
        self.service_agent_role_granted = service_agent_role_granted
        self.calls: list[tuple[str, ...]] = []

    def run(self, arguments: Sequence[str]) -> CommandResult:
        """Return bounded synthetic gcloud output and record the requested argument vector."""

        command = tuple(arguments)
        self.calls.append(command)
        if command[:2] == ("projects", "describe"):
            if not self.exists:
                if self.ambiguous_missing_project:
                    return CommandResult(
                        1,
                        "",
                        "does not have permission to access projects instance "
                        "(or it may not exist): The caller does not have permission",
                    )
                return CommandResult(1, "", "NOT_FOUND: project does not exist")
            parent_kind, parent_id = self.parent.split("/", maxsplit=1)
            parent_type = "folder" if parent_kind == "folders" else "organization"
            return CommandResult(
                0,
                json.dumps(
                    {
                        "projectId": PROJECT_ID,
                        "projectNumber": self.project_number,
                        "lifecycleState": "ACTIVE",
                        "parent": {"type": parent_type, "id": parent_id},
                    }
                ),
                "",
            )
        if command[:2] == ("auth", "list"):
            return CommandResult(
                0,
                json.dumps([{"account": self.active_account, "status": "ACTIVE"}]),
                "",
            )
        if command[:3] == ("resource-manager", "folders", "describe"):
            return CommandResult(
                0,
                json.dumps(
                    {
                        "name": f"folders/{command[3]}",
                        "displayName": self.parent_display_name,
                        "lifecycleState": self.parent_state,
                    }
                ),
                "",
            )
        if command[:2] == ("organizations", "describe"):
            return CommandResult(
                0,
                json.dumps(
                    {
                        "name": f"organizations/{command[2]}",
                        "displayName": self.parent_display_name,
                        "state": self.parent_state,
                    }
                ),
                "",
            )
        if command[:3] == ("billing", "accounts", "describe"):
            return CommandResult(
                0,
                json.dumps(
                    {
                        "name": f"billingAccounts/{command[3]}",
                        "displayName": self.billing_display_name,
                        "open": self.billing_open,
                    }
                ),
                "",
            )
        if command[:3] == ("billing", "projects", "describe"):
            document: dict[str, object] = {"billingEnabled": self.billing_enabled}
            if self.billing_account is not None:
                document["billingAccountName"] = self.billing_account
            return CommandResult(0, json.dumps(document), "")
        if command[:2] == ("services", "list"):
            return CommandResult(
                0,
                json.dumps(
                    [
                        {"name": f"projects/{PROJECT_NUMBER}/services/{service}"}
                        for service in sorted(self.services)
                    ]
                ),
                "",
            )
        if command[:2] == ("projects", "get-iam-policy"):
            email = cloud_run_service_agent_email(self.project_number)
            bindings = (
                [
                    {
                        "role": "roles/run.serviceAgent",
                        "members": [f"serviceAccount:{email}"],
                    }
                ]
                if self.service_agent_role_granted
                else []
            )
            return CommandResult(0, json.dumps({"bindings": bindings}), "")
        if command[:2] == ("projects", "create"):
            if self.project_create_fails:
                return CommandResult(
                    1,
                    "",
                    "ERROR: (gcloud.projects.create) Project creation failed. The project ID "
                    "you specified is already in use by another project. Please try an "
                    "alternative ID.",
                )
            self.exists = True
            return CommandResult(0, "", "")
        if command[:3] == ("billing", "projects", "link"):
            if self.billing_link_fails_with_quota:
                return CommandResult(
                    1,
                    "",
                    "ERROR: (gcloud.billing.projects.link) FAILED_PRECONDITION: Precondition "
                    "check failed.\n- '@type': type.googleapis.com/google.rpc.QuotaFailure\n"
                    "  violations:\n  - description: 'Cloud billing quota exceeded: "
                    "https://support.google.com/code/contact/billing_quota_increase'\n",
                )
            self.billing_enabled = True
            self.billing_account = f"billingAccounts/{BILLING_ACCOUNT}"
            return CommandResult(0, "", "")
        if command[:2] == ("services", "enable"):
            self.services = BOOTSTRAP_SERVICES
            return CommandResult(0, "", "")
        if command[:4] == ("beta", "services", "identity", "create"):
            return CommandResult(
                0,
                json.dumps({"email": cloud_run_service_agent_email(self.project_number)}),
                "",
            )
        if command[:2] == ("projects", "add-iam-policy-binding"):
            self.service_agent_role_granted = True
            return CommandResult(0, "", "")
        raise AssertionError(f"unexpected fake gcloud command: {command}")


def _configuration(
    environment: Mapping[str, str] | None = None,
    *,
    require_number: bool = True,
    require_name: bool = True,
) -> ProjectConfiguration:
    """Build one validated synthetic configuration without consulting gcloud defaults."""

    return ProjectConfiguration.from_environment(
        environment or _environment(),
        require_number=require_number,
        require_name=require_name,
    )


def test_project_configuration_requires_exact_id_number_billing_and_one_parent() -> None:
    """Reject missing or ambiguous selections before any provider adapter can run."""

    with pytest.raises(ProjectConfigurationError, match="FA_GCP_PROJECT_ID"):
        _configuration(_environment(FA_GCP_PROJECT_ID=""))
    with pytest.raises(ProjectConfigurationError, match="FA_GCP_PROJECT_NUMBER"):
        _configuration(_environment(FA_GCP_PROJECT_NUMBER=""))
    with pytest.raises(ProjectConfigurationError, match="FA_GCP_BILLING_ACCOUNT_ID"):
        _configuration(_environment(FA_GCP_BILLING_ACCOUNT_ID="billingAccounts/invalid"))
    with pytest.raises(ProjectConfigurationError, match="exactly one"):
        _configuration(_environment(FA_GCP_ORGANIZATION_ID="987654321098"))


def test_local_project_environment_supplies_unexported_values(tmp_path: Path) -> None:
    """Load allow-listed local selections without executing file contents or provider calls."""

    environment_file = _local_project_environment_file(tmp_path)
    environment_file.write_text(
        "\n".join(
            (
                "# Finance-owned project selection",
                "FA_DEBUG=1",
                f"FA_GCP_PROJECT_ID={PROJECT_ID}",
                "FA_GCP_PROJECT_NAME='Finance Assistant Staging'",
                f"FA_GCP_PROJECT_NUMBER={PROJECT_NUMBER}",
                f"FA_GCP_BILLING_ACCOUNT_ID={BILLING_ACCOUNT}",
                f"FA_GCP_FOLDER_ID={PARENT_ID}",
                "FA_GCP_ORGANIZATION_ID=",
            )
        ),
        encoding="utf-8",
    )

    loaded = load_project_environment({}, environment_file)
    configuration = _configuration(loaded)

    assert configuration.project_id == PROJECT_ID
    assert configuration.project_name == "Finance Assistant Staging"
    assert configuration.parent.reference == f"folders/{PARENT_ID}"
    assert "FA_DEBUG" not in loaded


def test_explicit_environment_overrides_local_file_including_empty_value(tmp_path: Path) -> None:
    """Give process selections precedence, including an empty value that clears a choice."""

    organization_id = "987654321098"
    environment_file = _local_project_environment_file(tmp_path)
    environment_file.write_text(
        "\n".join(
            (
                "FA_GCP_PROJECT_ID=wrong-project",
                "FA_GCP_PROJECT_NAME=Wrong Project",
                f"FA_GCP_PROJECT_NUMBER={PROJECT_NUMBER}",
                f"FA_GCP_BILLING_ACCOUNT_ID={BILLING_ACCOUNT}",
                f"FA_GCP_FOLDER_ID={PARENT_ID}",
            )
        ),
        encoding="utf-8",
    )
    explicit = {
        "FA_GCP_PROJECT_ID": PROJECT_ID,
        "FA_GCP_PROJECT_NAME": "Finance Assistant Staging",
        "FA_GCP_FOLDER_ID": "",
        "FA_GCP_ORGANIZATION_ID": organization_id,
    }

    loaded = load_project_environment(explicit, environment_file)
    configuration = _configuration(loaded)

    assert configuration.project_id == PROJECT_ID
    assert configuration.parent.reference == f"organizations/{organization_id}"


@pytest.mark.parametrize(
    "contents, message",
    [
        ("UNRELATED=value", "unsupported key"),
        (f"FA_GCP_PROJECT_ID={PROJECT_ID}\nFA_GCP_PROJECT_ID=duplicate", "repeats"),
        ("FA_GCP_PROJECT_ID", "KEY=VALUE"),
        ("FA_GCP_PROJECT_NAME='unfinished", "unmatched quotes"),
    ],
)
def test_local_project_environment_rejects_ambiguous_input(
    tmp_path: Path,
    contents: str,
    message: str,
) -> None:
    """Reject one malformed local file without disclosing its operator-local path.

    The parametrized input is written beneath the isolated temporary directory, then parsed with
    no process overrides. Each unsupported, duplicate, syntactically incomplete, or improperly
    quoted selection must raise ``ProjectConfigurationError`` containing the bounded reason but
    not the file path. The test performs local fixture I/O only and grants no provider authority.
    """

    environment_file = _local_project_environment_file(tmp_path)
    environment_file.write_text(contents, encoding="utf-8")

    with pytest.raises(ProjectConfigurationError, match=message) as captured:
        load_project_environment({}, environment_file)

    assert str(environment_file) not in str(captured.value)


def test_local_project_environment_read_failure_does_not_disclose_path(tmp_path: Path) -> None:
    """Record an unexpected local read failure once without exposing its path.

    The temporary directory is deliberately passed where a file is required, exercising the local
    read failure without provider access. The canonical unexpected error and diagnostic record
    must exclude the supplied path; no file or cloud state is mutated.
    """

    output = io.StringIO()
    diagnostics = OperatorDiagnostics(
        "project-environment",
        output=output,
        diagnostic_id_factory=lambda: "c" * 32,
        clock=lambda: datetime(2026, 12, 3, 12, 0, tzinfo=UTC),
    )
    with pytest.raises(UnexpectedInfrastructureError) as captured:
        load_project_environment({}, tmp_path, diagnostics=diagnostics)

    assert str(tmp_path) not in str(captured.value)
    assert isinstance(captured.value.__cause__, OSError)
    assert output.getvalue().count("event=unexpected-error") == 1
    assert str(tmp_path) not in output.getvalue()


def test_unmigrated_project_environment_caller_retains_bounded_read_failure(
    tmp_path: Path,
) -> None:
    """Avoid changing unrelated entry points before they adopt canonical diagnostics."""

    with pytest.raises(ProjectConfigurationError, match="could not be read") as captured:
        load_project_environment({}, tmp_path)

    assert str(tmp_path) not in str(captured.value)


def test_project_environment_invalid_utf8_remains_expected_input_failure(tmp_path: Path) -> None:
    """Treat malformed configuration bytes as a refusal rather than a software error."""

    environment_file = _local_project_environment_file(tmp_path)
    environment_file.write_bytes(b"FA_GCP_PROJECT_ID=\xff")
    output = io.StringIO()
    diagnostics = OperatorDiagnostics("project-environment", output=output)

    with pytest.raises(ProjectConfigurationError, match="valid UTF-8") as captured:
        load_project_environment({}, environment_file, diagnostics=diagnostics)

    assert str(environment_file) not in str(captured.value)
    assert output.getvalue() == ""


def test_project_environment_records_unforeseen_read_exception_at_boundary(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Do not defer an unforeseen filesystem-adapter exception to the CLI safety net."""

    output = io.StringIO()
    diagnostics = OperatorDiagnostics(
        "project-environment",
        output=output,
        diagnostic_id_factory=lambda: "e" * 32,
        clock=lambda: datetime(2026, 12, 3, 12, 0, tzinfo=UTC),
    )

    def fail_read(*args: object, **kwargs: object) -> str:
        del args, kwargs
        raise RuntimeError("private read failure")

    monkeypatch.setattr(Path, "read_text", fail_read)

    with pytest.raises(UnexpectedInfrastructureError) as captured:
        load_project_environment({}, tmp_path / ".gcp.env", diagnostics=diagnostics)

    assert isinstance(captured.value.__cause__, RuntimeError)
    assert captured.value.diagnostic_id == "e" * 32
    value = output.getvalue()
    assert value.count("event=unexpected-error") == 1
    assert "operation=read-file" in value
    assert "private read failure" not in value


@pytest.mark.parametrize("exception_type", (OSError, RuntimeError))
def test_gcloud_runner_records_and_chains_every_process_exception(
    monkeypatch: pytest.MonkeyPatch,
    exception_type: type[Exception],
) -> None:
    """Classify known and unforeseen exceptions at the gcloud boundary exactly once."""

    output = io.StringIO()
    diagnostics = OperatorDiagnostics(
        "gcloud-cli",
        output=output,
        diagnostic_id_factory=lambda: "d" * 32,
        clock=lambda: datetime(2026, 12, 3, 12, 0, tzinfo=UTC),
    )

    def fail_process(*args: object, **kwargs: object) -> None:
        del args, kwargs
        raise exception_type("token=do-not-log")

    monkeypatch.setattr(
        "finance_assistant_infrastructure.gcp_project.subprocess.run",
        fail_process,
    )

    with pytest.raises(UnexpectedInfrastructureError) as captured:
        GcloudCommandRunner(diagnostics=diagnostics).run(["projects", "describe", PROJECT_ID])

    assert isinstance(captured.value.__cause__, exception_type)
    assert captured.value.diagnostic_id == "d" * 32
    value = output.getvalue()
    assert value.count("event=unexpected-error") == 1
    assert "operation=execute-command" in value
    assert "token" not in value
    assert "do-not-log" not in value


def test_gcloud_runner_prints_nonzero_provider_error_only_in_debug(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Expose the original gcloud failure at its subprocess boundary only in debug mode."""

    def failed_process(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        del args, kwargs
        return subprocess.CompletedProcess(
            args=["gcloud"],
            returncode=1,
            stdout="",
            stderr="FAILED_PRECONDITION: billing account requires attention",
        )

    monkeypatch.setattr(
        "finance_assistant_infrastructure.gcp_project.subprocess.run",
        failed_process,
    )
    normal_output = io.StringIO()
    normal = GcloudCommandRunner(
        diagnostics=OperatorDiagnostics("gcloud-cli", output=normal_output)
    ).run(["billing", "projects", "describe", PROJECT_ID])
    assert normal.returncode == 1
    assert normal_output.getvalue() == ""

    debug_output = io.StringIO()
    debug = GcloudCommandRunner(
        diagnostics=OperatorDiagnostics("gcloud-cli", debug=True, output=debug_output)
    ).run(["billing", "projects", "describe", PROJECT_ID])
    assert debug.returncode == 1
    assert "FAILED_PRECONDITION: billing account requires attention" in debug_output.getvalue()


def test_gcloud_runner_sends_secret_input_without_placing_it_in_arguments(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep an ephemeral secret payload on stdin and out of command or diagnostic output."""

    observed: dict[str, object] = {}
    secret = "ephemeral-bootstrap-token-0123456789"

    def successful_process(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        observed["args"] = args
        observed["kwargs"] = kwargs
        return subprocess.CompletedProcess(args=["gcloud"], returncode=0, stdout="{}", stderr="")

    monkeypatch.setattr(
        "finance_assistant_infrastructure.gcp_project.subprocess.run",
        successful_process,
    )
    output = io.StringIO()
    result = GcloudCommandRunner(
        diagnostics=OperatorDiagnostics("gcloud-cli", debug=True, output=output)
    ).run_with_input(
        ["secrets", "versions", "add", "owner-bootstrap", "--data-file=-"],
        secret,
    )

    assert result.returncode == 0
    arguments = observed["args"]
    assert isinstance(arguments, tuple)
    assert secret not in repr(arguments)
    kwargs = observed["kwargs"]
    assert isinstance(kwargs, dict)
    assert kwargs["input"] == secret
    assert secret not in output.getvalue()


def test_gcloud_runner_places_quiet_before_container_scoped_flags(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep the gcloud-wide non-interactive flag outside a container override boundary."""

    observed: dict[str, object] = {}

    def successful_process(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        observed["args"] = args
        del kwargs
        return subprocess.CompletedProcess(args=["gcloud"], returncode=0, stdout="{}", stderr="")

    monkeypatch.setattr(
        "finance_assistant_infrastructure.gcp_project.subprocess.run",
        successful_process,
    )

    result = GcloudCommandRunner().run(
        [
            "run",
            "jobs",
            "execute",
            "migration-job",
            "--container=operator",
            "--args=-m,ai_finance_assistant.persistence.cli,verify",
        ]
    )

    assert result.returncode == 0
    process_args = observed["args"]
    assert isinstance(process_args, tuple)
    assert process_args[0] == [
        "gcloud",
        "--quiet",
        "run",
        "jobs",
        "execute",
        "migration-job",
        "--container=operator",
        "--args=-m,ai_finance_assistant.persistence.cli,verify",
    ]


def test_unmigrated_gcloud_runner_reraises_unforeseen_exception_unchanged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Do not translate an unforeseen exception into a legacy expected refusal."""

    failure = RuntimeError("unforeseen failure")

    def fail_process(*args: object, **kwargs: object) -> None:
        del args, kwargs
        raise failure

    monkeypatch.setattr(
        "finance_assistant_infrastructure.gcp_project.subprocess.run",
        fail_process,
    )

    with pytest.raises(RuntimeError) as captured:
        GcloudCommandRunner().run(["projects", "describe", PROJECT_ID])

    assert captured.value is failure


def test_migrated_gcloud_runner_preserves_interrupt_without_diagnostic(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep control-flow signals outside the boundary's Exception catch-all."""

    output = io.StringIO()
    diagnostics = OperatorDiagnostics("gcloud-cli", output=output)
    interrupt = KeyboardInterrupt()

    def interrupt_process(*args: object, **kwargs: object) -> None:
        del args, kwargs
        raise interrupt

    monkeypatch.setattr(
        "finance_assistant_infrastructure.gcp_project.subprocess.run",
        interrupt_process,
    )

    with pytest.raises(KeyboardInterrupt) as captured:
        GcloudCommandRunner(diagnostics=diagnostics).run(["projects", "describe", PROJECT_ID])

    assert captured.value is interrupt
    assert output.getvalue() == ""


def test_project_environment_file_defaults_to_repository_root() -> None:
    """Keep the CLI default bound to the ignored repository-local configuration path."""

    assert DEFAULT_PROJECT_ENVIRONMENT_FILE == REPO_ROOT / ".env" / ".gcp.env"


def test_read_only_check_requires_matching_project_identity_and_posture() -> None:
    """Return verified readback only for exact project, parent, billing, and API posture."""

    runner = FakeGcloudRunner()
    result = GcpProjectLifecycle(runner).check(_configuration(require_name=False))

    assert result.outcome == "verified"
    assert result.readback.project_id == PROJECT_ID
    assert result.readback.project_number == PROJECT_NUMBER
    assert not any(
        call[:2] in {("projects", "create"), ("services", "enable")} for call in runner.calls
    )


def test_project_prerequisites_include_platform_connect_services() -> None:
    """Require Compute, IAM, and Cloud Run before Finance can request platform connection."""

    assert {
        "compute.googleapis.com",
        "iam.googleapis.com",
        "run.googleapis.com",
    }.issubset(BOOTSTRAP_SERVICES)


def test_read_only_check_rejects_missing_cloud_run_service_agent_binding() -> None:
    """Fail closed when the exact project-derived service-agent grant is absent."""

    missing_role = FakeGcloudRunner(service_agent_role_granted=False)
    with pytest.raises(ProjectOperationError, match="service-agent binding is unavailable"):
        GcpProjectLifecycle(missing_role).check(_configuration(require_name=False))


def test_read_only_check_does_not_directly_access_google_managed_service_agent() -> None:
    """Validate Google-managed service-agent posture through project IAM only."""

    runner = FakeGcloudRunner()

    result = GcpProjectLifecycle(runner).check(_configuration(require_name=False))

    assert result.outcome == "verified"
    assert not any(call[:3] == ("iam", "service-accounts", "describe") for call in runner.calls)


def test_enable_platform_connect_repairs_only_missing_finance_prerequisites() -> None:
    """Enable missing APIs, materialize the exact agent, grant its role, and reread."""

    runner = FakeGcloudRunner(
        services=frozenset(
            {
                "cloudresourcemanager.googleapis.com",
                "serviceusage.googleapis.com",
                "storage.googleapis.com",
            }
        ),
        service_agent_role_granted=False,
    )
    previews: list[PlatformConnectPreview] = []

    def approve(preview: PlatformConnectPreview) -> bool:
        """Capture and approve the exact synthetic missing-asset proposal."""

        previews.append(preview)
        return True

    result = GcpProjectLifecycle(runner).enable_platform_connect(
        _configuration(require_name=False),
        confirm=approve,
    )

    assert result.outcome == "prepared"
    assert previews[0].missing_assets == (
        "service:compute.googleapis.com",
        "service:iam.googleapis.com",
        "service:run.googleapis.com",
        "identity:cloud-run-service-agent",
        "role:roles/run.serviceAgent",
    )
    assert any(call[:2] == ("services", "enable") for call in runner.calls)
    assert any(call[:4] == ("beta", "services", "identity", "create") for call in runner.calls)
    role_grant = next(
        call for call in runner.calls if call[:2] == ("projects", "add-iam-policy-binding")
    )
    assert f"--member=serviceAccount:{cloud_run_service_agent_email(PROJECT_NUMBER)}" in role_grant
    assert "--role=roles/run.serviceAgent" in role_grant
    assert "--condition=None" in role_grant


def test_enable_platform_connect_requires_approval_before_mutation() -> None:
    """Display missing posture but leave every repair unreachable after denial."""

    runner = FakeGcloudRunner(
        services=BOOTSTRAP_SERVICES - {"run.googleapis.com"},
        service_agent_role_granted=False,
    )

    with pytest.raises(ProjectOperationError, match="repair was not approved"):
        GcpProjectLifecycle(runner).enable_platform_connect(
            _configuration(require_name=False),
            confirm=lambda _preview: False,
        )

    assert not any(
        call[:2] in {("services", "enable"), ("projects", "add-iam-policy-binding")}
        or call[:4] == ("beta", "services", "identity", "create")
        for call in runner.calls
    )


def test_enable_platform_connect_is_unchanged_without_approval_when_complete() -> None:
    """Return idempotently when all exact prerequisites already pass readback."""

    runner = FakeGcloudRunner()
    confirmation_called = False

    def approve(_preview: PlatformConnectPreview) -> bool:
        """Record an unexpected request for mutation approval."""

        nonlocal confirmation_called
        confirmation_called = True
        return True

    result = GcpProjectLifecycle(runner).enable_platform_connect(
        _configuration(require_name=False),
        confirm=approve,
    )

    assert result.outcome == "unchanged"
    assert confirmation_called is False
    assert not any(
        call[:2] in {("services", "enable"), ("projects", "add-iam-policy-binding")}
        or call[:4] == ("beta", "services", "identity", "create")
        for call in runner.calls
    )


def test_read_only_check_rejects_project_number_mismatch() -> None:
    """Refuse assigned-number drift without mutating the synthetic provider posture."""

    runner = FakeGcloudRunner(project_number="999999999999")

    with pytest.raises(ProjectOperationError, match="project number readback mismatch"):
        GcpProjectLifecycle(runner).check(_configuration(require_name=False))


def test_bootstrap_creates_missing_project_and_returns_provider_number() -> None:
    """Create, link, enable, and reread a missing synthetic project after approval."""

    runner = FakeGcloudRunner(
        exists=False,
        billing_account=None,
        billing_enabled=False,
        services=frozenset(),
        service_agent_role_granted=False,
    )
    environment = _environment(FA_GCP_PROJECT_NUMBER="")
    configuration = _configuration(environment, require_number=False)
    previews: list[ProjectBootstrapPreview] = []

    def approve(preview: ProjectBootstrapPreview) -> bool:
        """Record and approve the exact synthetic mutation preview."""

        previews.append(preview)
        return True

    result = GcpProjectLifecycle(runner).bootstrap(
        configuration,
        confirm=approve,
    )

    assert result.outcome == "bootstrapped"
    assert result.readback.project_number == PROJECT_NUMBER
    assert previews == [
        ProjectBootstrapPreview(
            action="Create",
            authenticated_account=ACTIVE_ACCOUNT,
            project_id=PROJECT_ID,
            project_name="Finance Assistant Staging",
            parent_reference=f"folders/{PARENT_ID}",
            parent_display_name="Finance Applications",
            parent_state="ACTIVE",
            billing_account_reference=f"billingAccounts/{BILLING_ACCOUNT}",
            billing_account_display_name="Finance Billing",
            billing_account_open=True,
            missing_platform_connect_assets=(
                "service:cloudresourcemanager.googleapis.com",
                "service:compute.googleapis.com",
                "service:iam.googleapis.com",
                "service:run.googleapis.com",
                "service:serviceusage.googleapis.com",
                "identity:cloud-run-service-agent",
                "role:roles/run.serviceAgent",
            ),
        )
    ]
    assert (
        "projects",
        "create",
        PROJECT_ID,
        f"--folder={PARENT_ID}",
        "--name=Finance Assistant Staging",
    ) in runner.calls
    assert any(call[:3] == ("billing", "projects", "link") for call in runner.calls)
    assert any(call[:2] == ("services", "enable") for call in runner.calls)
    assert any(call[:4] == ("beta", "services", "identity", "create") for call in runner.calls)
    assert any(call[:2] == ("projects", "add-iam-policy-binding") for call in runner.calls)


def test_bootstrap_check_reports_create_readiness_without_mutation() -> None:
    """Report create readiness using read-only calls while every mutation remains unreachable."""

    runner = FakeGcloudRunner(
        exists=False,
        billing_account=None,
        billing_enabled=False,
        services=frozenset(),
        ambiguous_missing_project=True,
    )

    readiness = GcpProjectLifecycle(runner).bootstrap_check(
        _configuration(_environment(FA_GCP_PROJECT_NUMBER=""), require_number=False)
    )

    assert readiness.outcome == "ready"
    assert readiness.complete is False
    assert readiness.preview.action == "Create"
    assert readiness.preview.project_existence_unconfirmed is True
    assert not any(
        call[:2] in {("projects", "create"), ("services", "enable")}
        or call[:3] == ("billing", "projects", "link")
        for call in runner.calls
    )


def test_bootstrap_check_reports_repair_or_no_change_for_existing_project() -> None:
    """Classify incomplete and complete projects without changing their provider state."""

    repair_runner = FakeGcloudRunner(
        billing_account=None,
        billing_enabled=False,
        services=frozenset(),
    )
    repair = GcpProjectLifecycle(repair_runner).bootstrap_check(_configuration())

    complete_runner = FakeGcloudRunner()
    complete = GcpProjectLifecycle(complete_runner).bootstrap_check(_configuration())

    assert repair.preview.action == "Repair"
    assert repair.complete is False
    assert complete.preview.action == "No change"
    assert complete.complete is True
    for runner in (repair_runner, complete_runner):
        assert not any(
            call[:2] in {("projects", "create"), ("services", "enable")}
            or call[:3] == ("billing", "projects", "link")
            for call in runner.calls
        )


def test_bootstrap_uses_confirmed_create_to_resolve_permission_or_absence_response() -> None:
    """Use an approved create to resolve Google's intentionally ambiguous absence response."""

    runner = FakeGcloudRunner(
        exists=False,
        billing_account=None,
        billing_enabled=False,
        services=frozenset(),
        ambiguous_missing_project=True,
    )
    previews: list[ProjectBootstrapPreview] = []

    def approve(preview: ProjectBootstrapPreview) -> bool:
        """Record and approve the preview whose project existence was not pre-established."""

        previews.append(preview)
        return True

    result = GcpProjectLifecycle(runner).bootstrap(
        _configuration(_environment(FA_GCP_PROJECT_NUMBER=""), require_number=False),
        confirm=approve,
    )

    assert result.outcome == "bootstrapped"
    assert previews[0].project_existence_unconfirmed is True
    assert any(call[:2] == ("projects", "create") for call in runner.calls)
    assert any(call[:3] == ("billing", "projects", "link") for call in runner.calls)


def test_unconfirmed_project_collision_stops_before_billing_or_service_mutation() -> None:
    """Stop after failed creation and never cross into billing or API mutation."""

    runner = FakeGcloudRunner(
        exists=False,
        billing_account=None,
        billing_enabled=False,
        services=frozenset(),
        ambiguous_missing_project=True,
        project_create_fails=True,
    )

    with pytest.raises(
        ProjectOperationError,
        match="FA_GCP_PROJECT_ID is already in use; choose a globally unique project ID",
    ):
        GcpProjectLifecycle(runner).bootstrap(
            _configuration(_environment(FA_GCP_PROJECT_NUMBER=""), require_number=False),
            confirm=lambda _preview: True,
        )

    assert any(call[:2] == ("projects", "create") for call in runner.calls)
    assert not any(call[:3] == ("billing", "projects", "link") for call in runner.calls)
    assert not any(call[:2] == ("services", "enable") for call in runner.calls)


def test_billing_quota_failure_returns_recovery_guidance() -> None:
    """Translate known link-quota failure without exposing raw provider output."""

    runner = FakeGcloudRunner(
        billing_account=None,
        billing_enabled=False,
        services=frozenset(),
        billing_link_fails_with_quota=True,
    )

    with pytest.raises(
        ProjectOperationError,
        match="Cloud Billing project-link quota is exhausted",
    ) as captured:
        GcpProjectLifecycle(runner).bootstrap(
            _configuration(),
            confirm=lambda _preview: True,
        )

    assert "billing_quota_increase" in str(captured.value)
    assert "select another eligible billing account" in str(captured.value)
    assert any(call[:3] == ("billing", "projects", "link") for call in runner.calls)
    assert not any(call[:2] == ("services", "enable") for call in runner.calls)


def test_bootstrap_is_unchanged_when_exact_readback_is_already_complete() -> None:
    """Return unchanged for complete posture without approval or provider mutation."""

    runner = FakeGcloudRunner()
    result = GcpProjectLifecycle(runner).bootstrap(
        _configuration(),
        confirm=lambda _prompt: pytest.fail("unchanged bootstrap must not request approval"),
    )

    assert result.outcome == "unchanged"
    assert not any(
        call[:2] in {("projects", "create"), ("services", "enable")}
        or call[:3] == ("billing", "projects", "link")
        or call[:4] == ("beta", "services", "identity", "create")
        or call[:2] == ("projects", "add-iam-policy-binding")
        for call in runner.calls
    )


def test_bootstrap_refuses_wrong_existing_parent_before_any_mutation() -> None:
    """Reject parent drift before bootstrap can request or exercise mutation authority."""

    runner = FakeGcloudRunner(parent="folders/999999999999")

    with pytest.raises(ProjectOperationError, match="different parent"):
        GcpProjectLifecycle(runner).bootstrap(_configuration(), confirm=lambda _prompt: True)

    assert not any(
        call[:2] in {("projects", "create"), ("services", "enable")}
        or call[:3] == ("billing", "projects", "link")
        for call in runner.calls
    )


def test_bootstrap_refuses_when_operator_declines_mutation() -> None:
    """Honor denied approval and leave project, billing, and API mutations unreachable."""

    runner = FakeGcloudRunner(
        billing_account=None,
        billing_enabled=False,
        services=frozenset(),
    )

    with pytest.raises(ProjectOperationError, match="was not approved"):
        GcpProjectLifecycle(runner).bootstrap(_configuration(), confirm=lambda _prompt: False)

    assert len(runner.calls) == 6


def test_bootstrap_resolves_organization_and_billing_names_before_approval() -> None:
    """Resolve selected scope for confirmation without choosing or mutating resources."""

    organization_id = "987654321098"
    environment = _environment(
        FA_GCP_FOLDER_ID="",
        FA_GCP_ORGANIZATION_ID=organization_id,
    )
    runner = FakeGcloudRunner(
        parent=f"organizations/{organization_id}",
        billing_account=None,
        billing_enabled=False,
        services=frozenset(),
        parent_display_name="Comfforts",
    )
    previews: list[ProjectBootstrapPreview] = []

    def decline(preview: ProjectBootstrapPreview) -> bool:
        """Capture the resolved synthetic scope and deny mutation authority."""

        previews.append(preview)
        return False

    with pytest.raises(ProjectOperationError, match="was not approved"):
        GcpProjectLifecycle(runner).bootstrap(
            _configuration(environment),
            confirm=decline,
        )

    assert previews[0].parent_reference == f"organizations/{organization_id}"
    assert previews[0].parent_display_name == "Comfforts"
    assert previews[0].billing_account_display_name == "Finance Billing"
    assert (
        "organizations",
        "describe",
        organization_id,
        "--format=json",
    ) in runner.calls


def test_bootstrap_refuses_closed_billing_account_before_approval_or_mutation() -> None:
    """Reject a closed billing selection before approval or any state transition."""

    runner = FakeGcloudRunner(
        exists=False,
        billing_account=None,
        billing_enabled=False,
        services=frozenset(),
        billing_open=False,
    )
    approved = False

    def approve(_preview: ProjectBootstrapPreview) -> bool:
        """Record an unexpected approval request without performing external interaction."""

        nonlocal approved
        approved = True
        return True

    with pytest.raises(ProjectOperationError, match="billing account is not open"):
        GcpProjectLifecycle(runner).bootstrap(
            _configuration(_environment(FA_GCP_PROJECT_NUMBER=""), require_number=False),
            confirm=approve,
        )

    assert approved is False
    assert not any(
        call[:2] in {("projects", "create"), ("services", "enable")}
        or call[:3] == ("billing", "projects", "link")
        for call in runner.calls
    )


def test_cli_confirmation_displays_resolved_scope(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Display resolved account and parent while keeping billing identity redacted."""

    preview = ProjectBootstrapPreview(
        action="Create",
        authenticated_account=ACTIVE_ACCOUNT,
        project_id=PROJECT_ID,
        project_name="Finance Assistant Staging",
        parent_reference=f"folders/{PARENT_ID}",
        parent_display_name="Finance Applications",
        parent_state="ACTIVE",
        billing_account_reference=f"billingAccounts/{BILLING_ACCOUNT}",
        billing_account_display_name="Finance Billing",
        billing_account_open=True,
    )
    monkeypatch.setattr("builtins.input", lambda _prompt: "no")

    assert _confirm(preview) is False
    stderr = capsys.readouterr().err
    assert f"Authenticated account: {ACTIVE_ACCOUNT}" in stderr
    assert f"Project ID: {PROJECT_ID}" in stderr
    assert "Project name: Finance Assistant Staging" in stderr
    assert f"Parent: folders/{PARENT_ID} (Finance Applications; ACTIVE)" in stderr
    assert "Billing account: [redacted and provider-validated]" in stderr
    assert BILLING_ACCOUNT not in stderr
    assert "Finance Billing" not in stderr


def test_cli_requires_local_approval_before_provider_readback(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Refuse denied inspection before constructing an adapter or reading gcloud state."""

    _set_project_environment(monkeypatch, FA_GCP_PROJECT_NUMBER="")
    prompts: list[str] = []

    def decline(prompt: str) -> str:
        """Capture the sole readback prompt and deny its inspection authority."""

        prompts.append(prompt)
        return "no"

    monkeypatch.setattr("builtins.input", decline)
    monkeypatch.setattr(
        gcp_project_cli,
        "GcloudCommandRunner",
        lambda: pytest.fail("declined readback must not construct a provider runner"),
    )

    exit_code = gcp_project_cli.main(
        ["bootstrap-check", "--environment-file", str(tmp_path / "missing.env")]
    )

    assert exit_code == 2
    assert prompts == ["Proceed with read-only gcloud inspection? [y/N] "]
    stderr = capsys.readouterr().err
    assert "GCP PROJECT READINESS ACCESS" in stderr
    assert "Billing account: [configured; details redacted]" in stderr
    assert BILLING_ACCOUNT not in stderr
    assert "No cloud mutation is authorized by this prompt" in stderr
    assert "gcloud readiness inspection was not approved" in stderr


def test_cli_configuration_failure_does_not_disclose_environment_file_path(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Keep a rejected local environment-file path out of terminal output.

    The test clears all allow-listed process overrides, writes one unsupported key to a temporary
    file, and invokes the public CLI ``check`` operation. The command must return status two and
    emit the bounded configuration reason to captured stderr without the selected path. Parsing
    fails before gcloud construction, provider access, or any state transition.
    """

    for key in PROJECT_ENVIRONMENT_KEYS:
        monkeypatch.delenv(key, raising=False)
    environment_file = _local_project_environment_file(tmp_path)
    environment_file.write_text("UNSUPPORTED=value\n", encoding="utf-8")

    exit_code = gcp_project_cli.main(["check", "--environment-file", str(environment_file)])

    assert exit_code == 2
    stderr = capsys.readouterr().err
    assert "unsupported key" in stderr
    assert str(environment_file) not in stderr


def test_cli_presents_recorded_project_environment_error_once(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Present the project-file boundary error safely without duplicate entry-point logging."""

    _set_project_environment(monkeypatch)
    monkeypatch.setenv("FA_DEBUG", "0")

    def fail_read(*args: object, **kwargs: object) -> str:
        del args, kwargs
        raise RuntimeError("private environment failure")

    monkeypatch.setattr(Path, "read_text", fail_read)

    exit_code = gcp_project_cli.main(["check", "--environment-file", str(tmp_path / "project.env")])

    assert exit_code == 1
    stderr = capsys.readouterr().err
    assert stderr.count("event=unexpected-error") == 1
    assert "[project-environment] severity=error" in stderr
    assert "diagnostic_id=" in stderr
    assert "private environment failure" not in stderr


def test_cli_readiness_json_excludes_billing_details(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Emit bounded readiness JSON without billing identity or provider payloads."""

    _set_project_environment(monkeypatch, FA_GCP_PROJECT_NUMBER="")
    runner = FakeGcloudRunner(
        exists=False,
        billing_account=None,
        billing_enabled=False,
        services=frozenset(),
        ambiguous_missing_project=True,
    )
    monkeypatch.setattr("builtins.input", lambda _prompt: "yes")
    monkeypatch.setattr(gcp_project_cli, "GcloudCommandRunner", lambda **_kwargs: runner)

    exit_code = gcp_project_cli.main(
        ["bootstrap-check", "--environment-file", str(tmp_path / "missing.env")]
    )

    assert exit_code == 0
    captured = capsys.readouterr()
    assert BILLING_ACCOUNT not in captured.out
    assert BILLING_ACCOUNT not in captured.err
    assert "Finance Billing" not in captured.out
    assert "Finance Billing" not in captured.err
    document = json.loads(captured.out)
    assert document["selected_billing_account_validated"] is True
    assert "billing_account_reference" not in document
    assert "billing_account_display_name" not in document
    assert "billing_account_open" not in document


def test_cli_project_check_json_excludes_billing_details(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Emit project posture with only a constant billing-validation marker."""

    _set_project_environment(monkeypatch)
    monkeypatch.setattr(
        gcp_project_cli,
        "GcloudCommandRunner",
        lambda **_kwargs: FakeGcloudRunner(),
    )

    exit_code = gcp_project_cli.main(["check", "--environment-file", str(tmp_path / "missing.env")])

    assert exit_code == 0
    captured = capsys.readouterr()
    assert BILLING_ACCOUNT not in captured.out
    assert BILLING_ACCOUNT not in captured.err
    document = json.loads(captured.out)
    assert document["billing_account_validated"] is True
    assert "billing_account" not in document
    assert "billing_enabled" not in document


def test_cli_project_check_passes_global_debug_to_gcloud_boundary(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Adopt the shared debug posture at the project-readback provider boundary."""

    _set_project_environment(monkeypatch)
    monkeypatch.setenv("FA_DEBUG", "1")
    observed: list[OperatorDiagnostics] = []

    def runner_factory(**kwargs: object) -> FakeGcloudRunner:
        diagnostics = kwargs.get("diagnostics")
        assert isinstance(diagnostics, OperatorDiagnostics)
        observed.append(diagnostics)
        return FakeGcloudRunner()

    monkeypatch.setattr(gcp_project_cli, "GcloudCommandRunner", runner_factory)

    exit_code = gcp_project_cli.main(["check", "--environment-file", str(tmp_path / "missing.env")])

    assert exit_code == 0
    assert len(observed) == 1
    assert observed[0].component == "gcloud-cli"
    assert observed[0].debug is True
    assert "billing_account_validated" in capsys.readouterr().out


def test_cli_bootstrap_uses_separate_readback_and_mutation_prompts(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Require distinct approvals for provider inspection and bounded mutation."""

    _set_project_environment(monkeypatch, FA_GCP_PROJECT_NUMBER="")
    runner = FakeGcloudRunner(
        exists=False,
        billing_account=None,
        billing_enabled=False,
        services=frozenset(),
        ambiguous_missing_project=True,
    )
    answers = iter(("yes", "no"))
    prompts: list[str] = []

    def answer(prompt: str) -> str:
        """Record and approve each synthetic CLI ceremony prompt."""

        prompts.append(prompt)
        return next(answers)

    monkeypatch.setattr("builtins.input", answer)
    monkeypatch.setattr(gcp_project_cli, "GcloudCommandRunner", lambda **_kwargs: runner)

    exit_code = gcp_project_cli.main(
        ["bootstrap", "--environment-file", str(tmp_path / "missing.env")]
    )

    assert exit_code == 2
    assert prompts == [
        "Proceed with read-only gcloud inspection? [y/N] ",
        "Proceed with project create? [y/N] ",
    ]
    assert f"Authenticated account: {ACTIVE_ACCOUNT}" in capsys.readouterr().err
    assert not any(
        call[:2] in {("projects", "create"), ("services", "enable")}
        or call[:3] == ("billing", "projects", "link")
        for call in runner.calls
    )


def test_cli_enable_platform_connect_displays_and_repairs_missing_assets(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Require inspection and repair approvals before preparing platform connection."""

    _set_project_environment(monkeypatch)
    runner = FakeGcloudRunner(
        services=BOOTSTRAP_SERVICES - {"run.googleapis.com"},
        service_agent_role_granted=False,
    )
    answers = iter(("yes", "yes"))
    prompts: list[str] = []

    def answer(prompt: str) -> str:
        """Record and approve the synthetic read and repair ceremonies."""

        prompts.append(prompt)
        return next(answers)

    monkeypatch.setattr("builtins.input", answer)
    monkeypatch.setattr(gcp_project_cli, "GcloudCommandRunner", lambda **_kwargs: runner)

    exit_code = gcp_project_cli.main(
        ["enable-platform-connect", "--environment-file", str(tmp_path / "missing.env")]
    )

    assert exit_code == 0
    assert prompts == [
        "Proceed with read-only gcloud inspection? [y/N] ",
        "Install the missing platform-connect prerequisites? [y/N] ",
    ]
    captured = capsys.readouterr()
    assert "service:run.googleapis.com" in captured.err
    assert "identity:cloud-run-service-agent" in captured.err
    assert "role:roles/run.serviceAgent" in captured.err
    document = json.loads(captured.out)
    assert document["outcome"] == "prepared"
    assert document["cloud_run_service_identity"] == "ready"
    assert document["cloud_run_service_agent_role"] == "ready"


def test_cli_reports_actionable_project_id_collision(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Return bounded collision guidance without raw provider details after failed creation."""

    _set_project_environment(monkeypatch, FA_GCP_PROJECT_NUMBER="")
    runner = FakeGcloudRunner(
        exists=False,
        billing_account=None,
        billing_enabled=False,
        services=frozenset(),
        ambiguous_missing_project=True,
        project_create_fails=True,
    )
    answers = iter(("yes", "yes"))
    monkeypatch.setattr("builtins.input", lambda _prompt: next(answers))
    monkeypatch.setattr(gcp_project_cli, "GcloudCommandRunner", lambda **_kwargs: runner)

    exit_code = gcp_project_cli.main(
        ["bootstrap", "--environment-file", str(tmp_path / "missing.env")]
    )

    assert exit_code == 2
    stderr = capsys.readouterr().err
    assert "FA_GCP_PROJECT_ID is already in use" in stderr
    assert "choose a globally unique project ID" in stderr


def test_cli_confirmation_labels_unconfirmed_project_existence(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Label ambiguous project lookup before approval without claiming absence."""

    preview = ProjectBootstrapPreview(
        action="Create",
        authenticated_account=ACTIVE_ACCOUNT,
        project_id=PROJECT_ID,
        project_name="Finance Assistant Staging",
        parent_reference=f"folders/{PARENT_ID}",
        parent_display_name="Finance Applications",
        parent_state="ACTIVE",
        billing_account_reference=f"billingAccounts/{BILLING_ACCOUNT}",
        billing_account_display_name="Finance Billing",
        billing_account_open=True,
        project_existence_unconfirmed=True,
    )
    monkeypatch.setattr("builtins.input", lambda _prompt: "no")

    assert _confirm(preview) is False
    assert "Project lookup: inaccessible or unused" in capsys.readouterr().err


def test_active_infrastructure_contains_no_former_project_identifier() -> None:
    """Keep active execution free of former project selectors and ownership."""

    active_paths = [
        REPO_ROOT / ".env.example",
        REPO_ROOT / ".github/workflows",
        REPO_ROOT / "infrastructure/terraform",
    ]
    findings: list[str] = []
    for root in active_paths:
        paths = [root] if root.is_file() else sorted(root.rglob("*"))
        for path in paths:
            if not path.is_file() or ".terraform" in path.parts or path.suffix == ".tfplan":
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            if "comfforts-369117" in text or "730340912967" in text:
                findings.append(str(path.relative_to(REPO_ROOT)))

    assert findings == []


@pytest.mark.parametrize(
    ("operator_file", "project_file", "exported", "make_override", "expected"),
    [
        (None, None, None, None, ""),
        (None, "FA_DEBUG=1\n", None, None, "1"),
        ("MAX_REMOVALS=5\n", "FA_DEBUG=1\n", None, None, "1"),
        ("  FA_DEBUG = 0  \n", "FA_DEBUG=1\n", None, None, "0"),
        ("FA_DEBUG=\n", "FA_DEBUG=1\n", None, None, ""),
        ("FA_DEBUG=0\n", "FA_DEBUG=0\n", "yes", None, "yes"),
        ("FA_DEBUG=1\n", "FA_DEBUG=1\n", "yes", "0", "0"),
        ("FA_DEBUG=$(printf evaluated)\n", None, None, None, "$(printf evaluated)"),
    ],
)
def test_make_resolves_operator_debug_preference(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    operator_file: str | None,
    project_file: str | None,
    exported: str | None,
    make_override: str | None,
    expected: str,
) -> None:
    """Exercise operator settings precedence and verification isolation with synthetic local files.

    Use the real Make recipes with a fake uv that reports the received value without launching
    any Python operator or provider interaction. A shell expression in the file stays literal.
    """
    project_path = _local_project_environment_file(tmp_path)
    if project_file is not None:
        project_path.write_text(project_file, encoding="utf-8")
    if operator_file is not None:
        project_path.with_name(".operator.env").write_text(operator_file, encoding="utf-8")
    (tmp_path / "infrastructure" / "python").mkdir(parents=True)
    uv = tmp_path / "uv"
    uv.write_text('#!/bin/sh\nprintf "<%s>\\n" "${FA_DEBUG-unset}"\n', encoding="utf-8")
    uv.chmod(0o700)
    monkeypatch.setenv("PATH", str(tmp_path), prepend=":")
    monkeypatch.delenv("FA_DEBUG", raising=False)
    if exported is not None:
        monkeypatch.setenv("FA_DEBUG", exported)

    command = [
        "make",
        "--silent",
        "--no-print-directory",
        "-j1",
        "-f",
        str(REPO_ROOT / "Makefile"),
        "gcp-project-check",
        "app-platform-image-retention-review",
        "app-platform-image-retention-check",
    ]
    if make_override is not None:
        command.append(f"FA_DEBUG={make_override}")
    result = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True, check=True)

    verification_value = make_override or exported or "unset"
    assert result.stdout.splitlines() == [
        f"<{expected}>",
        f"<{expected}>",
        f"<{verification_value}>",
    ]


def test_makefile_exposes_project_bootstrap_platform_repair_and_shared_checks() -> None:
    """Route project mutation and live transaction commands through one prerequisite service."""

    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")

    assert "FA_DEBUG_FILE_VALUE :=" in makefile
    assert "FA_DEBUG ?= $(FA_DEBUG_FILE_VALUE)" in makefile
    assert "$(FA_DEBUG_OPERATOR_TARGETS): export FA_DEBUG := $(FA_DEBUG)" in makefile
    assert "\nexport FA_DEBUG\n" not in makefile
    assert 'FA_DEBUG="$(FA_DEBUG)"' not in makefile
    debug_targets = makefile.split("FA_DEBUG_OPERATOR_TARGETS :=", maxsplit=1)[1].split(
        "$(FA_DEBUG_OPERATOR_TARGETS):", maxsplit=1
    )[0]
    for target in (
        "gcp-project-bootstrap-check",
        "gcp-project-bootstrap",
        "gcp-project-check",
        "platform-connect-check",
        "enable-platform-connect",
        "app-platform-candidate-preflight",
        "app-platform-layer-plan",
        "app-platform-layer-apply",
        "app-platform-layer-output",
        "app-platform-layer-deploy",
        "app-platform-database-privileges",
        "app-platform-migrate",
        "app-platform-attachment-resolution",
        "app-platform-images-publish",
        "app-platform-attachments-readback",
        "deploy-prepare-finance",
        "app-platform-candidate",
    ):
        assert target in debug_targets

    assert "gcp-project-bootstrap-check:" in makefile
    assert "gcp_project_cli bootstrap-check" in makefile
    assert "gcp-project-bootstrap:" in makefile
    assert "gcp_project_cli bootstrap" in makefile
    assert "gcp-project-check:" in makefile
    assert "gcp_project_cli check" in makefile
    assert "platform-connect-check: gcp-project-check" in makefile
    assert "enable-platform-connect:" in makefile
    assert "gcp_project_cli enable-platform-connect" in makefile
    bundle_import = makefile.split("app-platform-bundle-import:\n", maxsplit=1)[1].split(
        "\n\n", maxsplit=1
    )[0]
    assert "INTEGRATION_INPUT" not in bundle_import
    assert "import-app-platform-bundle.sh" in bundle_import
    for target in (
        "app-platform-bundle-import",
        "app-platform-layer-input",
        "app-platform-layer-output",
        "app-platform-images-publish",
        "app-platform-database-privileges",
        "app-platform-migrate",
        "app-platform-attachment-resolution",
        "app-platform-attachment-input-check",
        "app-platform-attachment-input-create",
        "app-platform-attachments-readback",
    ):
        recipe = makefile.split(f"{target}:\n", maxsplit=1)[1].split("\n\n", maxsplit=1)[0]
        assert "$(MAKE) platform-connect-check" in recipe
        assert recipe.rindex("@test") < recipe.index("$(MAKE) platform-connect-check")
