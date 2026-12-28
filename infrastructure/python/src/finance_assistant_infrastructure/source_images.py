"""Exact-source GitHub image workflow operation for Finance deployments and development."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Protocol, cast

from finance_assistant_infrastructure.image_publication import load_image_policy
from finance_assistant_infrastructure.operator_diagnostics import (
    read_approval,
    record_entrypoint_failure,
)
from finance_assistant_infrastructure.operator_records import (
    DEFAULT_OPERATOR_RECORDS_ROOT,
    OperatorRecordError,
    OperatorRecordStore,
    QualificationKind,
    RepositoryState,
    inspect_repository_state,
)

REPO_ROOT = Path(__file__).resolve().parents[4]


class SourceImageError(RuntimeError):
    """Raised when an exact source-image workflow cannot be trusted or completed."""


class SourceImageDispatchApprovalRequired(SourceImageError):
    """Raised when no usable run exists and a new workflow dispatch needs approval."""


@dataclass(frozen=True, slots=True)
class CommandResult:
    """Captured bounded GitHub command result."""

    returncode: int
    stdout: str
    stderr: str


class CommandRunner(Protocol):
    """Run one GitHub argument vector without shell expansion."""

    def run(self, arguments: Sequence[str], *, timeout_seconds: int) -> CommandResult:
        """Return bounded captured output for one command."""


class SubprocessCommandRunner:
    """Run GitHub commands without reflecting provider output on failure."""

    def run(self, arguments: Sequence[str], *, timeout_seconds: int) -> CommandResult:
        try:
            completed = subprocess.run(
                list(arguments),
                check=False,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise SourceImageError("GitHub image workflow command did not complete") from error
        return CommandResult(completed.returncode, completed.stdout, completed.stderr)


@dataclass(frozen=True, slots=True)
class SourceImageContext:
    """Exact repository source selected for a source-image workflow."""

    repository: str
    workflow: str
    branch: str
    revision: str
    deployment_id: str | None
    qualification_kind: QualificationKind | None


@dataclass(frozen=True, slots=True)
class WorkflowRun:
    """Bounded GitHub workflow-run readback used for exact-source selection."""

    run_id: int
    branch: str
    revision: str
    event: str
    status: str
    conclusion: str | None


@dataclass(frozen=True, slots=True)
class SourceImageResult:
    """Terminal outcome for an exact-source workflow operation."""

    context: SourceImageContext
    run_id: int
    status: Literal["created", "resumed", "unchanged"]


def resolve_source_image_context(
    *,
    deployment_id: str | None,
    records_root: Path = DEFAULT_OPERATOR_RECORDS_ROOT,
    repository_state: RepositoryState | None = None,
    policy: Mapping[str, Any] | None = None,
) -> SourceImageContext:
    """Derive source from Git and optionally bind it to one immutable Deployment Intent."""

    selected = dict(policy or load_image_policy())
    repository = selected.get("source_repository")
    publication = selected.get("publication")
    workflow = publication.get("workflow") if isinstance(publication, Mapping) else None
    if not isinstance(repository, str) or not repository:
        raise SourceImageError("image policy source repository is invalid")
    if not isinstance(workflow, str) or not workflow.startswith(".github/workflows/"):
        raise SourceImageError("image policy workflow is invalid")

    qualification_kind: QualificationKind | None = None
    intent = None
    if deployment_id is not None:
        store = OperatorRecordStore(records_root)
        directory = store.find_deployment(deployment_id)
        intent = store.load_intent(directory)
        qualification_kind = intent.qualification_kind
    state = repository_state or inspect_repository_state(
        repository_root=REPO_ROOT,
        allow_dirty=qualification_kind == "dirty",
    )
    if intent is not None and (
        state.revision != intent.application_source_revision
        or state.branch != intent.source_branch
        or state.clean != intent.source_clean
        or state.source_snapshot_digest != intent.source_snapshot_digest
    ):
        raise SourceImageError("repository source does not match the immutable Deployment Intent")
    if intent is not None and qualification_kind == "dirty" and not state.pushed:
        raise SourceImageError(
            "dirty source image creation requires the exact HEAD revision on its upstream"
        )

    return SourceImageContext(
        repository=repository,
        workflow=workflow,
        branch=state.branch,
        revision=state.revision,
        deployment_id=deployment_id,
        qualification_kind=qualification_kind,
    )


def _require_github_access(context: SourceImageContext, runner: CommandRunner) -> None:
    auth = runner.run(["gh", "auth", "status"], timeout_seconds=30)
    if auth.returncode != 0:
        raise SourceImageError("GitHub CLI authentication is unavailable")
    repository = runner.run(
        [
            "gh",
            "repo",
            "view",
            context.repository,
            "--json",
            "nameWithOwner",
            "--jq",
            ".nameWithOwner",
        ],
        timeout_seconds=30,
    )
    if (
        repository.returncode != 0
        or repository.stdout.strip().lower() != context.repository.lower()
    ):
        raise SourceImageError("configured GitHub source repository is unavailable")


def _parse_runs(document: str) -> list[WorkflowRun]:
    try:
        values = json.loads(document)
    except json.JSONDecodeError as error:
        raise SourceImageError("GitHub image workflow readback is invalid") from error
    if not isinstance(values, list):
        raise SourceImageError("GitHub image workflow readback is invalid")
    runs: list[WorkflowRun] = []
    try:
        for value in values:
            if not isinstance(value, dict):
                raise ValueError
            conclusion = value.get("conclusion")
            if conclusion == "":
                conclusion = None
            if conclusion is not None and not isinstance(conclusion, str):
                raise ValueError
            runs.append(
                WorkflowRun(
                    run_id=int(value["databaseId"]),
                    branch=cast(str, value["headBranch"]),
                    revision=cast(str, value["headSha"]),
                    event=cast(str, value["event"]),
                    status=cast(str, value["status"]),
                    conclusion=conclusion,
                )
            )
    except (KeyError, TypeError, ValueError) as error:
        raise SourceImageError("GitHub image workflow readback is invalid") from error
    if any(
        run.run_id < 1
        or not run.branch
        or len(run.revision) != 40
        or not run.event
        or not run.status
        for run in runs
    ):
        raise SourceImageError("GitHub image workflow readback is invalid")
    return runs


def _list_exact_runs(context: SourceImageContext, runner: CommandRunner) -> list[WorkflowRun]:
    result = runner.run(
        [
            "gh",
            "run",
            "list",
            "--repo",
            context.repository,
            "--workflow",
            context.workflow,
            "--branch",
            context.branch,
            "--commit",
            context.revision,
            "--limit",
            "50",
            "--json",
            "databaseId,headBranch,headSha,event,status,conclusion",
        ],
        timeout_seconds=60,
    )
    if result.returncode != 0:
        raise SourceImageError("GitHub image workflow runs could not be read")
    allowed_events = {"workflow_dispatch"}
    if context.branch == "main":
        allowed_events.add("push")
    return [
        run
        for run in _parse_runs(result.stdout)
        if run.branch == context.branch
        and run.revision == context.revision
        and run.event in allowed_events
    ]


def _validate_completed_run(
    context: SourceImageContext,
    runner: CommandRunner,
    *,
    run_id: int,
) -> WorkflowRun:
    result = runner.run(
        [
            "gh",
            "run",
            "view",
            str(run_id),
            "--repo",
            context.repository,
            "--json",
            "databaseId,headBranch,headSha,event,status,conclusion",
        ],
        timeout_seconds=60,
    )
    if result.returncode != 0:
        raise SourceImageError("GitHub image workflow result could not be read")
    runs = _parse_runs(f"[{result.stdout}]")
    run = runs[0]
    allowed_events = (
        {"workflow_dispatch", "push"} if context.branch == "main" else {"workflow_dispatch"}
    )
    if (
        run.run_id != run_id
        or run.branch != context.branch
        or run.revision != context.revision
        or run.event not in allowed_events
        or run.status != "completed"
        or run.conclusion != "success"
    ):
        raise SourceImageError("GitHub image workflow did not succeed for the exact source")
    return run


def _wait_for_run(context: SourceImageContext, runner: CommandRunner, run: WorkflowRun) -> None:
    result = runner.run(
        [
            "gh",
            "run",
            "watch",
            str(run.run_id),
            "--repo",
            context.repository,
            "--exit-status",
            "--interval",
            "10",
        ],
        timeout_seconds=3600,
    )
    if result.returncode != 0:
        raise SourceImageError(
            f"GitHub image workflow {run.run_id} failed for the exact source; inspect it with "
            f"`gh run view {run.run_id} --repo {context.repository} --log-failed`"
        )
    _validate_completed_run(context, runner, run_id=run.run_id)


def ensure_source_images(
    context: SourceImageContext,
    runner: CommandRunner,
    *,
    dispatch_approved: bool,
    sleeper: Callable[[float], None] = time.sleep,
) -> SourceImageResult:
    """Reuse, resume, or explicitly dispatch one exact-source trusted image workflow."""

    _require_github_access(context, runner)
    runs = _list_exact_runs(context, runner)
    successful = next(
        (run for run in runs if run.status == "completed" and run.conclusion == "success"),
        None,
    )
    if successful is not None:
        _validate_completed_run(context, runner, run_id=successful.run_id)
        return SourceImageResult(context=context, run_id=successful.run_id, status="unchanged")
    active = next((run for run in runs if run.status in {"queued", "in_progress"}), None)
    if active is not None:
        _wait_for_run(context, runner, active)
        return SourceImageResult(context=context, run_id=active.run_id, status="resumed")
    if not dispatch_approved:
        raise SourceImageDispatchApprovalRequired(
            "a new exact-source GitHub image workflow requires approval"
        )

    known_ids = {run.run_id for run in runs}
    dispatched = runner.run(
        [
            "gh",
            "workflow",
            "run",
            context.workflow,
            "--repo",
            context.repository,
            "--ref",
            context.branch,
            "-f",
            f"expected_source_revision={context.revision}",
        ],
        timeout_seconds=60,
    )
    if dispatched.returncode != 0:
        raise SourceImageError("GitHub image workflow dispatch failed")
    for _ in range(30):
        matching = [run for run in _list_exact_runs(context, runner) if run.run_id not in known_ids]
        if matching:
            run = matching[0]
            if run.status == "completed":
                _validate_completed_run(context, runner, run_id=run.run_id)
            else:
                _wait_for_run(context, runner, run)
            return SourceImageResult(context=context, run_id=run.run_id, status="created")
        sleeper(2)
    raise SourceImageError("dispatched GitHub image workflow could not be identified")


def _print_dispatch_preview(context: SourceImageContext) -> None:
    print("FINANCE SOURCE IMAGE CREATION", file=sys.stderr)
    print(f"Repository: {context.repository}", file=sys.stderr)
    print(f"Workflow: {context.workflow}", file=sys.stderr)
    print(f"Source branch: {context.branch}", file=sys.stderr)
    print(f"Source revision: {context.revision}", file=sys.stderr)
    if context.deployment_id is not None:
        print(f"Deployment ID: {context.deployment_id}", file=sys.stderr)
    if context.qualification_kind == "dirty":
        print(
            "Dirty staging testing creates runtime images for the exact upstream HEAD revision; "
            "uncommitted changes are not included and grant no qualification authority.",
            file=sys.stderr,
        )
    print(
        "This dispatches the trusted GitHub builder for the exact pushed source. The workflow "
        "builds, scans, attests, and publishes backend and frontend source images to GHCR; it "
        "does not publish to the Finance Artifact Registry or deploy a workload.",
        file=sys.stderr,
    )


def main(arguments: Sequence[str] | None = None) -> int:
    """Operate exact-source images with an explicit dispatch approval when mutation is needed.

    Returns ``0`` on success and ``2`` after printing a bounded refusal for an expected
    failure. An exception that no boundary classified reaches the final safety net, which
    records it once and prints only its safe diagnostic ID, then returns ``3``.
    ``KeyboardInterrupt`` and ``SystemExit`` propagate unchanged.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deployment-id")
    parser.add_argument("--records-root", type=Path, default=DEFAULT_OPERATOR_RECORDS_ROOT)
    selected = parser.parse_args(arguments)
    runner = SubprocessCommandRunner()
    try:
        context = resolve_source_image_context(
            deployment_id=selected.deployment_id,
            records_root=selected.records_root,
        )
        try:
            result = ensure_source_images(context, runner, dispatch_approved=False)
        except SourceImageDispatchApprovalRequired:
            _print_dispatch_preview(context)
            try:
                approved = read_approval("Create these exact source images? [y/N] ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                approved = ""
            if approved not in {"y", "yes"}:
                raise SourceImageError("source image creation was not approved") from None
            current = resolve_source_image_context(
                deployment_id=selected.deployment_id,
                records_root=selected.records_root,
            )
            if current != context:
                raise SourceImageError(
                    "repository or Deployment Intent changed after approval"
                ) from None
            result = ensure_source_images(context, runner, dispatch_approved=True)
    except (
        SourceImageError,
        OperatorRecordError,
        OSError,
        json.JSONDecodeError,
        ValueError,
    ) as error:
        print(f"Finance source image operation refused: {error}", file=sys.stderr)
        return 2
    except Exception as error:
        unexpected = record_entrypoint_failure("source-images", error)
        print(f"Finance source image operation failed: {unexpected}", file=sys.stderr)
        return 3
    print(
        json.dumps(
            {
                "branch": result.context.branch,
                "deployment_id": result.context.deployment_id,
                "operation": "source-image-creation",
                "repository": result.context.repository,
                "run_id": result.run_id,
                "source_revision": result.context.revision,
                "status": result.status,
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
