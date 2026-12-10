"""Credential-free App Platform foundation plan compilation and policy review.

The module validates one non-secret, application-produced Finance infrastructure integration input,
the live-provider configuration contract, derives only Terraform variables owned by Finance, runs a
refresh-disabled Terraform plan, and reduces that plan to a secret-free resource summary. Provider
containers are reviewed as metadata only. The module never imports the application package,
validates the source Platform Integration Bundle, applies Terraform, reads provider or secret state,
accesses Platform State, or retains the binary plan or expanded variables.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, cast

from finance_assistant_infrastructure.deployment_profile import LiveProviderConfiguration
from finance_assistant_infrastructure.integration_input import (
    consume_infrastructure_integration_input,
)
from finance_assistant_infrastructure.operator_diagnostics import record_entrypoint_failure

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_INPUT = (
    REPO_ROOT / "backend/data/qualification/deployment/app-platform/"
    "foundation-plan-input.staging.synthetic.v1.json"
)
DEFAULT_POLICY = REPO_ROOT / "contracts/deployment/app-platform-foundation.v1.json"
DEFAULT_LIVE_PROVIDER_CONFIGURATION = (
    REPO_ROOT / "contracts/deployment/live-provider-configuration.v1.json"
)
DEFAULT_TERRAFORM_ROOT = (
    REPO_ROOT / "infrastructure/terraform/qualification/app-platform-foundation-plan"
)
PROJECT_ID_PATTERN = re.compile(r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
PROJECT_NUMBER_PATTERN = re.compile(r"^[1-9][0-9]{5,18}$")
BILLING_ACCOUNT_PATTERN = re.compile(r"^[0-9A-F]{6}-[0-9A-F]{6}-[0-9A-F]{6}$")


class FoundationPlanError(RuntimeError):
    """Report invalid qualification input, Terraform failure, or policy-plan drift."""


class CommandRunner(Protocol):
    """Execute one bounded local Terraform command without exposing provider output."""

    def run(
        self,
        arguments: Sequence[str],
        *,
        cwd: Path,
        environment: Mapping[str, str],
    ) -> str:
        """Execute one bounded Terraform argument vector and return captured stdout.

        ``cwd`` selects the qualification-only root and ``environment`` supplies the isolated,
        credential-free process context. Implementations must avoid shell expansion, logging, apply,
        and provider-state access. Missing commands, timeouts, nonzero status, or unsafe invocation
        raise ``FoundationPlanError`` without reflecting command output.
        """


@dataclass(frozen=True, slots=True)
class SubprocessCommandRunner:
    """Run local Terraform with captured output, a deadline, and generic failures."""

    executable: str = "terraform"
    timeout_seconds: int = 180

    def run(
        self,
        arguments: Sequence[str],
        *,
        cwd: Path,
        environment: Mapping[str, str],
    ) -> str:
        """Execute one non-interactive command and return stdout.

        Inputs are an allow-listed Terraform argument vector, working directory, and temporary
        credential-free environment. Output is captured in memory. A missing executable, timeout,
        or nonzero exit raises a generic ``FoundationPlanError`` so provider, billing, path, and
        account material cannot flow into logs. The method performs no shell expansion.
        """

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
            raise FoundationPlanError(
                "credential-free Terraform command did not complete"
            ) from error
        if completed.returncode != 0:
            raise FoundationPlanError("credential-free Terraform command failed")
        return completed.stdout


def _json_object(path: Path, description: str) -> dict[str, Any]:
    """Load one UTF-8 JSON object without accepting arrays or malformed content.

    The path and a non-sensitive description are inputs. The returned mapping is mutable only for
    local normalization. Missing, unreadable, malformed, or non-object files raise
    ``FoundationPlanError`` without returning partial content. The function performs only the
    selected local file read; it makes no provider, Terraform, network, or Platform State call.
    """

    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise FoundationPlanError(f"{description} is unavailable or invalid") from error
    if not isinstance(value, dict):
        raise FoundationPlanError(f"{description} must be one JSON object")
    return cast(dict[str, Any], value)


def _json_object_with_digest(path: Path, description: str) -> tuple[dict[str, Any], str]:
    """Load one repository JSON object and return its exact byte digest.

    The selected path and safe description are inputs. A validated object plus the SHA-256 digest
    of its exact bytes is returned. The function reads only that local file and performs no
    Terraform, provider, network, or mutation operation. Missing, symbolic, unreadable, malformed,
    or non-object input raises ``FoundationPlanError`` without reflecting its contents.
    """

    try:
        if path.is_symlink():
            raise FoundationPlanError(f"{description} cannot be a symbolic link")
        contents = path.read_bytes()
        value = json.loads(contents.decode("utf-8"))
    except FoundationPlanError:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise FoundationPlanError(f"{description} is unavailable or invalid") from error
    if not isinstance(value, dict):
        raise FoundationPlanError(f"{description} must be one JSON object")
    return cast(dict[str, Any], value), f"sha256:{hashlib.sha256(contents).hexdigest()}"


def build_foundation_variables(
    plan_input: Mapping[str, Any],
    integration_document: Mapping[str, Any],
    live_provider_configuration_document: Mapping[str, Any],
) -> dict[str, object]:
    """Derive the complete non-secret Terraform interface from validated Finance inputs.

    ``plan_input`` supplies synthetic or operator-selected Finance project, budget, image, and
    repository values. ``integration_document`` is the application-produced projection of a
    separately validated Platform bundle. ``live_provider_configuration_document`` is the closed
    repository contract that owns stable model, market, and news secret IDs. The function validates
    the independently transferred bundle digest, exact application project/region, and provider
    metadata, then returns only Finance Terraform variables. It performs no file, application
    import, provider, Terraform, or network access and raises ``FoundationPlanError`` before
    returning a partial interface.
    """

    expected_digest = plan_input.get("infrastructure_integration_input_digest")
    if not isinstance(expected_digest, str):
        raise FoundationPlanError("foundation input requires an infrastructure input digest")
    try:
        integration_input = consume_infrastructure_integration_input(
            integration_document,
            expected_digest=expected_digest,
        )
    except ValueError as error:
        raise FoundationPlanError(
            "foundation input contains an invalid infrastructure integration input"
        ) from error

    project_id = plan_input.get("project_id")
    project_number = plan_input.get("project_number")
    billing_account_id = plan_input.get("billing_account_id")
    monthly_budget_usd = plan_input.get("monthly_budget_usd")
    if not isinstance(project_id, str) or PROJECT_ID_PATTERN.fullmatch(project_id) is None:
        raise FoundationPlanError("foundation input requires an exact Finance project ID")
    if (
        not isinstance(project_number, str)
        or PROJECT_NUMBER_PATTERN.fullmatch(project_number) is None
    ):
        raise FoundationPlanError("foundation input requires an exact Finance project number")
    if (
        not isinstance(billing_account_id, str)
        or BILLING_ACCOUNT_PATTERN.fullmatch(billing_account_id) is None
    ):
        raise FoundationPlanError("foundation input requires a valid billing account selection")
    if (
        not isinstance(monthly_budget_usd, int)
        or isinstance(monthly_budget_usd, bool)
        or not 1 <= monthly_budget_usd <= 10_000
    ):
        raise FoundationPlanError("foundation input requires a bounded monthly budget")
    if integration_input.environment != "staging":
        raise FoundationPlanError("foundation input requires the staging platform environment")
    if integration_input.application_project.project_id != project_id:
        raise FoundationPlanError("infrastructure input project ID does not match foundation input")
    if integration_input.application_project.project_number != project_number:
        raise FoundationPlanError(
            "infrastructure input project number does not match foundation input"
        )

    try:
        live_provider_configuration = LiveProviderConfiguration.model_validate(
            live_provider_configuration_document
        )
    except ValueError as error:
        raise FoundationPlanError(
            "foundation input contains an invalid live-provider configuration"
        ) from error

    required_strings = {
        key: plan_input.get(key)
        for key in (
            "backend_image",
            "cloud_sql_proxy_image",
            "database_tier",
            "repository",
            "repository_id",
            "repository_owner_id",
            "ref",
        )
    }
    if any(not isinstance(value, str) or not value for value in required_strings.values()):
        raise FoundationPlanError("foundation input is missing a required non-secret selection")

    return {
        "project_id": project_id,
        "project_number": project_number,
        "region": integration_input.network.region,
        "billing_account_id": billing_account_id,
        "monthly_budget_usd": monthly_budget_usd,
        "integration_bundle_digest": integration_input.integration_bundle_digest,
        "platform_network": {
            "host_project_id": integration_input.network.host_project_id,
            "host_project_number": integration_input.network.host_project_number,
            "network_reference": integration_input.network.network_reference,
            "subnetwork_reference": integration_input.network.subnetwork_reference,
            "egress_mode": integration_input.network.egress_mode,
        },
        "live_provider_secret_ids": {
            "market": live_provider_configuration.secrets.market_secret_id,
            "model": live_provider_configuration.secrets.model_secret_id,
            "news": live_provider_configuration.secrets.news_secret_id,
        },
        **required_strings,
    }


def _resource_changes(plan: Mapping[str, Any]) -> tuple[dict[str, Any], ...]:
    """Return normalized managed-resource changes from one Terraform plan document.

    The function accepts decoded ``terraform show -json`` content and returns an immutable tuple of
    resource-change mappings. Missing, malformed, data-source, or empty change sets raise before a
    policy review can pass. It has no side effects or external interactions.
    """

    changes = plan.get("resource_changes")
    if not isinstance(changes, list) or not changes:
        raise FoundationPlanError("Terraform plan contains no reviewable resource changes")
    normalized: list[dict[str, Any]] = []
    for item in changes:
        if not isinstance(item, dict) or item.get("mode", "managed") != "managed":
            raise FoundationPlanError("Terraform plan contains an unsupported resource change")
        normalized.append(cast(dict[str, Any], item))
    return tuple(normalized)


def _walk_strings(value: object) -> tuple[str, ...]:
    """Return every string nested in one JSON-compatible plan value.

    ``value`` may contain mappings, lists, tuples, primitives, or nested combinations. The pure
    recursive traversal preserves encounter order, ignores non-string leaves, returns an immutable
    tuple, and never mutates input, raises for supported JSON-compatible values, or performs
    external access.
    """

    if isinstance(value, str):
        return (value,)
    if isinstance(value, Mapping):
        return tuple(item for nested in value.values() for item in _walk_strings(nested))
    if isinstance(value, (list, tuple)):
        return tuple(item for nested in value for item in _walk_strings(nested))
    return ()


def _nested_values(value: object, key: str) -> tuple[object, ...]:
    """Return every value associated with an exact nested plan key.

    ``value`` is recursively traversed through mappings, lists, and tuples; ``key`` is matched
    literally rather than as a path. Values are returned in encounter order as an immutable tuple.
    The pure helper ignores unsupported leaves, mutates nothing, and performs no external access.
    """

    if isinstance(value, Mapping):
        matches = (value[key],) if key in value else ()
        return matches + tuple(
            item for nested in value.values() for item in _nested_values(nested, key)
        )
    if isinstance(value, (list, tuple)):
        return tuple(item for nested in value for item in _nested_values(nested, key))
    return ()


def _single_resource_values(
    values_by_type: Mapping[str, Sequence[Mapping[str, Any]]],
    resource_type: str,
) -> Mapping[str, Any]:
    """Return the sole planned value object for one topology-defining resource type.

    ``values_by_type`` contains normalized post-plan values and ``resource_type`` selects the
    required family. Exactly one match is an invariant; zero or multiple matches raise
    ``FoundationPlanError`` before topology evidence can pass. The pure helper returns the existing
    mapping without mutation or external access.
    """

    matches = values_by_type.get(resource_type, ())
    if len(matches) != 1:
        raise FoundationPlanError(f"Terraform plan requires exactly one {resource_type} resource")
    return matches[0]


def _review_iam_roles(
    values_by_type: Mapping[str, Sequence[Mapping[str, Any]]],
    policy: Mapping[str, Any],
) -> None:
    """Require exact reviewed IAM role counts for every foundation IAM resource family.

    Planned resource values and the committed policy are the only inputs. Each policy family and
    positive count is validated, planned roles are counted, and any malformed or unequal posture
    raises ``FoundationPlanError``. Success returns ``None``. The deterministic review performs no
    mutation, provider access, logging, or inference beyond the exact role allow-list.
    """

    required_role_counts = policy.get("required_iam_role_counts")
    if not isinstance(required_role_counts, Mapping):
        raise FoundationPlanError("foundation policy IAM role counts are invalid")
    for resource_type, expected_value in required_role_counts.items():
        if not isinstance(resource_type, str) or not isinstance(expected_value, Mapping):
            raise FoundationPlanError("foundation policy IAM role counts are invalid")
        expected: Counter[str] = Counter()
        for role, count in expected_value.items():
            if (
                not isinstance(role, str)
                or not isinstance(count, int)
                or isinstance(count, bool)
                or count < 1
            ):
                raise FoundationPlanError("foundation policy IAM role counts are invalid")
            expected[role] = count
        observed: Counter[str] = Counter()
        for values in values_by_type.get(resource_type, ()):
            role = values.get("role")
            if not isinstance(role, str):
                raise FoundationPlanError("Terraform plan IAM role is unavailable")
            observed[role] += 1
        if observed != expected:
            raise FoundationPlanError("Terraform plan IAM roles differ from the reviewed policy")


def _review_live_provider_secret_metadata(
    values_by_type: Mapping[str, Sequence[Mapping[str, Any]]],
    variables: Mapping[str, object],
) -> None:
    """Require three protected regional provider containers without versions or runtime IAM.

    Planned resource values and the derived variable object are the only inputs. The pure review
    requires exact model, market, and news IDs, Finance staging labels, selected-region replication,
    and deletion protection. It returns no data, mutates nothing, and raises
    ``FoundationPlanError`` before qualification can pass when metadata is missing or drifted.
    Secret payloads, versions, provider state, and runtime access are neither read nor inferred.
    """

    secret_ids = variables.get("live_provider_secret_ids")
    region = variables.get("region")
    if (
        not isinstance(secret_ids, Mapping)
        or set(secret_ids) != {"market", "model", "news"}
        or not isinstance(region, str)
        or any(not isinstance(value, str) for value in secret_ids.values())
        or len(set(secret_ids.values())) != 3
    ):
        raise FoundationPlanError("live-provider secret metadata variables are invalid")
    provider_by_id = {cast(str, value): provider for provider, value in secret_ids.items()}
    planned_by_id = {
        cast(str, values.get("secret_id")): values
        for values in values_by_type.get("google_secret_manager_secret", ())
        if values.get("secret_id") in provider_by_id
    }
    if set(planned_by_id) != set(provider_by_id):
        raise FoundationPlanError("Terraform plan lacks exact live-provider secret metadata")
    for secret_id, provider in provider_by_id.items():
        values = planned_by_id[secret_id]
        expected_labels = {
            "application": "finance-assistant",
            "capability": "live-provider",
            "environment": "staging",
            "managed-by": "terraform",
            "provider-role": provider,
            "state-owner": "application",
        }
        if values.get("deletion_protection") is not True:
            raise FoundationPlanError(
                "live-provider secret metadata must enable deletion protection"
            )
        if values.get("labels") != expected_labels:
            raise FoundationPlanError("live-provider secret metadata labels are invalid")
        if _nested_values(values.get("replication"), "location") != (region,):
            raise FoundationPlanError(
                "live-provider secret metadata must use the selected foundation region"
            )


def review_foundation_plan(
    plan: Mapping[str, Any],
    policy: Mapping[str, Any],
    variables: Mapping[str, object],
) -> dict[str, object]:
    """Enforce the Finance-only foundation plan policy and return a stable summary.

    Inputs are a decoded Terraform plan, the reviewed foundation policy, and variables derived from
    a validated bundle. Every managed resource type, action, project field, and Platform project
    reference is checked. Only exact Shared VPC network/subnet references may name the Platform
    project. The output contains sorted addresses, types, actions, counts, and truthful negative
    claims; it excludes resource values, billing data, identities, plans, and state. Any mismatch
    raises before evidence exists. The function is deterministic and performs no external access.
    """

    allowed_types = policy.get("allowed_resource_types")
    required_types = policy.get("required_resource_types")
    required_type_counts = policy.get("required_resource_type_counts")
    prohibited_types = policy.get("prohibited_resource_types")
    if not all(
        isinstance(value, list) for value in (allowed_types, required_types, prohibited_types)
    ):
        raise FoundationPlanError("foundation policy resource type lists are invalid")
    allowed = {value for value in cast(list[object], allowed_types) if isinstance(value, str)}
    required = {value for value in cast(list[object], required_types) if isinstance(value, str)}
    prohibited = {value for value in cast(list[object], prohibited_types) if isinstance(value, str)}
    if not isinstance(required_type_counts, Mapping) or any(
        not isinstance(resource_type, str)
        or not isinstance(count, int)
        or isinstance(count, bool)
        or count < 1
        for resource_type, count in required_type_counts.items()
    ):
        raise FoundationPlanError("foundation policy resource type counts are invalid")
    expected_counts = cast(Mapping[str, int], required_type_counts)

    project_id = variables.get("project_id")
    platform_network = variables.get("platform_network")
    if not isinstance(project_id, str) or not isinstance(platform_network, Mapping):
        raise FoundationPlanError("foundation variables are incomplete")
    host_project_id = platform_network.get("host_project_id")
    host_project_number = platform_network.get("host_project_number")
    network_reference = platform_network.get("network_reference")
    subnetwork_reference = platform_network.get("subnetwork_reference")
    if not all(
        isinstance(value, str)
        for value in (
            host_project_id,
            host_project_number,
            network_reference,
            subnetwork_reference,
        )
    ):
        raise FoundationPlanError("validated Platform network variables are incomplete")
    allowed_platform_references = {
        cast(str, network_reference),
        cast(str, subnetwork_reference),
        f"https://www.googleapis.com/compute/v1/{network_reference}",
    }

    resources: list[dict[str, object]] = []
    values_by_type: dict[str, list[Mapping[str, Any]]] = {}
    counts: Counter[str] = Counter()
    for resource in _resource_changes(plan):
        address = resource.get("address")
        resource_type = resource.get("type")
        change = resource.get("change")
        if not isinstance(address, str) or not isinstance(resource_type, str):
            raise FoundationPlanError("Terraform plan resource identity is invalid")
        if resource_type not in allowed or resource_type in prohibited:
            raise FoundationPlanError(
                f"Terraform plan contains prohibited resource type {resource_type}"
            )
        if not isinstance(change, Mapping):
            raise FoundationPlanError("Terraform plan resource change is invalid")
        actions = change.get("actions")
        if not isinstance(actions, list) or not actions:
            raise FoundationPlanError("Terraform plan resource actions are invalid")
        if any(action not in {"create", "no-op"} for action in actions):
            raise FoundationPlanError("Terraform plan contains an unsupported resource action")
        after = change.get("after")
        if not isinstance(after, Mapping):
            raise FoundationPlanError("Terraform plan resource values are unavailable")
        resource_project = after.get("project")
        if resource_project is not None and resource_project != project_id:
            raise FoundationPlanError("Terraform plan contains a non-Finance resource project")
        for value in _walk_strings(after):
            if cast(str, host_project_id) in value and value not in allowed_platform_references:
                raise FoundationPlanError(
                    "Terraform plan contains an unapproved Platform reference"
                )
            if cast(str, host_project_number) in value:
                raise FoundationPlanError(
                    "Terraform plan contains an unapproved Platform project-number reference"
                )
        resources.append(
            {
                "address": address,
                "type": resource_type,
                "actions": tuple(cast(list[str], actions)),
            }
        )
        values_by_type.setdefault(resource_type, []).append(cast(Mapping[str, Any], after))
        counts[resource_type] += 1

    missing = sorted(required - counts.keys())
    if missing:
        raise FoundationPlanError(
            f"Terraform plan is missing required Finance resource types: {', '.join(missing)}"
        )
    if dict(counts) != dict(expected_counts):
        raise FoundationPlanError("Terraform plan resource counts differ from the reviewed policy")

    _review_iam_roles(values_by_type, policy)
    _review_live_provider_secret_metadata(values_by_type, variables)

    state_bucket = _single_resource_values(values_by_type, "google_storage_bucket")
    if state_bucket.get("force_destroy") is not False:
        raise FoundationPlanError("the Terraform state bucket must refuse force destroy")
    if state_bucket.get("public_access_prevention") != "enforced":
        raise FoundationPlanError(
            "the Terraform state bucket must enforce public-access prevention"
        )
    if state_bucket.get("uniform_bucket_level_access") is not True:
        raise FoundationPlanError("the Terraform state bucket must use uniform access")
    if _nested_values(state_bucket, "enabled") != (True,):
        raise FoundationPlanError("the Terraform state bucket must enable versioning")
    if _nested_values(state_bucket, "retention_duration_seconds") != (604800,):
        raise FoundationPlanError("the Terraform state bucket must retain soft-deleted objects")

    registry = _single_resource_values(
        values_by_type,
        "google_artifact_registry_repository",
    )
    if registry.get("deletion_policy") != "ABANDON":
        raise FoundationPlanError("the Finance image registry must retain protected content")
    if _nested_values(registry, "immutable_tags") != (True,):
        raise FoundationPlanError("the Finance image registry must enforce immutable tags")

    sql_instance = _single_resource_values(
        values_by_type,
        "google_sql_database_instance",
    )
    if _nested_values(sql_instance, "ipv4_enabled") != (False,):
        raise FoundationPlanError("Cloud SQL must disable public IPv4")
    if _nested_values(sql_instance, "ssl_mode") != ("ENCRYPTED_ONLY",):
        raise FoundationPlanError("Cloud SQL must require TLS for every database connection")
    if _nested_values(sql_instance, "psc_enabled") != (True,):
        raise FoundationPlanError("Cloud SQL must enable Private Service Connect")
    allowed_consumers = _nested_values(sql_instance, "allowed_consumer_projects")
    project_number = variables.get("project_number")
    if allowed_consumers != ([project_number],):
        raise FoundationPlanError("Cloud SQL PSC must allow only the Finance project")

    address = _single_resource_values(values_by_type, "google_compute_address")
    if address.get("address_type") != "INTERNAL":
        raise FoundationPlanError("the Finance PSC address must be internal")
    if address.get("subnetwork") != subnetwork_reference:
        raise FoundationPlanError("the Finance PSC address must use the bundle subnet")

    forwarding_rule = _single_resource_values(
        values_by_type,
        "google_compute_forwarding_rule",
    )
    if forwarding_rule.get("network") != network_reference:
        raise FoundationPlanError("the Finance PSC endpoint must use the bundle network")
    if forwarding_rule.get("subnetwork") != subnetwork_reference:
        raise FoundationPlanError("the Finance PSC endpoint must use the bundle subnet")
    if forwarding_rule.get("allow_psc_global_access") is not True:
        raise FoundationPlanError("the Finance PSC endpoint must enable global access")

    dns_zone = _single_resource_values(values_by_type, "google_dns_managed_zone")
    expected_network_url = f"https://www.googleapis.com/compute/v1/{network_reference}"
    if dns_zone.get("visibility") != "private":
        raise FoundationPlanError("the Finance database DNS zone must be private")
    if _nested_values(dns_zone, "network_url") != (expected_network_url,):
        raise FoundationPlanError(
            "the Finance private DNS zone must bind only to the bundle network"
        )

    dns_record = _single_resource_values(values_by_type, "google_dns_record_set")
    if dns_record.get("type") != "A":
        raise FoundationPlanError("the Finance database DNS record must be an A record")

    return {
        "schema_version": "1",
        "status": "passed",
        "environment": "staging",
        "topology": "manual_private_service_connect_endpoint",
        "resource_count": len(resources),
        "resource_type_counts": dict(sorted(counts.items())),
        "resources": sorted(resources, key=lambda item: cast(str, item["address"])),
        "assertions": {
            "finance_owned_resources_only": True,
            "exact_bundle_network_references_only": True,
            "platform_state_mutation": False,
            "cloud_run_attachment_services": False,
            "application_registration": False,
            "public_dns_or_oauth": False,
            "former_project_cleanup": False,
            "secret_payloads": False,
            "live_provider_secret_metadata": True,
            "reviewed_iam_roles": True,
            "protected_state_and_registry": True,
            "database_tls_required": True,
            "terraform_apply": False,
        },
    }


def qualify_foundation_plan(
    *,
    input_path: Path,
    policy_path: Path,
    terraform_root: Path,
    runner: CommandRunner,
) -> dict[str, object]:
    """Compile, plan, review, and summarize the credential-free foundation.

    Paths select committed non-secret fixtures, policy, and the qualification-only Terraform root;
    ``runner`` supplies the local command adapter. The function validates the application-produced
    infrastructure document before writing a mode-0600 variables file inside a mode-0700 temporary
    directory, initializes an isolated Terraform data directory, plans with refresh disabled and a
    non-credential placeholder token, and reviews the JSON plan. Temporary variables, state,
    protected provider resource IDs, and the binary plan are deleted on return. The file contains
    no provider payload or numeric version. The operation never calls apply or any provider API.
    Command, input, and policy failures raise ``FoundationPlanError``.
    """

    plan_input = _json_object(input_path, "foundation plan input")
    integration_value = plan_input.get("infrastructure_integration_input")
    if not isinstance(integration_value, str):
        raise FoundationPlanError(
            "foundation plan input requires an infrastructure integration input path"
        )
    integration_path = REPO_ROOT / integration_value
    integration_document = _json_object(
        integration_path,
        "infrastructure integration input fixture",
    )
    live_configuration_value = plan_input.get("live_provider_configuration")
    expected_live_configuration_digest = plan_input.get("live_provider_configuration_digest")
    if (
        live_configuration_value != "contracts/deployment/live-provider-configuration.v1.json"
        or not isinstance(expected_live_configuration_digest, str)
    ):
        raise FoundationPlanError(
            "foundation plan input requires the canonical live-provider configuration"
        )
    live_configuration, live_configuration_digest = _json_object_with_digest(
        DEFAULT_LIVE_PROVIDER_CONFIGURATION,
        "live-provider configuration",
    )
    if live_configuration_digest != expected_live_configuration_digest:
        raise FoundationPlanError("live-provider configuration digest does not match")
    policy = _json_object(policy_path, "foundation plan policy")
    variables = build_foundation_variables(
        plan_input,
        integration_document,
        live_configuration,
    )

    with tempfile.TemporaryDirectory(prefix="aifa-foundation-plan-") as temporary:
        temporary_path = Path(temporary)
        variable_file = temporary_path / "foundation.auto.tfvars.json"
        plan_file = temporary_path / "foundation.tfplan"
        variable_file.write_text(
            json.dumps(variables, sort_keys=True, separators=(",", ":")),
            encoding="utf-8",
        )
        variable_file.chmod(0o600)
        environment = os.environ.copy()
        for credential_name in (
            "CLOUDSDK_AUTH_ACCESS_TOKEN",
            "GOOGLE_APPLICATION_CREDENTIALS",
            "GOOGLE_CREDENTIALS",
            "GOOGLE_IMPERSONATE_SERVICE_ACCOUNT",
        ):
            environment.pop(credential_name, None)
        environment.update(
            {
                "TF_DATA_DIR": str(temporary_path / "terraform-data"),
                "TF_IN_AUTOMATION": "1",
                "GOOGLE_OAUTH_ACCESS_TOKEN": "credential-free-plan-only",
                "GOOGLE_CLOUD_PROJECT": cast(str, variables["project_id"]),
            }
        )
        runner.run(
            ("init", "-backend=false", "-input=false"),
            cwd=terraform_root,
            environment=environment,
        )
        runner.run(
            (
                "plan",
                "-refresh=false",
                "-input=false",
                "-lock=false",
                f"-var-file={variable_file}",
                f"-out={plan_file}",
            ),
            cwd=terraform_root,
            environment=environment,
        )
        plan_output = runner.run(
            ("show", "-json", str(plan_file)),
            cwd=terraform_root,
            environment=environment,
        )
        try:
            plan_document = json.loads(plan_output)
        except json.JSONDecodeError as error:
            raise FoundationPlanError("Terraform plan JSON is invalid") from error
        if not isinstance(plan_document, dict):
            raise FoundationPlanError("Terraform plan JSON must be one object")
        return review_foundation_plan(plan_document, policy, variables)


def main(arguments: Sequence[str] | None = None) -> int:
    """Run credential-free qualification and emit or write only the reviewed summary.

    CLI arguments may override committed input, policy, Terraform root, executable, and output
    paths. Success returns zero after printing or writing stable secret-free JSON. Validation or
    command failure prints one generic refusal and returns two. An exception that no boundary
    classified is recorded once by the final safety net, which prints only its safe diagnostic
    ID and returns three; ``KeyboardInterrupt`` and ``SystemExit`` propagate unchanged. The
    command never applies Terraform, retains a plan, or accesses provider or Platform state.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--policy", type=Path, default=DEFAULT_POLICY)
    parser.add_argument("--terraform-root", type=Path, default=DEFAULT_TERRAFORM_ROOT)
    parser.add_argument("--terraform-executable", default="terraform")
    parser.add_argument("--output", type=Path)
    selected = parser.parse_args(arguments)
    try:
        summary = qualify_foundation_plan(
            input_path=selected.input,
            policy_path=selected.policy,
            terraform_root=selected.terraform_root,
            runner=SubprocessCommandRunner(executable=selected.terraform_executable),
        )
    except FoundationPlanError as error:
        print(f"Finance foundation plan refused: {error}", file=sys.stderr)
        return 2
    except Exception as error:
        unexpected = record_entrypoint_failure("foundation-plan", error)
        print(f"Finance foundation plan failed: {unexpected}", file=sys.stderr)
        return 3
    rendered = json.dumps(summary, indent=2, sort_keys=True) + "\n"
    if selected.output is None:
        print(rendered, end="")
    else:
        selected.output.write_text(rendered, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
