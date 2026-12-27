"""Preview staging image retention in-cycle or from an existing Finance publication."""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal, TextIO
from uuid import uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, ValidationError

from finance_assistant_infrastructure.application_activation import (
    APPLICATION_ACTIVATION_RELATIVE_PATH,
)
from finance_assistant_infrastructure.attachments import FinanceAttachmentReadback
from finance_assistant_infrastructure.deployment_profile import ApplicationActivationRecord
from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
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
    plan_package,
)
from finance_assistant_infrastructure.image_retention_readback import (
    GcloudJsonReader,
    StagingReadback,
)
from finance_assistant_infrastructure.integration_input import (
    consume_infrastructure_integration_input,
    document_digest,
)
from finance_assistant_infrastructure.operator_diagnostics import (
    OperatorDiagnostics,
    OperatorDiagnosticsError,
    debug_enabled,
)
from finance_assistant_infrastructure.operator_records import (
    ATTACHMENT_READBACK_RELATIVE_PATH,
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

_MAX_REVIEW_AGE = timedelta(hours=1)


class PublicationBindingError(RetentionReadbackError):
    """The exact image publication required by this deployment cannot be confirmed."""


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
    """The operator's current, complete declaration of cross-session lifecycle references."""

    reviewed_at: AwareDatetime
    complete_registry_scope_reviewed: Literal[True]
    deployments: tuple[ReviewedDeployment, ...]
    pins_digest: Digest | None = None


@dataclass(frozen=True, slots=True)
class ReviewContext:
    """Verified staging scope and the exact immutable image publication being reviewed."""

    directory: Path
    intent: DeploymentIntent
    publication: ImagePublicationRecord
    scope: RegistryScope


@dataclass(frozen=True, slots=True)
class RetentionPreview:
    """Least-data preview with an explicit coverage result and no execution authority."""

    observed_at: str
    protection_review_digest: str | None
    pins_digest: str | None
    immutable_tags: bool | None
    packages: tuple[PackagePreview, ...]
    repository_marker: str | None = None
    repository_configuration_digest: str | None = None
    runtime_digest: str | None = None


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


def _read_protection_review(
    store: OperatorRecordStore,
    context: ReviewContext,
    provider: StagingReadback,
    inventory: dict[str, tuple[RegistryImage, ...]],
    now: datetime,
    diagnostics: OperatorDiagnostics,
    pins_digest: str | None,
) -> tuple[str, set[Protection], bool]:
    """Revalidate the registry-wide operator review and bind each named deployment to exact records.

    The private input is a positive declaration of cross-session coverage. Its absence does not
    imply an empty set. Stale, unbound, or malformed evidence becomes a bounded refusal. No
    Platform-owned private files are read or copied by this step.
    """

    scope = context.scope
    try:
        document = _registry_input(store, scope, "protection.v1.json")
        if document is None:
            raise RetentionReadbackError("registry-wide protection review is missing or unverified")
        if document.get("complete_registry_scope_reviewed") is not True:
            raise RetentionReadbackError("registry-wide protection coverage is unconfirmed")
        review = ProtectionReview.model_validate(document)
        if (
            not review.matches(scope)
            or not timedelta(0) <= now - review.reviewed_at <= _MAX_REVIEW_AGE
        ):
            raise RetentionReadbackError(
                "registry protection review is stale or belongs to another scope"
            )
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
        return document_digest(review), protections, active == 1
    except (OSError, ValidationError, OperatorRecordError) as error:
        raise RetentionReadbackError(
            "registry-wide protection review is missing or unverified"
        ) from error
    except (RetentionReadbackError, UnexpectedInfrastructureError):
        raise
    except Exception as error:
        raise diagnostics.unexpected("read-protection-review", error) from error


def preview(
    context: ReviewContext,
    store: OperatorRecordStore,
    provider: StagingReadback,
    diagnostics: OperatorDiagnostics,
    *,
    clock: Callable[[], datetime],
    require_manual_cleanup: bool = False,
) -> RetentionPreview:
    """Inventory the verified registry and withhold proposals on missing coverage or drift.

    The preview rechecks the lifecycle, registry, and runtime facts used to calculate its
    rows. It raises ``PublicationBindingError`` if provider readback disproves the required
    publication. Ordinary inability to prove retention safety produces a blocked result.
    No credential, provider payload, or deletion capability is returned.
    """

    inventory: dict[str, tuple[RegistryImage, ...]] = {}
    known: set[Protection] = set()
    blockers: list[str] = []
    immutable: bool | None = None
    repository = None
    runtime_digest: str | None = None
    review_digest: str | None = None
    pins_digest: str | None = None
    try:
        repository = provider.repository(require_manual_cleanup=require_manual_cleanup)
        immutable = repository.immutable_tags
        inventory = provider.inventory()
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
        known.update(runtime.bindings)
        coverage = _read_protection_review(
            store, context, provider, inventory, clock(), diagnostics, pins_digest
        )
        review_digest, bindings, has_active = coverage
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
                store, context, provider, final_inventory, clock(), diagnostics, pins_digest
            )
            != coverage
        ):
            raise RetentionReadbackError("registry or lifecycle readback changed during review")
    except PublicationBindingError:
        raise
    except RetentionReadbackError as error:
        blockers.append(str(error))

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
        packages=tuple(
            plan_package(
                package,
                inventory.get(package, ()),
                (item for item in known if item.package == package),
                immutable_tags=immutable is not False,
                blockers=tuple(blockers),
            )
            for package in PACKAGE_NAMES
            if package in inventory
        )
        or tuple(
            PackagePreview(package, None, None, (), tuple(blockers)) for package in PACKAGE_NAMES
        ),
    )


def _utc_now() -> datetime:
    """Return the operator's current aware UTC readback time."""

    return datetime.now(UTC)


def _display_report_rows(package: PackagePreview, output: TextIO) -> None:
    """Group an existing package result and render only its labels, upload times, and tags."""

    images: dict[Disposition, list[RegistryImage]] = defaultdict(list)
    for row in package.rows:
        images[row.disposition].append(row.image)

    headings: tuple[tuple[Disposition, str], ...] = (
        ("proposed", "Proposed removals"),
        ("immutable-tags", "Blocked by immutable tags"),
        ("withheld", "Withheld"),
        ("protected", "Protected"),
        ("recent", "Recent"),
        ("dependency", "Dependencies"),
    )
    for disposition, heading in headings:
        rows = images.get(disposition)
        if not rows:
            continue
        print(f"\n  {heading} ({len(rows)})", file=output)
        for image in rows:
            tags = ", ".join(image.tags) or "untagged"
            print(f"    {package.package}@{image.digest}", file=output)
            print(
                f"      Uploaded: {image.uploaded_at.isoformat()}  Tags: {tags}",
                file=output,
            )


def _display(
    result: RetentionPreview, context: ReviewContext, output: TextIO, *, compact: bool = False
) -> None:
    """Write the verified scope, blockers, and in-cycle or standalone terminal view."""

    print(f"Finance staging image retention preview for {context.scope.root}", file=output)
    tag_policy = {True: "enabled", False: "disabled", None: "unverified"}[result.immutable_tags]
    print(f"Immutable tags: {tag_policy}", file=output)
    for package_result in result.packages:
        if compact:
            print(file=output)
        package = package_result.package
        versions = package_result.versions if package_result.versions is not None else "unverified"
        counts = Counter(row.disposition for row in package_result.rows)
        print(
            f"{package}: {versions} deployable versions, {counts['proposed']} proposed removals, "
            f"{counts['immutable-tags']} blocked by immutable tags, {counts['withheld']} withheld",
            file=output,
        )
        if package_result.overflow:
            print(f"  {package_result.overflow} protected versions above the target", file=output)
        for reason in package_result.blockers:
            print(f"  Proposals withheld: {reason}", file=output)
        if compact:
            _display_report_rows(package_result, output)
            continue
        for row in package_result.rows:
            tags = ",".join(row.image.tags) or "untagged"
            reasons = f" ({', '.join(row.reasons)})" if row.reasons else ""
            print(
                f"  {row.disposition} {context.scope.root}/{package}@{row.image.digest} "
                f"uploaded={row.image.uploaded_at.isoformat()} tags={tags}{reasons}",
                file=output,
            )


def _acknowledge() -> bool:
    """Collect optional interactive acknowledgement of the private preview, defaulting to skip."""

    if not sys.stdin.isatty():
        return False
    print("Save the read-only retention preview? [y/N] ", end="", file=sys.stderr, flush=True)
    try:
        return input().strip().lower() in {"y", "yes"}
    except EOFError:
        return False


def _json_default(value: object) -> str:
    """Serialize only the date instances in a normalized preview."""

    if not isinstance(value, datetime):
        raise TypeError("unexpected image retention evidence value")
    return value.isoformat()


def main(arguments: Sequence[str] | None = None) -> int:
    """Read one selected staging publication and calculate the live retention preview.

    In-cycle previews use stderr, skip dirty diagnostics, and may save one acknowledged private
    record. Standalone reports use stdout and skip acknowledgement and record creation.
    Return zero after rendering, including when safety checks withhold proposals. Return two
    for an invalid deployment, a disproven publication, or a standalone report that cannot
    start, and one for an unexpected recorded failure.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deployment-id", required=True)
    parser.add_argument(
        "--report-only",
        action="store_true",
        help="print the live preview to stdout without prompting or saving evidence",
    )
    options = parser.parse_args(arguments)
    try:
        diagnostics = OperatorDiagnostics("image-retention", debug=debug_enabled(False, os.environ))
    except OperatorDiagnosticsError as error:
        print(str(error), file=sys.stderr)
        return 2

    try:
        store = OperatorRecordStore()
        directory = store.find_deployment(options.deployment_id)
        intent = store.load_intent(directory)
        if intent.qualification_kind == "dirty":
            if options.report_only:
                print("Select a published staging Candidate or Release.", file=sys.stderr)
                return 2
            print("Image retention preview skipped for dirty diagnostics.", file=sys.stderr)
            return 0
        context = _context(store, directory, intent)
        reader = GcloudJsonReader.from_gcloud(
            SubprocessCommandRunner(), intent.authenticated_gcloud_account, diagnostics
        )
        result = preview(
            context, store, StagingReadback(context.scope, reader), diagnostics, clock=_utc_now
        )
        if options.report_only:
            print(f"Standalone read-only report for {intent.deployment_id}")
            _display(result, context, sys.stdout, compact=True)
            return 0
        _display(result, context, sys.stderr)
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
    except RetentionReadbackError as error:
        print(f"Image retention proposals withheld: {error}", file=sys.stderr)
        if options.report_only:
            return 2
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
