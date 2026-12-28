"""Review staging image retention and offer renewal of stale shared protection."""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Any, Literal, TextIO, cast
from uuid import uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, ValidationError

from finance_assistant_infrastructure.application_activation import (
    APPLICATION_ACTIVATION_RELATIVE_PATH,
)
from finance_assistant_infrastructure.attachments import FinanceAttachmentReadback
from finance_assistant_infrastructure.cloud_run_readback import CloudRunReadbackError
from finance_assistant_infrastructure.deployment_profile import ApplicationActivationRecord
from finance_assistant_infrastructure.deployment_status import (
    DeploymentStatusError,
    read_configured_deployment_status,
)
from finance_assistant_infrastructure.environment import (
    DEFAULT_MAX_REMOVALS,
    RetentionLimitError,
    load_retention_max_removals,
)
from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.gcp_project import ProjectConfigurationError
from finance_assistant_infrastructure.image_publication import (
    ImagePublicationError,
    SubprocessCommandRunner,
    load_image_policy,
)
from finance_assistant_infrastructure.image_retention import (
    PACKAGE_NAMES,
    REPOSITORY,
    Disposition,
    PackagePreview,
    Protection,
    RegistryImage,
    RegistryScope,
    RetentionReadbackError,
    cap_removal_candidates,
    plan_package,
)
from finance_assistant_infrastructure.image_retention_cleanup_provider import (
    CleanupError,
    CleanupPolicy,
    CleanupReservation,
    ImageVersion,
    Package,
    StagingCleanupProvider,
    VersionedProtection,
)
from finance_assistant_infrastructure.image_retention_readback import (
    GcloudJsonReader,
    RuntimeSnapshot,
    StagingReadback,
)
from finance_assistant_infrastructure.integration_input import (
    consume_infrastructure_integration_input,
    document_digest,
)
from finance_assistant_infrastructure.operator_diagnostics import (
    OperatorDiagnostics,
    OperatorDiagnosticsError,
    confirm_approval,
    debug_enabled,
)
from finance_assistant_infrastructure.operator_records import (
    ATTACHMENT_READBACK_RELATIVE_PATH,
    IMAGE_PUBLICATION_RELATIVE_PATH,
    INTEGRATION_INPUT_RELATIVE_PATH,
    DeploymentId,
    DeploymentIntent,
    Digest,
    ImagePublicationRecord,
    OperatorRecordError,
    OperatorRecordStore,
    file_digest,
    read_private_json,
)


class PublicationBindingError(RetentionReadbackError):
    """The exact image publication required by this deployment cannot be confirmed."""


class RetentionDeploymentError(OperatorRecordError):
    """Report a bounded refusal to select a default staging deployment."""


class PublicationBinding(BaseModel):
    """One exact Finance image publication selected for protection."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    deployment_id: DeploymentId
    image_publication_digest: Digest


class ReviewedDeployment(PublicationBinding):
    """One publication protected by a reviewed deployment lifecycle role."""

    purpose: Literal["active", "rollback", "candidate", "pending"]
    registration_generation_digest: Digest | None = None


class RetentionRecordScope(BaseModel):
    """Exact staging registry scope shared by private retention inputs."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    contract_version: Literal[1]
    environment: Literal["staging"]
    project_id: str
    project_number: str
    region: str
    repository: Literal["finance-containers"]

    def matches(self, scope: RegistryScope) -> bool:
        """Check the validated scope without accessing provider or local state."""

        return (self.project_id, self.project_number, self.region) == (
            scope.project,
            scope.project_number,
            scope.region,
        )


class RetentionPins(RetentionRecordScope):
    """Owner-selected publications that remain protected independently of lifecycle review."""

    deployments: tuple[PublicationBinding, ...]


class ProtectionReview(RetentionRecordScope):
    """The operator's declaration of the complete set of staging lifecycle references."""

    reviewed_at: AwareDatetime
    complete_registry_scope_reviewed: Literal[True]
    deployments: tuple[ReviewedDeployment, ...]
    pins_digest: Digest | None = None


class ProtectionSnapshot(BaseModel):
    """Reviewed references bound to the observed registry and Cloud Run state."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    review: ProtectionReview
    registry_bindings_digest: Digest
    runtime_bindings_digest: Digest
    registry_versions: tuple[ImageVersion, ...] | None = None


class SharedProtectionRecord(BaseModel):
    """One shared protection generation, with an empty snapshot marking invalidation."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    contract_version: Literal[2] = 2
    repository: str
    snapshot: ProtectionSnapshot | None


@dataclass(frozen=True, slots=True)
class ReviewContext:
    """Verified staging scope and the exact immutable image publication being reviewed."""

    directory: Path
    intent: DeploymentIntent
    publication: ImagePublicationRecord
    scope: RegistryScope


@dataclass(frozen=True, slots=True)
class RetentionPreview:
    """Read-only preview of protection coverage and the per-package removal limit."""

    observed_at: str
    protection_review_digest: str | None
    pins_digest: str | None
    immutable_tags: bool | None
    packages: tuple[PackagePreview, ...]
    repository_marker: str | None = None
    repository_configuration_digest: str | None = None
    runtime_digest: str | None = None
    registry_bindings_digest: str | None = None
    protection_review_generation: str | None = None
    max_removals: int = DEFAULT_MAX_REMOVALS


def _select_deployment(
    store: OperatorRecordStore, deployment_id: str | None, diagnostics: OperatorDiagnostics
) -> tuple[Path, DeploymentIntent]:
    """Read an exact local intent or select the latest staging Candidate or Release publication.

    Defaults are ordered by intent approval time and then numeric attachment revision. An
    incomplete transaction without a publication is ineligible. Refuse ambiguous or invalid
    selections rather than falling back. Explicit selection can address an unpublished intent for
    the pre-publication deployment guard. This reads local records without checking Git or GCP.
    """

    if deployment_id is not None:
        directory = store.find_deployment(deployment_id)
        return directory, store.load_intent(directory)

    try:
        staging = store.root / "staging"
        intents: list[DeploymentIntent] = []
        for kind in ("candidate", "release"):
            for path in (staging / kind).glob(f"*/{IMAGE_PUBLICATION_RELATIVE_PATH.as_posix()}"):
                directory = path.parent.parent
                intent = store.load_intent(directory)
                if directory != store.deployment_directory(intent):
                    raise RetentionDeploymentError("a staging publication path is invalid")
                intents.append(intent)
        if not intents:
            raise RetentionDeploymentError("no published staging Candidate or Release was found")
        newest = max((intent.approved_at, intent.attachment_revision) for intent in intents)
        matches = [
            intent
            for intent in intents
            if (intent.approved_at, intent.attachment_revision) == newest
        ]
        if len(matches) != 1:
            raise RetentionDeploymentError(
                "the latest staging publication is ambiguous; specify DEPLOYMENT_ID"
            )
        intent = matches[0]
        directory = store.find_deployment(intent.deployment_id)
        store.load_image_publication(directory)
        return directory, intent
    except RetentionDeploymentError:
        raise
    except (OSError, OperatorRecordError, UnicodeError) as error:
        raise RetentionDeploymentError("the local staging publication record is invalid") from error
    except Exception as error:
        raise diagnostics.unexpected("select-staging-publication", error) from error


def _transaction_scope(
    store: OperatorRecordStore, directory: Path, intent: DeploymentIntent
) -> RegistryScope:
    """Resolve the staging registry from the transaction projection and image policy."""

    integration = store.load_platform_integration(directory)
    projection = consume_infrastructure_integration_input(
        read_private_json(directory / INTEGRATION_INPUT_RELATIVE_PATH, "Finance integration input"),
        expected_digest=integration.infrastructure_input_digest,
    )
    destination = load_image_policy().get("destination")
    if (
        not isinstance(destination, dict)
        or destination.get("repository_id") != REPOSITORY
        or (destination.get("backend_image"), destination.get("frontend_image")) != PACKAGE_NAMES
        or projection.environment != intent.target_environment
        or projection.application_project.project_id != intent.project_id
        or projection.application_project.project_number != intent.project_number
        or projection.integration_bundle_digest != integration.integration_bundle_digest
        or projection.platform_source_revision != integration.platform_source_revision
        or projection.platform_source_authority != integration.platform_source_authority
        or projection.qualification_status != integration.qualification_status
        or projection.generation != integration.generation
    ):
        raise PublicationBindingError(
            "publication scope disagrees with Finance deployment authority"
        )
    return RegistryScope(intent.project_id, intent.project_number, projection.network.region)


def _context(
    store: OperatorRecordStore, directory: Path, intent: DeploymentIntent
) -> ReviewContext:
    """Bind the existing publication to the staging transaction's exact registry."""

    scope = _transaction_scope(store, directory, intent)
    publication = store.load_image_publication(directory)
    if publication.region != scope.region:
        raise PublicationBindingError(
            "publication scope disagrees with Finance deployment authority"
        )
    return ReviewContext(directory, intent, publication, scope)


def _application_images(publication: ImagePublicationRecord) -> tuple[tuple[str, str], ...]:
    """Return only the two Finance application package references from a validated record."""

    return tuple(
        zip(PACKAGE_NAMES, (publication.backend_image, publication.frontend_image), strict=True)
    )


def _publication_protection(
    intent: DeploymentIntent,
    publication: ImagePublicationRecord,
    inventory: dict[str, tuple[RegistryImage, ...]],
    reason: str,
) -> set[Protection]:
    """Require the exact image and revision tag, allowing a verified single-child wrapper."""

    protection: set[Protection] = set()
    for package, reference in _application_images(publication):
        digest = reference.rsplit("@", 1)[1]
        images = inventory[package]
        tagged = [row for row in images if intent.application_source_revision in row.tags]
        if (
            not any(row.digest == digest for row in images)
            or len(tagged) != 1
            or (tagged[0].digest != digest and tagged[0].children != (digest,))
        ):
            raise PublicationBindingError(
                "published image or revision tag disagrees with the registry"
            )
        protection.add(Protection(package, digest, reason))
        if tagged[0].digest != digest:
            protection.add(Protection(package, tagged[0].digest, f"{reason} revision tag"))
    return protection


def _verify_registration(
    directory: Path,
    intent: DeploymentIntent,
    binding: ReviewedDeployment,
    publication: ImagePublicationRecord,
    provider: StagingReadback,
) -> None:
    """Rebind a selected active or rollback generation and corroborate its exact image targets."""

    activation = ApplicationActivationRecord.model_validate(
        read_private_json(directory / APPLICATION_ACTIVATION_RELATIVE_PATH, "activation record")
    )
    readback_path = directory / ATTACHMENT_READBACK_RELATIVE_PATH
    readback = FinanceAttachmentReadback.model_validate(
        read_private_json(readback_path, "attachment readback")
    )
    if (
        activation.intent_digest != document_digest(intent)
        or activation.deployment_id != binding.deployment_id
        or activation.registration_generation_digest != binding.registration_generation_digest
        or activation.attachment_readback_digest
        != file_digest(readback_path, "attachment readback")
        or readback.platform_environment != "staging"
        or readback.attachment_revision != intent.attachment_revision
        or readback.application_source_revision != intent.application_source_revision
        or tuple(target.image for target in readback.targets)
        != (publication.backend_image, publication.frontend_image)
    ):
        raise RetentionReadbackError(
            "reviewed Registration Generation disagrees with Finance records"
        )
    for target in readback.targets:
        provider.verify_retained_revision(
            target.resource_reference, target.latest_ready_revision, target.image
        )


def _registry_input(
    store: OperatorRecordStore,
    scope: RegistryScope,
    filename: Literal["pins.v1.json", "protection.v1.json", "cleanup.v1.json"],
) -> dict[str, Any] | None:
    """Read an optional bounded owner-private document within the exact registry scope."""

    directory = store.root / "staging" / "image-retention" / scope.project / scope.region
    path = directory / filename
    try:
        metadata = path.lstat()
    except FileNotFoundError:
        return None
    if (
        not stat.S_ISREG(metadata.st_mode)
        or metadata.st_uid != os.geteuid()
        or metadata.st_size > 1024 * 1024
        or not directory.resolve().is_relative_to(store.root.resolve())
    ):
        raise RetentionReadbackError("retention input is not a bounded private record")
    return read_private_json(path, "registry retention input")


def _bound_publication(
    store: OperatorRecordStore, scope: RegistryScope, binding: PublicationBinding
) -> tuple[Path, DeploymentIntent, ImagePublicationRecord]:
    """Read the exact Finance publication and validate its scope and record digest."""

    directory = store.find_deployment(binding.deployment_id)
    intent = store.load_intent(directory)
    publication = store.load_image_publication(directory)
    if RegistryScope(
        intent.project_id, intent.project_number, publication.region
    ) != scope or binding.image_publication_digest != document_digest(publication):
        raise RetentionReadbackError("retained deployment disagrees with its publication")
    return directory, intent, publication


def _read_cleanup_policy(store: OperatorRecordStore, scope: RegistryScope) -> CleanupPolicy | None:
    """Read the optional private coordination configuration and verify exact staging scope."""

    document = _registry_input(store, scope, "cleanup.v1.json")
    if document is None:
        return None
    try:
        policy = CleanupPolicy.model_validate(document)
    except ValueError as error:
        raise CleanupError("staging cleanup policy is invalid") from error
    if not policy.matches(scope):
        raise CleanupError("cleanup policy disagrees with the staging registry")
    return policy


def _registry_bindings_digest(inventory: dict[str, tuple[RegistryImage, ...]]) -> str:
    """Fingerprint exact in-scope digests, tags, and manifest relationships independent of order."""

    return document_digest(
        {
            package: [
                {
                    "digest": image.digest,
                    "tags": sorted(image.tags),
                    "children": sorted(image.children),
                    "subject": image.subject,
                    "deployable": image.deployable,
                    "uploaded_at": image.uploaded_at.astimezone(UTC).isoformat(),
                }
                for image in sorted(images, key=lambda image: image.digest)
            ]
            for package, images in inventory.items()
        }
    )


def _registry_versions(inventory: dict[str, tuple[RegistryImage, ...]]) -> tuple[ImageVersion, ...]:
    """Keep only exact digest and tag membership so a later publication can prove its delta."""

    return tuple(
        ImageVersion(
            package=cast(Package, package), digest=image.digest, tags=tuple(sorted(image.tags))
        )
        for package in PACKAGE_NAMES
        for image in sorted(inventory[package], key=lambda image: image.digest)
    )


def _runtime_bindings_digest(runtime: RuntimeSnapshot) -> str:
    """Bind shared protection to live image references, excluding unrelated metadata updates."""

    return document_digest({"bindings": [asdict(binding) for binding in runtime.bindings]})


def read_retention_pins(
    store: OperatorRecordStore,
    scope: RegistryScope,
    inventory: dict[str, tuple[RegistryImage, ...]],
    diagnostics: OperatorDiagnostics,
) -> tuple[str | None, set[Protection]]:
    """Verify optional owner pins against exact publications and live tag bindings.

    This read-only input protects named digests even for diagnostic publications. It supplies no
    lifecycle coverage or qualification evidence. Invalid pins block removal proposals.
    """

    try:
        document = _registry_input(store, scope, "pins.v1.json")
        if document is None:
            return None, set()
        pins = RetentionPins.model_validate(document)
        if not pins.matches(scope) or len({b.deployment_id for b in pins.deployments}) != len(
            pins.deployments
        ):
            raise RetentionReadbackError("operator pins select an unexpected scope or duplicate")
        protection: set[Protection] = set()
        for binding in pins.deployments:
            _, intent, publication = _bound_publication(store, scope, binding)
            try:
                protection.update(
                    _publication_protection(intent, publication, inventory, "operator pin")
                )
            except PublicationBindingError as error:
                raise RetentionReadbackError(
                    "operator pin disagrees with registry readback"
                ) from error
        return document_digest(pins), protection
    except (OSError, ValidationError, OperatorRecordError) as error:
        raise RetentionReadbackError("operator pins could not be verified") from error
    except (RetentionReadbackError, UnexpectedInfrastructureError):
        raise
    except Exception as error:
        raise diagnostics.unexpected("read-retention-pins", error) from error


def _verify_protection_references(
    store: OperatorRecordStore,
    context: ReviewContext,
    provider: StagingReadback,
    inventory: dict[str, tuple[RegistryImage, ...]],
    review: ProtectionReview,
    diagnostics: OperatorDiagnostics,
    pins_digest: str | None,
) -> tuple[set[Protection], bool]:
    """Bind every reviewed reference to the exact publication, registration, and registry image.

    Verify the scope, pin revision, lifecycle roles, and named references without reading private
    App Platform state. Missing or changed Finance evidence becomes a bounded refusal.
    """

    scope = context.scope
    try:
        if not review.matches(scope):
            raise RetentionReadbackError("registry protection review belongs to another scope")
        if review.pins_digest != pins_digest:
            raise RetentionReadbackError("registry protection review does not bind current pins")
        active = sum(binding.purpose == "active" for binding in review.deployments)
        if active > 1 or len({(b.deployment_id, b.purpose) for b in review.deployments}) != len(
            review.deployments
        ):
            raise RetentionReadbackError("reviewed lifecycle references are ambiguous")
        protections: set[Protection] = set()
        for binding in review.deployments:
            directory, intent, publication = _bound_publication(store, scope, binding)
            if intent.qualification_kind == "dirty" or (
                binding.purpose == "candidate" and intent.qualification_kind != "candidate"
            ):
                raise RetentionReadbackError(
                    "reviewed lifecycle role disagrees with its deployment"
                )
            if binding.purpose in {"active", "rollback"}:
                _verify_registration(directory, intent, binding, publication, provider)
            try:
                protections.update(
                    _publication_protection(
                        intent, publication, inventory, f"reviewed {binding.purpose}"
                    )
                )
            except PublicationBindingError as error:
                raise RetentionReadbackError(
                    "reviewed publication disagrees with registry"
                ) from error
        return protections, active == 1
    except (OSError, ValidationError, OperatorRecordError) as error:
        raise RetentionReadbackError(
            "registry-wide protection review is missing or unverified"
        ) from error
    except (RetentionReadbackError, UnexpectedInfrastructureError):
        raise
    except Exception as error:
        raise diagnostics.unexpected("verify-protection-references", error) from error


def _shared_snapshot(
    version: VersionedProtection | None, scope: RegistryScope
) -> ProtectionSnapshot:
    """Decode the live shared record and refuse missing, invalidated, or out-of-scope coverage."""

    if version is None:
        raise RetentionReadbackError("shared registry protection review is missing")
    try:
        record = SharedProtectionRecord.model_validate(version.document)
    except ValidationError as error:
        raise RetentionReadbackError("shared registry protection record is invalid") from error
    if record.repository != scope.repository or (
        record.snapshot is not None and not record.snapshot.review.matches(scope)
    ):
        raise RetentionReadbackError("shared registry protection belongs to another scope")
    if record.snapshot is None:
        raise RetentionReadbackError("shared registry protection was invalidated")
    return record.snapshot


def _read_protection_review(
    store: OperatorRecordStore,
    context: ReviewContext,
    provider: StagingReadback,
    inventory: dict[str, tuple[RegistryImage, ...]],
    diagnostics: OperatorDiagnostics,
    *,
    read_protection: Callable[[], VersionedProtection | None] | None,
    registry_digest: str | None,
    runtime_bindings_digest: str,
    pins_digest: str | None,
) -> tuple[VersionedProtection, set[Protection], bool]:
    """Read and validate one shared generation against the verified registry and lifecycle facts."""

    version = read_protection() if read_protection is not None else None
    snapshot = _shared_snapshot(version, context.scope)
    assert version is not None
    if snapshot.registry_bindings_digest != registry_digest:
        raise RetentionReadbackError(
            "registry digest or tag bindings changed since protection review"
        )
    if snapshot.runtime_bindings_digest != runtime_bindings_digest:
        raise RetentionReadbackError("live runtime references changed since protection review")
    protections, active = _verify_protection_references(
        store, context, provider, inventory, snapshot.review, diagnostics, pins_digest
    )
    return version, protections, active


def _capture_protection_snapshot(
    store: OperatorRecordStore,
    context: ReviewContext,
    provider: StagingReadback,
    diagnostics: OperatorDiagnostics,
) -> ProtectionSnapshot:
    """Bind the local protection draft to observed state for an explicit shared publication."""

    try:
        document = _registry_input(store, context.scope, "protection.v1.json")
        if document is None:
            raise RetentionReadbackError("an operator protection draft is required")
        review = ProtectionReview.model_validate(document)
    except (OSError, ValidationError, OperatorRecordError) as error:
        raise RetentionReadbackError(
            "the operator protection draft could not be verified"
        ) from error
    if not provider.repository(require_manual_cleanup=True).immutable_tags:
        raise RetentionReadbackError(
            "staging immutability requires recovery before protection review"
        )
    inventory = provider.inventory()
    _publication_protection(context.intent, context.publication, inventory, "selected publication")
    pins_digest, _ = read_retention_pins(store, context.scope, inventory, diagnostics)
    runtime = provider.runtime()
    _, active = _verify_protection_references(
        store, context, provider, inventory, review, diagnostics, pins_digest
    )
    if not active and any(
        item.reason == "observed Cloud Run revision" for item in runtime.bindings
    ):
        raise RetentionReadbackError("an active Registration Generation has not been accounted for")
    return ProtectionSnapshot(
        review=review,
        registry_bindings_digest=_registry_bindings_digest(inventory),
        runtime_bindings_digest=_runtime_bindings_digest(runtime),
        registry_versions=_registry_versions(inventory),
    )


def update_shared_protection(
    context: ReviewContext,
    store: OperatorRecordStore,
    readback: StagingReadback,
    diagnostics: OperatorDiagnostics,
    *,
    read_protection: Callable[[], VersionedProtection | None],
    connect_for_write: Callable[[], StagingCleanupProvider],
    confirm: Callable[[str, str], bool],
    invalidate: bool = False,
    prefer_publication_delta: bool = False,
) -> str | None:
    """Publish, renew, or invalidate shared protection under the staging lock.

    Bind the local draft or, when requested and verifiable, carry forward the existing baseline
    across one exact image publication. Prompt for that specific snapshot before opening a write
    session. Recheck it using the same evidence under the lock and condition the write on the
    approved predecessor generation. Expected readback or coordination refusals propagate.
    Return the verified generation, or None on decline. Invalidation replaces the snapshot with
    an empty generation. Both operations are limited to the shared protection record and lock.
    """

    previous = read_protection()
    expected_generation = previous.generation if previous is not None else "0"
    capture = partial(_capture_protection_snapshot, store, context, readback, diagnostics)
    snapshot = None
    if not invalidate:
        if prefer_publication_delta:
            try:
                baseline = _shared_snapshot(previous, context.scope)
                carry_forward = partial(
                    _capture_publication_refresh, store, context, readback, diagnostics, baseline
                )
                snapshot = carry_forward()
            except RetentionReadbackError:
                snapshot = capture()
            else:
                capture = carry_forward
        else:
            snapshot = capture()
    record = SharedProtectionRecord(repository=context.scope.repository, snapshot=snapshot)
    document = record.model_dump(mode="json")
    approval_digest = document_digest(
        {"expected_generation": expected_generation, "record": document}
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
        has_baseline = previous is not None and previous.document.get("snapshot") is not None
        action = "Renew" if has_baseline else "Publish"
        if not confirm(f"{action} the shared staging protection review? [y/N] ", "y"):
            print("Shared protection update skipped.", file=sys.stderr)
            return None

    provider = connect_for_write()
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
        if provider.read_protection() != previous:
            raise CleanupError("shared protection generation changed after approval")
        if snapshot is not None and capture() != snapshot:
            raise CleanupError("protection draft or observed bindings changed after approval")
        written = provider.write_protection(held, document, expected_generation=expected_generation)
    finally:
        provider.release(held)
    return written.generation


def _published_manifest_digests(images: dict[str, RegistryImage], root: str) -> set[str]:
    """Find the publication digest and its children linked by manifest digest."""

    pending = {root}
    published: set[str] = set()
    while pending:
        digest = pending.pop()
        image = images.get(digest)
        if image is None:
            raise RetentionReadbackError("published manifest relationships are incomplete")
        published.add(digest)
        pending.update(set(image.children) - published)
    return published


def _verify_publication_delta(
    context: ReviewContext,
    inventory: dict[str, tuple[RegistryImage, ...]],
    snapshot: ProtectionSnapshot,
    registry_digest: str,
) -> None:
    """Prove that only the selected publication's manifests and revision tags were added.

    Reconstruct the approved inventory using its digest and tag membership. The old fingerprint
    must still match, including the metadata of all existing manifests. The only mutable input to
    that reconstruction is the exact source revision tag, which may be added on the verified
    publication digest. A legacy record without membership can only cover an unchanged registry.
    """

    if registry_digest == snapshot.registry_bindings_digest:
        if (
            snapshot.registry_versions is not None
            and snapshot.registry_versions != _registry_versions(inventory)
        ):
            raise RetentionReadbackError("shared protection registry membership disagrees")
        return
    if snapshot.registry_versions is None:
        raise RetentionReadbackError("shared protection needs a reviewed registry baseline")

    source_tag = context.intent.application_source_revision
    previous: dict[str, tuple[RegistryImage, ...]] = {}
    for package, reference in _application_images(context.publication):
        root = reference.rsplit("@", 1)[1]
        current = {row.digest: row for row in inventory[package]}
        published = _published_manifest_digests(current, root)
        baseline: list[RegistryImage] = []
        for version in snapshot.registry_versions:
            if version.package != package:
                continue
            row = current.pop(version.digest, None)
            if row is None:
                raise RetentionReadbackError("a reviewed registry digest was removed")
            expected_tags = set(version.tags)
            if row.digest == root and source_tag in row.tags:
                expected_tags.add(source_tag)
            if set(row.tags) != expected_tags:
                raise RetentionReadbackError(
                    "registry tags changed outside the verified publication"
                )
            baseline.append(replace(row, tags=version.tags))
        if any(
            row.digest not in published or row.tags != ((source_tag,) if row.digest == root else ())
            for row in current.values()
        ):
            raise RetentionReadbackError(
                "registry manifests changed outside the verified publication"
            )
        previous[package] = tuple(baseline)

    if _registry_bindings_digest(previous) != snapshot.registry_bindings_digest:
        raise RetentionReadbackError("reviewed registry manifest metadata changed")


def _capture_publication_refresh(
    store: OperatorRecordStore,
    context: ReviewContext,
    provider: StagingReadback,
    diagnostics: OperatorDiagnostics,
    previous: ProtectionSnapshot,
) -> ProtectionSnapshot:
    """Build a new protection snapshot from one verified publication and unchanged lifecycle facts.

    Read the exact staging registry and runtime without writing. Recheck the existing lifecycle
    declarations and pins, carry them forward, and add the selected publication as pending. Refuse
    any other change, incomplete evidence, or an unsafe repository policy. Keep the review's
    original approval time and roles. A caller must recheck and publish under the shared lock.
    """

    if not provider.repository(require_manual_cleanup=True).immutable_tags:
        raise RetentionReadbackError(
            "staging immutability requires recovery before protection refresh"
        )
    inventory = provider.inventory()
    _publication_protection(context.intent, context.publication, inventory, "selected publication")
    registry_digest = _registry_bindings_digest(inventory)
    _verify_publication_delta(context, inventory, previous, registry_digest)
    runtime = provider.runtime()
    runtime_digest = _runtime_bindings_digest(runtime)
    if runtime_digest != previous.runtime_bindings_digest:
        raise RetentionReadbackError("live runtime references changed since protection review")
    pins_digest, _ = read_retention_pins(store, context.scope, inventory, diagnostics)
    review = previous.review
    if not any(
        binding.deployment_id == context.intent.deployment_id for binding in review.deployments
    ):
        binding = ReviewedDeployment(
            deployment_id=context.intent.deployment_id,
            image_publication_digest=document_digest(context.publication),
            purpose="pending",
        )
        review = review.model_copy(update={"deployments": (*review.deployments, binding)})
    _, active = _verify_protection_references(
        store, context, provider, inventory, review, diagnostics, pins_digest
    )
    if not active and any(
        item.reason == "observed Cloud Run revision" for item in runtime.bindings
    ):
        raise RetentionReadbackError("an active Registration Generation has not been accounted for")
    return ProtectionSnapshot(
        review=review,
        registry_bindings_digest=registry_digest,
        runtime_bindings_digest=runtime_digest,
        registry_versions=_registry_versions(inventory),
    )


def preview(
    context: ReviewContext,
    store: OperatorRecordStore,
    provider: StagingReadback,
    diagnostics: OperatorDiagnostics,
    *,
    clock: Callable[[], datetime],
    read_protection: Callable[[], VersionedProtection | None] | None = None,
    require_manual_cleanup: bool = False,
    max_removals: int = DEFAULT_MAX_REMOVALS,
) -> RetentionPreview:
    """Inventory the verified registry and withhold proposals on missing coverage or drift.

    The preview rechecks the lifecycle, registry, and runtime facts used to calculate its
    rows, including the current shared protection generation. It raises ``PublicationBindingError``
    if provider readback disproves the publication. Inability to prove coverage blocks proposals.
    Apply the removal limit to each package after classifying protection. No credential, provider
    payload, or deletion capability is returned.
    """

    inventory: dict[str, tuple[RegistryImage, ...]] = {}
    known: set[Protection] = set()
    blockers: list[str] = []
    immutable: bool | None = None
    repository = None
    runtime_digest: str | None = None
    registry_digest: str | None = None
    review_digest: str | None = None
    review_generation: str | None = None
    pins_digest: str | None = None
    try:
        repository = provider.repository(require_manual_cleanup=require_manual_cleanup)
        immutable = repository.immutable_tags
        inventory = provider.inventory()
        registry_digest = _registry_bindings_digest(inventory)
        known.update(
            _publication_protection(
                context.intent, context.publication, inventory, "selected publication"
            )
        )
        pins = read_retention_pins(store, context.scope, inventory, diagnostics)
        pins_digest, pinned = pins
        known.update(pinned)
        runtime = provider.runtime()
        runtime_digest = document_digest(asdict(runtime))
        runtime_bindings_digest = _runtime_bindings_digest(runtime)
        known.update(runtime.bindings)
        coverage = _read_protection_review(
            store,
            context,
            provider,
            inventory,
            diagnostics,
            read_protection=read_protection,
            registry_digest=registry_digest,
            runtime_bindings_digest=runtime_bindings_digest,
            pins_digest=pins_digest,
        )
        version, bindings, has_active = coverage
        review_generation = version.generation
        review_digest = document_digest(version.document)
        known.update(bindings)
        if not has_active and any(
            item.reason == "observed Cloud Run revision" for item in runtime.bindings
        ):
            raise RetentionReadbackError(
                "an active Registration Generation has not been accounted for"
            )
        final_inventory = provider.inventory()
        _publication_protection(
            context.intent, context.publication, final_inventory, "selected publication"
        )
        if (
            inventory != final_inventory
            or provider.repository(require_manual_cleanup=require_manual_cleanup) != repository
            or provider.runtime() != runtime
            or read_retention_pins(store, context.scope, final_inventory, diagnostics) != pins
            or _read_protection_review(
                store,
                context,
                provider,
                final_inventory,
                diagnostics,
                read_protection=read_protection,
                registry_digest=registry_digest,
                runtime_bindings_digest=runtime_bindings_digest,
                pins_digest=pins_digest,
            )
            != coverage
        ):
            raise RetentionReadbackError("registry or lifecycle readback changed during review")
    except PublicationBindingError:
        raise
    except (RetentionReadbackError, CleanupError) as error:
        blockers.append(str(error))

    packages = tuple(
        plan_package(
            package,
            inventory.get(package, ()),
            (item for item in known if item.package == package),
            immutable_tags=immutable is not False,
            blockers=tuple(blockers),
        )
        for package in PACKAGE_NAMES
        if package in inventory
    ) or tuple(
        PackagePreview(package, None, None, (), tuple(blockers)) for package in PACKAGE_NAMES
    )
    return RetentionPreview(
        observed_at=clock().isoformat(),
        protection_review_digest=review_digest,
        pins_digest=pins_digest,
        immutable_tags=immutable,
        repository_marker=repository.updated if repository is not None else None,
        repository_configuration_digest=(
            repository.configuration_digest if repository is not None else None
        ),
        runtime_digest=runtime_digest,
        registry_bindings_digest=registry_digest,
        protection_review_generation=review_generation,
        packages=cap_removal_candidates(packages, max_removals),
        max_removals=max_removals,
    )


def _utc_now() -> datetime:
    """Return the operator's current aware UTC readback time."""

    return datetime.now(UTC)


def _display_image_table(
    package: str, images: Sequence[RegistryImage], output: TextIO, *, bordered: bool
) -> None:
    """Print aligned image metadata newest first, with optional column separators."""

    rows = [
        (image.tags or ("untagged",), f"{package}@{image.digest}", image.uploaded_at.isoformat())
        for image in sorted(images, key=lambda image: image.uploaded_at, reverse=True)
    ]
    tag_width = max(len("Tags"), max(len(tag) for tags, _, _ in rows for tag in tags))
    image_width = max(len(label) for _, label, _ in rows)
    separator = " | " if bordered else "  "
    print(
        f"    {'Tags':<{tag_width}}{separator}{'Image':<{image_width}}{separator}Uploaded",
        file=output,
    )
    if bordered:
        uploaded_width = max(len(uploaded) for _, _, uploaded in rows)
        print(f"    {'-' * tag_width}-+-{'-' * image_width}-+-{'-' * uploaded_width}", file=output)
    for tags, label, uploaded in rows:
        first_tag, *other_tags = tags
        print(
            f"    {first_tag:<{tag_width}}{separator}{label:<{image_width}}{separator}{uploaded}",
            file=output,
        )
        for tag in other_tags:
            line = f"    {tag:<{tag_width}}{separator}{'':<{image_width}}{separator}"
            print(line.rstrip(), file=output)


def _display_image_groups(
    package: PackagePreview, output: TextIO, *, bordered: bool, reference_digest: str | None
) -> None:
    """Show review reference and protections first or group the cleanup table by disposition."""

    images: dict[Disposition, list[RegistryImage]] = defaultdict(list)
    reference_images: list[RegistryImage] = []
    for row in package.rows:
        if row.image.digest == reference_digest:
            reference_images.append(row.image)
        else:
            images[row.disposition].append(row.image)

    if reference_digest is not None:
        print("\n  Reference image", file=output)
        if reference_images:
            _display_image_table(package.package, reference_images, output, bordered=bordered)
        else:
            print(f"    {package.package}@{reference_digest}", file=output)
            print("      Registry details unavailable", file=output)

    headings: dict[Disposition, str] = {
        "proposed": "Proposed removals",
        "immutable-tags": "Eligible for removal (Blocked by immutable tags)",
        "deferred": "Deferred by removal limit",
        "withheld": "Withheld",
        "protected": "Protected",
        "recent": "Recent",
        "dependency": "Dependencies",
    }
    order: tuple[Disposition, ...] = (
        tuple(headings)
        if reference_digest is None
        else (
            "protected",
            "dependency",
            "recent",
            "proposed",
            "immutable-tags",
            "deferred",
            "withheld",
        )
    )
    for disposition in order:
        rows = images.get(disposition)
        if not rows:
            continue
        print(f"\n  {headings[disposition]} ({len(rows)})", file=output)
        _display_image_table(package.package, rows, output, bordered=bordered)


def _display(
    result: RetentionPreview,
    context: ReviewContext,
    output: TextIO,
    *,
    cleanup: bool = False,
) -> None:
    """Write the verified scope, blockers, and image rows in the requested terminal layout."""

    print(f"Finance staging image retention preview for {context.scope.root}", file=output)
    references = (
        {}
        if cleanup
        else {
            package: reference.rsplit("@", 1)[1]
            for package, reference in _application_images(context.publication)
        }
    )
    tag_policy = {True: "enabled", False: "disabled", None: "unverified"}[result.immutable_tags]
    print(f"Immutable tags: {tag_policy}", file=output)
    if result.protection_review_generation is not None:
        print(f"Shared protection generation: {result.protection_review_generation}", file=output)
    print(f"Removal limit: {result.max_removals} per package (oldest eligible first)", file=output)
    for package_result in result.packages:
        print(file=output)
        package = package_result.package
        versions = package_result.versions if package_result.versions is not None else "unverified"
        counts = Counter(row.disposition for row in package_result.rows)
        print(
            f"{package}: {versions} deployable versions, {counts['proposed']} proposed removals, "
            f"{counts['immutable-tags']} blocked by immutable tags, {counts['withheld']} withheld",
            file=output,
        )
        if counts["deferred"]:
            print(
                f"  {counts['deferred']} eligible digests deferred by the removal limit",
                file=output,
            )
        if package_result.overflow:
            print(f"  {package_result.overflow} protected versions above the target", file=output)
        for reason in package_result.blockers:
            print(f"  Proposals withheld: {reason}", file=output)
        _display_image_groups(
            package_result, output, bordered=cleanup, reference_digest=references.get(package)
        )


def _acknowledge() -> bool:
    """Collect optional interactive acknowledgement of the private preview, defaulting to skip."""

    if not sys.stdin.isatty():
        return False
    print("\nSave the image retention report? [y/N] ", end="", file=sys.stderr, flush=True)
    try:
        return input().strip().lower() in {"y", "yes"}
    except EOFError:
        return False
    finally:
        print(file=sys.stderr, flush=True)


def _json_default(value: object) -> str:
    """Serialize only the date instances in a normalized preview."""

    if not isinstance(value, datetime):
        raise TypeError("unexpected image retention evidence value")
    return value.isoformat()


def review_current_protection(
    context: ReviewContext,
    store: OperatorRecordStore,
    readback: StagingReadback,
    diagnostics: OperatorDiagnostics,
    *,
    coordination: StagingCleanupProvider | None,
    confirm: Callable[[str, str], bool],
    max_removals: int,
    require_manual_cleanup: bool = False,
) -> tuple[RetentionPreview, int]:
    """Return a live report and exit status after resolving any protection approval.

    Read the stored generation for the selected staging publication. For interactive runs with
    verified immutability and missing coverage, offer a separate protection update. Only an
    explicit approval opens a write session. Re-read the stored generation and inventory before
    returning the report, including after decline or refusal. Return status 1 after a recorded
    unexpected update error so the caller can display the report and stop further mutations.
    Approval here only authorizes the shared record and never a repository change or removal.
    """

    review = partial(
        preview,
        context,
        store,
        readback,
        diagnostics,
        clock=_utc_now,
        read_protection=coordination.read_protection if coordination is not None else None,
        require_manual_cleanup=require_manual_cleanup,
        max_removals=max_removals,
    )
    result = review()
    if (
        coordination is None
        or result.immutable_tags is not True
        or result.protection_review_generation is not None
        or not sys.stdin.isatty()
    ):
        return result, 0

    exit_code = 0
    try:
        generation = update_shared_protection(
            context,
            store,
            readback,
            diagnostics,
            read_protection=coordination.read_protection,
            connect_for_write=coordination.connect_for_write,
            confirm=confirm,
            prefer_publication_delta=True,
        )
        if generation is not None:
            diagnostics.phase(
                "refresh-protection", f"Verified shared staging protection generation {generation}."
            )
    except (CleanupError, RetentionReadbackError) as error:
        print(f"Shared protection update unavailable: {error}", file=sys.stderr)
    except UnexpectedInfrastructureError as error:
        print(f"Shared protection update failed: {error}", file=sys.stderr)
        exit_code = 1
    return review(), exit_code


def main(arguments: Sequence[str] | None = None) -> int:
    """Report live staging retention, offering an approved protection update when needed.

    Select the deployment serving staging Cloud Run traffic when no ID is supplied. Present the
    reference deployment and grouped preview on stdout. An interactive operator can approve a
    verified protection update if coverage is unavailable and independently choose to save the
    report. Declines and expected update refusals still produce the live report. Return zero after
    review, two for an unavailable reference or invalid publication, and one for an unexpected
    recorded failure.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deployment-id", help="override the currently serving staging deployment")
    parser.add_argument("--max-removals", help="limit oldest eligible digests per package")
    options = parser.parse_args(arguments)
    try:
        diagnostics = OperatorDiagnostics("image-retention", debug=debug_enabled(False, os.environ))
    except OperatorDiagnosticsError as error:
        print(str(error), file=sys.stderr)
        return 2

    try:
        max_removals = load_retention_max_removals(options.max_removals, os.environ, diagnostics)
        store = OperatorRecordStore()
        deployment_id = options.deployment_id
        if deployment_id is None:
            deployment_id = read_configured_deployment_status(store, diagnostics).deployment_id
        directory, intent = _select_deployment(store, deployment_id, diagnostics)
        if intent.qualification_kind == "dirty":
            print("Image retention preview skipped for dirty diagnostics.", file=sys.stderr)
            return 0
        context = _context(store, directory, intent)
        runner = SubprocessCommandRunner()
        reader = GcloudJsonReader.from_gcloud(
            runner, intent.authenticated_gcloud_account, diagnostics
        )
        try:
            policy = _read_cleanup_policy(store, context.scope)
        except (CleanupError, RetentionReadbackError) as error:
            print(f"Shared protection unavailable: {error}", file=sys.stderr)
            policy = None
        coordination = (
            StagingCleanupProvider(
                context.scope,
                policy,
                runner,
                diagnostics,
                reader.token,
                intent.authenticated_gcloud_account,
            )
            if policy is not None
            else None
        )
        readback = StagingReadback(context.scope, reader)
        result, exit_code = review_current_protection(
            context,
            store,
            readback,
            diagnostics,
            coordination=coordination,
            confirm=confirm_approval,
            max_removals=max_removals,
        )
        serving_label = " (serving staging)" if options.deployment_id is None else ""
        print(f"Reference deployment: {intent.deployment_id}{serving_label}")
        _display(result, context, sys.stdout)
        sys.stdout.flush()
        if _acknowledge():
            report = {
                "contract_version": 1,
                "document_kind": "finance-image-retention-preview",
                "deployment_id": intent.deployment_id,
                "environment": intent.target_environment,
                "source_revision": intent.application_source_revision,
                "image_publication_digest": document_digest(context.publication),
                "scope": asdict(context.scope),
                "repository": REPOSITORY,
                "operator_decision": "acknowledged",
                **asdict(result),
            }
            try:
                store.write_image_retention_preview(
                    directory, uuid4().hex, json.loads(json.dumps(report, default=_json_default))
                )
            except OperatorRecordError as error:
                print(f"Image retention evidence skipped: {error}", file=sys.stderr)
        else:
            print("Private image retention evidence skipped.", file=sys.stderr)
        return exit_code
    except RetentionLimitError as error:
        print(f"Image retention refused: {error}", file=sys.stderr)
        return 2
    except (CloudRunReadbackError, DeploymentStatusError, ProjectConfigurationError) as error:
        print(
            f"Current staging deployment could not be resolved: {error}. "
            "Supply DEPLOYMENT_ID to review a published deployment.",
            file=sys.stderr,
        )
        return 2
    except (
        PublicationBindingError,
        OperatorRecordError,
        ImagePublicationError,
        ValueError,
    ) as error:
        # Contract validators may include private values. Never reflect their failure text.
        print("Image retention refused: deployment or publication is invalid.", file=sys.stderr)
        diagnostics.failure("validate-publication", error)
        return 2
    except (RetentionReadbackError, CleanupError) as error:
        print(f"Image retention proposals withheld: {error}", file=sys.stderr)
    except UnexpectedInfrastructureError as error:
        print(f"Image retention preview failed: {error}", file=sys.stderr)
        return 1
    except Exception as error:
        print(
            f"Image retention preview failed: {diagnostics.unexpected('entry-point', error)}",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
