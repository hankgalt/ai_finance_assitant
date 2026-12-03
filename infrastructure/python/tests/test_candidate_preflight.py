"""Exact-source App Platform Candidate and Release preflight tests."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

import pytest

from finance_assistant_infrastructure.candidate_preflight import (
    CandidatePreflightError,
    run_candidate_preflight,
)
from finance_assistant_infrastructure.gcp_project import (
    BOOTSTRAP_SERVICES,
    CommandResult,
    ProjectOperationError,
    cloud_run_service_agent_email,
)
from finance_assistant_infrastructure.operator_records import QualificationKind

PROJECT_ID = "finance-assistant-staging"
PROJECT_NUMBER = "123456789012"
BILLING_ACCOUNT = "ABCDEF-123456-ABCDEF"
PARENT_ID = "123456789012"
REVISION = "5" * 40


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
