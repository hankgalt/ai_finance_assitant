"""All-or-none Google Cloud Run readback for Finance App Platform attachments."""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol, cast
from urllib.parse import urlsplit

from finance_assistant_infrastructure.attachments import (
    AttachmentConfiguration,
    AttachmentConfigurationError,
    AttachmentTargetReadback,
    FinanceAttachmentReadback,
    utc_timestamp,
)
from finance_assistant_infrastructure.integration_input import (
    FinanceInfrastructureIntegrationInput,
)
from finance_assistant_infrastructure.operator_diagnostics import OperatorDiagnostics


class CloudRunReadbackError(RuntimeError):
    """Raised when provider state is missing, malformed, partial, or policy-incompatible."""


class CommandRunner(Protocol):
    """Execute one bounded gcloud read-only command and return decoded JSON text."""

    def run(self, arguments: Sequence[str]) -> str:
        """Execute one argument vector without shell expansion or mutation."""


@dataclass(frozen=True, slots=True)
class SubprocessCommandRunner:
    """Run gcloud read-only commands with captured output and generic failures."""

    executable: str = "gcloud"
    timeout_seconds: int = 60
    diagnostics: OperatorDiagnostics | None = None

    def run(self, arguments: Sequence[str]) -> str:
        """Execute one non-interactive gcloud command without reflecting provider output."""

        try:
            completed = subprocess.run(
                [self.executable, *arguments],
                check=False,
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            if self.diagnostics is not None:
                raise self.diagnostics.unexpected("execute-command", error) from error
            raise CloudRunReadbackError("Cloud Run readback did not complete") from error
        except Exception as error:
            if self.diagnostics is None:
                raise
            raise self.diagnostics.unexpected("execute-command", error) from error
        if completed.returncode != 0:
            if self.diagnostics is not None:
                self.diagnostics.provider_failure(
                    "execute-command",
                    returncode=completed.returncode,
                    stdout=completed.stdout,
                    stderr=completed.stderr,
                )
            raise CloudRunReadbackError("Cloud Run readback failed")
        return completed.stdout


@dataclass(frozen=True, slots=True)
class ProviderTargetDocuments:
    """Ephemeral service and IAM documents for one target; never a retained artifact."""

    service: Mapping[str, Any]
    iam_policy: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class CompleteAttachmentPosture:
    """Fresh complete-set provider documents and their normalized validated readback."""

    readback: FinanceAttachmentReadback
    provider_documents: Mapping[str, ProviderTargetDocuments]


class GcloudCloudRunProvider:
    """Read exact Cloud Run service and IAM documents through bounded gcloud commands."""

    def __init__(self, runner: CommandRunner | None = None) -> None:
        """Select a supplied deterministic runner or the bounded subprocess runner."""

        self._runner = runner or SubprocessCommandRunner()

    def read_target(
        self,
        *,
        service_name: str,
        project_id: str,
        region: str,
    ) -> ProviderTargetDocuments:
        """Read one service and IAM policy without changing provider configuration or state."""

        common = [
            service_name,
            f"--project={project_id}",
            f"--region={region}",
            "--platform=managed",
            "--format=json",
        ]
        service = _json_object(
            self._runner.run(["run", "services", "describe", *common]),
            "Cloud Run service readback",
        )
        policy = _json_object(
            self._runner.run(["run", "services", "get-iam-policy", *common]),
            "Cloud Run IAM readback",
        )
        return ProviderTargetDocuments(service=service, iam_policy=policy)


def read_complete_attachment_posture(
    *,
    configuration: AttachmentConfiguration,
    integration: FinanceInfrastructureIntegrationInput,
    provider: GcloudCloudRunProvider,
    observed_at: datetime,
) -> CompleteAttachmentPosture:
    """Freshly read and validate the all-or-none Finance ``api`` and ``web`` target set.

    The provider performs four read-only gcloud calls: service and IAM-policy readback for each
    exact Finance service. Compilation rejects partial, stale, public, unready, misrouted,
    incorrectly imaged, or incorrectly networked targets before a normalized result is returned.
    Raw provider documents remain ephemeral and are never written by this function.
    """

    documents = {
        "api": provider.read_target(
            service_name="finance-backend",
            project_id=configuration.project_id,
            region=configuration.region,
        ),
        "web": provider.read_target(
            service_name="finance-frontend",
            project_id=configuration.project_id,
            region=configuration.region,
        ),
    }
    return CompleteAttachmentPosture(
        readback=compile_attachment_readback(
            configuration,
            integration,
            documents,
            observed_at=observed_at,
        ),
        provider_documents=documents,
    )


def _json_object(value: str, description: str) -> dict[str, Any]:
    """Decode one provider response in memory and reject non-object content generically."""

    try:
        document = json.loads(value)
    except json.JSONDecodeError as error:
        raise CloudRunReadbackError(f"{description} is invalid") from error
    if not isinstance(document, dict):
        raise CloudRunReadbackError(f"{description} must be one object")
    return cast(dict[str, Any], document)


def _mapping(value: object, description: str) -> Mapping[str, Any]:
    """Return one mapping or raise a stable readback error."""

    if not isinstance(value, Mapping):
        raise CloudRunReadbackError(f"{description} is unavailable")
    return cast(Mapping[str, Any], value)


def _sequence(value: object, description: str) -> Sequence[object]:
    """Return one non-string sequence or raise a stable readback error."""

    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        raise CloudRunReadbackError(f"{description} is unavailable")
    return value


def _service_template(document: Mapping[str, Any]) -> Mapping[str, Any]:
    """Return the v2 or Knative service template mapping."""

    if isinstance(document.get("template"), Mapping):
        return cast(Mapping[str, Any], document["template"])
    spec = _mapping(document.get("spec"), "Cloud Run service spec")
    template = _mapping(spec.get("template"), "Cloud Run service template")
    return _mapping(template.get("spec"), "Cloud Run service template spec")


def _service_annotations(document: Mapping[str, Any]) -> Mapping[str, Any]:
    """Return v2 or Knative service-level annotations."""

    if isinstance(document.get("annotations"), Mapping):
        return cast(Mapping[str, Any], document["annotations"])
    metadata = _mapping(document.get("metadata"), "Cloud Run service metadata")
    return _mapping(metadata.get("annotations"), "Cloud Run service annotations")


def _service_labels(document: Mapping[str, Any]) -> Mapping[str, Any]:
    """Return v2 or Knative service labels."""

    if isinstance(document.get("labels"), Mapping):
        return cast(Mapping[str, Any], document["labels"])
    metadata = _mapping(document.get("metadata"), "Cloud Run service metadata")
    return _mapping(metadata.get("labels"), "Cloud Run service labels")


def _service_identity(
    document: Mapping[str, Any],
    template: Mapping[str, Any],
) -> tuple[str, str | None]:
    """Return the service account and optional full provider resource name."""

    service_account = template.get("serviceAccount") or template.get("serviceAccountName")
    if not isinstance(service_account, str):
        raise CloudRunReadbackError("Cloud Run service account is unavailable")
    name = document.get("name")
    if name is not None and not isinstance(name, str):
        raise CloudRunReadbackError("Cloud Run resource name is invalid")
    return service_account, name


def _container(
    template: Mapping[str, Any],
    container_name: str,
) -> Mapping[str, Any]:
    """Return exactly one named container from a Cloud Run template."""

    matches = [
        _mapping(item, "Cloud Run container")
        for item in _sequence(template.get("containers"), "Cloud Run containers")
        if isinstance(item, Mapping) and item.get("name") == container_name
    ]
    if len(matches) != 1:
        raise CloudRunReadbackError(f"Cloud Run {container_name} container is unavailable")
    return matches[0]


def environment_variable_names(
    document: Mapping[str, Any],
    *,
    container_name: str,
) -> frozenset[str]:
    """Return only unique environment-variable names for one exact Cloud Run container.

    The read-only helper accepts the same v2 or Knative service document as target compilation,
    validates every environment entry name, and deliberately ignores literal and secret-backed
    values. It is suitable for ephemeral qualification policy checks but must not be used to infer
    that a referenced secret exists, is enabled, or contains an acceptable value.
    """

    container = _container(_service_template(document), container_name)
    result: set[str] = set()
    for item in _sequence(container.get("env", []), "Cloud Run environment"):
        environment = _mapping(item, "Cloud Run environment entry")
        name = environment.get("name")
        if not isinstance(name, str) or not name or name in result:
            raise CloudRunReadbackError("Cloud Run environment name is invalid")
        result.add(name)
    return frozenset(result)


def _environment(container: Mapping[str, Any]) -> dict[str, str]:
    """Return non-secret literal environment values while excluding secret references."""

    result: dict[str, str] = {}
    for item in _sequence(container.get("env", []), "Cloud Run environment"):
        env = _mapping(item, "Cloud Run environment entry")
        name = env.get("name")
        value = env.get("value")
        if isinstance(name, str) and isinstance(value, str):
            result[name] = value
    return result


def _network(
    document: Mapping[str, Any],
    template: Mapping[str, Any],
) -> tuple[str, str, str]:
    """Return exact v2 or Knative direct-VPC network, subnet, and egress values."""

    vpc_access = template.get("vpcAccess")
    if isinstance(vpc_access, Mapping):
        interfaces = _sequence(vpc_access.get("networkInterfaces"), "Cloud Run network interfaces")
        if len(interfaces) != 1:
            raise CloudRunReadbackError("Cloud Run requires exactly one network interface")
        interface = _mapping(interfaces[0], "Cloud Run network interface")
        network = interface.get("network")
        subnetwork = interface.get("subnetwork")
        egress = vpc_access.get("egress")
    else:
        spec = _mapping(document.get("spec"), "Cloud Run service spec")
        template_wrapper = _mapping(spec.get("template"), "Cloud Run service template")
        metadata = _mapping(template_wrapper.get("metadata"), "Cloud Run template metadata")
        annotations = _mapping(metadata.get("annotations"), "Cloud Run template annotations")
        raw_interfaces = annotations.get("run.googleapis.com/network-interfaces")
        if not isinstance(raw_interfaces, str):
            raise CloudRunReadbackError("Cloud Run network interfaces are unavailable")
        try:
            interfaces = json.loads(raw_interfaces)
        except json.JSONDecodeError as error:
            raise CloudRunReadbackError("Cloud Run network interfaces are invalid") from error
        if not isinstance(interfaces, list) or len(interfaces) != 1:
            raise CloudRunReadbackError("Cloud Run requires exactly one network interface")
        interface = _mapping(interfaces[0], "Cloud Run network interface")
        network = interface.get("network")
        subnetwork = interface.get("subnetwork")
        egress = annotations.get("run.googleapis.com/vpc-access-egress")
    if not all(isinstance(value, str) for value in (network, subnetwork, egress)):
        raise CloudRunReadbackError("Cloud Run network posture is unavailable")
    return cast(str, network), cast(str, subnetwork), cast(str, egress)


def _ready_revision(document: Mapping[str, Any]) -> str:
    """Return the latest ready revision only when the provider reports Ready true/succeeded."""

    terminal = document.get("terminalCondition")
    if isinstance(terminal, Mapping):
        ready = terminal.get("state") == "CONDITION_SUCCEEDED"
        revision = document.get("latestReadyRevision")
    else:
        status = _mapping(document.get("status"), "Cloud Run status")
        conditions = _sequence(status.get("conditions"), "Cloud Run conditions")
        ready = any(
            isinstance(item, Mapping)
            and item.get("type") == "Ready"
            and item.get("status") == "True"
            for item in conditions
        )
        revision = status.get("latestReadyRevisionName")
    if not ready or not isinstance(revision, str) or not revision:
        raise CloudRunReadbackError("Cloud Run target is not Ready")
    return revision


def _private_edge_access(policy: Mapping[str, Any], expected_caller: str) -> None:
    """Require exact viewer/invoker edge access and prohibit broad principals in all bindings."""

    edge_members: dict[str, list[str]] = {
        "roles/run.invoker": [],
        "roles/run.viewer": [],
    }
    broad = {"allUsers", "allAuthenticatedUsers"}
    for item in _sequence(policy.get("bindings", []), "Cloud Run IAM bindings"):
        binding = _mapping(item, "Cloud Run IAM binding")
        members = _sequence(binding.get("members", []), "Cloud Run IAM members")
        strings = [member for member in members if isinstance(member, str)]
        if len(strings) != len(members) or broad.intersection(strings):
            raise CloudRunReadbackError("Cloud Run IAM contains a public or invalid member")
        role = binding.get("role")
        if isinstance(role, str) and role in edge_members:
            edge_members[role].extend(strings)
    if any(members != [expected_caller] for members in edge_members.values()):
        raise CloudRunReadbackError("Cloud Run edge grants do not match the Platform edge")


_RUN_APP_HOST_PATTERN = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+run\.app")


def _normalize_ingress(document: Mapping[str, Any]) -> str:
    """Require internal ingress while retaining the URI used by Shared Edge."""

    ingress = document.get("ingress")
    disabled = document.get("defaultUriDisabled")
    if ingress is None or disabled is None:
        metadata = _mapping(document.get("metadata"), "Cloud Run service metadata")
        annotations = _mapping(metadata.get("annotations"), "Cloud Run service annotations")
        ingress = annotations.get("run.googleapis.com/ingress")
        disabled = annotations.get("run.googleapis.com/default-url-disabled") == "true"
    valid_ingress = ingress in {
        "INGRESS_TRAFFIC_INTERNAL_ONLY",
        "internal",
    }
    if not valid_ingress:
        raise CloudRunReadbackError("Cloud Run target is not restricted to the shared edge")
    if disabled is not False:
        raise CloudRunReadbackError("Cloud Run default target URI is disabled")
    return "shared_edge_only"


def target_uri(document: Mapping[str, Any]) -> str:
    """Return one validated provider-derived HTTPS ``run.app`` URI.

    Callers may use the URI only for ephemeral direct-origin denial probes. It is not an
    application-owned identifier, handoff input, or retained qualification field.
    """

    uri = document.get("uri")
    if uri is None:
        status = document.get("status")
        uri = status.get("url") if isinstance(status, Mapping) else None
    if not isinstance(uri, str):
        raise CloudRunReadbackError("Cloud Run target URI is unavailable")
    try:
        parsed = urlsplit(uri)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as error:
        raise CloudRunReadbackError("Cloud Run target URI is invalid") from error
    if not (
        parsed.scheme == "https"
        and isinstance(hostname, str)
        and _RUN_APP_HOST_PATTERN.fullmatch(hostname) is not None
        and parsed.username is None
        and parsed.password is None
        and port is None
        and parsed.path == ""
        and not parsed.query
        and not parsed.fragment
    ):
        raise CloudRunReadbackError("Cloud Run target URI is invalid")
    return uri


def compile_attachment_readback(
    configuration: AttachmentConfiguration,
    integration: FinanceInfrastructureIntegrationInput,
    provider_documents: Mapping[str, ProviderTargetDocuments],
    *,
    observed_at: datetime,
) -> FinanceAttachmentReadback:
    """Validate both targets and return one complete canonical readback or nothing.

    Exactly ``api`` and ``web`` must be supplied. Each provider service and IAM policy is checked
    against project, region, source, image, identity, network, readiness, ingress, and caller
    posture. A failure raises before a partial document exists. Raw provider documents are not
    included in the result and no provider, Terraform, credential, or mutation call occurs here.
    """

    if set(provider_documents) != {"api", "web"}:
        raise CloudRunReadbackError("provider readback requires exactly api and web targets")
    if (
        integration.application_project.project_id != configuration.project_id
        or integration.application_project.project_number != configuration.project_number
        or integration.network.region != configuration.region
    ):
        raise CloudRunReadbackError("integration scope does not match attachment configuration")
    targets = tuple(
        _compile_target(
            attachment_id,
            configuration,
            integration,
            provider_documents[attachment_id],
        )
        for attachment_id in ("api", "web")
    )
    try:
        return FinanceAttachmentReadback(
            platform_environment=integration.environment,
            application_source_revision=configuration.application_source_revision,
            attachment_revision=configuration.attachment_revision,
            integration_bundle_digest=integration.integration_bundle_digest,
            observed_at=utc_timestamp(observed_at),
            targets=cast(tuple[AttachmentTargetReadback, AttachmentTargetReadback], targets),
        )
    except (AttachmentConfigurationError, ValueError) as error:
        raise CloudRunReadbackError("complete attachment readback is invalid") from error


def _compile_target(
    attachment_id: str,
    configuration: AttachmentConfiguration,
    integration: FinanceInfrastructureIntegrationInput,
    documents: ProviderTargetDocuments,
) -> AttachmentTargetReadback:
    """Validate one provider target against exact expected Finance and Platform posture."""

    expected = {
        "api": {
            "service": "finance-backend",
            "container": "backend",
            "mount": "/api",
            "forwarding": "strip_application_prefix",
            "identity": configuration.backend_service_account_email,
            "image": configuration.backend_image,
        },
        "web": {
            "service": "finance-frontend",
            "container": "frontend",
            "mount": "/",
            "forwarding": "preserve",
            "identity": configuration.frontend_service_account_email,
            "image": configuration.frontend_image,
        },
    }.get(attachment_id)
    if expected is None:
        raise CloudRunReadbackError("unsupported Finance attachment")

    service = documents.service
    labels = _service_labels(service)
    service_annotations = _service_annotations(service)
    template = _service_template(service)
    service_account, full_name = _service_identity(service, template)
    container = _container(template, expected["container"])
    environment = _environment(container)
    network, subnetwork, egress = _network(service, template)
    latest_revision = _ready_revision(service)
    _normalize_ingress(service)
    target_uri(service)
    _private_edge_access(documents.iam_policy, integration.identity.edge_caller_reference)

    if full_name is not None:
        expected_name = (
            f"projects/{configuration.project_id}/locations/{configuration.region}/services/"
            f"{expected['service']}"
        )
        if full_name != expected_name:
            raise CloudRunReadbackError("Cloud Run resource name does not match Finance ownership")
    else:
        metadata = _mapping(service.get("metadata"), "Cloud Run service metadata")
        if metadata.get("name") != expected["service"]:
            raise CloudRunReadbackError("Cloud Run service name does not match Finance ownership")
        namespace = metadata.get("namespace")
        if namespace is not None and namespace != configuration.project_number:
            raise CloudRunReadbackError("Cloud Run project number does not match Finance ownership")

    expected_values = {
        "application label": labels.get("application_id") == "finance-assistant",
        "attachment label": labels.get("attachment") == attachment_id,
        "attachment revision": labels.get("attachment-rev")
        == str(configuration.attachment_revision),
        "environment label": labels.get("environment") == configuration.deployment_stage,
        "managed by": labels.get("managed-by") == "terraform",
        "source label": labels.get("source-revision") == configuration.application_source_revision,
        "state owner": labels.get("state_owner") == "application",
        "tier": labels.get("tier") == expected["container"],
        "service account": service_account == expected["identity"],
        "image": container.get("image") == expected["image"],
        "network": network == integration.network.network_reference,
        "subnetwork": subnetwork == integration.network.subnetwork_reference,
        "egress": egress in {"ALL_TRAFFIC", "all-traffic", "all"},
        "issuer": environment.get("AIFA_APP_PLATFORM_ISSUER") == integration.identity.issuer,
        "audience": environment.get("AIFA_APP_PLATFORM_AUDIENCE") == integration.identity.audience,
        "platform audience environment": environment.get("APP_PLATFORM_ASSERTION_AUDIENCE")
        == integration.identity.audience,
        "platform audience annotation": service_annotations.get("comfforts.com/identity-audience")
        == integration.identity.audience,
        "JWKS URI": environment.get("AIFA_APP_PLATFORM_JWKS_URI") == integration.identity.jwks_uri,
    }
    failures = sorted(name for name, valid in expected_values.items() if not valid)
    if failures:
        raise CloudRunReadbackError(f"Cloud Run target posture differs: {', '.join(failures)}")

    return AttachmentTargetReadback(
        attachment_id=cast(Any, attachment_id),
        resource_reference=(
            "urn:comfforts:app-platform:gcp:cloud-run:"
            f"{configuration.project_number}:{configuration.region}:{expected['service']}"
        ),
        mount_path=cast(Any, expected["mount"]),
        forwarding_mode=cast(Any, expected["forwarding"]),
        owner_application_id="finance-assistant",
        adapter_kind="gcp-cloud-run-v1",
        application_project_id=configuration.project_id,
        network_reference=integration.network.network_reference,
        subnetwork_reference=integration.network.subnetwork_reference,
        egress_mode="all-traffic",
        ingress_mode="shared_edge_only",
        caller_grant=integration.identity.edge_caller_reference,
        audience="urn:comfforts:app-platform:audience:finance-assistant",
        environment_label=configuration.deployment_stage,
        ready=True,
        public_invoker=False,
        service_account_email=expected["identity"],
        image=expected["image"],
        latest_ready_revision=latest_revision,
    )
