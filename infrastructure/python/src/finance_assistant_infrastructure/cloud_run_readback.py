"""All-or-none Google Cloud Run readback for Finance App Platform attachments."""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol, cast
from urllib.parse import urlsplit

from finance_assistant_infrastructure.attachments import (
    AttachmentConfiguration,
    AttachmentConfigurationError,
    AttachmentProviderSecretReadback,
    AttachmentTargetReadback,
    FinanceAttachmentReadback,
    provider_literal_environment,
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
class ServingRevision:
    """One verified Cloud Run traffic revision and its resolved image references."""

    name: str
    images: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CompleteAttachmentPosture:
    """Fresh complete-set provider documents and their normalized validated readback."""

    readback: FinanceAttachmentReadback
    provider_documents: Mapping[str, ProviderTargetDocuments]
    provider_secret_policies: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)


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

    def read_serving_revision(
        self, *, service_name: str, project_id: str, project_number: str, region: str
    ) -> ServingRevision:
        """Read the exact service and the resolved images of its sole serving revision.

        Callers supply a validated Finance registration target and project. A split,
        incomplete, or mismatched normal traffic assignment cannot identify one deployment.
        Zero-percent tagged revisions do not receive normal traffic. Payloads stay in memory.
        """

        common = [
            f"--project={project_id}",
            f"--region={region}",
            "--platform=managed",
        ]
        service = _json_object(
            self._runner.run(
                [
                    "run",
                    "services",
                    "describe",
                    service_name,
                    *common,
                    "--format=json(metadata.name,metadata.namespace,status.conditions,"
                    "status.latestReadyRevisionName,status.traffic)",
                ]
            ),
            "Cloud Run service readback",
        )
        metadata = _mapping(service.get("metadata"), "Cloud Run service identity")
        if (metadata.get("name"), metadata.get("namespace")) != (service_name, project_number):
            raise CloudRunReadbackError("Cloud Run service identity disagrees with registration")
        _ready_revision(service)
        status = _mapping(service.get("status"), "Cloud Run service status")
        allocations: dict[str, int] = {}
        for item in _sequence(status.get("traffic"), "Cloud Run active traffic"):
            target = _mapping(item, "Cloud Run traffic target")
            percent = target.get("percent", 0)
            if type(percent) is not int or not 0 <= percent <= 100:
                raise CloudRunReadbackError("Cloud Run traffic percentage is invalid")
            if not percent:
                continue
            name = target.get("revisionName")
            if (
                not isinstance(name, str)
                or not name.startswith(f"{service_name}-")
                or re.fullmatch(r"[a-z][a-z0-9-]{1,61}[a-z0-9]", name) is None
            ):
                raise CloudRunReadbackError("Cloud Run traffic revision is invalid")
            allocations[name] = allocations.get(name, 0) + percent
        if len(allocations) != 1 or sum(allocations.values()) != 100:
            raise CloudRunReadbackError("Cloud Run traffic does not select one serving revision")
        name = next(iter(allocations))
        revision = _json_object(
            self._runner.run(
                [
                    "run",
                    "revisions",
                    "describe",
                    name,
                    *common,
                    "--format=json(metadata.name,metadata.namespace,metadata.labels,"
                    "status.containerStatuses)",
                ]
            ),
            "Cloud Run serving revision",
        )
        metadata = _mapping(revision.get("metadata"), "Cloud Run revision identity")
        labels = _mapping(metadata.get("labels"), "Cloud Run revision labels")
        if (metadata.get("name"), metadata.get("namespace")) != (
            name,
            project_number,
        ) or labels.get("serving.knative.dev/service") != service_name:
            raise CloudRunReadbackError("Cloud Run serving revision identity disagrees")
        revision_status = _mapping(revision.get("status"), "Cloud Run revision status")
        containers = _sequence(
            revision_status.get("containerStatuses"), "Cloud Run resolved images"
        )
        images: list[str] = []
        for item in containers:
            image = _mapping(item, "Cloud Run resolved container").get("imageDigest")
            if (
                not isinstance(image, str)
                or re.fullmatch(r"[^\s@]+@sha256:[a-f0-9]{64}", image) is None
            ):
                raise CloudRunReadbackError("Cloud Run serving revision image is unresolved")
            images.append(image)
        if not images:
            raise CloudRunReadbackError("Cloud Run serving revision has no resolved images")
        return ServingRevision(name, tuple(sorted(images)))

    def read_secret_iam_policy(
        self,
        *,
        secret_id: str,
        project_id: str,
    ) -> Mapping[str, Any]:
        """Read one Secret Manager IAM policy without accessing a secret version or payload.

        The validated secret ID and Finance project are passed directly to one bounded, read-only
        gcloud IAM-policy command. The decoded object is returned in memory; it is not persisted or
        logged. Command, provider, timeout, or JSON failures raise a generic readback error and no
        external state is changed.
        """

        return _json_object(
            self._runner.run(
                [
                    "secrets",
                    "get-iam-policy",
                    secret_id,
                    f"--project={project_id}",
                    "--format=json",
                ]
            ),
            "Secret Manager IAM readback",
        )


def read_complete_attachment_posture(
    *,
    configuration: AttachmentConfiguration,
    integration: FinanceInfrastructureIntegrationInput,
    provider: GcloudCloudRunProvider,
    observed_at: datetime,
) -> CompleteAttachmentPosture:
    """Freshly read and validate the all-or-none Finance ``api`` and ``web`` target set.

    The provider reads the service and IAM policy for each exact Finance target. New checkpoint-5
    resolutions also read the three provider-secret IAM policies, never versions or payloads.
    Compilation rejects partial, stale, public, unready, misrouted, incorrectly imaged,
    incorrectly networked, mixed-profile, or wrongly authorized posture before a normalized result
    is returned. Raw provider documents remain ephemeral and are never written by this function.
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
    metadata = configuration.provider_secret_metadata
    secret_policies = (
        {
            role: provider.read_secret_iam_policy(
                secret_id=getattr(metadata, role),
                project_id=configuration.project_id,
            )
            for role in ("model", "market", "news")
        }
        if metadata is not None
        else {}
    )
    return CompleteAttachmentPosture(
        readback=compile_attachment_readback(
            configuration,
            integration,
            documents,
            provider_secret_policies=secret_policies,
            observed_at=observed_at,
        ),
        provider_documents=documents,
        provider_secret_policies=secret_policies,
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


_PROVIDER_LITERAL_NAMES = frozenset(
    {
        "AIFA_PROVIDER_MODE",
        "AIFA_MODEL_MODE",
        "AIFA_MARKET_DATA_PROVIDER",
        "AIFA_ALPHA_VANTAGE_TERMS_APPROVED",
        "AIFA_ALPHA_VANTAGE_ENTITLEMENT",
        "AIFA_MASSIVE_TERMS_APPROVED",
        "AIFA_MASSIVE_ENTITLEMENT",
        "AIFA_MARKET_PROVIDER_REQUEST_BUDGET",
        "AIFA_MARKET_PROVIDER_REQUESTS_PER_MINUTE",
        "AIFA_TAVILY_TERMS_APPROVED",
        "AIFA_TAVILY_ENTITLEMENT",
        "AIFA_NEWS_PROVIDER_REQUEST_BUDGET",
        "AIFA_NEWS_PROVIDER_REQUESTS_PER_MINUTE",
        "AIFA_OPENAI_MODEL",
        "AIFA_OPENAI_TERMS_APPROVED",
        "AIFA_MODEL_REQUEST_BUDGET",
        "AIFA_API_RUN_DEADLINE_SECONDS",
        "AIFA_LOCAL_DEPLOYMENT_AUDIENCE",
        "AIFA_PROVIDER_CACHE_ENABLED",
    }
)
_PROVIDER_SECRET_NAMES = frozenset(
    {
        "AIFA_OPENAI_API_KEY",
        "AIFA_ALPHA_VANTAGE_API_KEY",
        "AIFA_MASSIVE_API_KEY",
        "AIFA_TAVILY_API_KEY",
    }
)


def _provider_environment(
    container: Mapping[str, Any],
    *,
    project_id: str,
    project_number: str,
) -> tuple[dict[str, str], dict[str, tuple[str, str]]]:
    """Extract a closed provider-only literal and secret-reference environment projection.

    The provider container document and selected Finance project identity are inspected entirely in
    memory. Duplicate names, literal provider credentials, cross-project or malformed secret
    references, and entries carrying both a literal and a reference are rejected. Same-project
    fully qualified Secret Manager names are normalized to their ID. The result contains only
    non-secret literals plus secret IDs and exact numeric versions; it never reads or returns a
    payload and performs no external operation.
    """

    literals: dict[str, str] = {}
    secrets: dict[str, tuple[str, str]] = {}
    seen: set[str] = set()
    for raw in _sequence(container.get("env", []), "Cloud Run environment"):
        entry = _mapping(raw, "Cloud Run environment entry")
        name = entry.get("name")
        if not isinstance(name, str) or not name or name in seen:
            raise CloudRunReadbackError("Cloud Run environment name is invalid")
        seen.add(name)
        if (
            name not in _PROVIDER_SECRET_NAMES
            and name != "AIFA_QDRANT_API_KEY"
            and re.fullmatch(r"AIFA_[A-Z0-9_]*(?:API_KEY|TOKEN|SECRET|PASSWORD)", name) is not None
        ):
            raise CloudRunReadbackError("Cloud Run contains an unexpected credential variable")
        if name not in _PROVIDER_LITERAL_NAMES | _PROVIDER_SECRET_NAMES:
            continue
        value = entry.get("value")
        source = entry.get("valueSource") or entry.get("value_source") or entry.get("valueFrom")
        if name in _PROVIDER_LITERAL_NAMES:
            if not isinstance(value, str) or source is not None:
                raise CloudRunReadbackError("Cloud Run provider literal is invalid")
            literals[name] = value
            continue
        if value is not None or not isinstance(source, Mapping):
            raise CloudRunReadbackError("Cloud Run provider secret reference is invalid")
        reference = source.get("secretKeyRef") or source.get("secret_key_ref")
        if not isinstance(reference, Mapping):
            raise CloudRunReadbackError("Cloud Run provider secret reference is invalid")
        secret_id = reference.get("secret") or reference.get("name")
        version = reference.get("version") or reference.get("key")
        if isinstance(secret_id, str) and "/" in secret_id:
            match = re.fullmatch(
                rf"projects/(?:{re.escape(project_id)}|{re.escape(project_number)})/secrets/"
                r"([A-Za-z0-9_-]{1,255})",
                secret_id,
            )
            if match is None:
                raise CloudRunReadbackError("Cloud Run provider secret reference is invalid")
            secret_id = match.group(1)
        if (
            not isinstance(secret_id, str)
            or re.fullmatch(r"[A-Za-z0-9_-]{1,255}", secret_id) is None
            or not isinstance(version, str)
            or re.fullmatch(r"[1-9][0-9]*", version) is None
        ):
            raise CloudRunReadbackError("Cloud Run provider secret reference is invalid")
        secrets[name] = (secret_id, version)
    return literals, secrets


def _provider_secret_access(
    policy: Mapping[str, Any],
    *,
    expected_member: str,
    frontend_member: str,
    required: bool,
) -> bool:
    """Require exact backend-only Secret Manager accessor posture for one provider container.

    The ephemeral policy plus expected backend and prohibited frontend principals are the only
    inputs. Public principals and any unexpected secretAccessor member are rejected. Live mode
    requires exactly the backend member; credential-free mode requires no accessor binding. The
    helper returns the resulting backend-access boolean and performs no provider or mutation call.
    """

    accessor_members: list[str] = []
    for raw in _sequence(policy.get("bindings", []), "Secret Manager IAM bindings"):
        binding = _mapping(raw, "Secret Manager IAM binding")
        members = _sequence(binding.get("members", []), "Secret Manager IAM members")
        if any(member in {"allUsers", "allAuthenticatedUsers"} for member in members):
            raise CloudRunReadbackError("provider secret IAM contains a broad principal")
        if binding.get("role") == "roles/secretmanager.secretAccessor":
            if not all(isinstance(member, str) for member in members):
                raise CloudRunReadbackError("provider secret IAM member is invalid")
            accessor_members.extend(cast(Sequence[str], members))
    expected = [expected_member] if required else []
    if accessor_members != expected or frontend_member in accessor_members:
        raise CloudRunReadbackError("provider secret IAM differs from backend-only policy")
    return required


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
    provider_secret_policies: Mapping[str, Mapping[str, Any]] | None = None,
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
    provider_bindings = _compile_provider_readback(
        configuration,
        provider_documents,
        provider_secret_policies or {},
    )
    try:
        return FinanceAttachmentReadback(
            platform_environment=integration.environment,
            application_source_revision=configuration.application_source_revision,
            attachment_revision=configuration.attachment_revision,
            integration_bundle_digest=integration.integration_bundle_digest,
            provider_mode=configuration.provider_mode,
            model_mode=configuration.model_mode,
            live_provider_capability_activation_digest=(
                configuration.live_provider_capability_activation_digest
            ),
            provider_secret_bindings=provider_bindings,
            observed_at=utc_timestamp(observed_at),
            targets=cast(tuple[AttachmentTargetReadback, AttachmentTargetReadback], targets),
        )
    except (AttachmentConfigurationError, ValueError) as error:
        raise CloudRunReadbackError("complete attachment readback is invalid") from error


def _compile_provider_readback(
    configuration: AttachmentConfiguration,
    provider_documents: Mapping[str, ProviderTargetDocuments],
    secret_policies: Mapping[str, Mapping[str, Any]],
) -> tuple[AttachmentProviderSecretReadback, ...]:
    """Validate the complete backend-only provider projection and return least-data proof.

    The immutable attachment configuration, already fetched Cloud Run documents, and ephemeral
    Secret Manager IAM policies are the only inputs. Historical records without foundation
    provider metadata retain their pre-checkpoint-5 compatibility path. New records require exact
    backend literals, exact live numeric secret references, no frontend provider configuration,
    and all-or-none backend-only accessor grants. The returned tuple contains IDs, selectors, and
    access booleans only; payloads are neither accepted nor emitted. No external call or mutation
    occurs.
    """

    metadata = configuration.provider_secret_metadata
    if metadata is None:
        return ()
    if set(secret_policies) != {"model", "market", "news"}:
        raise CloudRunReadbackError("provider secret readback is incomplete")
    backend = _container(_service_template(provider_documents["api"].service), "backend")
    frontend = _container(_service_template(provider_documents["web"].service), "frontend")
    backend_literals, backend_secrets = _provider_environment(
        backend,
        project_id=configuration.project_id,
        project_number=configuration.project_number,
    )
    frontend_literals, frontend_secrets = _provider_environment(
        frontend,
        project_id=configuration.project_id,
        project_number=configuration.project_number,
    )
    if frontend_literals or frontend_secrets:
        raise CloudRunReadbackError("frontend contains provider configuration")
    if backend_literals != provider_literal_environment(configuration):
        raise CloudRunReadbackError("backend provider literal configuration differs")

    runtime = configuration.live_provider_runtime
    expected_secret_environment = (
        {
            binding.environment_variable: (binding.id, binding.version)
            for binding in (runtime.model_secret, runtime.market_secret, runtime.news_secret)
        }
        if runtime is not None
        else {}
    )
    if backend_secrets != expected_secret_environment:
        raise CloudRunReadbackError("backend provider secret configuration differs")

    expected_member = f"serviceAccount:{configuration.backend_service_account_email}"
    frontend_member = f"serviceAccount:{configuration.frontend_service_account_email}"
    bindings = (
        ("model", metadata.model, runtime.model_secret if runtime is not None else None),
        ("market", metadata.market, runtime.market_secret if runtime is not None else None),
        ("news", metadata.news, runtime.news_secret if runtime is not None else None),
    )
    return tuple(
        AttachmentProviderSecretReadback(
            role=cast(Any, role),
            secret_id=secret_id,
            environment_variable=binding.environment_variable if binding is not None else None,
            version=binding.version if binding is not None else None,
            backend_secret_accessor=_provider_secret_access(
                secret_policies[role],
                expected_member=expected_member,
                frontend_member=frontend_member,
                required=runtime is not None,
            ),
        )
        for role, secret_id, binding in bindings
    )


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
