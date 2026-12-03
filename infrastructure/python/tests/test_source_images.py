"""Exact-source GitHub image workflow operator tests."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from finance_assistant_infrastructure.operator_records import (
    OperatorRecordStore,
    QualificationKind,
    RepositoryState,
    build_deployment_intent,
    build_runtime_profile,
)
from finance_assistant_infrastructure.source_images import (
    CommandResult,
    SourceImageDispatchApprovalRequired,
    SourceImageError,
    ensure_source_images,
    resolve_source_image_context,
)

REVISION = "5" * 40
BRANCH = "feat/platform-application-attachments"
POLICY: Mapping[str, Any] = {
    "source_repository": "hankgalt/ai_finance_assitant",
    "publication": {"workflow": ".github/workflows/images.yml"},
}


class FakeGitHubRunner:
    """Emulate exact successful, absent, and newly dispatched workflow states."""

    def __init__(self, *, existing: bool, watch_failure: bool = False) -> None:
        self.existing = existing
        self.watch_failure = watch_failure
        self.dispatched = False
        self.watched = False
        self.calls: list[tuple[str, ...]] = []

    def _run_document(self, *, completed: bool) -> dict[str, object]:
        return {
            "databaseId": 123456,
            "headBranch": BRANCH,
            "headSha": REVISION,
            "event": "workflow_dispatch",
            "status": "completed" if completed else "queued",
            "conclusion": "success" if completed else "",
        }

    def run(self, arguments: Sequence[str], *, timeout_seconds: int) -> CommandResult:
        del timeout_seconds
        command = tuple(arguments)
        self.calls.append(command)
        if command[:3] == ("gh", "auth", "status"):
            return CommandResult(0, "authenticated", "")
        if command[:3] == ("gh", "repo", "view"):
            return CommandResult(0, "hankgalt/ai_finance_assitant\n", "")
        if command[:3] == ("gh", "run", "list"):
            if not self.existing and not self.dispatched:
                return CommandResult(0, "[]", "")
            return CommandResult(
                0,
                json.dumps([self._run_document(completed=self.existing or self.watched)]),
                "",
            )
        if command[:3] == ("gh", "workflow", "run"):
            self.dispatched = True
            return CommandResult(0, "", "")
        if command[:3] == ("gh", "run", "watch"):
            if self.watch_failure:
                return CommandResult(1, "", "synthetic workflow failure")
            self.watched = True
            return CommandResult(0, "completed", "")
        if command[:3] == ("gh", "run", "view"):
            return CommandResult(0, json.dumps(self._run_document(completed=True)), "")
        raise AssertionError(f"unexpected command: {command}")


def _write_intent(
    root: Path,
    *,
    dirty: bool = False,
    source_clean: bool = False,
    pushed: bool = True,
    branch: str = BRANCH,
) -> tuple[OperatorRecordStore, str, RepositoryState]:
    kind: QualificationKind = "dirty" if dirty else "candidate"
    profile = build_runtime_profile(qualification_kind=kind, runtime_overrides={})
    repository = RepositoryState(
        revision=REVISION,
        branch=branch,
        clean=source_clean if dirty else True,
        pushed=pushed,
        source_snapshot_digest="sha256:" + "a" * 64 if dirty else None,
    )
    intent = build_deployment_intent(
        qualification_kind=kind,
        repository_state=repository,
        project_id="finance-app-staging",
        project_number="123456789012",
        authenticated_gcloud_account="finance-operator@example.com",
        previous_attachment_revision=None,
        runtime_profile=profile,
        approved_at=datetime(2026, 12, 2, 12, 0, tzinfo=UTC),
    )
    store = OperatorRecordStore(root)
    store.write_intent(intent, profile)
    return store, intent.deployment_id, repository


def test_deployment_source_images_require_exact_repository_intent_binding(tmp_path: Path) -> None:
    """Reject a locally selected branch or revision that differs from immutable intent."""

    store, deployment_id, _ = _write_intent(tmp_path / ".operator-records")
    matching = RepositoryState(revision=REVISION, branch=BRANCH, clean=True, pushed=True)

    context = resolve_source_image_context(
        deployment_id=deployment_id,
        records_root=store.root,
        repository_state=matching,
        policy=POLICY,
    )

    assert context.deployment_id == deployment_id
    assert context.qualification_kind == "candidate"
    with pytest.raises(SourceImageError, match="does not match"):
        resolve_source_image_context(
            deployment_id=deployment_id,
            records_root=store.root,
            repository_state=RepositoryState(
                revision="6" * 40,
                branch=BRANCH,
                clean=True,
                pushed=True,
            ),
            policy=POLICY,
        )


def test_dirty_source_images_use_upstream_head_only_for_exact_local_snapshot(
    tmp_path: Path,
) -> None:
    """Do not imply that a GitHub image contains uncommitted dirty-test changes."""

    store, deployment_id, repository = _write_intent(
        tmp_path / ".operator-records",
        dirty=True,
    )

    context = resolve_source_image_context(
        deployment_id=deployment_id,
        records_root=store.root,
        repository_state=repository,
        policy=POLICY,
    )

    assert context.qualification_kind == "dirty"
    assert context.revision == REVISION
    with pytest.raises(SourceImageError, match="does not match"):
        resolve_source_image_context(
            deployment_id=deployment_id,
            records_root=store.root,
            repository_state=repository.model_copy(
                update={"source_snapshot_digest": "sha256:" + "b" * 64}
            ),
            policy=POLICY,
        )


def test_dirty_source_images_accept_clean_main_but_require_github_visible_revision(
    tmp_path: Path,
) -> None:
    """Keep dirty eligibility broad while enforcing the image dispatch prerequisite locally."""

    store, deployment_id, repository = _write_intent(
        tmp_path / ".operator-records",
        dirty=True,
        source_clean=True,
        branch="main",
    )
    context = resolve_source_image_context(
        deployment_id=deployment_id,
        records_root=store.root,
        repository_state=repository,
        policy=POLICY,
    )
    assert context.branch == "main"

    unpushed_store, unpushed_id, unpushed = _write_intent(
        tmp_path / ".unpushed-records",
        dirty=True,
        source_clean=True,
        pushed=False,
        branch="main",
    )
    with pytest.raises(SourceImageError, match="upstream"):
        resolve_source_image_context(
            deployment_id=unpushed_id,
            records_root=unpushed_store.root,
            repository_state=unpushed,
            policy=POLICY,
        )


def test_exact_successful_workflow_is_reused_without_dispatch() -> None:
    """Treat an exact successful publishing workflow as an idempotent no-change result."""

    context = resolve_source_image_context(
        deployment_id=None,
        repository_state=RepositoryState(
            revision=REVISION,
            branch=BRANCH,
            clean=True,
            pushed=True,
        ),
        policy=POLICY,
    )
    runner = FakeGitHubRunner(existing=True)

    result = ensure_source_images(context, runner, dispatch_approved=False, sleeper=lambda _: None)

    assert result.status == "unchanged"
    assert result.run_id == 123456
    assert not any(command[:3] == ("gh", "workflow", "run") for command in runner.calls)
    listed = next(command for command in runner.calls if command[:3] == ("gh", "run", "list"))
    assert listed[listed.index("--commit") + 1] == REVISION


def test_missing_workflow_requires_approval_then_dispatches_exact_source() -> None:
    """Dispatch only after approval and wait for an exact branch and revision readback."""

    context = resolve_source_image_context(
        deployment_id=None,
        repository_state=RepositoryState(
            revision=REVISION,
            branch=BRANCH,
            clean=True,
            pushed=True,
        ),
        policy=POLICY,
    )
    runner = FakeGitHubRunner(existing=False)
    with pytest.raises(SourceImageDispatchApprovalRequired):
        ensure_source_images(context, runner, dispatch_approved=False, sleeper=lambda _: None)

    result = ensure_source_images(context, runner, dispatch_approved=True, sleeper=lambda _: None)

    assert result.status == "created"
    dispatch = next(command for command in runner.calls if command[:3] == ("gh", "workflow", "run"))
    assert dispatch[dispatch.index("--ref") + 1] == BRANCH
    assert f"expected_source_revision={REVISION}" in dispatch


def test_failed_workflow_reports_safe_exact_diagnostic_command() -> None:
    """Expose the non-secret run identity without reflecting raw provider logs."""

    context = resolve_source_image_context(
        deployment_id=None,
        repository_state=RepositoryState(
            revision=REVISION,
            branch=BRANCH,
            clean=True,
            pushed=True,
        ),
        policy=POLICY,
    )
    runner = FakeGitHubRunner(existing=False, watch_failure=True)
    runner.dispatched = True

    with pytest.raises(
        SourceImageError,
        match=(
            r"workflow 123456 failed.*"
            r"gh run view 123456 --repo hankgalt/ai_finance_assitant --log-failed"
        ),
    ):
        ensure_source_images(context, runner, dispatch_approved=False, sleeper=lambda _: None)
