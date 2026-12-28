"""Review and execute one approved Finance staging image cleanup plan."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from contextlib import suppress
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from functools import partial
from typing import cast
from uuid import uuid4

from finance_assistant_infrastructure.environment import (
    DEFAULT_MAX_REMOVALS,
    RetentionLimitError,
    load_retention_max_removals,
)
from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.image_publication import SubprocessCommandRunner
from finance_assistant_infrastructure.image_retention import (
    PACKAGE_NAMES,
    REMOVAL_ELIGIBLE_DISPOSITIONS,
    PackagePreview,
    RegistryImage,
    RetentionReadbackError,
    oldest_removal_candidates,
)
from finance_assistant_infrastructure.image_retention_cleanup_provider import (
    CleanupError,
    CleanupProtectionRefresh,
    CleanupReservation,
    ImageVersion,
    Package,
    StagingCleanupProvider,
    VersionedProtection,
)
from finance_assistant_infrastructure.image_retention_operator import (
    RetentionPreview,
    ReviewContext,
    SharedProtectionRecord,
    _capture_protection_snapshot,
    _capture_publication_refresh,
    _context,
    _display,
    _json_default,
    _read_cleanup_policy,
    _read_protection_review,
    _runtime_bindings_digest,
    _select_deployment,
    _shared_snapshot,
    _transaction_scope,
    _utc_now,
    preview,
    read_retention_pins,
)
from finance_assistant_infrastructure.image_retention_readback import (
    GcloudJsonReader,
    StagingReadback,
)
from finance_assistant_infrastructure.integration_input import document_digest
from finance_assistant_infrastructure.operator_diagnostics import (
    OperatorDiagnostics,
    OperatorDiagnosticsError,
    debug_enabled,
    read_approval,
)
from finance_assistant_infrastructure.operator_records import (
    OperatorRecordError,
    OperatorRecordStore,
)


@dataclass(frozen=True, slots=True)
class RemovalPlan:
    """Exact deployment-bound inventory, readbacks, and proposed deletions."""

    deployment_id: str
    repository: str
    source_revision: str
    publication_digest: str
    policy_digest: str
    review: RetentionPreview
    removals: tuple[ImageVersion, ...]
    retained: tuple[ImageVersion, ...]
    protection_refresh: CleanupProtectionRefresh | None = None

    @property
    def digest(self) -> str:
        """Bind approval to the entire plan without binding the observation clock."""

        payload = asdict(self)
        del payload["review"]["observed_at"]
        payload["removals"] = [image.model_dump(mode="json") for image in self.removals]
        payload["retained"] = [image.model_dump(mode="json") for image in self.retained]
        if self.protection_refresh is None:
            del payload["protection_refresh"]
        else:
            payload["protection_refresh"] = self.protection_refresh.model_dump(mode="json")
        return document_digest(json.loads(json.dumps(payload, default=_json_default)))

    @property
    def needs_mutable_tags(self) -> bool:
        """Require a temporary setting change only when a proposed digest has tags."""

        return any(image.tags for image in self.removals)


def plan_removal(
    context: ReviewContext,
    review: RetentionPreview,
    policy_digest: str,
    *,
    refresh_protection: bool = False,
) -> RemovalPlan:
    """Bind the verified staging preview and cleanup policy to an exact removal plan.

    Reject incomplete protection or a batch exceeding MAX_REMOVALS for any package. Order selected
    digests oldest first and preserve the remaining digests and tags for post-cleanup verification.
    This function performs no provider operations and does not authorize removal.
    """

    if (
        review.immutable_tags is not True
        or review.protection_review_digest is None
        or review.repository_marker is None
        or review.repository_configuration_digest is None
        or review.runtime_digest is None
        or review.registry_bindings_digest is None
        or review.protection_review_generation is None
        or tuple(package.package for package in review.packages) != PACKAGE_NAMES
        or any(package.blockers for package in review.packages)
    ):
        raise CleanupError(
            "cleanup requires a verified, immutable staging registry and protection review"
        )
    removals = tuple(
        ImageVersion(package=cast(Package, image.package), digest=image.digest, tags=image.tags)
        for image in oldest_removal_candidates(review.packages)
    )
    removals_per_package = Counter(image.package for image in removals)
    if max(removals_per_package.values(), default=0) > review.max_removals:
        raise CleanupError("the removal plan exceeds MAX_REMOVALS for a package")
    retained: list[ImageVersion] = []
    packages: list[PackagePreview] = []
    for package in review.packages:
        rows = []
        for row in package.rows:
            if row.disposition in REMOVAL_ELIGIBLE_DISPOSITIONS:
                row = replace(row, disposition="proposed")
            else:
                retained.append(
                    ImageVersion(
                        package=cast(Package, package.package),
                        digest=row.image.digest,
                        tags=row.image.tags,
                    )
                )
            rows.append(row)
        packages.append(replace(package, rows=tuple(rows)))
    return RemovalPlan(
        deployment_id=context.intent.deployment_id,
        repository=context.scope.repository,
        source_revision=context.intent.application_source_revision,
        publication_digest=document_digest(context.publication),
        policy_digest=policy_digest,
        review=replace(review, packages=tuple(packages)),
        removals=removals,
        retained=tuple(retained),
        protection_refresh=(
            CleanupProtectionRefresh(
                previous_generation=review.protection_review_generation,
                replacement_digest=review.protection_review_digest,
            )
            if refresh_protection
            else None
        ),
    )


def _read_batch(
    context: ReviewContext,
    store: OperatorRecordStore,
    readback: StagingReadback,
    provider: StagingCleanupProvider,
    diagnostics: OperatorDiagnostics,
    plan: RemovalPlan,
    removed: Sequence[ImageVersion],
    *,
    immutable: bool,
    repository_marker: str | None,
) -> str:
    """Verify only completed approved changes, current protections, and the expected tag policy."""

    policy = readback.repository(require_manual_cleanup=True)
    if (
        policy.immutable_tags != immutable
        or policy.configuration_digest != plan.review.repository_configuration_digest
        or (repository_marker is not None and policy.updated != repository_marker)
    ):
        raise CleanupError("repository settings changed during cleanup")
    inventory = readback.inventory()
    deleted = {(image.package, image.digest) for image in removed}
    expected: dict[str, set[RegistryImage]] = {
        package.package: {
            row.image for row in package.rows if (package.package, row.image.digest) not in deleted
        }
        for package in plan.review.packages
    }
    if {package: set(images) for package, images in inventory.items()} != expected:
        raise CleanupError("registry digest or tag changes disagree with the approved batch")
    pins_digest, _ = read_retention_pins(store, context.scope, inventory, diagnostics)
    runtime = readback.runtime()
    runtime_digest = document_digest(asdict(runtime))
    # The inventory equality above accounts for this batch's approved removals. The shared
    # generation must still attest the pre-mutation registry bindings used for approval.
    version, _, _ = _read_protection_review(
        store,
        context,
        readback,
        inventory,
        diagnostics,
        read_protection=provider.read_protection,
        registry_digest=plan.review.registry_bindings_digest,
        runtime_bindings_digest=_runtime_bindings_digest(runtime),
        pins_digest=pins_digest,
    )
    if (
        pins_digest != plan.review.pins_digest
        or version.generation != plan.review.protection_review_generation
        or document_digest(version.document) != plan.review.protection_review_digest
        or runtime_digest != plan.review.runtime_digest
    ):
        raise CleanupError("protected references changed during cleanup")
    return policy.updated


def execute_removal(
    context: ReviewContext,
    store: OperatorRecordStore,
    readback: StagingReadback,
    provider: StagingCleanupProvider,
    diagnostics: OperatorDiagnostics,
    plan: RemovalPlan,
    *,
    approved_plan_digest: str,
    clock: Callable[[], datetime] = _utc_now,
) -> tuple[ImageVersion, ...]:
    """Consume one exact approval under a durable lock, verify each deletion, and restore policy.

    Under the reservation, rederive the whole plan using its approved limit and verify any planned
    protection refresh before publishing it. Recheck the resulting generation before registry
    changes. An uncertain mutation retains the reservation for operator recovery.
    """

    if not plan.removals or approved_plan_digest != plan.digest:
        raise CleanupError("cleanup requires approval of the exact nonempty removal plan")
    refresh = plan.protection_refresh
    attempt_id = uuid4().hex
    held = provider.acquire(
        CleanupReservation(
            repository=plan.repository,
            deployment_id=plan.deployment_id,
            attempt_id=attempt_id,
            plan_digest=plan.digest,
            removals=plan.removals,
            retained=plan.retained,
            protection_refresh=refresh,
        )
    )
    removed: list[ImageVersion] = []
    mutation_attempted = False
    toggle_attempted = False
    batch_complete = False
    verified = False
    immutable_verified = False
    try:
        proposed_protection = None
        if refresh is not None:
            previous = provider.read_protection()
            if previous is None or previous.generation != refresh.previous_generation:
                raise CleanupError("shared protection generation changed since approval")
            proposed_protection = _propose_protection_refresh(
                context, store, readback, diagnostics, previous
            )
            if proposed_protection is None:
                raise CleanupError("shared protection refresh changed since approval")
        current = preview(
            context,
            store,
            readback,
            diagnostics,
            clock=clock,
            read_protection=(
                (lambda: proposed_protection)
                if proposed_protection is not None
                else provider.read_protection
            ),
            require_manual_cleanup=True,
            max_removals=plan.review.max_removals,
        )
        if (
            plan_removal(
                context,
                current,
                document_digest(provider.policy),
                refresh_protection=refresh is not None,
            ).digest
            != approved_plan_digest
        ):
            raise CleanupError("staging cleanup plan changed since approval")
        marker = plan.review.repository_marker
        if proposed_protection is not None:
            mutation_attempted = True
            updated = provider.write_protection(
                held,
                proposed_protection.document,
                expected_generation=proposed_protection.generation,
            )
            mutation_attempted = False
            plan = replace(
                plan,
                review=replace(plan.review, protection_review_generation=updated.generation),
            )
            diagnostics.phase("refresh-protection", "Refreshed shared staging protection.")
            marker = _read_batch(
                context,
                store,
                readback,
                provider,
                diagnostics,
                plan,
                removed,
                immutable=True,
                repository_marker=marker,
            )
        if plan.needs_mutable_tags:
            diagnostics.phase("disable-immutable-tags", "Disabling immutable tags for cleanup.")
            mutation_attempted = True
            toggle_attempted = True
            provider.set_immutable(held, False)
            _read_batch(
                context,
                store,
                readback,
                provider,
                diagnostics,
                plan,
                removed,
                immutable=False,
                repository_marker=None,
            )
        for image in plan.removals:
            mutation_attempted = True
            provider.delete(held, image)
            marker = _read_batch(
                context,
                store,
                readback,
                provider,
                diagnostics,
                plan,
                [*removed, image],
                immutable=not toggle_attempted,
                repository_marker=None,
            )
            removed.append(image)
        batch_complete = True
    finally:
        try:
            if toggle_attempted:
                # Losing the progress output stream must not prevent restoration.
                with suppress(OSError, ValueError):
                    diagnostics.phase("restore-immutable-tags", "Restoring immutable tags.")
                provider.set_immutable(held, True)
            immutable_verified = readback.repository().immutable_tags
            if not immutable_verified:
                raise CleanupError("immutable tags could not be verified; recovery is required")
            if batch_complete:
                _read_batch(
                    context,
                    store,
                    readback,
                    provider,
                    diagnostics,
                    plan,
                    removed,
                    immutable=True,
                    repository_marker=None if toggle_attempted else marker,
                )
                verified = True
        finally:
            store.write_image_cleanup_result(
                context.directory,
                attempt_id,
                {
                    "contract_version": 1,
                    "deployment_id": plan.deployment_id,
                    "source_revision": plan.source_revision,
                    "repository": plan.repository,
                    "image_publication_digest": plan.publication_digest,
                    "plan_digest": approved_plan_digest,
                    "max_removals": plan.review.max_removals,
                    "protection_review_digest": plan.review.protection_review_digest,
                    "protection_review_generation": plan.review.protection_review_generation,
                    "protection_refresh": refresh.model_dump(mode="json") if refresh else None,
                    "pins_digest": plan.review.pins_digest,
                    "operator_decision": "approved",
                    "approved": [item.model_dump(mode="json") for item in plan.removals],
                    "verified_removed": [item.model_dump(mode="json") for item in removed],
                    "retained": [item.model_dump(mode="json") for item in plan.retained],
                    "immutable_tags_verified": immutable_verified,
                    "outcome": "verified" if verified else "stopped",
                    "recorded_at": clock().isoformat(),
                },
            )
            if immutable_verified and (verified or not mutation_attempted):
                provider.release(held)
            else:
                print(
                    "The staging cleanup reservation remains active. Check provider operations "
                    "before running app-platform-image-retention-recover.",
                    file=sys.stderr,
                )
    return tuple(removed)


def _confirm(message: str, expected: str) -> bool:
    """Read an explicit terminal confirmation with refusal as the default."""

    if not sys.stdin.isatty():
        return False
    try:
        answer = read_approval(message).strip()
    except EOFError:
        return False
    return answer.lower() in {"y", "yes"} if expected == "y" else answer == expected


def _update_protection(
    context: ReviewContext,
    store: OperatorRecordStore,
    readback: StagingReadback,
    provider: StagingCleanupProvider,
    diagnostics: OperatorDiagnostics,
    *,
    invalidate: bool,
) -> None:
    """Publish a reviewed snapshot or invalidate it atomically under the cleanup mutex.

    Publication requires an explicit approval of the draft and observed bindings and rechecks
    the observations under the lock. Invalidation publishes an empty generation, so a reviewer
    who captured the preceding generation cannot replace it. Neither operation writes images.
    """

    previous = provider.read_protection()
    expected_generation = previous.generation if previous is not None else "0"
    snapshot = (
        None if invalidate else _capture_protection_snapshot(store, context, readback, diagnostics)
    )
    record = SharedProtectionRecord(repository=context.scope.repository, snapshot=snapshot)
    approval_digest = document_digest(
        {"expected_generation": expected_generation, "record": record.model_dump(mode="json")}
    )
    if snapshot is not None:
        print(f"Shared staging protection review {approval_digest}", file=sys.stderr)
        print(f"Registry bindings {snapshot.registry_bindings_digest}", file=sys.stderr)
        print(f"Live runtime references {snapshot.runtime_bindings_digest}", file=sys.stderr)
        for binding in snapshot.review.deployments:
            print(f"  {binding.purpose} {binding.deployment_id}", file=sys.stderr)
        print(
            "Confirm the reviewed references and pins cover all sessions, and pause any ongoing "
            "lifecycle change before publishing this generation.",
            file=sys.stderr,
        )
        if not _confirm("Publish the shared staging protection review? [y/N] ", "y"):
            print("Shared protection publication skipped.", file=sys.stderr)
            return
    held = provider.acquire(
        CleanupReservation(
            repository=context.scope.repository,
            deployment_id=context.intent.deployment_id,
            attempt_id=uuid4().hex,
            plan_digest=approval_digest,
            removals=(),
            retained=(),
            operation="protection",
        )
    )
    try:
        if (
            snapshot is not None
            and _capture_protection_snapshot(store, context, readback, diagnostics) != snapshot
        ):
            raise CleanupError("protection draft or observed bindings changed after approval")
        written = provider.write_protection(
            held, record.model_dump(mode="json"), expected_generation=expected_generation
        )
    finally:
        provider.release(held)
    outcome = "Invalidated" if invalidate else "Published"
    print(f"{outcome} shared staging protection generation {written.generation}.")


def _propose_protection_refresh(
    context: ReviewContext,
    store: OperatorRecordStore,
    readback: StagingReadback,
    diagnostics: OperatorDiagnostics,
    previous: VersionedProtection | None,
) -> VersionedProtection | None:
    """Read and validate a replacement document against the predecessor without publishing it.

    The result uses the predecessor's generation so approval can bind both the existing object
    and the proposed new content. Return None if the predecessor already covers the publication.
    Refuse missing coverage or unrelated drift using the same rules as a protection-only refresh.
    """

    baseline = _shared_snapshot(previous, context.scope)
    snapshot = _capture_publication_refresh(store, context, readback, diagnostics, baseline)
    if snapshot == baseline:
        return None
    assert previous is not None
    record = SharedProtectionRecord(repository=context.scope.repository, snapshot=snapshot)
    return VersionedProtection(previous.generation, record.model_dump(mode="json"))


def _refresh_protection_after_publication(
    context: ReviewContext,
    store: OperatorRecordStore,
    readback: StagingReadback,
    provider: StagingCleanupProvider,
    diagnostics: OperatorDiagnostics,
) -> None:
    """Advance existing verified staging protection for one published image set.

    A refused delta leaves the prior generation intact and allows deployment to proceed with the
    normal cleanup coverage checks. For a verified delta, acquire a protection-only reservation,
    recheck live evidence and generation under it, and use a conditional write. Coordination
    failures stop the operation. This path has no authority to change registry policy or images.
    """

    previous = provider.read_protection()
    try:
        proposal = _propose_protection_refresh(context, store, readback, diagnostics, previous)
    except RetentionReadbackError as error:
        print(f"Shared protection refresh skipped: {error}.", file=sys.stderr)
        return
    if proposal is None:
        print("Shared staging protection already covers this publication.", file=sys.stderr)
        return

    held = provider.acquire(
        CleanupReservation(
            repository=context.scope.repository,
            deployment_id=context.intent.deployment_id,
            attempt_id=uuid4().hex,
            plan_digest=document_digest(
                {"expected_generation": proposal.generation, "record": proposal.document}
            ),
            removals=(),
            retained=(),
            operation="protection",
        )
    )
    try:
        if provider.read_protection() != previous:
            raise CleanupError("shared protection generation changed before the refresh")
        if _propose_protection_refresh(context, store, readback, diagnostics, previous) != proposal:
            raise CleanupError("publication or protected references changed before the refresh")
        updated = provider.write_protection(
            held, proposal.document, expected_generation=proposal.generation
        )
    finally:
        provider.release(held)
    print(f"Refreshed shared staging protection generation {updated.generation} after publication.")


def _recover(
    context: ReviewContext,
    store: OperatorRecordStore,
    readback: StagingReadback,
    provider: StagingCleanupProvider,
) -> None:
    """Recover a stopped cleanup or protection update under its exact reservation."""

    held = provider.current()
    if held is None:
        raise CleanupError("no matching staging cleanup reservation is available for recovery")
    if held.record.deployment_id != context.intent.deployment_id:
        raise CleanupError(
            f"the staging reservation belongs to {held.record.deployment_id}; "
            "specify that DEPLOYMENT_ID for recovery"
        )
    print(
        f"Recover staging {held.record.operation} plan {held.record.plan_digest}", file=sys.stderr
    )
    print(
        "Confirm the interrupted operator has stopped, provider operations have settled, "
        "and the shared maintenance window remains in force.",
        file=sys.stderr,
    )
    if not _confirm(
        "Type the plan digest to recover the reservation (Enter skips): ", held.record.plan_digest
    ):
        print("Cleanup recovery skipped.", file=sys.stderr)
        return
    if held.record.operation == "protection":
        if not readback.repository().immutable_tags:
            raise CleanupError("immutable tags could not be verified after the protection update")
        provider.release(held)
        print("Released the interrupted protection reservation with immutable tags enabled.")
        return
    if not readback.repository().immutable_tags:
        provider.set_immutable(held, True)
    images = {
        (image.package, image.digest): image.tags
        for rows in readback.inventory().values()
        for image in rows
    }
    if not readback.repository().immutable_tags or any(
        images.get((item.package, item.digest)) != item.tags for item in held.record.retained
    ):
        raise CleanupError("recovery could not verify immutable tags and retained versions")
    store.write_image_cleanup_result(
        context.directory,
        uuid4().hex,
        {
            "contract_version": 1,
            "deployment_id": context.intent.deployment_id,
            "source_revision": context.intent.application_source_revision,
            "repository": context.scope.repository,
            "plan_digest": held.record.plan_digest,
            "reservation_attempt_id": held.record.attempt_id,
            "immutable_tags_verified": True,
            "outcome": "recovered",
            "recorded_at": datetime.now(UTC).isoformat(),
        },
    )
    provider.release(held)
    print("Restored immutable tags and verified retained versions.", file=sys.stderr)


def main(arguments: Sequence[str] | None = None) -> int:
    """Run staging cleanup, protection coordination, or recovery for a selected deployment.

    Omission selects the latest local staging publication. Recovery requires a matching
    reservation and cleanup requires approval of one exact plan before acquiring the lock.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "operation", choices=("cleanup", "recover", "guard", "protect", "invalidate", "refresh")
    )
    parser.add_argument("--deployment-id", help="override the latest local staging publication")
    parser.add_argument("--max-removals", help="limit oldest eligible digests per package")
    selected = parser.parse_args(arguments)
    diagnostics = OperatorDiagnostics("image-retention-cleanup")
    try:
        diagnostics = OperatorDiagnostics(
            "image-retention-cleanup", debug=debug_enabled(False, os.environ)
        )
        max_removals = (
            load_retention_max_removals(selected.max_removals, os.environ, diagnostics)
            if selected.operation == "cleanup"
            else DEFAULT_MAX_REMOVALS
        )
        store = OperatorRecordStore()
        directory, intent = _select_deployment(store, selected.deployment_id, diagnostics)
        if selected.deployment_id is None:
            print(f"Selected staging deployment {intent.deployment_id}", file=sys.stderr)
        scope = _transaction_scope(store, directory, intent)
        policy = _read_cleanup_policy(store, scope)
        if selected.operation in {"guard", "refresh"} and policy is None:
            return 0
        runner = SubprocessCommandRunner()
        reader = GcloudJsonReader.from_gcloud(
            runner, intent.authenticated_gcloud_account, diagnostics
        )
        readback = StagingReadback(scope, reader)
        if selected.operation == "guard":
            assert policy is not None
            provider = StagingCleanupProvider(
                scope,
                policy,
                runner,
                diagnostics,
                reader.token,
                intent.authenticated_gcloud_account,
            )
            provider.verify_bucket()
            if provider.current() is not None:
                raise CleanupError(
                    "a staging cleanup reservation is active; verify completion or recover it"
                )
            if not readback.repository().immutable_tags:
                raise CleanupError("staging repository immutability requires recovery")
            return 0
        if intent.qualification_kind == "dirty":
            print("Image cleanup skipped for dirty diagnostics.", file=sys.stderr)
            return 0
        context = _context(store, directory, intent)
        if selected.operation in {"recover", "protect", "invalidate", "refresh"}:
            if policy is None:
                raise CleanupError("staging coordination requires the approved cleanup policy")
            provider = StagingCleanupProvider.connect(
                scope, policy, intent.authenticated_gcloud_account, runner, diagnostics
            )
            if selected.operation == "recover":
                _recover(context, store, readback, provider)
            elif selected.operation == "refresh":
                _refresh_protection_after_publication(
                    context, store, readback, provider, diagnostics
                )
            else:
                _update_protection(
                    context,
                    store,
                    readback,
                    provider,
                    diagnostics,
                    invalidate=selected.operation == "invalidate",
                )
            return 0
        coordination = (
            StagingCleanupProvider(
                scope,
                policy,
                runner,
                diagnostics,
                reader.token,
                intent.authenticated_gcloud_account,
            )
            if policy is not None
            else None
        )
        review_cleanup = partial(
            preview,
            context,
            store,
            readback,
            diagnostics,
            clock=_utc_now,
            require_manual_cleanup=True,
            max_removals=max_removals,
        )
        result = review_cleanup(
            read_protection=coordination.read_protection if coordination is not None else None
        )
        proposal = None
        if (
            coordination is not None
            and result.immutable_tags is True
            and any(package.blockers for package in result.packages)
        ):
            try:
                proposal = _propose_protection_refresh(
                    context, store, readback, diagnostics, coordination.read_protection()
                )
            except RetentionReadbackError as error:
                print(f"Shared protection refresh unavailable: {error}.", file=sys.stderr)
            if proposal is not None:
                result = review_cleanup(read_protection=lambda: proposal)
        if result.immutable_tags is False:
            raise CleanupError("staging repository immutability requires recovery")
        if (
            policy is None
            or result.immutable_tags is None
            or any(p.blockers for p in result.packages)
        ):
            _display(result, context, sys.stderr, cleanup=True)
            print(
                "Image cleanup withheld pending staging policy and verified protection coverage.",
                file=sys.stderr,
            )
            return 0
        plan = plan_removal(
            context, result, document_digest(policy), refresh_protection=proposal is not None
        )
        displayed = (
            replace(plan.review, protection_review_generation=None)
            if plan.protection_refresh is not None
            else plan.review
        )
        _display(displayed, context, sys.stderr, cleanup=True)
        if not plan.removals:
            print("No image digests selected for removal.", file=sys.stderr)
            return 0
        if plan.protection_refresh is not None:
            print("This plan refreshes shared protection before removing images.", file=sys.stderr)
        if plan.needs_mutable_tags:
            print(
                "This plan temporarily disables and then restores immutable tags.", file=sys.stderr
            )
        print(f"Staging cleanup plan: {plan.digest}", file=sys.stderr)
        print(
            "Confirm the staging maintenance window is in effect. Publication, repository "
            "changes, deployment, qualification and rollback outside this lock must be paused.",
            file=sys.stderr,
        )
        if not _confirm("Approve the exact staging removal plan? [y/N] ", "y"):
            try:
                store.write_image_cleanup_result(
                    context.directory,
                    uuid4().hex,
                    {
                        "contract_version": 1,
                        "deployment_id": plan.deployment_id,
                        "source_revision": plan.source_revision,
                        "repository": plan.repository,
                        "plan_digest": plan.digest,
                        "max_removals": plan.review.max_removals,
                        "operator_decision": "declined",
                        "outcome": "skipped",
                        "recorded_at": _utc_now().isoformat(),
                    },
                )
            except (OperatorRecordError, OSError):
                print("The private cleanup skip record could not be saved.", file=sys.stderr)
            print("Image cleanup skipped.", file=sys.stderr)
            return 0
        provider = StagingCleanupProvider.connect(
            scope, policy, intent.authenticated_gcloud_account, runner, diagnostics
        )
        removed = execute_removal(
            context, store, readback, provider, diagnostics, plan, approved_plan_digest=plan.digest
        )
        print(f"Verified removal of {len(removed)} image digests. Immutable tags are enabled.")
    except (
        CleanupError,
        RetentionLimitError,
        OperatorDiagnosticsError,
        OperatorRecordError,
        RetentionReadbackError,
    ) as error:
        print(f"Finance image cleanup refused or stopped: {error}", file=sys.stderr)
        return 2
    except UnexpectedInfrastructureError as error:
        print(f"Finance image cleanup failed: {error}", file=sys.stderr)
        return 1
    except Exception as error:
        print(
            f"Finance image cleanup failed: {diagnostics.unexpected('entry-point', error)}",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
