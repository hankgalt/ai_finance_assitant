"""Validate the Finance-owned document seam into infrastructure execution.

The module consumes only the bounded projection emitted after application-owned Platform bundle
validation. It does not read the original Platform bundle, import application code, discover
provider state, access Platform State, or mutate an external system.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StringConstraints

Digest = Annotated[
    str,
    StringConstraints(pattern=r"^sha256:[0-9a-f]{64}$", min_length=71, max_length=71),
]


class _ClosedModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ApplicationProjectInput(_ClosedModel):
    """Exact Finance project identity derived from a validated bundle."""

    project_id: str = Field(pattern=r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
    project_number: str = Field(pattern=r"^[1-9][0-9]{5,18}$")


class PlatformNetworkInput(_ClosedModel):
    """Exact App Platform Shared VPC facts permitted as infrastructure inputs."""

    host_project_id: str = Field(pattern=r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
    host_project_number: str = Field(pattern=r"^[1-9][0-9]{5,18}$")
    region: str = Field(pattern=r"^[a-z][a-z0-9-]{1,61}[a-z0-9]$")
    network_reference: str = Field(
        pattern=(
            r"^projects/[a-z][a-z0-9-]{4,28}[a-z0-9]/global/networks/"
            r"[a-z][a-z0-9-]{1,61}[a-z0-9]$"
        )
    )
    subnetwork_reference: str = Field(
        pattern=(
            r"^projects/[a-z][a-z0-9-]{4,28}[a-z0-9]/regions/"
            r"[a-z][a-z0-9-]{1,61}[a-z0-9]/subnetworks/"
            r"[a-z][a-z0-9-]{1,61}[a-z0-9]$"
        )
    )
    egress_mode: Literal["all-traffic"]


class PlatformIdentityInput(_ClosedModel):
    """Exact assertion-verification and edge-caller facts permitted as inputs."""

    issuer: str = Field(pattern=r"^https://[a-z0-9][a-z0-9./_-]+$", max_length=512)
    jwks_uri: str = Field(pattern=r"^https://[a-z0-9][a-z0-9./_-]+$", max_length=512)
    audience: str = Field(min_length=8, max_length=512)
    edge_caller_reference: str = Field(
        pattern=(
            r"^serviceAccount:[a-z][a-z0-9-]{4,28}[a-z0-9]@"
            r"[a-z][a-z0-9-]{4,28}[a-z0-9]\.iam\.gserviceaccount\.com$"
        ),
        min_length=50,
        max_length=320,
    )


class AttachmentInput(_ClosedModel):
    """Exact target adapter posture permitted as infrastructure input."""

    adapter_kind: Literal["gcp-cloud-run-v1"]
    ingress_mode: Literal["shared_edge_only"]


class FinanceInfrastructureIntegrationInput(_ClosedModel):
    """Validated version-one application projection consumed by infrastructure tooling."""

    contract_version: Literal[1]
    document_kind: Literal["finance-infrastructure-integration-input"]
    environment: Literal["staging", "production"]
    application_id: Literal["finance-assistant"]
    route_intent: Literal["/finance_assistant"]
    generation: StrictInt = Field(ge=1, le=2_147_483_647)
    platform_source_authority: Literal["accepted", "candidate"]
    platform_source_revision: str = Field(pattern=r"^[0-9a-f]{40}$")
    qualification_status: Literal["qualified", "unqualified"]
    integration_bundle_digest: Digest
    application_project: ApplicationProjectInput
    network: PlatformNetworkInput
    identity: PlatformIdentityInput
    attachment: AttachmentInput


def canonical_document_bytes(document: BaseModel | Mapping[str, Any]) -> bytes:
    """Return stable UTF-8 JSON for one local integration document.

    Pydantic models or decoded mappings are serialized with sorted keys, compact separators, and
    non-finite numbers prohibited. The pure transformation performs no file, provider, network, or
    state access and raises only when the supplied content cannot be represented as canonical JSON.
    """

    value = document.model_dump(mode="json") if isinstance(document, BaseModel) else dict(document)
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def document_digest(document: BaseModel | Mapping[str, Any]) -> str:
    """Return the SHA-256 digest of one canonical local integration document.

    The supplied model or mapping is processed only in memory through ``canonical_document_bytes``.
    No credential, file, provider, network, or state access occurs; serialization failure is
    propagated and no digest is returned for non-canonical content.
    """

    return f"sha256:{hashlib.sha256(canonical_document_bytes(document)).hexdigest()}"


def consume_infrastructure_integration_input(
    document: Mapping[str, Any],
    *,
    expected_digest: str,
) -> FinanceInfrastructureIntegrationInput:
    """Validate one exact application-produced infrastructure input document.

    ``document`` is decoded non-secret JSON and ``expected_digest`` is transferred independently.
    The function validates the closed version-one shape and canonical digest, returning an
    immutable model only when both match. Malformed, extra, coerced, or digest-mismatched input
    raises ``ValueError`` before infrastructure variables exist. It performs no file, application,
    provider, network, Terraform, Platform State, or mutation operation.
    """

    integration_input = FinanceInfrastructureIntegrationInput.model_validate(document)
    if document_digest(integration_input) != expected_digest:
        raise ValueError("infrastructure integration input digest mismatch")
    return integration_input
