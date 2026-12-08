"""Finance-owned App Platform handoff validation and request construction.

The module consumes a non-secret Platform Integration Bundle and application-owned target
readbacks. It returns only the application-owned Application Handoff Request. It never discovers
provider state, reads Platform State, compiles platform-owned documents, or mutates an external
system.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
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
QualificationKind = Literal["candidate", "release", "dirty"]
PlatformSourceAuthority = Literal["accepted", "candidate"]
PlatformQualificationStatus = Literal["qualified", "unqualified"]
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
MountPath = Annotated[
    str,
    StringConstraints(
        pattern=r"^(?:/|(?:/[a-z0-9][a-z0-9_-]{0,62})+)$",
        min_length=1,
        max_length=256,
    ),
]
CatalogueText = Annotated[
    str,
    StringConstraints(pattern=r"^[^<>\x00-\x1F\x7F]+$", min_length=1),
]

_RESOURCE_REFERENCE = re.compile(
    r"^urn:comfforts:app-platform:gcp:cloud-run:"
    r"(?P<project_number>[1-9][0-9]{5,18}):"
    r"(?P<region>[a-z][a-z0-9-]{1,61}[a-z0-9]):"
    r"(?P<service>[a-z][a-z0-9-]{1,61}[a-z0-9])$"
)
_PROHIBITED_KEYS = {
    "access_token",
    "assertion",
    "browser_state",
    "credential",
    "credentials",
    "oauth_client_secret",
    "password",
    "private_key",
    "provider_response",
    "recovery_material",
    "request_body",
    "response_body",
    "restricted_members",
    "saved_plan",
    "secret",
    "secret_value",
    "session",
    "terraform_state",
}
_PROHIBITED_VALUE_MARKERS = (
    "-----begin private key-----",
    ":latest",
    ".tfplan",
    ".tfstate",
    "ghp_",
    "terraform_remote_state",
    "/versions/latest",
    "ya29.",
)
_PLACEHOLDER_MARKERS = (
    "changeme",
    "example.invalid",
    "placeholder",
    "replace-me",
    "replace_me",
    "todo",
)


class _ClosedModel(BaseModel):
    # JSON arrays intentionally normalize to immutable tuples and enum strings to ``StrEnum``
    # values. Field constraints and literal contracts retain the externally visible JSON types.
    model_config = ConfigDict(extra="forbid", frozen=True)


class PlatformEndpoints(_ClosedModel):
    external_origin: str = Field(pattern=r"^https://[a-z0-9][a-z0-9.-]+$", max_length=300)
    issuer: str = Field(pattern=r"^https://[a-z0-9][a-z0-9./_-]+$", max_length=512)
    jwks_uri: str = Field(pattern=r"^https://[a-z0-9][a-z0-9./_-]+$", max_length=512)
    oauth_redirect_uri: str = Field(pattern=r"^https://[a-z0-9][a-z0-9./_-]+$", max_length=512)


class PlatformIdentity(_ClosedModel):
    oauth_client_id: str = Field(min_length=8, max_length=512)
    audience: str = Field(min_length=8, max_length=512)
    edge_caller_reference: str = Field(
        pattern=(
            r"^serviceAccount:[a-z][a-z0-9-]{4,28}[a-z0-9]@"
            r"[a-z][a-z0-9-]{4,28}[a-z0-9]\.iam\.gserviceaccount\.com$"
        ),
        min_length=50,
        max_length=320,
    )


class ApplicationProject(_ClosedModel):
    project_id: str = Field(pattern=r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
    project_number: str = Field(pattern=r"^[1-9][0-9]{5,18}$")


class PlatformNetwork(_ClosedModel):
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


class AttachmentContract(_ClosedModel):
    adapter_kind: Literal["gcp-cloud-run-v1"]
    ingress_mode: Literal["shared_edge_only"]
    maximum_additional_attachments: StrictInt
    root_attachment_required: StrictBool

    @model_validator(mode="after")
    def validate_version_three_limits(self) -> AttachmentContract:
        """Require the exact Version 3 root-plus-fifteen attachment contract."""

        if self.maximum_additional_attachments != 15 or not self.root_attachment_required:
            raise ValueError("integration bundle attachment contract is unsupported")
        return self


class PlatformIntegrationBundle(_ClosedModel):
    """Validated Finance-compatible Platform Integration Bundle Version 3."""

    contract_version: Literal[3]
    document_kind: Literal["platform-integration-bundle"]
    environment: Literal["staging", "production"]
    application_id: ApplicationId
    access_mode: Literal["restricted"]
    identity_delivery: Literal["required"]
    route_intent: Literal["/finance_assistant"]
    generation: StrictInt = Field(ge=1, le=2_147_483_647)
    profile_digest: Digest
    platform_source_authority: PlatformSourceAuthority
    platform_source_revision: SourceRevision
    specification_digest: Digest
    deployment_progress_digest: Digest
    endpoints: PlatformEndpoints
    identity: PlatformIdentity
    application_project: ApplicationProject
    network: PlatformNetwork
    attachment_contract: AttachmentContract
    qualification_status: PlatformQualificationStatus

    @model_validator(mode="after")
    def validate_finance_bindings(self) -> PlatformIntegrationBundle:
        """Require the Finance application, environment endpoints, identity, and network region."""

        if self.application_id != "finance-assistant":
            raise ValueError("integration bundle is not for finance-assistant")
        origin = {
            "staging": "https://apps-staging.comfforts.com",
            "production": "https://apps.comfforts.com",
        }[self.environment]
        expected_endpoints = {
            "external_origin": origin,
            "issuer": f"{origin}/_platform",
            "jwks_uri": f"{origin}/.well-known/jwks.json",
            "oauth_redirect_uri": f"{origin}/_platform/auth/callback",
        }
        if self.endpoints.model_dump() != expected_endpoints:
            raise ValueError("integration bundle endpoints do not match the environment")
        if self.identity.audience != ("urn:comfforts:app-platform:audience:finance-assistant"):
            raise ValueError("integration bundle audience does not match finance-assistant")
        region_segment = f"/regions/{self.network.region}/"
        if region_segment not in self.network.subnetwork_reference:
            raise ValueError("integration bundle subnet does not match the selected region")
        return self


class InfrastructureIdentityInput(_ClosedModel):
    """Bundle-derived trust and caller facts required by Finance infrastructure."""

    issuer: str = Field(pattern=r"^https://[a-z0-9][a-z0-9./_-]+$", max_length=512)
    jwks_uri: str = Field(pattern=r"^https://[a-z0-9][a-z0-9./_-]+$", max_length=512)
    audience: str = Field(min_length=8, max_length=512)
    edge_caller_reference: str = Field(min_length=50, max_length=320)


class InfrastructureAttachmentInput(_ClosedModel):
    """Bundle-derived target adapter posture required by Finance infrastructure."""

    adapter_kind: Literal["gcp-cloud-run-v1"]
    ingress_mode: Literal["shared_edge_only"]


class FinanceInfrastructureIntegrationInput(_ClosedModel):
    """Versioned non-secret application projection consumed by infrastructure tooling."""

    contract_version: Literal[1] = 1
    document_kind: Literal["finance-infrastructure-integration-input"] = (
        "finance-infrastructure-integration-input"
    )
    environment: Literal["staging", "production"]
    application_id: ApplicationId
    route_intent: Literal["/finance_assistant"]
    generation: StrictInt = Field(ge=1, le=2_147_483_647)
    platform_source_authority: PlatformSourceAuthority
    platform_source_revision: SourceRevision
    qualification_status: PlatformQualificationStatus
    integration_bundle_digest: Digest
    application_project: ApplicationProject
    network: PlatformNetwork
    identity: InfrastructureIdentityInput
    attachment: InfrastructureAttachmentInput


class ForwardingMode(StrEnum):
    PRESERVE = "preserve"
    STRIP_APPLICATION_PREFIX = "strip_application_prefix"
    STRIP_ATTACHMENT_MOUNT = "strip_attachment_mount"


class CatalogueVisibility(StrEnum):
    LISTED = "listed"
    UNLISTED = "unlisted"


class TargetReadback(_ClosedModel):
    """Provider-independent facts read from one Finance-owned Cloud Run target."""

    attachment_id: AttachmentId
    resource_reference: ResourceReference
    mount_path: MountPath
    forwarding_mode: ForwardingMode
    owner_application_id: ApplicationId
    adapter_kind: Literal["gcp-cloud-run-v1"]
    application_project_id: str = Field(pattern=r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
    network_reference: str
    subnetwork_reference: str
    egress_mode: Literal["all-traffic"]
    ingress_mode: Literal["shared_edge_only"]
    caller_grant: str
    audience: str
    environment_label: Literal["qualification", "staging", "production"]
    ready: StrictBool
    public_invoker: StrictBool


class AttachmentReadbackTarget(TargetReadback):
    """Target posture plus exact image, identity, and ready-revision provider facts."""

    service_account_email: str = Field(
        pattern=r"^[a-z][a-z0-9-]{4,28}[a-z0-9]@[a-z][a-z0-9-]{4,28}[a-z0-9]\.iam\.gserviceaccount\.com$"
    )
    image: str = Field(pattern=r"^[a-z0-9.-]+/[a-z0-9_./-]+@sha256:[0-9a-f]{64}$")
    latest_ready_revision: str = Field(min_length=1, max_length=255)


class AttachmentProviderSecretReadback(_ClosedModel):
    """Least-data provider secret selector and backend IAM proof consumed by Finance."""

    role: Literal["model", "market", "news"]
    secret_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,255}$")
    environment_variable: str | None = Field(default=None, pattern=r"^AIFA_[A-Z0-9_]+$")
    version: str | None = Field(default=None, pattern=r"^[1-9][0-9]*$")
    backend_secret_accessor: bool


class FinanceAttachmentReadback(_ClosedModel):
    """Complete infrastructure-produced attachment readback consumed by Finance."""

    contract_version: Literal[1]
    document_kind: Literal["finance-attachment-readback"]
    platform_environment: Literal["staging", "production"]
    application_id: Literal["finance-assistant"]
    application_source_revision: SourceRevision
    attachment_revision: StrictInt = Field(ge=1, le=2_147_483_647)
    integration_bundle_digest: Digest
    provider_mode: Literal["credential_free", "live"] = "credential_free"
    model_mode: Literal["credential_free", "openai_live"] = "credential_free"
    live_provider_capability_activation_digest: Digest | None = None
    provider_secret_bindings: tuple[AttachmentProviderSecretReadback, ...] = ()
    provider_configuration_verified: Literal[True] = True
    secret_payloads_recorded: Literal[False] = False
    observed_at: AwareDatetime
    targets: tuple[AttachmentReadbackTarget, AttachmentReadbackTarget]

    @model_validator(mode="after")
    def validate_complete_set(self) -> FinanceAttachmentReadback:
        """Require canonical api/web ordering, exact routes, and unique references."""

        if [target.attachment_id for target in self.targets] != ["api", "web"]:
            raise ValueError("attachment readback must contain canonical api and web targets")
        if len({target.resource_reference for target in self.targets}) != 2:
            raise ValueError("attachment resource references must be unique")
        expected_routes = {
            "api": ("/api", ForwardingMode.STRIP_APPLICATION_PREFIX),
            "web": ("/", ForwardingMode.PRESERVE),
        }
        if any(
            (target.mount_path, target.forwarding_mode) != expected_routes[target.attachment_id]
            for target in self.targets
        ):
            raise ValueError("attachment readback routes do not match Finance attachment policy")
        bindings = self.provider_secret_bindings
        if self.provider_mode == "credential_free":
            if self.model_mode != "credential_free" or (
                self.live_provider_capability_activation_digest is not None
            ):
                raise ValueError("credential-free readback contains a live-provider identity")
            if bindings and (
                [binding.role for binding in bindings] != ["model", "market", "news"]
                or any(
                    binding.environment_variable is not None
                    or binding.version is not None
                    or binding.backend_secret_accessor
                    for binding in bindings
                )
            ):
                raise ValueError("credential-free readback contains a live-provider binding")
        elif (
            self.model_mode != "openai_live"
            or self.live_provider_capability_activation_digest is None
            or [binding.role for binding in bindings] != ["model", "market", "news"]
            or any(
                binding.environment_variable is None
                or binding.version is None
                or not binding.backend_secret_accessor
                for binding in bindings
            )
        ):
            raise ValueError("live-provider attachment readback is incomplete")
        if bindings and len({binding.secret_id for binding in bindings}) != 3:
            raise ValueError("provider readback requires three distinct secret containers")
        if self.provider_mode == "live" and tuple(
            binding.environment_variable for binding in bindings
        ) not in {
            (
                "AIFA_OPENAI_API_KEY",
                "AIFA_ALPHA_VANTAGE_API_KEY",
                "AIFA_TAVILY_API_KEY",
            ),
            (
                "AIFA_OPENAI_API_KEY",
                "AIFA_MASSIVE_API_KEY",
                "AIFA_TAVILY_API_KEY",
            ),
        }:
            raise ValueError("live-provider readback environment selection is invalid")
        return self


class HandoffIntent(_ClosedModel):
    """Finance-owned catalogue and monotonic attachment-revision choices."""

    application_source_revision: SourceRevision
    attachment_revision: StrictInt = Field(ge=1, le=2_147_483_647)
    previous_attachment_revision: StrictInt | None = Field(default=None, ge=1, le=2_147_483_647)
    catalogue_visibility: CatalogueVisibility
    catalogue_title: CatalogueText = Field(max_length=80)
    catalogue_summary: CatalogueText = Field(max_length=240)

    @model_validator(mode="after")
    def validate_monotonic_revision(self) -> HandoffIntent:
        """Require every successor attachment revision to increase monotonically."""

        if (
            self.previous_attachment_revision is not None
            and self.attachment_revision <= self.previous_attachment_revision
        ):
            raise ValueError("attachment revision must increase monotonically")
        return self


class HandoffAttachment(_ClosedModel):
    attachment_id: AttachmentId
    resource_reference: ResourceReference
    mount_path: MountPath
    forwarding_mode: ForwardingMode


class ApplicationHandoffRequest(_ClosedModel):
    """Application-owned request accepted by the App Platform Version 3 compiler."""

    contract_version: Literal[1] = 1
    document_kind: Literal["application-handoff-request"] = "application-handoff-request"
    environment: Literal["staging", "production"]
    application_id: ApplicationId
    application_source_revision: SourceRevision
    attachment_revision: StrictInt = Field(ge=1, le=2_147_483_647)
    catalogue_visibility: CatalogueVisibility
    catalogue_title: CatalogueText = Field(max_length=80)
    catalogue_summary: CatalogueText = Field(max_length=240)
    root_attachment: HandoffAttachment
    additional_attachments: tuple[HandoffAttachment, ...] = Field(min_length=1, max_length=15)


def _reject_prohibited_material(value: object) -> None:
    """Refuse secret, state, member, provider-payload, and placeholder material."""

    if isinstance(value, Mapping):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError("prohibited material: document keys must be strings")
            if key.lower() in _PROHIBITED_KEYS or key.lower() in {
                "member",
                "member_list",
                "member_records",
                "members",
                "platform_members",
            }:
                raise ValueError("prohibited material is not allowed in a handoff document")
            _reject_prohibited_material(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _reject_prohibited_material(item)
    elif isinstance(value, str):
        lowered = value.lower()
        if any(marker in lowered for marker in (*_PROHIBITED_VALUE_MARKERS, *_PLACEHOLDER_MARKERS)):
            raise ValueError("prohibited material is not allowed in a handoff document")


def consume_platform_integration_bundle(
    document: Mapping[str, Any],
    *,
    expected_digest: str,
    qualification_kind: QualificationKind = "release",
) -> PlatformIntegrationBundle:
    """Validate one exact Finance-compatible Version 3 integration bundle.

    The caller supplies already transferred non-secret JSON material and its independently
    transferred canonical digest. Candidate qualification accepts either Platform source authority
    and qualification posture so Finance can qualify the exact staging Candidate jointly with App
    Platform. Dirty testing uses that same provisional bundle posture but grants no Candidate or
    Release qualification authority. Release qualification requires an accepted, qualified
    Platform source. Validation performs no file, credential, provider, network, Terraform, or
    Platform State access. Invalid, wrong-application, wrong-policy, or digest-mismatched documents
    raise before a usable bundle is returned.
    """

    if qualification_kind not in {"candidate", "release", "dirty"}:
        raise ValueError("qualification kind is unsupported")
    _reject_prohibited_material(document)
    bundle = PlatformIntegrationBundle.model_validate(document)
    if document_digest(bundle) != expected_digest:
        raise ValueError("integration bundle digest mismatch")
    if qualification_kind == "release" and (
        bundle.platform_source_authority != "accepted" or bundle.qualification_status != "qualified"
    ):
        raise ValueError("release qualification requires an accepted, qualified Platform source")
    return bundle


def build_infrastructure_integration_input(
    bundle: PlatformIntegrationBundle,
    *,
    integration_bundle_digest: str,
) -> FinanceInfrastructureIntegrationInput:
    """Project a validated Platform bundle into the narrow infrastructure document interface.

    ``bundle`` must already have passed ``consume_platform_integration_bundle`` and the separately
    supplied digest must still match its canonical content. The returned immutable document
    contains only application identity, project, network, caller, and assertion-verification facts
    required by Finance infrastructure. OAuth material, Platform State, registration state, member
    data, and provider payloads are excluded. Digest mismatch raises before a projection exists;
    the pure function performs no file, provider, network, Terraform, or platform interaction.
    """

    if document_digest(bundle) != integration_bundle_digest:
        raise ValueError("integration bundle digest mismatch")
    return FinanceInfrastructureIntegrationInput(
        environment=bundle.environment,
        application_id=bundle.application_id,
        route_intent=bundle.route_intent,
        generation=bundle.generation,
        platform_source_authority=bundle.platform_source_authority,
        platform_source_revision=bundle.platform_source_revision,
        qualification_status=bundle.qualification_status,
        integration_bundle_digest=integration_bundle_digest,
        application_project=bundle.application_project,
        network=bundle.network,
        identity=InfrastructureIdentityInput(
            issuer=bundle.endpoints.issuer,
            jwks_uri=bundle.endpoints.jwks_uri,
            audience=bundle.identity.audience,
            edge_caller_reference=bundle.identity.edge_caller_reference,
        ),
        attachment=InfrastructureAttachmentInput(
            adapter_kind=bundle.attachment_contract.adapter_kind,
            ingress_mode=bundle.attachment_contract.ingress_mode,
        ),
    )


def consume_finance_attachment_readback(
    document: Mapping[str, Any],
    *,
    expected_digest: str,
) -> FinanceAttachmentReadback:
    """Validate one complete attachment readback and its independently transferred digest.

    The caller supplies decoded, non-secret infrastructure output. Closed-shape, canonical order,
    prohibited-material, and digest checks run before a usable readback is returned. The function
    performs no file, credential, provider, network, Terraform, or Platform State access.
    """

    _reject_prohibited_material(document)
    readback = FinanceAttachmentReadback.model_validate(document)
    if document_digest(readback) != expected_digest:
        raise ValueError("attachment readback digest mismatch")
    return readback


def canonical_document_bytes(document: BaseModel | Mapping[str, Any]) -> bytes:
    """Serialize one validated handoff document with App Platform canonical JSON rules."""

    value = document.model_dump(mode="json") if isinstance(document, BaseModel) else dict(document)
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def document_digest(document: BaseModel | Mapping[str, Any]) -> str:
    """Return the platform-compatible SHA-256 digest of one canonical handoff document."""

    return f"sha256:{hashlib.sha256(canonical_document_bytes(document)).hexdigest()}"


def _validate_target(bundle: PlatformIntegrationBundle, target: TargetReadback) -> None:
    """Reject a target whose exact readback does not match the selected integration bundle."""

    reference = _RESOURCE_REFERENCE.fullmatch(target.resource_reference)
    if reference is None:
        raise ValueError("target resource reference is invalid")
    expected_service = {
        "web": "finance-frontend",
        "api": "finance-backend",
    }.get(target.attachment_id)
    expected_stage = (
        {"qualification", "staging"} if bundle.environment == "staging" else {"production"}
    )
    comparisons = {
        "owner": target.owner_application_id == bundle.application_id,
        "adapter": target.adapter_kind == bundle.attachment_contract.adapter_kind,
        "project_id": target.application_project_id == bundle.application_project.project_id,
        "project_number": (
            reference.group("project_number") == bundle.application_project.project_number
        ),
        "region": reference.group("region") == bundle.network.region,
        "service": reference.group("service") == expected_service,
        "network": target.network_reference == bundle.network.network_reference,
        "subnetwork": target.subnetwork_reference == bundle.network.subnetwork_reference,
        "egress": target.egress_mode == bundle.network.egress_mode,
        "ingress": target.ingress_mode == bundle.attachment_contract.ingress_mode,
        "caller": target.caller_grant == bundle.identity.edge_caller_reference,
        "audience": target.audience == bundle.identity.audience,
        "stage": target.environment_label in expected_stage,
        "ready": target.ready,
        "private": not target.public_invoker,
    }
    failures = sorted(name for name, valid in comparisons.items() if not valid)
    if failures:
        raise ValueError(
            f"target readback does not match integration bundle: {', '.join(failures)}"
        )


def build_application_handoff_request(
    bundle: PlatformIntegrationBundle,
    intent: HandoffIntent,
    readback: FinanceAttachmentReadback,
) -> ApplicationHandoffRequest:
    """Build one complete canonical Finance handoff request from exact target readbacks.

    Both Finance attachments must be present with their accepted mounts and forwarding modes. Every
    ``intent`` supplies only application-owned catalogue and revision choices. ``readback`` is the
    separately digest-verified infrastructure output. Both targets are matched to the bundle's
    application, source, revision, project, region, network, caller, audience, stage, readiness,
    and non-public posture. Owner bootstrap deliberately remains outside this pre-registration
    request. Invalid or partial input raises before a request exists; no external interaction
    occurs.
    """

    _reject_prohibited_material(intent.model_dump(mode="json"))
    bundle_digest = document_digest(bundle)
    bindings = {
        "environment": readback.platform_environment == bundle.environment,
        "application": readback.application_id == bundle.application_id,
        "source": readback.application_source_revision == intent.application_source_revision,
        "revision": readback.attachment_revision == intent.attachment_revision,
        "bundle digest": readback.integration_bundle_digest == bundle_digest,
    }
    failures = sorted(name for name, valid in bindings.items() if not valid)
    if failures:
        raise ValueError(
            f"attachment readback does not match handoff intent: {', '.join(failures)}"
        )
    targets = {target.attachment_id: target for target in readback.targets}
    if set(targets) != {"web", "api"} or len(targets) != len(readback.targets):
        raise ValueError("handoff requires exactly one web and one api target")
    expected_routes = {
        "web": ("/", ForwardingMode.PRESERVE),
        "api": ("/api", ForwardingMode.STRIP_APPLICATION_PREFIX),
    }
    resource_references = {target.resource_reference for target in readback.targets}
    mount_paths = {target.mount_path for target in readback.targets}
    if len(resource_references) != 2 or len(mount_paths) != 2:
        raise ValueError("attachment resource references and mounts must be unique")
    for attachment_id, target in targets.items():
        if (target.mount_path, target.forwarding_mode) != expected_routes[attachment_id]:
            raise ValueError(f"{attachment_id} attachment route does not match Finance authority")
        _validate_target(bundle, target)

    def attachment(target: TargetReadback) -> HandoffAttachment:
        """Return one request attachment from an already validated provider readback."""

        return HandoffAttachment(
            attachment_id=target.attachment_id,
            resource_reference=target.resource_reference,
            mount_path=target.mount_path,
            forwarding_mode=target.forwarding_mode,
        )

    return ApplicationHandoffRequest(
        environment=bundle.environment,
        application_id=bundle.application_id,
        application_source_revision=intent.application_source_revision,
        attachment_revision=intent.attachment_revision,
        catalogue_visibility=intent.catalogue_visibility,
        catalogue_title=intent.catalogue_title,
        catalogue_summary=intent.catalogue_summary,
        root_attachment=attachment(targets["web"]),
        additional_attachments=(attachment(targets["api"]),),
    )
