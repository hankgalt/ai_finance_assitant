"""Verify one Finance registration against durable App Platform state."""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field, StrictInt, ValidationError

from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.integration_input import document_digest
from finance_assistant_infrastructure.operator_diagnostics import (
    OperatorDiagnostics,
    OperatorDiagnosticsError,
    debug_enabled,
)
from finance_assistant_infrastructure.operator_records import (
    DEFAULT_OPERATOR_RECORDS_ROOT,
    INTEGRATION_INPUT_RELATIVE_PATH,
    Digest,
    OperatorRecordError,
    OperatorRecordStore,
    SourceRevision,
    read_private_json,
)

_MAXIMUM_DOCUMENT_BYTES = 4 * 1024 * 1024
_HANDOFF_REQUEST_RELATIVE_PATH = Path("handoff/application-handoff-request.v1.json")


class RegistrationVerificationError(RuntimeError):
    """Raised when durable Platform state does not prove the exact Finance registration."""


class _ClosedModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class _HandoffFamily(_ClosedModel):
    application_id: Literal["finance-assistant"]
    attachment_bundle_digest: Digest
    contract_version: Literal[3]
    environment: Literal["staging"]
    format_version: Literal[1]
    handoff_digest: Digest
    integration_bundle_digest: Digest
    registration_intent_digest: Digest
    request_digest: Digest


class _Target(_ClosedModel):
    adapter_kind: Literal["gcp-cloud-run-v1"]
    application_project_id: str
    audience: str
    caller_grant: str
    egress_mode: Literal["all-traffic"]
    ingress_mode: Literal["shared_edge_only"]
    network_reference: str
    owner_application_id: Literal["finance-assistant"]
    resource_reference: str
    subnetwork_reference: str


class _AdditionalAttachment(_ClosedModel):
    attachment_id: Literal["api"]
    target: _Target


class _AttachmentBundle(_ClosedModel):
    additional_attachments: tuple[_AdditionalAttachment, ...]
    application_id: Literal["finance-assistant"]
    application_source_revision: SourceRevision
    attachment_revision: StrictInt = Field(ge=1, le=2_147_483_647)
    contract_version: Literal[3]
    document_kind: Literal["application-attachment-bundle"]
    environment: Literal["staging"]
    platform_integration_bundle_digest: Digest
    target: _Target


class _AttachmentBinding(_ClosedModel):
    attachment_id: Literal["api"]
    forwarding_mode: Literal["strip_application_prefix"]
    mount_path: Literal["/api"]


class _RegistrationIntent(_ClosedModel):
    """Restricted Finance registration intent with a Platform-supported visibility value."""

    access_mode: Literal["restricted"]
    additional_attachment_bindings: tuple[_AttachmentBinding, ...]
    application_id: Literal["finance-assistant"]
    attachment_id: Literal["web"]
    catalogue_summary: str
    catalogue_title: str
    catalogue_visibility: Literal["listed", "unlisted"]
    contract_version: Literal[3]
    document_kind: Literal["registration-intent"]
    forwarding_mode: Literal["preserve"]
    identity_delivery: Literal["required"]
    mount_path: Literal["/"]


class _RegistrationRecord(_ClosedModel):
    application_id: Literal["finance-assistant"]
    application_source_revision: SourceRevision
    attachment_bundle_digest: Digest
    attachment_revision: StrictInt = Field(ge=1, le=2_147_483_647)
    environment: Literal["staging"]
    integration_bundle_digest: Digest
    registration_generation: StrictInt = Field(ge=1, le=2_147_483_647)
    registration_generation_digest: Digest


class _CurrentGeneration(_ClosedModel):
    generation_digest: Digest
    revision_name: str = Field(pattern=r"^app-platform-edge-g[1-9][0-9]*-[0-9a-f]{12}$")


class _ProviderGeneration(_ClosedModel):
    generation_digest: Digest
    object_generation: StrictInt = Field(ge=1)
    revision_name: str = Field(pattern=r"^app-platform-edge-g[1-9][0-9]*-[0-9a-f]{12}$")


@dataclass(frozen=True, slots=True)
class RegistrationVerification:
    """Bounded read-only result for one exact active Finance registration."""

    deployment_id: str
    application_source_revision: str
    attachment_revision: int
    handoff_digest: str
    generation: int
    generation_digest: str
    revision_name: str


def _read_external_object(
    path: Path,
    description: str,
    diagnostics: OperatorDiagnostics,
) -> tuple[bytes, dict[str, Any]]:
    """Read one Platform-owned artifact at the first external filesystem boundary."""

    try:
        if path.is_symlink():
            raise RegistrationVerificationError(f"{description} cannot be a symbolic link")
        metadata = path.stat()
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > _MAXIMUM_DOCUMENT_BYTES:
            raise RegistrationVerificationError(f"{description} is unavailable or too large")
        contents = path.read_bytes()
        document = json.loads(contents)
    except RegistrationVerificationError:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise RegistrationVerificationError(f"{description} is unavailable or invalid") from error
    except Exception as error:
        raise diagnostics.unexpected("read-platform-state", error) from error
    if not isinstance(document, dict):
        raise RegistrationVerificationError(f"{description} must be one JSON object")
    return contents, cast(dict[str, Any], document)


def _model(
    model: type[BaseModel],
    document: Mapping[str, Any],
    description: str,
) -> BaseModel:
    try:
        return model.model_validate(document)
    except ValidationError as error:
        raise RegistrationVerificationError(f"{description} contract is invalid") from error


def _mapping(value: Any, description: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise RegistrationVerificationError(f"{description} is invalid")
    return cast(Mapping[str, Any], value)


def _sequence(value: Any, description: str) -> list[Any]:
    if not isinstance(value, list):
        raise RegistrationVerificationError(f"{description} is invalid")
    return value


def _one_application(values: Any, description: str) -> Mapping[str, Any]:
    matches = [
        item
        for item in _sequence(values, description)
        if isinstance(item, Mapping) and item.get("application_id") == "finance-assistant"
    ]
    if len(matches) != 1:
        raise RegistrationVerificationError(f"{description} is invalid")
    return cast(Mapping[str, Any], matches[0])


def _expected_target(
    *,
    integration_input: Mapping[str, Any],
    project_id: str,
    resource_reference: Any,
) -> dict[str, Any]:
    identity = _mapping(integration_input.get("identity"), "Finance identity projection")
    network = _mapping(integration_input.get("network"), "Finance network projection")
    attachment = _mapping(integration_input.get("attachment"), "Finance attachment projection")
    return {
        "adapter_kind": attachment.get("adapter_kind"),
        "application_project_id": project_id,
        "audience": identity.get("audience"),
        "caller_grant": identity.get("edge_caller_reference"),
        "egress_mode": network.get("egress_mode"),
        "ingress_mode": attachment.get("ingress_mode"),
        "network_reference": network.get("network_reference"),
        "owner_application_id": "finance-assistant",
        "resource_reference": resource_reference,
        "subnetwork_reference": network.get("subnetwork_reference"),
    }


def _expected_compiled_attachments(
    bundle: _AttachmentBundle,
    registration: _RegistrationIntent,
) -> list[dict[str, Any]]:
    if (
        len(bundle.additional_attachments) != 1
        or len(registration.additional_attachment_bindings) != 1
    ):
        raise RegistrationVerificationError("Platform attachment set is incomplete")
    api = bundle.additional_attachments[0]
    api_binding = registration.additional_attachment_bindings[0]

    def compiled(
        *,
        attachment_id: str,
        target: _Target,
        mount_path: str,
        forwarding_mode: str,
    ) -> dict[str, Any]:
        return {
            "adapter_kind": target.adapter_kind,
            "attachment_id": attachment_id,
            "audience": target.audience,
            "contract_version": 2,
            "forwarding_mode": forwarding_mode,
            "identity_requirement": "verified",
            "ingress_mode": target.ingress_mode,
            "mount_path": mount_path,
            "owner_application_id": target.owner_application_id,
            "resource_reference": target.resource_reference,
        }

    return sorted(
        [
            compiled(
                attachment_id=api.attachment_id,
                target=api.target,
                mount_path=api_binding.mount_path,
                forwarding_mode=api_binding.forwarding_mode,
            ),
            compiled(
                attachment_id=registration.attachment_id,
                target=bundle.target,
                mount_path=registration.mount_path,
                forwarding_mode=registration.forwarding_mode,
            ),
        ],
        key=lambda item: cast(str, item["attachment_id"]),
    )


def verify_platform_registration(
    *,
    store: OperatorRecordStore,
    deployment_id: str,
    apps_platform_repository: Path,
    diagnostics: OperatorDiagnostics,
) -> RegistrationVerification:
    """Verify a Candidate, Release, or dirty diagnostic against durable Platform state.

    The operation reads the immutable Finance transaction and App Platform's durable staging
    registration artifacts, requires the complete active generation to remain internally
    consistent, and returns only the exact public registration bindings. Candidate and Release
    qualification, plus non-persisted dirty diagnostics, require the same read-only proof. This
    function creates no activation or qualification evidence. It does not copy artifacts or mutate
    either repository, cloud state, registration state, or provider state. Expected contract/state
    disagreement raises ``RegistrationVerificationError``; unexpected external-read failures are
    recorded once through the supplied diagnostics boundary.
    """

    if not apps_platform_repository.is_absolute():
        raise RegistrationVerificationError("App Platform repository path must be absolute")
    directory = store.find_deployment(deployment_id)
    intent = store.load_intent(directory)
    integration = store.load_platform_integration(directory)
    integration_input = read_private_json(
        directory / INTEGRATION_INPUT_RELATIVE_PATH,
        "Finance infrastructure integration input",
    )
    finance_request = read_private_json(
        directory / _HANDOFF_REQUEST_RELATIVE_PATH,
        "Finance application handoff request",
    )
    state = apps_platform_repository / ".platform-operator/environments/staging"
    application = state / "applications/finance-assistant"
    current_path = state / "generations/current.v1.json"
    current_before_bytes, current_before_document = _read_external_object(
        current_path,
        "App Platform current generation",
        diagnostics,
    )
    current = cast(
        _CurrentGeneration,
        _model(_CurrentGeneration, current_before_document, "App Platform current generation"),
    )
    _, platform_request = _read_external_object(
        application / "deployments" / deployment_id / "application-handoff-request.v1.json",
        "App Platform deployment handoff request",
        diagnostics,
    )
    _, current_family_document = _read_external_object(
        application / "handoff-families/current.v1.json",
        "App Platform current handoff family",
        diagnostics,
    )
    family = cast(
        _HandoffFamily,
        _model(_HandoffFamily, current_family_document, "App Platform current handoff family"),
    )
    family_directory = (
        application / "handoff-families" / family.handoff_digest.removeprefix("sha256:")
    )
    _, immutable_family_document = _read_external_object(
        family_directory / "handoff.v1.json",
        "App Platform immutable handoff family",
        diagnostics,
    )
    _, attachment_document = _read_external_object(
        family_directory / "application-attachment-bundle.v3.json",
        "App Platform Application Attachment Bundle",
        diagnostics,
    )
    _, registration_intent_document = _read_external_object(
        family_directory / "registration-intent.v3.json",
        "App Platform Registration Intent",
        diagnostics,
    )
    bundle = cast(
        _AttachmentBundle,
        _model(
            _AttachmentBundle,
            attachment_document,
            "App Platform Application Attachment Bundle",
        ),
    )
    registration_intent = cast(
        _RegistrationIntent,
        _model(
            _RegistrationIntent,
            registration_intent_document,
            "App Platform Registration Intent",
        ),
    )
    registration_path = (
        application
        / "handoffs"
        / (
            f"{current.generation_digest.removeprefix('sha256:')}."
            f"{intent.attachment_revision}.v1.json"
        )
    )
    _, registration_document = _read_external_object(
        registration_path,
        "App Platform registration record",
        diagnostics,
    )
    registration = cast(
        _RegistrationRecord,
        _model(_RegistrationRecord, registration_document, "App Platform registration record"),
    )
    generation_key = current.generation_digest.removeprefix("sha256:")
    _, provider_document = _read_external_object(
        state / "generations" / f"{generation_key}.provider.v1.json",
        "App Platform provider generation",
        diagnostics,
    )
    provider = cast(
        _ProviderGeneration,
        _model(_ProviderGeneration, provider_document, "App Platform provider generation"),
    )
    _, proposal = _read_external_object(
        state / "generations" / f"{generation_key}.proposal.v1.json",
        "App Platform generation proposal",
        diagnostics,
    )
    current_after_bytes, _ = _read_external_object(
        current_path,
        "App Platform current generation reread",
        diagnostics,
    )
    if current_before_bytes != current_after_bytes:
        raise RegistrationVerificationError("App Platform active generation changed during verify")

    request_root = _mapping(finance_request.get("root_attachment"), "Finance root attachment")
    request_additional = _sequence(
        finance_request.get("additional_attachments"),
        "Finance additional attachments",
    )
    if len(request_additional) != 1 or not isinstance(request_additional[0], Mapping):
        raise RegistrationVerificationError("Finance additional attachments are invalid")
    expected_root = _expected_target(
        integration_input=integration_input,
        project_id=intent.project_id,
        resource_reference=request_root.get("resource_reference"),
    )
    expected_api = _expected_target(
        integration_input=integration_input,
        project_id=intent.project_id,
        resource_reference=request_additional[0].get("resource_reference"),
    )
    compiled = _mapping(proposal.get("compiled_configuration"), "compiled configuration")
    proposal_route = _one_application(compiled.get("routes"), "compiled Finance route")
    proposal_state = _one_application(
        compiled.get("application_states"),
        "compiled Finance application state",
    )
    proposal_admission = _one_application(
        compiled.get("admission_policies"),
        "compiled Finance admission",
    )
    registration_set = _mapping(proposal.get("registration_set"), "registration set")
    proposed_registration = _one_application(
        registration_set.get("registrations"),
        "proposed Finance registration",
    )
    expected_compiled = _expected_compiled_attachments(bundle, registration_intent)
    proposed_attachments = _sequence(
        proposed_registration.get("attachments"),
        "proposed Finance attachments",
    )
    compiled_attachments = _sequence(
        proposal_route.get("attachments"),
        "compiled Finance attachments",
    )
    expected_revision = (
        f"app-platform-edge-g{registration.registration_generation}-{generation_key[:12]}"
    )
    bindings = {
        "Finance request": finance_request == platform_request,
        "immutable family": immutable_family_document == current_family_document,
        "request digest": family.request_digest == document_digest(finance_request),
        "integration bundle": family.integration_bundle_digest
        == integration.integration_bundle_digest
        == bundle.platform_integration_bundle_digest
        == registration.integration_bundle_digest,
        "attachment bundle digest": family.attachment_bundle_digest
        == document_digest(bundle)
        == registration.attachment_bundle_digest,
        "registration intent digest": family.registration_intent_digest
        == document_digest(registration_intent),
        "source revision": bundle.application_source_revision
        == registration.application_source_revision
        == intent.application_source_revision,
        "attachment revision": bundle.attachment_revision
        == registration.attachment_revision
        == intent.attachment_revision,
        "root target": bundle.target.model_dump(mode="json") == expected_root,
        "api target": len(bundle.additional_attachments) == 1
        and bundle.additional_attachments[0].target.model_dump(mode="json") == expected_api,
        "catalogue": registration_intent.catalogue_title == finance_request.get("catalogue_title")
        and registration_intent.catalogue_summary == finance_request.get("catalogue_summary")
        and registration_intent.catalogue_visibility == finance_request.get("catalogue_visibility"),
        "generation": compiled.get("generation") == registration.registration_generation,
        "generation digest": compiled.get("generation_digest")
        == registration.registration_generation_digest
        == current.generation_digest
        == provider.generation_digest
        == proposal.get("generation_digest"),
        "active revision": current.revision_name == provider.revision_name == expected_revision,
        "compiled route": proposal_route.get("route_prefix") == "/finance_assistant"
        and sorted(compiled_attachments, key=lambda item: str(item.get("attachment_id")))
        == expected_compiled,
        "proposed registration": proposed_registration.get("lifecycle") == "active"
        and proposed_registration.get("route_prefix") == "/finance_assistant"
        and sorted(proposed_attachments, key=lambda item: str(item.get("attachment_id")))
        == expected_compiled,
        "application state": proposal_state.get("lifecycle") == "active"
        and proposal_state.get("route_prefix") == "/finance_assistant",
        "admission": proposal_admission.get("admission_mode") == "restricted"
        and proposal_admission.get("identity_delivery") == "required",
    }
    failures = sorted(name for name, valid in bindings.items() if not valid)
    if failures:
        raise RegistrationVerificationError(
            f"App Platform registration disagrees: {', '.join(failures)}"
        )
    return RegistrationVerification(
        deployment_id=intent.deployment_id,
        application_source_revision=intent.application_source_revision,
        attachment_revision=intent.attachment_revision,
        handoff_digest=family.handoff_digest,
        generation=registration.registration_generation,
        generation_digest=registration.registration_generation_digest,
        revision_name=current.revision_name,
    )


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deployment-id", required=True)
    parser.add_argument("--apps-platform-repository", type=Path, required=True)
    parser.add_argument("--records-root", type=Path, default=DEFAULT_OPERATOR_RECORDS_ROOT)
    parser.add_argument("--debug", action="store_true")
    selected = parser.parse_args(arguments)
    diagnostics: OperatorDiagnostics | None = None
    try:
        active_diagnostics = OperatorDiagnostics(
            "registration-verify",
            debug=debug_enabled(selected.debug, os.environ),
        )
        diagnostics = active_diagnostics
        result = verify_platform_registration(
            store=OperatorRecordStore(selected.records_root),
            deployment_id=selected.deployment_id,
            apps_platform_repository=selected.apps_platform_repository,
            diagnostics=active_diagnostics,
        )
    except (
        OperatorDiagnosticsError,
        OperatorRecordError,
        RegistrationVerificationError,
        UnexpectedInfrastructureError,
        ValueError,
    ) as error:
        print(f"Finance App Platform registration verification refused: {error}", file=sys.stderr)
        return 2
    except Exception as error:
        if diagnostics is None:
            diagnostics = OperatorDiagnostics("registration-verify")
        unexpected = diagnostics.unexpected("entrypoint", error)
        print(
            f"Finance App Platform registration verification failed: {unexpected}", file=sys.stderr
        )
        return 3
    print(
        json.dumps(
            {
                "application_source_revision": result.application_source_revision,
                "attachment_revision": result.attachment_revision,
                "deployment_id": result.deployment_id,
                "generation": result.generation,
                "generation_digest": result.generation_digest,
                "handoff_digest": result.handoff_digest,
                "operation": "app-platform-registration-verify",
                "revision_name": result.revision_name,
                "status": "verified",
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
