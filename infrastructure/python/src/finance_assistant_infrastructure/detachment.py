"""Fail-before-mutation guard for App Platform registered Finance targets.

The module validates a least-data Finance-normalized detachment readback. It does not query App
Platform, inspect Platform State, detach an application, initialize Terraform, or run a mutation.
Callers supply the expected current binding and an otherwise unreachable mutation callback.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime, timedelta
from typing import Annotated, Any, Literal, TypeVar

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StringConstraints,
    model_validator,
)

ApplicationId = Annotated[
    str,
    StringConstraints(pattern=r"^[a-z][a-z0-9-]{1,61}[a-z0-9]$", min_length=3, max_length=63),
]
AttachmentId = Annotated[
    str,
    StringConstraints(pattern=r"^[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?$", min_length=1, max_length=63),
]
Digest = Annotated[
    str,
    StringConstraints(pattern=r"^sha256:[0-9a-f]{64}$", min_length=71, max_length=71),
]
SourceRevision = Annotated[
    str,
    StringConstraints(pattern=r"^[0-9a-f]{40}$", min_length=40, max_length=40),
]
ResourceReference = Annotated[
    str,
    StringConstraints(
        pattern=(
            r"^urn:comfforts:app-platform:gcp:cloud-run:[1-9][0-9]{5,18}:"
            r"[a-z][a-z0-9-]{1,61}[a-z0-9]:[a-z][a-z0-9-]{1,61}[a-z0-9]$"
        ),
        min_length=40,
        max_length=324,
    ),
]

MutationResult = TypeVar("MutationResult")
MAX_DETACHMENT_VALIDITY = timedelta(minutes=10)


class _ClosedModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class DetachmentAttachment(_ClosedModel):
    attachment_id: AttachmentId
    resource_reference: ResourceReference


class DetachmentEvidence(_ClosedModel):
    """Finance-normalized, short-lived readback of one suspended registration."""

    contract_version: Literal[1]
    document_kind: Literal["finance-detachment-evidence"]
    environment: Literal["staging", "production"]
    application_id: ApplicationId
    platform_source_revision: SourceRevision
    generation: StrictInt = Field(ge=1, le=2_147_483_647)
    generation_digest: Digest
    integration_bundle_digest: Digest
    registration_lifecycle: Literal["suspended"]
    routing_active: Literal[False]
    readback_complete: Literal[True]
    attachments: tuple[DetachmentAttachment, ...] = Field(min_length=2, max_length=2)
    observed_at: AwareDatetime
    expires_at: AwareDatetime

    @model_validator(mode="after")
    def validate_complete_finance_set(self) -> DetachmentEvidence:
        """Require one canonical complete Finance attachment set and a forward expiry window."""

        identifiers = [item.attachment_id for item in self.attachments]
        references = [item.resource_reference for item in self.attachments]
        if identifiers != ["api", "web"]:
            raise ValueError("detachment evidence must contain canonical api and web attachments")
        if len(references) != len(set(references)):
            raise ValueError("detachment evidence resource references must be unique")
        if self.expires_at <= self.observed_at:
            raise ValueError("detachment evidence expiry must follow its observation")
        if self.expires_at - self.observed_at > MAX_DETACHMENT_VALIDITY:
            raise ValueError("detachment evidence validity must not exceed ten minutes")
        return self


class DestructionExpectation(_ClosedModel):
    """Exact application and generation binding required before target destruction."""

    environment: Literal["staging", "production"]
    application_id: ApplicationId
    platform_source_revision: SourceRevision
    generation: StrictInt = Field(ge=1, le=2_147_483_647)
    generation_digest: Digest
    integration_bundle_digest: Digest
    attachments: Mapping[AttachmentId, ResourceReference]

    @model_validator(mode="after")
    def validate_expected_finance_set(self) -> DestructionExpectation:
        """Refuse partial, extra, or aliased expected target sets."""

        if set(self.attachments) != {"web", "api"}:
            raise ValueError("destruction expectation requires web and api targets")
        if len(set(self.attachments.values())) != 2:
            raise ValueError("destruction expectation target references must be unique")
        return self


class DetachmentRefusal(ValueError):
    """Raised before mutation when detachment evidence is missing, stale, or mismatched."""


def require_current_detachment(
    document: Mapping[str, Any],
    expectation: DestructionExpectation,
    *,
    now: datetime,
) -> DetachmentEvidence:
    """Validate exact current detachment evidence without performing an external action.

    ``now`` must be timezone-aware. Evidence is accepted only inside its explicit validity window
    and only when every environment, application, platform, generation, bundle, and target binding
    exactly matches the caller's independently supplied expectation. Any refusal raises before a
    caller can reach Terraform or another mutation-capable adapter.
    """

    if now.tzinfo is None or now.utcoffset() is None:
        raise DetachmentRefusal("detachment guard requires a timezone-aware current time")
    try:
        evidence = DetachmentEvidence.model_validate(document)
    except ValueError as error:
        raise DetachmentRefusal("detachment evidence is malformed or incomplete") from error

    actual_attachments = {
        item.attachment_id: item.resource_reference for item in evidence.attachments
    }
    comparisons = {
        "environment": evidence.environment == expectation.environment,
        "application_id": evidence.application_id == expectation.application_id,
        "platform_source_revision": (
            evidence.platform_source_revision == expectation.platform_source_revision
        ),
        "generation": evidence.generation == expectation.generation,
        "generation_digest": evidence.generation_digest == expectation.generation_digest,
        "integration_bundle_digest": (
            evidence.integration_bundle_digest == expectation.integration_bundle_digest
        ),
        "attachments": actual_attachments == dict(expectation.attachments),
        "current": evidence.observed_at <= now < evidence.expires_at,
    }
    failures = sorted(name for name, valid in comparisons.items() if not valid)
    if failures:
        raise DetachmentRefusal(f"detachment evidence refused: {', '.join(failures)}")
    return evidence


def run_guarded_target_destruction(
    document: Mapping[str, Any],
    expectation: DestructionExpectation,
    *,
    now: datetime,
    mutation: Callable[[], MutationResult],
) -> MutationResult:
    """Run the supplied target mutation only after exact detachment validation succeeds."""

    require_current_detachment(document, expectation, now=now)
    return mutation()
