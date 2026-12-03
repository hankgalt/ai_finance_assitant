"""Read-only source, authentication, and Finance-project deployment preflight."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, cast

from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.gcp_project import (
    CommandResult,
    GcloudCommandRunner,
    GcpProjectLifecycle,
    ProjectConfiguration,
    ProjectConfigurationError,
    ProjectOperationError,
    load_project_environment,
)
from finance_assistant_infrastructure.gcp_project import (
    CommandRunner as GcpCommandRunner,
)
from finance_assistant_infrastructure.operator_diagnostics import (
    OperatorDiagnostics,
    OperatorDiagnosticsError,
    debug_enabled,
)
from finance_assistant_infrastructure.operator_records import (
    REPO_ROOT,
    GitRunner,
    OperatorRecordError,
    QualificationKind,
    RepositoryState,
    SubprocessGitRunner,
    inspect_repository_state,
)

DEFAULT_PROJECT_ENVIRONMENT_FILE = REPO_ROOT / ".env" / ".gcp.env"


class CandidatePreflightError(RuntimeError):
    """Raised when an exact-source deployment prerequisite is not satisfied."""


class GitHubRunner(Protocol):
    """Execute one bounded GitHub CLI authentication check."""

    def run(self, arguments: Sequence[str]) -> CommandResult:
        """Return the captured result without printing identity or provider output."""


class GhCommandRunner:
    """Run only the non-mutating GitHub CLI authentication status command."""

    def __init__(self, diagnostics: OperatorDiagnostics | None = None) -> None:
        """Select the shared unexpected-error recorder without external access."""

        self._diagnostics = diagnostics or OperatorDiagnostics("github-cli")

    def run(self, arguments: Sequence[str]) -> CommandResult:
        """Capture one allow-listed GitHub CLI command without shell expansion."""

        if tuple(arguments) != ("auth", "status"):
            raise CandidatePreflightError("GitHub preflight command is not allowed")
        try:
            completed = subprocess.run(
                ["gh", *arguments],
                check=False,
                capture_output=True,
                text=True,
                timeout=30,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise self._diagnostics.unexpected("authentication-status", error) from error
        except Exception as error:
            raise self._diagnostics.unexpected("authentication-status", error) from error
        return CommandResult(completed.returncode, completed.stdout, completed.stderr)


@dataclass(frozen=True, slots=True)
class CandidatePreflightResult:
    """Non-secret facts proven before Terraform contract validation starts."""

    qualification_kind: QualificationKind
    repository: RepositoryState
    project_id: str
    project_number: str


def _validate_source_branch(
    repository: RepositoryState,
    qualification_kind: QualificationKind,
) -> None:
    """Require only qualifying Candidate/Release work on their authoritative branches."""

    if qualification_kind == "candidate" and repository.branch == "main":
        raise CandidatePreflightError("Candidate qualification requires a non-main branch")
    if qualification_kind == "release" and repository.branch != "main":
        raise CandidatePreflightError("Release qualification requires the main branch")


def _verify_github_authentication(runner: GitHubRunner) -> None:
    """Require the GitHub CLI to validate its configured authentication."""

    result = runner.run(["auth", "status"])
    if result.returncode != 0:
        raise CandidatePreflightError("GitHub CLI authentication is not ready")


def _verify_gcp_authentication(
    runner: GcpCommandRunner,
    *,
    expected_project_id: str,
) -> None:
    """Require authenticated gcloud identities and the exact configured Finance project."""

    accounts_result = runner.run(["auth", "list", "--filter=status:ACTIVE", "--format=json"])
    adc_result = runner.run(["auth", "application-default", "print-access-token"])
    active_project_result = runner.run(["config", "get-value", "project"])
    if (
        accounts_result.returncode != 0
        or adc_result.returncode != 0
        or active_project_result.returncode != 0
    ):
        raise CandidatePreflightError(
            "active gcloud CLI, project configuration, and application-default authentication "
            "are required"
        )
    try:
        account_documents = json.loads(accounts_result.stdout)
        active_accounts = [
            item.get("account")
            for item in account_documents
            if isinstance(item, dict)
            and item.get("status") == "ACTIVE"
            and isinstance(item.get("account"), str)
            and item.get("account", "").strip()
        ]
    except (json.JSONDecodeError, TypeError) as error:
        raise CandidatePreflightError("active gcloud account readback failed") from error
    if len(active_accounts) != 1 or not adc_result.stdout.strip():
        raise CandidatePreflightError(
            "exactly one active gcloud account and valid application-default credentials "
            "are required"
        )
    if active_project_result.stdout.strip() != expected_project_id:
        raise CandidatePreflightError(
            "active gcloud project does not match FA_GCP_PROJECT_ID; run "
            f"gcloud config set project {expected_project_id}"
        )


def run_candidate_preflight(
    *,
    qualification_kind: QualificationKind,
    project_environment: Mapping[str, str],
    repository_root: Path = REPO_ROOT,
    git_runner: GitRunner | None = None,
    github_runner: GitHubRunner | None = None,
    gcloud_runner: GcpCommandRunner | None = None,
) -> CandidatePreflightResult:
    """Verify the exact source, authenticated CLIs, and configured Finance project readback."""

    project = ProjectConfiguration.from_environment(
        project_environment,
        require_number=True,
        require_name=False,
    )
    repository = inspect_repository_state(
        git_runner,
        repository_root=repository_root,
        allow_dirty=qualification_kind == "dirty",
    )
    _validate_source_branch(repository, qualification_kind)
    _verify_github_authentication(github_runner or GhCommandRunner())
    gcloud = gcloud_runner or GcloudCommandRunner()
    _verify_gcp_authentication(gcloud, expected_project_id=project.project_id)
    project_result = GcpProjectLifecycle(gcloud).check(project)
    return CandidatePreflightResult(
        qualification_kind=qualification_kind,
        repository=repository,
        project_id=project_result.readback.project_id,
        project_number=project_result.readback.project_number,
    )


def _success_document(result: CandidatePreflightResult) -> dict[str, object]:
    """Return a bounded summary that excludes authenticated identities and provider output."""

    return {
        "active_gcloud_project": result.project_id,
        "exact_head_pushed": result.repository.pushed,
        "gcp_authentication": "verified",
        "github_authentication": "verified",
        "operation": "app-platform-candidate-preflight",
        "project_id": result.project_id,
        "project_number": result.project_number,
        "qualification_kind": result.qualification_kind,
        "source_branch": result.repository.branch,
        "source_revision": result.repository.revision,
        "source_snapshot_digest": result.repository.source_snapshot_digest,
        "status": "source-and-provider-checks-passed",
        "worktree_clean": result.repository.clean,
    }


def main(arguments: Sequence[str] | None = None) -> int:
    """Run preflight with one safe presentation boundary for expected and unexpected failures."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--qualification-kind",
        choices=("candidate", "release", "dirty"),
        required=True,
    )
    parser.add_argument(
        "--project-environment-file",
        type=Path,
        default=DEFAULT_PROJECT_ENVIRONMENT_FILE,
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="emit sanitized diagnostic frames without exception messages or provider output",
    )
    selected = parser.parse_args(arguments)
    try:
        debug = debug_enabled(selected.debug, os.environ)
    except OperatorDiagnosticsError as error:
        print(f"Finance App Platform preflight refused: {error}", file=sys.stderr)
        return 2
    entry_diagnostics = OperatorDiagnostics("candidate-preflight", debug=debug)
    try:
        project_environment = load_project_environment(
            os.environ,
            selected.project_environment_file,
            diagnostics=OperatorDiagnostics("project-environment", debug=debug),
        )
        result = run_candidate_preflight(
            qualification_kind=cast(QualificationKind, selected.qualification_kind),
            project_environment=project_environment,
            git_runner=SubprocessGitRunner(OperatorDiagnostics("git-cli", debug=debug)),
            github_runner=GhCommandRunner(OperatorDiagnostics("github-cli", debug=debug)),
            gcloud_runner=GcloudCommandRunner(
                diagnostics=OperatorDiagnostics("gcloud-cli", debug=debug)
            ),
        )
        print(json.dumps(_success_document(result), indent=2, sort_keys=True))
    except (
        CandidatePreflightError,
        OperatorRecordError,
        OperatorDiagnosticsError,
        ProjectConfigurationError,
        ProjectOperationError,
    ) as error:
        print(f"Finance App Platform preflight refused: {error}", file=sys.stderr)
        return 2
    except UnexpectedInfrastructureError as error:
        print(f"Finance App Platform preflight failed: {error}", file=sys.stderr)
        return 1
    except Exception as error:
        unexpected = entry_diagnostics.unexpected("entry-point", error)
        print(f"Finance App Platform preflight failed: {unexpected}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
