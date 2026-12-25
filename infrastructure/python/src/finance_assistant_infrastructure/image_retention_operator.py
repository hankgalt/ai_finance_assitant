"""Run the staging image retention preview after successful Finance publication."""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal, TextIO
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


class ReviewedDeployment(BaseModel):
    """One named Finance deployment selected for registry-scoped protection."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    deployment_id: DeploymentId
    image_publication_digest: Digest
    purpose: Literal["active", "rollback", "candidate", "pending"]
    registration_generation_digest: Digest | None = None


class ProtectionReview(BaseModel):
    """The operator's current, complete declaration of cross-session lifecycle references."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    contract_version: Literal[1]
    environment: Literal["staging"]
    project_id: str
    project_number: str
    region: str
    repository: Literal["finance-containers"]
    reviewed_at: AwareDatetime
    complete_registry_scope_reviewed: Literal[True]
    deployments: tuple[ReviewedDeployment, ...]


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
    immutable_tags: bool | None
    packages: tuple[PackagePreview, ...]


def _context(
    store: OperatorRecordStore, directory: Path, intent: DeploymentIntent
) -> ReviewContext:
    """Bind the existing image publication to its exact Finance Platform projection and policy."""

    publication = store.load_image_publication(directory)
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
        or projection.network.region != publication.region
        or projection.integration_bundle_digest != integration.integration_bundle_digest
        or projection.platform_source_revision != integration.platform_source_revision
        or projection.platform_source_authority != integration.platform_source_authority
        or projection.qualification_status != integration.qualification_status
        or projection.generation != integration.generation
    ):
        raise PublicationBindingError(
            "publication scope disagrees with Finance deployment authority"
        )
    return ReviewContext(
        directory,
        intent,
        publication,
        RegistryScope(intent.project_id, intent.project_number, publication.region),
    )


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


def _read_protection_review(
    store: OperatorRecordStore,
    context: ReviewContext,
    provider: StagingReadback,
    inventory: dict[str, tuple[RegistryImage, ...]],
    now: datetime,
    diagnostics: OperatorDiagnostics,
) -> tuple[str, set[Protection], bool]:
    """Revalidate the registry-wide operator review and bind each named deployment to exact records.

    The private input is a positive declaration of cross-session coverage. Its absence does not
    imply an empty set. Stale, unbound, or malformed evidence becomes a bounded refusal. No
    Platform-owned private files are read or copied by this step.
    """

    scope = context.scope
    review_root = store.root / "staging" / "image-retention" / scope.project / scope.region
    path = review_root / "protection.v1.json"
    try:
        metadata = path.lstat()
        if (
            not stat.S_ISREG(metadata.st_mode)
            or metadata.st_uid != os.geteuid()
            or metadata.st_size > 1024 * 1024
            or not review_root.resolve().is_relative_to(store.root.resolve())
        ):
            raise RetentionReadbackError(
                "registry protection review is not a bounded private record"
            )
        document = read_private_json(path, "registry protection review")
        if document.get("complete_registry_scope_reviewed") is not True:
            raise RetentionReadbackError("registry-wide protection coverage is unconfirmed")
        review = ProtectionReview.model_validate(document)
        if (review.project_id, review.project_number, review.region) != (
            scope.project,
            scope.project_number,
            scope.region,
        ) or not timedelta(0) <= now - review.reviewed_at <= _MAX_REVIEW_AGE:
            raise RetentionReadbackError(
                "registry protection review is stale or belongs to another scope"
            )
        active = sum(binding.purpose == "active" for binding in review.deployments)
        if active > 1 or len({(b.deployment_id, b.purpose) for b in review.deployments}) != len(
            review.deployments
        ):
            raise RetentionReadbackError("reviewed lifecycle references are ambiguous")
        protections: set[Protection] = set()
        for binding in review.deployments:
            directory = store.find_deployment(binding.deployment_id)
            intent = store.load_intent(directory)
            publication = store.load_image_publication(directory)
            if (
                (intent.project_id, intent.project_number, publication.region)
                != (scope.project, scope.project_number, scope.region)
                or intent.qualification_kind == "dirty"
                or (binding.purpose == "candidate" and intent.qualification_kind != "candidate")
                or binding.image_publication_digest != document_digest(publication)
            ):
                raise RetentionReadbackError("reviewed deployment disagrees with its publication")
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
    review_digest: str | None = None
    try:
        immutable, marker = provider.repository()
        inventory = provider.inventory()
        known.update(
            _publication_protection(
                context.intent, context.publication, inventory, "current deployment"
            )
        )
        runtime = provider.runtime()
        known.update(runtime.bindings)
        coverage = _read_protection_review(
            store, context, provider, inventory, clock(), diagnostics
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
            context.intent, context.publication, final_inventory, "current deployment"
        )
        if (
            inventory != final_inventory
            or provider.repository() != (immutable, marker)
            or provider.runtime() != runtime
            or _read_protection_review(
                store, context, provider, final_inventory, clock(), diagnostics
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
        immutable_tags=immutable,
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


def _display(result: RetentionPreview, context: ReviewContext, output: TextIO) -> None:
    """Present bounded per-image decisions and reasons without authentication or raw payloads."""

    print(f"Finance staging image retention preview for {context.scope.root}", file=output)
    for package in result.packages:
        versions = package.versions if package.versions is not None else "unverified"
        print(f"{package}: {versions} deployable versions", file=output)
        if package.overflow:
            print(f"  {package.overflow} protected versions above the target", file=output)
        for reason in package.blockers:
            print(f"  Proposals withheld: {reason}", file=output)
        for row in package.rows:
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
    """Run the exact deployment preview without adding a provider mutation interface.

    Return zero when an expected preview refusal is reported, allowing the deployment's
    existing gates to decide whether it can proceed. Return two for an invalid deployment or
    a disproven publication and one for an unexpected recorded failure. Dirty deployment
    diagnostics skip retention. An acknowledged preview may write one private local record.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deployment-id", required=True)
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
            print("Image retention preview skipped for dirty diagnostics.", file=sys.stderr)
            return 0
        context = _context(store, directory, intent)
        reader = GcloudJsonReader.from_gcloud(
            SubprocessCommandRunner(), intent.authenticated_gcloud_account, diagnostics
        )
        result = preview(
            context, store, StagingReadback(context.scope, reader), diagnostics, clock=_utc_now
        )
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
