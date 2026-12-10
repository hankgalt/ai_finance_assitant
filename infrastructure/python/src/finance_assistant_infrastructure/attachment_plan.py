"""Offline Terraform qualification for Finance App Platform attachments."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, cast

from finance_assistant_infrastructure.attachments import (
    AttachmentConfiguration,
    AttachmentConfigurationError,
    build_attachment_variables,
    read_json_object,
)
from finance_assistant_infrastructure.operator_diagnostics import record_entrypoint_failure

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_INPUT = (
    REPO_ROOT
    / "backend/data/qualification/deployment/app-platform"
    / "attachment-plan-input.staging.synthetic.v1.json"
)
DEFAULT_TERRAFORM_ROOT = (
    REPO_ROOT / "infrastructure/terraform/qualification/app-platform-attachments-plan"
)


class AttachmentPlanError(RuntimeError):
    """Raised when qualification input, Terraform execution, or plan posture is invalid."""


class CommandRunner(Protocol):
    """Execute one bounded local Terraform command without exposing provider output."""

    def run(
        self,
        arguments: Sequence[str],
        *,
        cwd: Path,
        environment: Mapping[str, str],
    ) -> str:
        """Execute a bounded argument vector and return captured standard output."""


@dataclass(frozen=True, slots=True)
class SubprocessCommandRunner:
    """Run Terraform with captured output, a deadline, and generic failures."""

    executable: str = "terraform"
    timeout_seconds: int = 180

    def run(
        self,
        arguments: Sequence[str],
        *,
        cwd: Path,
        environment: Mapping[str, str],
    ) -> str:
        """Execute one non-interactive Terraform command without shell expansion."""

        try:
            completed = subprocess.run(
                [self.executable, *arguments],
                cwd=cwd,
                env=dict(environment),
                check=False,
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise AttachmentPlanError("attachment plan did not complete") from error
        if completed.returncode != 0:
            raise AttachmentPlanError("attachment plan failed")
        return completed.stdout


def build_qualification_variables(document: Mapping[str, Any]) -> dict[str, object]:
    """Validate one synthetic qualification envelope and return exact Terraform variables."""

    configuration_value = document.get("configuration")
    integration_value = document.get("infrastructure_integration_input")
    migration_value = document.get("migration_readback")
    if not all(
        isinstance(value, Mapping)
        for value in (
            configuration_value,
            integration_value,
            migration_value,
        )
    ):
        raise AttachmentPlanError("attachment qualification input is incomplete")
    try:
        configuration = AttachmentConfiguration.model_validate(configuration_value)
        return build_attachment_variables(
            configuration,
            cast(Mapping[str, Any], integration_value),
            cast(Mapping[str, Any], migration_value),
        )
    except (AttachmentConfigurationError, ValueError) as error:
        raise AttachmentPlanError("attachment qualification input is invalid") from error


def _write_private_qualification_variables(
    path: Path,
    variables: Mapping[str, object],
) -> None:
    """Create one owner-only temporary Terraform input containing non-secret references.

    ``path`` must not exist and ``variables`` is the already validated synthetic qualification
    mapping. The function creates exactly one mode-0600 JSON file, never overwrites an existing
    path, and reflects neither content nor local paths. Secret Manager resource IDs and positive
    numeric versions are selectors rather than credential payloads; Terraform requires their exact
    values to review the Cloud Run ``secret_key_ref`` posture. Filesystem failure becomes one
    bounded ``AttachmentPlanError`` and leaves no partially authorized provider operation.
    """

    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            # These are non-secret Secret Manager selectors; no credential payload is serialized.
            # codeql[py/clear-text-storage-sensitive-data]
            output.write(json.dumps(variables))
    except OSError as error:
        raise AttachmentPlanError("attachment variables could not be protected") from error


def review_attachment_plan(
    plan: Mapping[str, Any],
    variables: Mapping[str, object],
) -> dict[str, object]:
    """Require the exact mode-aware create-only attachment plan and return a safe summary."""

    changes = plan.get("resource_changes")
    if not isinstance(changes, list):
        raise AttachmentPlanError("Terraform attachment plan has no resource changes")
    expected_counts = {
        "google_cloud_run_v2_service": 2,
        "google_cloud_run_v2_service_iam_member": 4,
        "terraform_data": 1,
    }
    if variables["provider_mode"] == "live":
        expected_counts["google_secret_manager_secret_iam_member"] = 3
    observed: Counter[str] = Counter()
    services: dict[str, Mapping[str, Any]] = {}
    edge_bindings: list[Mapping[str, Any]] = []
    provider_bindings: list[Mapping[str, Any]] = []
    for raw_change in changes:
        if not isinstance(raw_change, Mapping):
            raise AttachmentPlanError("Terraform attachment change is invalid")
        resource_type = raw_change.get("type")
        change = raw_change.get("change")
        if not isinstance(resource_type, str) or not isinstance(change, Mapping):
            raise AttachmentPlanError("Terraform attachment change is incomplete")
        if change.get("actions") != ["create"]:
            raise AttachmentPlanError("Terraform attachment plan must be create-only")
        after = change.get("after")
        if not isinstance(after, Mapping):
            raise AttachmentPlanError("Terraform attachment planned values are unavailable")
        observed[resource_type] += 1
        if resource_type == "google_cloud_run_v2_service":
            name = after.get("name")
            if not isinstance(name, str):
                raise AttachmentPlanError("Terraform attachment service name is unavailable")
            services[name] = cast(Mapping[str, Any], after)
        elif resource_type == "google_cloud_run_v2_service_iam_member":
            edge_bindings.append(cast(Mapping[str, Any], after))
        elif resource_type == "google_secret_manager_secret_iam_member":
            provider_bindings.append(cast(Mapping[str, Any], after))
        elif resource_type != "terraform_data":
            raise AttachmentPlanError("Terraform attachment plan contains an unapproved resource")
    if dict(observed) != expected_counts:
        raise AttachmentPlanError("Terraform attachment resource set differs from policy")
    if set(services) != {"finance-backend", "finance-frontend"}:
        raise AttachmentPlanError("Terraform attachment plan requires exact Finance services")

    expected_caller = cast(Mapping[str, object], variables["platform_identity"])[
        "edge_caller_reference"
    ]
    observed_access = {
        (iam.get("name"), iam.get("role"), iam.get("member")) for iam in edge_bindings
    }
    expected_access = {
        (service, role, expected_caller)
        for service in ("finance-backend", "finance-frontend")
        for role in ("roles/run.invoker", "roles/run.viewer")
    }
    if observed_access != expected_access:
        raise AttachmentPlanError("Terraform attachment edge policy differs from Platform")
    for iam in edge_bindings:
        if iam.get("member") in {"allUsers", "allAuthenticatedUsers"}:
            raise AttachmentPlanError("Terraform attachment plan permits public invocation")
    expected_provider_access: set[tuple[object, object, object]] = set()
    live_runtime = variables.get("live_provider_runtime")
    if isinstance(live_runtime, Mapping):
        expected_provider_access = {
            (
                cast(Mapping[str, object], live_runtime[f"{role}_secret"])["id"],
                "roles/secretmanager.secretAccessor",
                f"serviceAccount:{variables['backend_service_account_email']}",
            )
            for role in ("model", "market", "news")
        }
    observed_provider_access = {
        (iam.get("secret_id"), iam.get("role"), iam.get("member")) for iam in provider_bindings
    }
    if observed_provider_access != expected_provider_access:
        raise AttachmentPlanError("Terraform provider secret policy differs from resolution")
    for name, service in services.items():
        _review_service(name, service, variables)

    return {
        "schema_version": "1",
        "status": "passed",
        "resource_count": sum(observed.values()),
        "resource_type_counts": dict(sorted(observed.items())),
        "services": sorted(services),
        "assertions": {
            "complete_attachment_set": True,
            "finance_owned_services_only": True,
            "immutable_images": True,
            "migration_precondition": True,
            "shared_edge_only": True,
            "exact_edge_caller": True,
            "exact_provider_secret_access": True,
            "independent_identity_verification": True,
            "all_traffic_shared_vpc": True,
            "application_registration": False,
            "platform_state_mutation": False,
            "former_project_operation": False,
            "terraform_apply": False,
        },
    }


def _review_service(
    name: str,
    service: Mapping[str, Any],
    variables: Mapping[str, object],
) -> None:
    """Require exact ingress, identity, image, network, stage, and runtime configuration."""

    expected = {
        "finance-backend": (
            "api",
            "backend",
            variables["backend_image"],
            variables["backend_service_account_email"],
        ),
        "finance-frontend": (
            "web",
            "frontend",
            variables["frontend_image"],
            variables["frontend_service_account_email"],
        ),
    }[name]
    labels = service.get("labels")
    template_items = service.get("template")
    if (
        not isinstance(labels, Mapping)
        or not isinstance(template_items, list)
        or len(template_items) != 1
    ):
        raise AttachmentPlanError("Terraform attachment service structure is invalid")
    template = template_items[0]
    if not isinstance(template, Mapping):
        raise AttachmentPlanError("Terraform attachment template is invalid")
    containers = template.get("containers")
    vpc_items = template.get("vpc_access")
    annotations = service.get("annotations")
    if not isinstance(containers, list) or not isinstance(vpc_items, list) or len(vpc_items) != 1:
        raise AttachmentPlanError("Terraform attachment runtime structure is invalid")
    named = [
        item for item in containers if isinstance(item, Mapping) and item.get("name") == expected[1]
    ]
    if len(named) != 1 or named[0].get("image") != expected[2]:
        raise AttachmentPlanError("Terraform attachment image differs from the selected digest")
    environment = {
        item.get("name"): item.get("value")
        for item in named[0].get("env", [])
        if isinstance(item, Mapping) and isinstance(item.get("value"), str)
    }
    secret_environment: dict[object, tuple[object, object]] = {}
    for item in named[0].get("env", []):
        if not isinstance(item, Mapping) or not isinstance(item.get("name"), str):
            continue
        source = item.get("value_source")
        if not isinstance(source, list) or len(source) != 1 or not isinstance(source[0], Mapping):
            continue
        references = source[0].get("secret_key_ref")
        if not isinstance(references, list) or len(references) != 1:
            continue
        reference = references[0]
        if isinstance(reference, Mapping):
            secret_environment[item["name"]] = (reference.get("secret"), reference.get("version"))
    identity = cast(Mapping[str, object], variables["platform_identity"])
    network = cast(Mapping[str, object], variables["platform_network"])
    runtime_overrides = cast(Mapping[str, object], variables["backend_runtime_overrides"])
    vpc = vpc_items[0]
    interfaces = vpc.get("network_interfaces") if isinstance(vpc, Mapping) else None
    valid = {
        "ingress": service.get("ingress") == "INGRESS_TRAFFIC_INTERNAL_ONLY",
        "default URI enabled": service.get("default_uri_disabled") is False,
        "application label": labels.get("application_id") == "finance-assistant",
        "attachment label": labels.get("attachment") == expected[0],
        "attachment revision": labels.get("attachment-rev")
        == str(variables["attachment_revision"]),
        "environment label": labels.get("environment") == variables["deployment_stage"],
        "managed by": labels.get("managed-by") == "terraform",
        "source label": labels.get("source-revision") == variables["application_source_revision"],
        "state owner": labels.get("state_owner") == "application",
        "tier": labels.get("tier") == expected[1],
        "service account": template.get("service_account") == expected[3],
        "identity issuer": environment.get("AIFA_APP_PLATFORM_ISSUER") == identity["issuer"],
        "identity audience": environment.get("AIFA_APP_PLATFORM_AUDIENCE") == identity["audience"],
        "platform audience environment": environment.get("APP_PLATFORM_ASSERTION_AUDIENCE")
        == identity["audience"],
        "platform audience annotation": isinstance(annotations, Mapping)
        and annotations.get("comfforts.com/identity-audience") == identity["audience"],
        "identity JWKS": environment.get("AIFA_APP_PLATFORM_JWKS_URI") == identity["jwks_uri"],
        "provider literals": name != "finance-backend"
        or all(
            environment.get(key) == value
            for key, value in cast(
                Mapping[str, str], variables["provider_literal_environment"]
            ).items()
        ),
        "provider secrets": _planned_provider_secret_environment(
            name,
            secret_environment,
            variables,
        ),
        "runtime overrides": name != "finance-backend"
        or all(environment.get(key) == value for key, value in runtime_overrides.items()),
        "VPC egress": isinstance(vpc, Mapping) and vpc.get("egress") == "ALL_TRAFFIC",
        "VPC interface": isinstance(interfaces, list)
        and len(interfaces) == 1
        and isinstance(interfaces[0], Mapping)
        and interfaces[0].get("network") == network["network_reference"]
        and interfaces[0].get("subnetwork") == network["subnetwork_reference"],
    }
    failures = sorted(key for key, value in valid.items() if not value)
    if failures:
        raise AttachmentPlanError(f"Terraform {name} posture differs: {', '.join(failures)}")


def _planned_provider_secret_environment(
    service_name: str,
    environment: Mapping[object, tuple[object, object]],
    variables: Mapping[str, object],
) -> bool:
    """Match backend-only provider secret references to the immutable live projection.

    The decoded planned service environment and already validated Terraform variables are the only
    inputs. Frontend and credential-free plans must contain no provider secret references; a live
    backend must contain the model, selected-market, and news names bound to exact IDs and positive
    numeric versions. Qdrant and unrelated non-provider entries are ignored by this focused helper.
    It performs no file, provider, credential, payload, Terraform, or mutation operation.
    """

    provider_names = {
        "AIFA_OPENAI_API_KEY",
        "AIFA_ALPHA_VANTAGE_API_KEY",
        "AIFA_MASSIVE_API_KEY",
        "AIFA_TAVILY_API_KEY",
    }
    observed = {key: value for key, value in environment.items() if key in provider_names}
    runtime = variables.get("live_provider_runtime")
    if service_name != "finance-backend" or not isinstance(runtime, Mapping):
        return not observed
    expected = {
        binding["environment_variable"]: (binding["id"], binding["version"])
        for role in ("model", "market", "news")
        if isinstance(binding := runtime.get(f"{role}_secret"), Mapping)
    }
    return observed == expected and len(expected) == 3


def qualify_attachment_plan(
    *,
    input_path: Path = DEFAULT_INPUT,
    terraform_root: Path = DEFAULT_TERRAFORM_ROOT,
    runner: CommandRunner | None = None,
) -> dict[str, object]:
    """Compile, review, and reduce one refresh-free plan without provider access or retention.

    The validated synthetic input is written only to an owner-readable temporary file, Terraform
    runs with its backend and refresh disabled, and the plan is reduced to the bounded policy
    summary returned to the caller. The temporary tree is removed on success or failure. Invalid
    input, local execution failure, malformed plan output, or policy drift raises a bounded
    ``AttachmentPlanError``; this function never applies Terraform or reads provider state.
    """

    variables = build_qualification_variables(
        read_json_object(input_path, "attachment qualification input")
    )
    selected_runner = runner or SubprocessCommandRunner()
    environment = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": os.environ.get("HOME", ""),
        "TF_IN_AUTOMATION": "1",
        "TF_INPUT": "0",
        "GOOGLE_OAUTH_ACCESS_TOKEN": "credential-free-plan-only",
    }
    with tempfile.TemporaryDirectory(prefix="aifa-attachment-plan-") as temporary:
        root = Path(temporary)
        variable_file = root / "variables.tfvars.json"
        plan_file = root / "attachments.tfplan"
        _write_private_qualification_variables(variable_file, variables)
        selected_runner.run(
            ["init", "-backend=false", "-input=false"], cwd=terraform_root, environment=environment
        )
        selected_runner.run(
            [
                "plan",
                "-refresh=false",
                "-input=false",
                "-lock=false",
                f"-var-file={variable_file}",
                f"-out={plan_file}",
            ],
            cwd=terraform_root,
            environment=environment,
        )
        plan = _decode_plan(
            selected_runner.run(
                ["show", "-json", str(plan_file)],
                cwd=terraform_root,
                environment=environment,
            )
        )
        return review_attachment_plan(plan, variables)


def _decode_plan(value: str) -> dict[str, Any]:
    """Decode one in-memory Terraform plan JSON object with generic failure text."""

    try:
        document = json.loads(value)
    except json.JSONDecodeError as error:
        raise AttachmentPlanError("Terraform attachment plan JSON is invalid") from error
    if not isinstance(document, dict):
        raise AttachmentPlanError("Terraform attachment plan JSON must be one object")
    return cast(dict[str, Any], document)


def main(argv: Sequence[str] | None = None) -> int:
    """Run mode-aware attachment qualification and emit only the safe summary.

    Returns ``0`` on success and ``2`` after printing a bounded refusal for an expected
    failure. An exception that no boundary classified reaches the final safety net, which
    records it once and prints only its safe diagnostic ID, then returns ``3``.
    ``KeyboardInterrupt`` and ``SystemExit`` propagate unchanged.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--terraform-root", type=Path, default=DEFAULT_TERRAFORM_ROOT)
    arguments = parser.parse_args(argv)
    try:
        summary = qualify_attachment_plan(
            input_path=arguments.input,
            terraform_root=arguments.terraform_root,
        )
    except (AttachmentConfigurationError, AttachmentPlanError) as error:
        print(f"Finance attachment qualification refused: {error}", file=sys.stderr)
        return 2
    except Exception as error:
        unexpected = record_entrypoint_failure("attachment-qualification", error)
        print(f"Finance attachment qualification failed: {unexpected}", file=sys.stderr)
        return 3
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
