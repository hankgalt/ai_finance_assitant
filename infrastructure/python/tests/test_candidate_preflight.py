"""Exact-source App Platform Candidate and Release preflight tests."""

from __future__ import annotations

import io
import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import pytest

from finance_assistant_infrastructure import candidate_preflight
from finance_assistant_infrastructure.candidate_preflight import (
    CandidatePreflightError,
    CandidatePreflightResult,
    GhCommandRunner,
    run_candidate_preflight,
)
from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.gcp_project import (
    BOOTSTRAP_SERVICES,
    CommandResult,
    ProjectOperationError,
    cloud_run_service_agent_email,
)
from finance_assistant_infrastructure.operator_diagnostics import OperatorDiagnostics
from finance_assistant_infrastructure.operator_records import (
    QualificationKind,
    RepositoryState,
    SubprocessGitRunner,
)

PROJECT_ID = "finance-assistant-staging"
PROJECT_NUMBER = "123456789012"
BILLING_ACCOUNT = "ABCDEF-123456-ABCDEF"
PARENT_ID = "123456789012"
REVISION = "5" * 40
DIAGNOSTIC_ID = "b" * 32


def _project_environment() -> dict[str, str]:
    """Return one exact synthetic Finance project selection."""

    return {
        "FA_GCP_PROJECT_ID": PROJECT_ID,
        "FA_GCP_PROJECT_NUMBER": PROJECT_NUMBER,
        "FA_GCP_BILLING_ACCOUNT_ID": BILLING_ACCOUNT,
        "FA_GCP_FOLDER_ID": PARENT_ID,
    }


class FakeGitRunner:
    """Return deterministic local repository and upstream state."""

    def __init__(
        self,
        branch: str,
        *,
        dirty: bool = False,
        upstream: str = REVISION,
    ) -> None:
        self.branch = branch
        self.dirty = dirty
        self.upstream = upstream

    def run(self, arguments: Sequence[str], *, cwd: Path) -> str:
        """Return the requested synthetic Git fact without external access."""

        del cwd
        responses = {
            ("rev-parse", "HEAD"): REVISION,
            ("symbolic-ref", "--quiet", "--short", "HEAD"): self.branch,
            ("status", "--porcelain", "--untracked-files=all"): (
                " M infrastructure/python/operator.py" if self.dirty else ""
            ),
            ("rev-parse", "@{upstream}"): self.upstream,
            (
                "diff",
                "--binary",
                "HEAD",
                "--",
                ".",
                ":(exclude)backend/artifacts/knowledge/**",
            ): "local operator change" if self.dirty else "",
            (
                "ls-files",
                "--others",
                "--exclude-standard",
                "-z",
                "--",
                ".",
                ":(exclude)backend/artifacts/knowledge/**",
            ): "",
        }
        return responses[tuple(arguments)]


class FakeGitHubRunner:
    """Model one GitHub CLI authentication status."""

    def __init__(self, returncode: int = 0) -> None:
        self.returncode = returncode
        self.calls: list[tuple[str, ...]] = []

    def run(self, arguments: Sequence[str]) -> CommandResult:
        """Return the selected status and retain the bounded command."""

        self.calls.append(tuple(arguments))
        return CommandResult(self.returncode, "", "synthetic failure")


class FakeGcloudRunner:
    """Return authenticated exact-project readback for preflight."""

    def __init__(
        self,
        *,
        active_project_id: str = PROJECT_ID,
        adc_ready: bool = True,
        project_number: str = PROJECT_NUMBER,
    ) -> None:
        self.active_project_id = active_project_id
        self.adc_ready = adc_ready
        self.project_number = project_number
        self.calls: list[tuple[str, ...]] = []

    def run(self, arguments: Sequence[str]) -> CommandResult:
        """Return one deterministic gcloud response without provider access."""

        command = tuple(arguments)
        self.calls.append(command)
        if command[:2] == ("auth", "list"):
            return CommandResult(
                0,
                json.dumps([{"account": "operator@example.test", "status": "ACTIVE"}]),
                "",
            )
        if command[:3] == ("auth", "application-default", "print-access-token"):
            return CommandResult(
                0 if self.adc_ready else 1, "test-token" if self.adc_ready else "", ""
            )
        if command[:3] == ("config", "get-value", "project"):
            return CommandResult(0, self.active_project_id, "")
        if command[:2] == ("projects", "describe"):
            return CommandResult(
                0,
                json.dumps(
                    {
                        "projectId": PROJECT_ID,
                        "projectNumber": self.project_number,
                        "lifecycleState": "ACTIVE",
                        "parent": {"type": "folder", "id": PARENT_ID},
                    }
                ),
                "",
            )
        if command[:3] == ("billing", "projects", "describe"):
            return CommandResult(
                0,
                json.dumps(
                    {
                        "billingAccountName": f"billingAccounts/{BILLING_ACCOUNT}",
                        "billingEnabled": True,
                    }
                ),
                "",
            )
        if command[:2] == ("services", "list"):
            return CommandResult(
                0,
                json.dumps([{"name": service} for service in sorted(BOOTSTRAP_SERVICES)]),
                "",
            )
        if command[:2] == ("projects", "get-iam-policy"):
            email = cloud_run_service_agent_email(self.project_number)
            return CommandResult(
                0,
                json.dumps(
                    {
                        "bindings": [
                            {
                                "role": "roles/run.serviceAgent",
                                "members": [f"serviceAccount:{email}"],
                            }
                        ]
                    }
                ),
                "",
            )
        raise AssertionError(f"unexpected command: {command}")


@pytest.mark.parametrize(
    ("qualification_kind", "branch"),
    (("candidate", "feat/app-platform-attachments"), ("release", "main")),
)
def test_preflight_accepts_only_the_branch_for_qualification_kind(
    tmp_path: Path,
    qualification_kind: QualificationKind,
    branch: str,
) -> None:
    """Accept a clean pushed feature Candidate or clean pushed main Release."""

    github = FakeGitHubRunner()
    gcloud = FakeGcloudRunner()
    result = run_candidate_preflight(
        qualification_kind=qualification_kind,
        project_environment=_project_environment(),
        repository_root=tmp_path,
        git_runner=FakeGitRunner(branch),
        github_runner=github,
        gcloud_runner=gcloud,
    )

    assert result.repository.branch == branch
    assert result.repository.revision == REVISION
    assert result.project_id == PROJECT_ID
    assert result.project_number == PROJECT_NUMBER
    assert github.calls == [("auth", "status")]
    assert ("config", "get-value", "project") in gcloud.calls


@pytest.mark.parametrize(
    ("branch", "dirty", "upstream"),
    (
        ("feat/app-platform-attachments", True, REVISION),
        ("main", False, "6" * 40),
    ),
)
def test_preflight_accepts_dirty_staging_test_without_granting_qualification(
    tmp_path: Path,
    branch: str,
    dirty: bool,
    upstream: str,
) -> None:
    """Accept clean or modified source on any branch without qualification authority."""

    result = run_candidate_preflight(
        qualification_kind="dirty",
        project_environment=_project_environment(),
        repository_root=tmp_path,
        git_runner=FakeGitRunner(branch, dirty=dirty, upstream=upstream),
        github_runner=FakeGitHubRunner(),
        gcloud_runner=FakeGcloudRunner(),
    )

    assert result.qualification_kind == "dirty"
    assert result.repository.branch == branch
    assert result.repository.clean is not dirty
    assert result.repository.pushed is (upstream == REVISION)
    assert result.repository.source_snapshot_digest is not None


@pytest.mark.parametrize(
    ("qualification_kind", "branch", "message"),
    (
        ("candidate", "main", "non-main"),
        ("release", "feat/app-platform-attachments", "main branch"),
    ),
)
def test_preflight_refuses_the_wrong_qualification_branch(
    tmp_path: Path,
    qualification_kind: QualificationKind,
    branch: str,
    message: str,
) -> None:
    """Fail before provider access when qualifying source branch posture is reversed."""

    github = FakeGitHubRunner()
    with pytest.raises(CandidatePreflightError, match=message):
        run_candidate_preflight(
            qualification_kind=qualification_kind,
            project_environment=_project_environment(),
            repository_root=tmp_path,
            git_runner=FakeGitRunner(branch),
            github_runner=github,
            gcloud_runner=FakeGcloudRunner(),
        )
    assert github.calls == []


def test_preflight_requires_github_and_gcp_authentication(tmp_path: Path) -> None:
    """Refuse before project readback when either authenticated CLI is unavailable."""

    with pytest.raises(CandidatePreflightError, match="GitHub CLI authentication"):
        run_candidate_preflight(
            qualification_kind="candidate",
            project_environment=_project_environment(),
            repository_root=tmp_path,
            git_runner=FakeGitRunner("feat/app-platform-attachments"),
            github_runner=FakeGitHubRunner(returncode=1),
            gcloud_runner=FakeGcloudRunner(),
        )
    with pytest.raises(CandidatePreflightError, match="application-default authentication"):
        run_candidate_preflight(
            qualification_kind="candidate",
            project_environment=_project_environment(),
            repository_root=tmp_path,
            git_runner=FakeGitRunner("feat/app-platform-attachments"),
            github_runner=FakeGitHubRunner(),
            gcloud_runner=FakeGcloudRunner(adc_ready=False),
        )


def test_preflight_requires_project_number_to_match_gcp_env(tmp_path: Path) -> None:
    """Reject an authenticated but different project identity before Terraform checks."""

    with pytest.raises(ProjectOperationError, match="project number readback mismatch"):
        run_candidate_preflight(
            qualification_kind="candidate",
            project_environment=_project_environment(),
            repository_root=tmp_path,
            git_runner=FakeGitRunner("feat/app-platform-attachments"),
            github_runner=FakeGitHubRunner(),
            gcloud_runner=FakeGcloudRunner(project_number="999999999999"),
        )


def test_preflight_requires_active_gcloud_project_to_match_gcp_env(tmp_path: Path) -> None:
    """Reject a valid login whose active gcloud configuration selects another project."""

    gcloud = FakeGcloudRunner(active_project_id="unrelated-project")
    with pytest.raises(CandidatePreflightError, match="gcloud config set project"):
        run_candidate_preflight(
            qualification_kind="candidate",
            project_environment=_project_environment(),
            repository_root=tmp_path,
            git_runner=FakeGitRunner("feat/app-platform-attachments"),
            github_runner=FakeGitHubRunner(),
            gcloud_runner=gcloud,
        )
    assert ("projects", "describe", PROJECT_ID, "--format=json") not in gcloud.calls


@pytest.mark.parametrize("exception_type", (OSError, RuntimeError))
def test_github_runner_records_and_chains_every_process_exception(
    monkeypatch: pytest.MonkeyPatch,
    exception_type: type[Exception],
) -> None:
    """Classify known and unforeseen exceptions at the GitHub boundary exactly once."""

    output = io.StringIO()
    diagnostics = OperatorDiagnostics(
        "github-cli",
        output=output,
        diagnostic_id_factory=lambda: DIAGNOSTIC_ID,
        clock=lambda: datetime(2026, 12, 3, 12, 0, tzinfo=UTC),
    )

    def fail_process(*args: object, **kwargs: object) -> None:
        del args, kwargs
        raise exception_type("credential=do-not-log")

    monkeypatch.setattr(
        "finance_assistant_infrastructure.candidate_preflight.subprocess.run",
        fail_process,
    )

    with pytest.raises(UnexpectedInfrastructureError) as captured:
        GhCommandRunner(diagnostics).run(["auth", "status"])

    assert isinstance(captured.value.__cause__, exception_type)
    assert captured.value.diagnostic_id == DIAGNOSTIC_ID
    value = output.getvalue()
    assert value.count("event=unexpected-error") == 1
    assert "operation=authentication-status" in value
    assert "credential" not in value
    assert "do-not-log" not in value


@pytest.mark.parametrize("exception_type", (OSError, RuntimeError))
def test_git_runner_records_and_chains_every_process_exception(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    exception_type: type[Exception],
) -> None:
    """Classify known and unforeseen exceptions at the Git boundary exactly once."""

    output = io.StringIO()
    diagnostics = OperatorDiagnostics(
        "git-cli",
        output=output,
        diagnostic_id_factory=lambda: DIAGNOSTIC_ID,
        clock=lambda: datetime(2026, 12, 3, 12, 0, tzinfo=UTC),
    )

    def fail_process(*args: object, **kwargs: object) -> None:
        del args, kwargs
        raise exception_type("credential=do-not-log")

    monkeypatch.setattr(
        "finance_assistant_infrastructure.operator_records.subprocess.run",
        fail_process,
    )

    with pytest.raises(UnexpectedInfrastructureError) as captured:
        SubprocessGitRunner(diagnostics).run(["rev-parse", "HEAD"], cwd=tmp_path)

    assert isinstance(captured.value.__cause__, exception_type)
    assert captured.value.diagnostic_id == DIAGNOSTIC_ID
    value = output.getvalue()
    assert value.count("event=unexpected-error") == 1
    assert "operation=inspect-repository" in value
    assert "credential" not in value
    assert "do-not-log" not in value


def _replace_main_dependencies(
    monkeypatch: pytest.MonkeyPatch,
    failure: BaseException,
) -> None:
    """Keep a CLI presentation test isolated from repository and provider access."""

    def load_environment(*args: object, **kwargs: object) -> dict[str, str]:
        del args, kwargs
        return _project_environment()

    def run_preflight(**kwargs: object) -> None:
        del kwargs
        raise failure

    monkeypatch.setattr(candidate_preflight, "load_project_environment", load_environment)
    monkeypatch.setattr(candidate_preflight, "run_candidate_preflight", run_preflight)


def _main_arguments(tmp_path: Path) -> list[str]:
    """Return bounded CLI input that requires no real local configuration."""

    return [
        "--qualification-kind",
        "dirty",
        "--project-environment-file",
        str(tmp_path / ".gcp.env"),
    ]


def test_main_presents_expected_failure_without_unexpected_record(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Keep documented refusals on their bounded exit path."""

    monkeypatch.delenv("FA_DEBUG", raising=False)
    _replace_main_dependencies(monkeypatch, CandidatePreflightError("GitHub is not ready"))

    assert candidate_preflight.main(_main_arguments(tmp_path)) == 2

    captured = capsys.readouterr()
    assert "Finance App Platform preflight refused: GitHub is not ready" in captured.err
    assert "event=unexpected-error" not in captured.err


def test_main_prints_bounded_success_document(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Preserve the documented successful CLI result while injecting diagnostic adapters."""

    monkeypatch.delenv("FA_DEBUG", raising=False)

    def load_environment(*args: object, **kwargs: object) -> dict[str, str]:
        del args, kwargs
        return _project_environment()

    def run_preflight(**kwargs: object) -> CandidatePreflightResult:
        del kwargs
        return CandidatePreflightResult(
            qualification_kind="dirty",
            repository=RepositoryState(
                revision=REVISION,
                branch="main",
                clean=True,
                pushed=False,
                source_snapshot_digest="sha256:" + "a" * 64,
            ),
            project_id=PROJECT_ID,
            project_number=PROJECT_NUMBER,
        )

    monkeypatch.setattr(candidate_preflight, "load_project_environment", load_environment)
    monkeypatch.setattr(candidate_preflight, "run_candidate_preflight", run_preflight)

    assert candidate_preflight.main(_main_arguments(tmp_path)) == 0

    captured = capsys.readouterr()
    document = json.loads(captured.out)
    assert document["status"] == "source-and-provider-checks-passed"
    assert document["qualification_kind"] == "dirty"
    assert document["project_id"] == PROJECT_ID
    assert captured.err == ""


def test_main_presents_recorded_unexpected_error_without_duplicate_log(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Do not record a canonical boundary error again at the entry point."""

    monkeypatch.delenv("FA_DEBUG", raising=False)
    failure = UnexpectedInfrastructureError(
        diagnostic_id=DIAGNOSTIC_ID,
        component="github-cli",
        operation="authentication-status",
    )
    _replace_main_dependencies(monkeypatch, failure)

    assert candidate_preflight.main(_main_arguments(tmp_path)) == 1

    captured = capsys.readouterr()
    assert captured.err.count(DIAGNOSTIC_ID) == 1
    assert "Finance App Platform preflight failed:" in captured.err
    assert "event=unexpected-error" not in captured.err


@pytest.mark.parametrize("debug", (False, True))
def test_main_safety_net_records_unclassified_failure_once_and_redacts_detail(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    debug: bool,
) -> None:
    """Make the entry point the first and only logger for an internal software defect."""

    monkeypatch.setenv("FA_DEBUG", "1" if debug else "0")
    _replace_main_dependencies(monkeypatch, RuntimeError("credential=do-not-log"))

    assert candidate_preflight.main(_main_arguments(tmp_path)) == 1

    captured = capsys.readouterr()
    assert captured.err.count("event=unexpected-error") == 1
    assert "Finance App Platform preflight failed:" in captured.err
    assert "diagnostic_id=" in captured.err
    assert f"debug={str(debug).lower()}" in captured.err
    assert ("Traceback (most recent call last):" in captured.err) is debug
    assert ("RuntimeError: credential=do-not-log" in captured.err) is debug
    if not debug:
        assert "credential" not in captured.err
        assert "do-not-log" not in captured.err


def test_main_preserves_native_interrupt_control_flow(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Never turn an operator interrupt into an infrastructure diagnostic."""

    monkeypatch.delenv("FA_DEBUG", raising=False)
    _replace_main_dependencies(monkeypatch, KeyboardInterrupt())

    with pytest.raises(KeyboardInterrupt):
        candidate_preflight.main(_main_arguments(tmp_path))

    assert "event=unexpected-error" not in capsys.readouterr().err
