"""Exact-plan Terraform execution for one immutable Finance deployment transaction."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol, cast

from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.gcp_project import (
    CommandRunner as GcloudRunner,
)
from finance_assistant_infrastructure.gcp_project import (
    GcloudCommandRunner,
    GcpProjectLifecycle,
    ProjectConfiguration,
    ProjectConfigurationError,
    ProjectOperationError,
    load_project_environment,
)
from finance_assistant_infrastructure.integration_input import document_digest
from finance_assistant_infrastructure.layer_inputs import build_layer_variables
from finance_assistant_infrastructure.legacy_owner_bootstrap_retirement import (
    LegacyOwnerBootstrapRetirementError,
    prepare_legacy_owner_bootstrap_database_retirement,
)
from finance_assistant_infrastructure.operator_diagnostics import (
    OperatorDiagnostics,
    OperatorDiagnosticsError,
    debug_enabled,
    read_approval,
    record_entrypoint_failure,
)
from finance_assistant_infrastructure.operator_records import (
    BOOTSTRAP_BACKEND_SELECTION_RELATIVE_PATH,
    BOOTSTRAP_LOCAL_APPLY_CHECKPOINT_RELATIVE_PATH,
    DEFAULT_OPERATOR_RECORDS_ROOT,
    REPO_ROOT,
    OperatorRecordError,
    OperatorRecordStore,
    TerraformApplyRecord,
    TerraformBootstrapBackendSelection,
    TerraformBootstrapLocalApplyCheckpoint,
    TerraformOutputRecord,
    ValidatedTerraformPlanRecord,
    file_digest,
    read_private_json,
)
from finance_assistant_infrastructure.redaction import redact_secrets

TerraformLayer = Literal["bootstrap", "delivery", "foundation", "attachments"]

DEFAULT_PROJECT_ENVIRONMENT_FILE = REPO_ROOT / ".env" / ".gcp.env"
ROOTS: dict[TerraformLayer, Path] = {
    "bootstrap": REPO_ROOT / "infrastructure/terraform/app-platform-bootstrap",
    "delivery": REPO_ROOT / "infrastructure/terraform/environments/app-platform-staging-delivery",
    "foundation": REPO_ROOT
    / "infrastructure/terraform/environments/app-platform-staging-foundation",
    "attachments": REPO_ROOT
    / "infrastructure/terraform/environments/app-platform-staging-attachments",
}
EXPECTED_RESOURCE_TYPE_COUNTS: dict[TerraformLayer, dict[str, int]] = {
    "bootstrap": {"google_storage_bucket": 1},
    "delivery": {
        "google_artifact_registry_repository": 1,
        "google_artifact_registry_repository_iam_member": 1,
        "google_iam_workload_identity_pool": 1,
        "google_iam_workload_identity_pool_provider": 1,
        "google_project_iam_member": 2,
        "google_project_service": 13,
        "google_service_account": 1,
        "google_service_account_iam_member": 1,
        "google_storage_bucket_iam_member": 1,
    },
    "foundation": {
        "google_billing_budget": 1,
        "google_cloud_run_v2_job": 3,
        "google_compute_address": 1,
        "google_compute_forwarding_rule": 1,
        "google_dns_managed_zone": 1,
        "google_dns_record_set": 1,
        "google_project_iam_member": 6,
        "google_secret_manager_secret": 5,
        "google_secret_manager_secret_iam_member": 2,
        "google_service_account": 5,
        "google_service_account_iam_member": 5,
        "google_sql_database": 1,
        "google_sql_database_instance": 1,
        "google_sql_user": 3,
    },
    "attachments": {
        "google_cloud_run_v2_service": 2,
        "google_cloud_run_v2_service_iam_member": 4,
        "terraform_data": 1,
    },
}
EXPECTED_OUTPUT_KEYS: dict[TerraformLayer, frozenset[str]] = {
    "bootstrap": frozenset({"staging_state_bucket"}),
    "delivery": frozenset({"delivery"}),
    "foundation": frozenset({"foundation"}),
    "attachments": frozenset({"attachments"}),
}
SAFE_UPDATE_RESOURCE_TYPES: dict[TerraformLayer, frozenset[str]] = {
    "bootstrap": frozenset({"google_storage_bucket"}),
    "delivery": frozenset(
        {
            "google_artifact_registry_repository",
            "google_iam_workload_identity_pool_provider",
        }
    ),
    "foundation": frozenset(
        {
            "google_billing_budget",
            "google_cloud_run_v2_job",
            "google_dns_record_set",
        }
    ),
    "attachments": frozenset(
        {
            "google_cloud_run_v2_service",
            "terraform_data",
        }
    ),
}
LEGACY_OWNER_BOOTSTRAP_RETIREMENT_RESOURCES: dict[str, str] = {
    'module.foundation.google_project_iam_member.database_roles["owner_bootstrap_client"]': (
        "google_project_iam_member"
    ),
    'module.foundation.google_project_iam_member.database_roles["owner_bootstrap_instance_user"]': (
        "google_project_iam_member"
    ),
    "module.foundation.google_secret_manager_secret.owner_bootstrap_challenge": (
        "google_secret_manager_secret"
    ),
    "module.foundation.google_secret_manager_secret_iam_member.owner_bootstrap_challenge": (
        "google_secret_manager_secret_iam_member"
    ),
    'module.foundation.google_service_account.workload["owner_bootstrap"]': (
        "google_service_account"
    ),
    (
        "module.foundation.google_service_account_iam_member."
        'delivery_workload_user["owner_bootstrap"]'
    ): ("google_service_account_iam_member"),
    "module.foundation.module.managed_state.google_sql_user.owner_bootstrap": "google_sql_user",
    (
        "module.foundation.module.managed_state_jobs.google_cloud_run_v2_job."
        'operator["owner_bootstrap"]'
    ): ("google_cloud_run_v2_job"),
}
ATTACHMENT_PROVIDER_ACCESS_RESOURCES = frozenset(
    {
        f'module.attachments.google_secret_manager_secret_iam_member.live_provider_runtime["{role}"]'
        for role in ("model", "market", "news")
    }
)
_ANSI_ESCAPE_PATTERN = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_MAX_DIAGNOSTIC_LINES = 16
_MAX_DIAGNOSTIC_CHARACTERS = 2400


class TerraformOperatorError(RuntimeError):
    """Raised before or after a bounded Terraform operation without leaking provider output."""


def _legacy_retirement_identity_matches(
    address: str,
    before: Mapping[str, Any],
    project_id: str,
) -> bool:
    """Require the exact provider identity formerly owned by the bootstrap foundation."""

    owner_email = f"finance-owner-bootstrap@{project_id}.iam.gserviceaccount.com"
    owner_member = f"serviceAccount:{owner_email}"
    delivery_member = f"serviceAccount:finance-staging-plan@{project_id}.iam.gserviceaccount.com"
    owner_service_account = f"projects/{project_id}/serviceAccounts/{owner_email}"
    common_project = before.get("project") == project_id
    if address.endswith('database_roles["owner_bootstrap_client"]'):
        return (
            common_project
            and before.get("role") == "roles/cloudsql.client"
            and before.get("member") == owner_member
        )
    if address.endswith('database_roles["owner_bootstrap_instance_user"]'):
        return (
            common_project
            and before.get("role") == "roles/cloudsql.instanceUser"
            and before.get("member") == owner_member
        )
    if address.endswith("google_secret_manager_secret.owner_bootstrap_challenge"):
        return common_project and before.get("secret_id") == (
            "finance-staging-owner-bootstrap-challenge"
        )
    if address.endswith("secret_iam_member.owner_bootstrap_challenge"):
        return (
            common_project
            and before.get("secret_id")
            == f"projects/{project_id}/secrets/finance-staging-owner-bootstrap-challenge"
            and before.get("role") == "roles/secretmanager.secretAccessor"
            and before.get("member") == owner_member
        )
    if address.endswith('service_account.workload["owner_bootstrap"]'):
        return (
            common_project
            and before.get("account_id") == "finance-owner-bootstrap"
            and before.get("email") == owner_email
        )
    if address.endswith('delivery_workload_user["owner_bootstrap"]'):
        return (
            before.get("service_account_id") == owner_service_account
            and before.get("role") == "roles/iam.serviceAccountUser"
            and before.get("member") == delivery_member
        )
    if address.endswith("google_sql_user.owner_bootstrap"):
        return (
            common_project
            and before.get("instance") == "aifa-staging-postgres"
            and before.get("name") == f"finance-owner-bootstrap@{project_id}.iam"
            and before.get("type") == "CLOUD_IAM_SERVICE_ACCOUNT"
        )
    if address.endswith('google_cloud_run_v2_job.operator["owner_bootstrap"]'):
        return (
            common_project
            and before.get("location") == "us-west1"
            and before.get("name") == "aifa-staging-bootstrap-owner"
        )
    return False


class CommandRunner(Protocol):
    """Execute one argument vector with captured output and no shell expansion."""

    def run(
        self,
        arguments: Sequence[str],
        *,
        cwd: Path,
        environment: Mapping[str, str],
        timeout_seconds: int,
    ) -> str:
        """Return stdout or raise a bounded operator refusal."""


@dataclass(frozen=True, slots=True)
class BootstrapStatePosture:
    """Read-only provider posture for the exact Finance bootstrap state location."""

    status: Literal["absent", "bucket_only", "managed"]
    bucket_name: str
    lineage: str | None = None
    serial: int | None = None

    def __post_init__(self) -> None:
        has_identity = self.lineage is not None and self.serial is not None
        if self.status == "managed" and not has_identity:
            raise ValueError("managed bootstrap state requires lineage and serial")
        if self.status != "managed" and (self.lineage is not None or self.serial is not None):
            raise ValueError("non-managed bootstrap state cannot carry state identity")


class BootstrapStateInspector(Protocol):
    """Read the exact external bootstrap state posture without mutation."""

    def inspect(self, project_id: str, project_number: str) -> BootstrapStatePosture:
        """Return absent, bucket-only, or exact managed-state posture."""


def _safe_diagnostic_excerpt(value: str) -> str:
    """Return bounded, redacted text from untrusted Terraform or gcloud output.

    Args:
        value: Raw stderr or a command line from an external tool.

    Returns:
        One line built from the last :data:`_MAX_DIAGNOSTIC_LINES` non-blank lines, joined
        with ``" | "`` and capped at :data:`_MAX_DIAGNOSTIC_CHARACTERS` (oldest text is
        dropped and marked with ``…``). ANSI escapes are removed, repository and home paths
        become ``<WORKSPACE>`` and ``<HOME>``, and secrets are removed by
        :func:`finance_assistant_infrastructure.redaction.redact_secrets`. Empty input gives
        a fixed placeholder.

    Reads the process environment, to redact known secret values, and has no other side
    effects.
    """

    normalized = _ANSI_ESCAPE_PATTERN.sub("", value).replace(str(REPO_ROOT), "<WORKSPACE>")
    normalized = normalized.replace(str(Path.home()), "<HOME>")
    # Terraform/provider diagnostics and debug command arguments can contain escaped
    # line separators. Normalize those separators before matching assignments so a
    # secret-looking key cannot evade redaction by immediately following ``\\n``.
    normalized = normalized.replace("\\r", "\r").replace("\\n", "\n").replace("\\t", "\t")
    normalized = redact_secrets(normalized)
    lines = [line.strip() for line in normalized.splitlines() if line.strip()]
    excerpt = " | ".join(lines[-_MAX_DIAGNOSTIC_LINES:])
    if len(excerpt) > _MAX_DIAGNOSTIC_CHARACTERS:
        excerpt = excerpt[-_MAX_DIAGNOSTIC_CHARACTERS:]
        excerpt = f"…{excerpt}"
    return excerpt or "no provider diagnostic was returned"


def _terraform_command_label(arguments: Sequence[str]) -> str:
    """Return a small non-sensitive operation label for one Terraform argument vector."""

    tokens = tuple(arguments)
    if len(tokens) >= 3 and tokens[1:3] == ("state", "push"):
        return "state push"
    if len(tokens) >= 2:
        return tokens[1]
    return "command"


@dataclass(frozen=True, slots=True)
class SubprocessCommandRunner:
    """Execute Terraform with bounded redacted failures and optional development diagnostics."""

    executable: str = "terraform"
    debug: bool = False

    def run(
        self,
        arguments: Sequence[str],
        *,
        cwd: Path,
        environment: Mapping[str, str],
        timeout_seconds: int,
    ) -> str:
        label = _terraform_command_label(arguments)
        command = [self.executable, *list(arguments)[1:]]
        if self.debug:
            command_display = _safe_diagnostic_excerpt(" ".join(arguments))
            print(
                f"[terraform-debug] start operation={label} command={command_display} "
                f"cwd=<WORKSPACE>/"
                f"{cwd.relative_to(REPO_ROOT) if cwd.is_relative_to(REPO_ROOT) else '<EXTERNAL>'}",
                file=sys.stderr,
            )
        started = time.monotonic()
        try:
            completed = subprocess.run(
                command,
                cwd=cwd,
                env=dict(environment),
                check=False,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
            )
        except OSError as error:
            raise TerraformOperatorError(f"Terraform {label} could not start") from error
        except subprocess.TimeoutExpired as error:
            raise TerraformOperatorError(
                f"Terraform {label} timed out after {timeout_seconds} seconds"
            ) from error
        elapsed = time.monotonic() - started
        safe_stderr = _safe_diagnostic_excerpt(completed.stderr)
        if self.debug:
            print(
                f"[terraform-debug] finish operation={label} exit={completed.returncode} "
                f"elapsed_seconds={elapsed:.3f} stdout_chars={len(completed.stdout)} "
                f"stderr={safe_stderr}",
                file=sys.stderr,
            )
        if completed.returncode != 0:
            detail = _safe_diagnostic_excerpt(completed.stderr)
            raise TerraformOperatorError(
                f"Terraform {label} failed with exit {completed.returncode}: {detail}"
            )
        return completed.stdout


def _provider_not_found(stderr: str) -> bool:
    normalized = stderr.upper()
    return any(
        marker in normalized
        for marker in ("NOT_FOUND", "NOT FOUND", "DOES NOT EXIST", "NO URLS MATCHED")
    )


def _state_identity(
    document: Mapping[str, Any],
    *,
    project_id: str,
    bucket_name: str,
    description: str,
) -> tuple[str, int]:
    """Validate the exact one-bucket bootstrap state and return its lineage and serial."""

    lineage = document.get("lineage")
    serial = document.get("serial")
    outputs = document.get("outputs")
    resources = document.get("resources")
    if (
        not isinstance(lineage, str)
        or re.fullmatch(
            r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
            lineage,
        )
        is None
        or not isinstance(serial, int)
        or serial < 0
        or not isinstance(outputs, Mapping)
        or not isinstance(resources, list)
    ):
        raise TerraformOperatorError(f"{description} identity is invalid")
    bucket_output = outputs.get("staging_state_bucket")
    if not isinstance(bucket_output, Mapping) or bucket_output.get("value") != bucket_name:
        raise TerraformOperatorError(f"{description} output does not match the Finance bucket")
    managed = [
        resource
        for resource in resources
        if isinstance(resource, Mapping) and resource.get("mode", "managed") == "managed"
    ]
    if len(managed) != 1:
        raise TerraformOperatorError(f"{description} resource family is invalid")
    resource = managed[0]
    instances = resource.get("instances")
    if (
        resource.get("type") != "google_storage_bucket"
        or resource.get("name") != "staging"
        or not isinstance(instances, list)
        or len(instances) != 1
        or not isinstance(instances[0], Mapping)
    ):
        raise TerraformOperatorError(f"{description} resource is invalid")
    attributes = instances[0].get("attributes")
    if (
        not isinstance(attributes, Mapping)
        or attributes.get("name") != bucket_name
        or attributes.get("project") != project_id
    ):
        raise TerraformOperatorError(f"{description} is not owned by the selected Finance project")
    return lineage, serial


class GcloudBootstrapStateInspector:
    """Read and validate the exact GCS bootstrap state through the authenticated gcloud CLI."""

    def __init__(self, runner: GcloudRunner) -> None:
        self._runner = runner

    def inspect(self, project_id: str, project_number: str) -> BootstrapStatePosture:
        del project_number
        bucket_name = f"{project_id}-aifa-tf-staging"
        bucket_url = f"gs://{bucket_name}"
        bucket = self._runner.run(["storage", "buckets", "describe", bucket_url, "--format=json"])
        if bucket.returncode != 0:
            if _provider_not_found(bucket.stderr):
                return BootstrapStatePosture(status="absent", bucket_name=bucket_name)
            raise TerraformOperatorError(
                "bootstrap state bucket readback failed: " + _safe_diagnostic_excerpt(bucket.stderr)
            )
        try:
            bucket_document = json.loads(bucket.stdout)
        except json.JSONDecodeError as error:
            raise TerraformOperatorError("bootstrap state bucket readback is invalid") from error
        if not isinstance(bucket_document, Mapping) or bucket_document.get("name") != bucket_name:
            raise TerraformOperatorError("bootstrap state bucket identity is invalid")
        state_url = f"{bucket_url}/bootstrap/default.tfstate"
        state_metadata = self._runner.run(
            ["storage", "objects", "describe", state_url, "--format=json"]
        )
        if state_metadata.returncode != 0:
            if _provider_not_found(state_metadata.stderr):
                return BootstrapStatePosture(status="bucket_only", bucket_name=bucket_name)
            raise TerraformOperatorError(
                "bootstrap state object readback failed: "
                + _safe_diagnostic_excerpt(state_metadata.stderr)
            )
        state = self._runner.run(["storage", "cat", state_url])
        if state.returncode != 0:
            raise TerraformOperatorError(
                "bootstrap state content readback failed: " + _safe_diagnostic_excerpt(state.stderr)
            )
        try:
            state_document = json.loads(state.stdout)
        except json.JSONDecodeError as error:
            raise TerraformOperatorError("bootstrap remote Terraform state is invalid") from error
        if not isinstance(state_document, Mapping):
            raise TerraformOperatorError("bootstrap remote Terraform state is invalid")
        lineage, serial = _state_identity(
            state_document,
            project_id=project_id,
            bucket_name=bucket_name,
            description="bootstrap remote Terraform state",
        )
        return BootstrapStatePosture(
            status="managed",
            bucket_name=bucket_name,
            lineage=lineage,
            serial=serial,
        )


def review_layer_plan(
    plan: Mapping[str, Any],
    layer: TerraformLayer,
    *,
    expected_project_id: str | None = None,
) -> dict[str, int]:
    """Require the exact family and bounded create/no-op/update or failed-job recovery."""

    changes = plan.get("resource_changes")
    if not isinstance(changes, list) or not changes:
        raise TerraformOperatorError("Terraform plan contains no reviewable resources")
    type_counts: Counter[str] = Counter()
    action_counts: Counter[str] = Counter({"create": 0, "delete": 0, "no-op": 0, "update": 0})
    retirement_addresses: set[str] = set()
    provider_access_removals: set[str] = set()
    provider_access_resources: set[str] = set()
    provider_access_secret_ids: set[str] = set()
    for raw_change in changes:
        if not isinstance(raw_change, Mapping) or raw_change.get("mode", "managed") != "managed":
            raise TerraformOperatorError("Terraform plan contains an unsupported resource")
        resource_type = raw_change.get("type")
        change = raw_change.get("change")
        if not isinstance(resource_type, str) or not isinstance(change, Mapping):
            raise TerraformOperatorError("Terraform plan contains a malformed resource")
        actions = change.get("actions")
        if not isinstance(actions, list) or len(actions) != 1:
            raise TerraformOperatorError("Terraform plan contains a mutating successor action")
        action = actions[0]
        address = raw_change.get("address")
        if action == "delete":
            if (
                layer == "attachments"
                and isinstance(address, str)
                and address in ATTACHMENT_PROVIDER_ACCESS_RESOURCES
                and resource_type == "google_secret_manager_secret_iam_member"
                and change.get("after") is None
            ):
                before = change.get("before")
                expected_member = (
                    f"serviceAccount:finance-backend@{expected_project_id}.iam.gserviceaccount.com"
                )
                if (
                    not isinstance(before, Mapping)
                    or expected_project_id is None
                    or before.get("project") != expected_project_id
                    or before.get("role") != "roles/secretmanager.secretAccessor"
                    or before.get("member") != expected_member
                    or not isinstance(before.get("secret_id"), str)
                    or not before["secret_id"]
                ):
                    raise TerraformOperatorError(
                        "Terraform plan contains mismatched provider runtime access"
                    )
                provider_access_removals.add(address)
                action_counts[action] += 1
                continue
            expected_type = (
                LEGACY_OWNER_BOOTSTRAP_RETIREMENT_RESOURCES.get(address)
                if layer == "foundation" and isinstance(address, str)
                else None
            )
            if expected_type != resource_type or change.get("after") is not None:
                raise TerraformOperatorError("Terraform plan contains a mutating successor action")
            before = change.get("before")
            if not isinstance(before, Mapping):
                raise TerraformOperatorError("Terraform plan contains malformed planned values")
            if expected_project_id is None or not _legacy_retirement_identity_matches(
                cast(str, address),
                before,
                expected_project_id,
            ):
                raise TerraformOperatorError(
                    "Terraform plan contains a mismatched legacy owner-bootstrap identity"
                )
            resource_project = before.get("project")
            if (
                expected_project_id is not None
                and resource_project is not None
                and resource_project != expected_project_id
            ):
                raise TerraformOperatorError(
                    "Terraform plan contains a non-Finance resource project"
                )
            retirement_addresses.add(cast(str, address))
            action_counts[action] += 1
            continue
        if action not in {"create", "no-op", "update"}:
            raise TerraformOperatorError("Terraform plan contains a mutating successor action")
        if action == "update" and resource_type not in SAFE_UPDATE_RESOURCE_TYPES[layer]:
            raise TerraformOperatorError("Terraform plan contains an unsafe in-place update")
        action_counts[action] += 1
        after = change.get("after")
        if not isinstance(after, Mapping):
            raise TerraformOperatorError("Terraform plan contains malformed planned values")
        resource_project = after.get("project")
        if (
            expected_project_id is not None
            and resource_project is not None
            and resource_project != expected_project_id
        ):
            raise TerraformOperatorError("Terraform plan contains a non-Finance resource project")
        if layer == "attachments" and resource_type == "google_secret_manager_secret_iam_member":
            expected_member = (
                f"serviceAccount:finance-backend@{expected_project_id}.iam.gserviceaccount.com"
            )
            if (
                not isinstance(address, str)
                or address not in ATTACHMENT_PROVIDER_ACCESS_RESOURCES
                or expected_project_id is None
                or after.get("project") != expected_project_id
                or after.get("role") != "roles/secretmanager.secretAccessor"
                or after.get("member") != expected_member
                or not isinstance(after.get("secret_id"), str)
                or not after["secret_id"]
            ):
                raise TerraformOperatorError(
                    "Terraform plan contains mismatched provider runtime access"
                )
            provider_access_resources.add(address)
            provider_access_secret_ids.add(cast(str, after["secret_id"]))
        type_counts[resource_type] += 1
    if retirement_addresses and action_counts["create"]:
        raise TerraformOperatorError(
            "Terraform plan mixes legacy owner-bootstrap retirement with resource creation"
        )
    if (
        provider_access_removals
        and provider_access_removals != ATTACHMENT_PROVIDER_ACCESS_RESOURCES
    ):
        raise TerraformOperatorError(
            "Terraform plan contains a partial provider runtime access removal"
        )
    if provider_access_resources and (
        provider_access_resources != ATTACHMENT_PROVIDER_ACCESS_RESOURCES
        or len(provider_access_secret_ids) != 3
    ):
        raise TerraformOperatorError("Terraform plan contains partial provider runtime access")
    expected = EXPECTED_RESOURCE_TYPE_COUNTS[layer]
    accepted_counts = [expected]
    if layer == "attachments":
        accepted_counts.append(
            {
                **expected,
                "google_secret_manager_secret_iam_member": 3,
            }
        )
    if dict(type_counts) not in accepted_counts:
        raise TerraformOperatorError("Terraform plan resource family does not match the layer")
    rendered = json.dumps(plan, sort_keys=True).lower()
    prohibited = (
        "allusers",
        "allauthenticatedusers",
        "google_compute_global_address",
        "google_compute_managed_ssl_certificate",
        "google_iap_web_backend_service_iam_member",
    )
    if any(marker in rendered for marker in prohibited):
        raise TerraformOperatorError("Terraform plan contains prohibited deployment material")
    return dict(sorted(action_counts.items()))


def validate_output_document(
    document: Mapping[str, Any],
    layer: TerraformLayer,
    *,
    require_live_provider_metadata: bool = False,
) -> None:
    """Accept only the explicit non-sensitive output interface for one layer.

    The decoded Terraform output, selected layer, and new-transaction metadata requirement are
    inputs. Success returns ``None`` after requiring one non-sensitive top-level interface and,
    when requested for foundation, the complete non-secret model/market/news container readback.
    The opt-in preserves loadability of historical credential-free transactions created before
    checkpoint 3. The pure validator performs no external access or mutation and raises
    ``TerraformOperatorError`` for sensitive, partial, malformed, or payload/version-bearing
    output.
    """

    if set(document) != EXPECTED_OUTPUT_KEYS[layer]:
        raise TerraformOperatorError("Terraform output keys do not match the selected layer")
    for value in document.values():
        if not isinstance(value, Mapping) or value.get("sensitive") is not False:
            raise TerraformOperatorError("Terraform output is malformed or sensitive")
        if "value" not in value:
            raise TerraformOperatorError("Terraform output has no value")
    if layer != "foundation" or not require_live_provider_metadata:
        return
    foundation_entry = document["foundation"]
    foundation = cast(Mapping[str, Any], foundation_entry).get("value")
    if not isinstance(foundation, Mapping):
        raise TerraformOperatorError("foundation Terraform output is malformed")
    provider_secrets = foundation.get("live_provider_secrets")
    if not isinstance(provider_secrets, Mapping) or set(provider_secrets) != {
        "market",
        "model",
        "news",
    }:
        raise TerraformOperatorError(
            "foundation Terraform output lacks complete live-provider secret metadata"
        )
    for metadata in provider_secrets.values():
        if not isinstance(metadata, Mapping) or set(metadata) != {
            "replication_region",
            "resource_name",
            "secret_id",
        }:
            raise TerraformOperatorError(
                "foundation Terraform output contains malformed live-provider secret metadata"
            )
        resource_name = metadata.get("resource_name")
        secret_id = metadata.get("secret_id")
        region = metadata.get("replication_region")
        if (
            not isinstance(secret_id, str)
            or re.fullmatch(r"[A-Za-z0-9_-]{1,255}", secret_id) is None
            or not isinstance(resource_name, str)
            or not resource_name.endswith(f"/secrets/{secret_id}")
            or not isinstance(region, str)
            or re.fullmatch(r"[a-z][a-z0-9-]{1,61}[a-z0-9]", region) is None
        ):
            raise TerraformOperatorError(
                "foundation Terraform output contains invalid live-provider secret metadata"
            )


def _private_write(path: Path, contents: str) -> None:
    """Create one owner-only immutable Terraform asset."""

    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            output.write(contents)
            if not contents.endswith("\n"):
                output.write("\n")
    except OSError as error:
        raise TerraformOperatorError("private Terraform asset could not be created") from error


def _terraform_environment(
    layer_directory: Path, *, data_directory_name: str = ".terraform-data"
) -> dict[str, str]:
    """Return a bounded Terraform process environment with transaction-local plugin metadata."""

    environment = dict(os.environ)
    environment["TF_DATA_DIR"] = str(layer_directory / data_directory_name)
    environment["TF_IN_AUTOMATION"] = "1"
    environment["TF_INPUT"] = "0"
    return environment


def _bootstrap_configuration_files(
    selection: TerraformBootstrapBackendSelection,
) -> dict[Path, bytes]:
    """Return exact source files for the transaction-selected bootstrap backend posture."""

    source_root = ROOTS["bootstrap"]
    files = {
        Path("app-platform-bootstrap") / path.name: path.read_bytes()
        for path in source_root.iterdir()
        if path.is_file()
        and (path.suffix == ".tf" or path.name == ".terraform.lock.hcl")
        and path.name != "backend.tf"
    }
    backend = "local" if selection.backend_mode == "local_create" else "gcs"
    files[Path("app-platform-bootstrap/backend.tf")] = (
        f'terraform {{\n  backend "{backend}" {{}}\n}}\n'.encode()
    )
    module_root = REPO_ROOT / "infrastructure/terraform/modules/terraform_state"
    for path in module_root.rglob("*"):
        if path.is_file():
            files[Path("modules/terraform_state") / path.relative_to(module_root)] = (
                path.read_bytes()
            )
    return files


def _prepare_bootstrap_configuration(
    layer_directory: Path,
    selection: TerraformBootstrapBackendSelection,
    *,
    require_existing: bool = False,
) -> Path:
    """Materialize or verify the immutable selected-backend bootstrap configuration."""

    configuration_root = layer_directory / "configuration"
    bootstrap_root = configuration_root / "app-platform-bootstrap"
    expected = _bootstrap_configuration_files(selection)
    if configuration_root.exists():
        try:
            entries = tuple(configuration_root.rglob("*"))
            if any(path.is_symlink() for path in entries):
                raise TerraformOperatorError(
                    "bootstrap working configuration contains a symbolic link"
                )
            actual_files = {
                path.relative_to(configuration_root) for path in entries if path.is_file()
            }
        except OSError as error:
            raise TerraformOperatorError(
                "bootstrap working configuration could not be inspected"
            ) from error
        if actual_files != set(expected):
            raise TerraformOperatorError(
                "bootstrap working configuration file set does not match repository source"
            )
        for relative_path, expected_content in expected.items():
            candidate = configuration_root / relative_path
            try:
                if not candidate.is_file() or candidate.read_bytes() != expected_content:
                    raise TerraformOperatorError(
                        "bootstrap working configuration does not match repository source"
                    )
            except OSError as error:
                raise TerraformOperatorError(
                    "bootstrap working configuration could not be verified"
                ) from error
        return bootstrap_root

    if require_existing:
        raise TerraformOperatorError("bootstrap working configuration is unavailable")
    layer_directory.mkdir(parents=True, exist_ok=True)
    temporary_root = Path(tempfile.mkdtemp(prefix=".bootstrap-configuration-", dir=layer_directory))
    try:
        for relative_path, content in expected.items():
            destination = temporary_root / relative_path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(content)
        os.replace(temporary_root, configuration_root)
    except (OSError, shutil.Error) as error:
        shutil.rmtree(temporary_root, ignore_errors=True)
        raise TerraformOperatorError(
            "bootstrap working configuration could not be created"
        ) from error
    return bootstrap_root


def _init_arguments(
    layer: TerraformLayer,
    project_id: str,
    layer_directory: Path,
    bootstrap_selection: TerraformBootstrapBackendSelection | None = None,
) -> list[str]:
    if layer == "bootstrap" and bootstrap_selection is not None:
        if bootstrap_selection.backend_mode == "remote_reuse":
            return [
                "terraform",
                "init",
                "-reconfigure",
                "-input=false",
                "-no-color",
                f"-backend-config=bucket={bootstrap_selection.state_bucket}",
                f"-backend-config=prefix={bootstrap_selection.state_prefix}",
            ]
        return [
            "terraform",
            "init",
            "-reconfigure",
            "-input=false",
            "-no-color",
            f"-backend-config=path={layer_directory / 'terraform.tfstate'}",
        ]
    return [
        "terraform",
        "init",
        "-reconfigure",
        "-input=false",
        "-no-color",
        f"-backend-config=bucket={project_id}-aifa-tf-staging",
        f"-backend-config=prefix={layer}",
    ]


def _ensure_bootstrap_backend_selection(
    *,
    store: OperatorRecordStore,
    deployment_directory: Path,
    inspector: BootstrapStateInspector,
) -> TerraformBootstrapBackendSelection:
    """Persist or reuse a provider-read exact bootstrap backend decision before planning."""

    intent = store.load_intent(deployment_directory)
    posture = inspector.inspect(intent.project_id, intent.project_number)
    expected_bucket = f"{intent.project_id}-aifa-tf-staging"
    if posture.bucket_name != expected_bucket:
        raise TerraformOperatorError("bootstrap state readback returned an unexpected bucket")
    if posture.status == "bucket_only":
        raise TerraformOperatorError(
            "bootstrap state bucket exists without managed bootstrap state"
        )
    selection = TerraformBootstrapBackendSelection(
        deployment_id=intent.deployment_id,
        project_id=intent.project_id,
        project_number=intent.project_number,
        backend_mode=("remote_reuse" if posture.status == "managed" else "local_create"),
        state_bucket=expected_bucket,
        observed_remote_lineage=posture.lineage,
        observed_remote_serial=posture.serial,
    )
    path = deployment_directory / BOOTSTRAP_BACKEND_SELECTION_RELATIVE_PATH
    if path.exists() or path.is_symlink():
        existing = store.load_bootstrap_backend_selection(deployment_directory)
        if existing != selection:
            raise TerraformOperatorError("bootstrap state posture changed after backend selection")
        return existing
    store.write_bootstrap_backend_selection(deployment_directory, selection)
    return selection


def _validated_local_bootstrap_state(
    *,
    deployment_directory: Path,
    project_id: str,
    bucket_name: str,
) -> tuple[str, int]:
    path = deployment_directory / "terraform/bootstrap/terraform.tfstate"
    document = read_private_json(path, "bootstrap local Terraform state")
    return _state_identity(
        document,
        project_id=project_id,
        bucket_name=bucket_name,
        description="bootstrap local Terraform state",
    )


def _migrate_bootstrap_state(
    *,
    runner: CommandRunner,
    inspector: BootstrapStateInspector,
    layer_directory: Path,
    selection: TerraformBootstrapBackendSelection,
    checkpoint: TerraformBootstrapLocalApplyCheckpoint,
) -> None:
    """Resume or complete first-bootstrap state migration with exact provider readback."""

    local_state = layer_directory / "terraform.tfstate"
    try:
        local_state.chmod(0o600)
    except OSError as error:
        raise TerraformOperatorError("bootstrap Terraform state could not be protected") from error
    if checkpoint.local_state_digest != file_digest(local_state, "bootstrap Terraform state"):
        raise TerraformOperatorError("bootstrap local state changed after successful apply")
    posture = inspector.inspect(selection.project_id, selection.project_number)
    if posture.status == "managed":
        if (
            posture.lineage != checkpoint.state_lineage
            or posture.serial != checkpoint.state_serial + 1
        ):
            raise TerraformOperatorError(
                "remote bootstrap state disagrees with the locally applied exact plan"
            )
        return
    if posture.status != "bucket_only":
        raise TerraformOperatorError(
            "bootstrap apply succeeded but its state bucket is unavailable"
        )
    remote_environment = _terraform_environment(
        layer_directory, data_directory_name=".terraform-remote-data"
    )
    runner.run(
        [
            "terraform",
            "init",
            "-reconfigure",
            "-input=false",
            "-no-color",
            f"-backend-config=bucket={selection.state_bucket}",
            "-backend-config=prefix=bootstrap",
        ],
        cwd=ROOTS["bootstrap"],
        environment=remote_environment,
        timeout_seconds=180,
    )
    runner.run(
        ["terraform", "state", "push", str(local_state)],
        cwd=ROOTS["bootstrap"],
        environment=remote_environment,
        timeout_seconds=180,
    )
    migrated = inspector.inspect(selection.project_id, selection.project_number)
    if (
        migrated.status != "managed"
        or migrated.lineage != checkpoint.state_lineage
        or migrated.serial != checkpoint.state_serial + 1
    ):
        raise TerraformOperatorError("bootstrap remote-state migration readback failed")


def _present(path: Path) -> bool:
    return path.exists() or path.is_symlink()


def _complete_asset_set(paths: tuple[Path, ...], description: str) -> bool:
    present = tuple(_present(path) for path in paths)
    if any(present) and not all(present):
        raise TerraformOperatorError(f"{description} is incomplete")
    return all(present)


def _plan_input_digests(
    deployment_directory: Path,
    layer: TerraformLayer,
) -> dict[str, str]:
    layer_directory = deployment_directory / "terraform" / layer
    digests = {
        "variables": file_digest(
            layer_directory / "variables.tfvars.json",
            "Terraform variables",
        )
    }
    if layer == "bootstrap":
        digests["bootstrap_backend_selection"] = file_digest(
            deployment_directory / BOOTSTRAP_BACKEND_SELECTION_RELATIVE_PATH,
            "bootstrap backend selection",
        )
    return digests


def load_validated_plan_if_present(
    *,
    store: OperatorRecordStore,
    deployment_directory: Path,
    layer: TerraformLayer,
) -> ValidatedTerraformPlanRecord | None:
    """Return one exact completed plan stage, refuse partial/drifted assets, or return absent."""

    intent = store.load_intent(deployment_directory)
    layer_directory = deployment_directory / "terraform" / layer
    plan_path = layer_directory / "plan.tfplan"
    rendered_path = layer_directory / "plan.json"
    record_path = deployment_directory / "records" / f"{layer}-validated-plan.v1.json"
    plan_present = _present(plan_path)
    rendered_present = _present(rendered_path)
    record_present = _present(record_path)
    if record_present and not (plan_present and rendered_present):
        raise TerraformOperatorError("Terraform plan stage is incomplete")
    if not record_present:
        return None
    try:
        record = ValidatedTerraformPlanRecord.model_validate(
            read_private_json(record_path, "validated Terraform plan record")
        )
    except ValueError as error:
        raise TerraformOperatorError("validated Terraform plan record is invalid") from error
    rendered = read_private_json(rendered_path, "rendered Terraform plan")
    action_counts = review_layer_plan(rendered, layer, expected_project_id=intent.project_id)
    bindings = {
        "deployment": record.deployment_id == intent.deployment_id,
        "layer": record.plan_kind == layer,
        "intent": record.intent_digest == document_digest(intent),
        "inputs": record.input_record_digests == _plan_input_digests(deployment_directory, layer),
        "saved plan": record.saved_plan_digest == file_digest(plan_path, "saved Terraform plan"),
        "rendered plan": record.rendered_plan_digest
        == file_digest(rendered_path, "rendered Terraform plan"),
        "policy": record.resource_action_counts == action_counts,
    }
    failures = sorted(name for name, valid in bindings.items() if not valid)
    if failures:
        raise TerraformOperatorError(f"validated Terraform plan disagrees: {', '.join(failures)}")
    if layer == "bootstrap":
        selection = store.load_bootstrap_backend_selection(deployment_directory)
        _prepare_bootstrap_configuration(
            layer_directory,
            selection,
            require_existing=True,
        )
    return record


def load_apply_result_if_present(
    *,
    store: OperatorRecordStore,
    deployment_directory: Path,
    layer: TerraformLayer,
) -> TerraformApplyRecord | None:
    """Return one exact completed apply stage or refuse evidence disagreement."""

    plan = load_validated_plan_if_present(
        store=store,
        deployment_directory=deployment_directory,
        layer=layer,
    )
    path = deployment_directory / "records" / f"{layer}-apply-result.v1.json"
    if not _present(path):
        return None
    if plan is None:
        raise TerraformOperatorError("Terraform apply exists without an exact validated plan")
    intent = store.load_intent(deployment_directory)
    try:
        record = TerraformApplyRecord.model_validate(
            read_private_json(path, "Terraform apply record")
        )
    except ValueError as error:
        raise TerraformOperatorError("Terraform apply record is invalid") from error
    bindings = {
        "deployment": record.deployment_id == intent.deployment_id,
        "layer": record.plan_kind == layer,
        "source": record.application_source_revision == intent.application_source_revision,
        "plan record": record.validated_plan_record_digest == document_digest(plan),
        "saved plan": record.saved_plan_digest == plan.saved_plan_digest,
    }
    failures = sorted(name for name, valid in bindings.items() if not valid)
    if failures:
        raise TerraformOperatorError(f"Terraform apply disagrees: {', '.join(failures)}")
    return record


def load_output_record_if_present(
    *,
    store: OperatorRecordStore,
    deployment_directory: Path,
    layer: TerraformLayer,
) -> TerraformOutputRecord | None:
    """Return one exact completed output stage or refuse partial/drifted output evidence."""

    output_path = deployment_directory / "terraform" / layer / "output.json"
    record_path = deployment_directory / "records" / f"{layer}-output.v1.json"
    if not _complete_asset_set((output_path, record_path), "Terraform output stage"):
        return None
    apply_record = load_apply_result_if_present(
        store=store,
        deployment_directory=deployment_directory,
        layer=layer,
    )
    if apply_record is None:
        raise TerraformOperatorError("Terraform output exists without an exact apply record")
    intent = store.load_intent(deployment_directory)
    output = read_private_json(output_path, "Terraform output")
    validate_output_document(
        output,
        layer,
        require_live_provider_metadata=intent.preflight_result_digest is not None,
    )
    try:
        record = TerraformOutputRecord.model_validate(
            read_private_json(record_path, "Terraform output record")
        )
    except ValueError as error:
        raise TerraformOperatorError("Terraform output record is invalid") from error
    bindings = {
        "deployment": record.deployment_id == intent.deployment_id,
        "layer": record.plan_kind == layer,
        "apply": record.apply_record_digest == document_digest(apply_record),
        "output": record.output_digest == file_digest(output_path, "Terraform output"),
    }
    failures = sorted(name for name, valid in bindings.items() if not valid)
    if failures:
        raise TerraformOperatorError(f"Terraform output disagrees: {', '.join(failures)}")
    return record


def create_layer_plan(
    *,
    store: OperatorRecordStore,
    deployment_directory: Path,
    layer: TerraformLayer,
    runner: CommandRunner,
    bootstrap_inspector: BootstrapStateInspector | None = None,
    approve_legacy_retirement: Callable[[tuple[str, ...]], bool] | None = None,
) -> ValidatedTerraformPlanRecord:
    """Create or reuse one exact policy-reviewed saved plan without applying it."""

    existing = load_validated_plan_if_present(
        store=store,
        deployment_directory=deployment_directory,
        layer=layer,
    )
    if existing is not None:
        return existing
    intent = store.load_intent(deployment_directory)
    layer_directory = deployment_directory / "terraform" / layer
    variables_path = layer_directory / "variables.tfvars.json"
    read_private_json(variables_path, "Terraform variables")
    plan_path = layer_directory / "plan.tfplan"
    rendered_path = layer_directory / "plan.json"
    record_path = deployment_directory / "records" / f"{layer}-validated-plan.v1.json"
    if _present(record_path):
        raise TerraformOperatorError("Terraform plan stage is incomplete")
    for unvalidated_path in (plan_path, rendered_path):
        if _present(unvalidated_path):
            try:
                unvalidated_path.unlink()
            except OSError as error:
                raise TerraformOperatorError(
                    "unvalidated Terraform plan stage could not be replaced"
                ) from error
    selection: TerraformBootstrapBackendSelection | None = None
    if layer == "bootstrap":
        selection = _ensure_bootstrap_backend_selection(
            store=store,
            deployment_directory=deployment_directory,
            inspector=bootstrap_inspector or GcloudBootstrapStateInspector(GcloudCommandRunner()),
        )
        root = _prepare_bootstrap_configuration(layer_directory, selection)
    else:
        root = ROOTS[layer]
    environment = _terraform_environment(layer_directory)
    runner.run(
        _init_arguments(layer, intent.project_id, layer_directory, selection),
        cwd=root,
        environment=environment,
        timeout_seconds=180,
    )
    with tempfile.TemporaryDirectory(prefix=".plan-stage-", dir=layer_directory) as temporary:
        temporary_directory = Path(temporary)
        temporary_plan = temporary_directory / "plan.tfplan"
        temporary_rendered = temporary_directory / "plan.json"
        arguments = [
            "terraform",
            "plan",
            "-input=false",
            "-lock-timeout=60s",
            "-no-color",
            f"-out={temporary_plan}",
            f"-var-file={variables_path}",
        ]
        runner.run(arguments, cwd=root, environment=environment, timeout_seconds=900)
        try:
            temporary_plan.chmod(0o600)
        except OSError as error:
            raise TerraformOperatorError("saved Terraform plan could not be protected") from error
        rendered = runner.run(
            ["terraform", "show", "-json", str(temporary_plan)],
            cwd=root,
            environment=environment,
            timeout_seconds=180,
        )
        try:
            plan_document = cast(dict[str, Any], json.loads(rendered))
        except (json.JSONDecodeError, TypeError) as error:
            raise TerraformOperatorError("Terraform plan JSON is invalid") from error
        resource_counts = review_layer_plan(
            plan_document,
            layer,
            expected_project_id=intent.project_id,
        )
        if resource_counts["delete"]:
            resources = tuple(
                sorted(
                    cast(str, change.get("address"))
                    for change in cast(list[Mapping[str, Any]], plan_document["resource_changes"])
                    if isinstance(change.get("change"), Mapping)
                    and change["change"].get("actions") == ["delete"]
                )
            )
            if approve_legacy_retirement is None or not approve_legacy_retirement(resources):
                raise TerraformOperatorError("legacy owner-bootstrap retirement was not approved")
        _private_write(
            temporary_rendered,
            json.dumps(plan_document, indent=2, sort_keys=True),
        )
        version_output = runner.run(
            ["terraform", "version", "-json"],
            cwd=root,
            environment=environment,
            timeout_seconds=30,
        )
        try:
            version = json.loads(version_output)
            terraform_version = version["terraform_version"]
            provider_versions = version.get("provider_selections", {})
            if not isinstance(terraform_version, str) or not isinstance(provider_versions, dict):
                raise TypeError
        except (json.JSONDecodeError, KeyError, TypeError) as error:
            raise TerraformOperatorError("Terraform version readback is invalid") from error
        record = ValidatedTerraformPlanRecord(
            deployment_id=intent.deployment_id,
            plan_kind=layer,
            intent_digest=document_digest(intent),
            input_record_digests=_plan_input_digests(deployment_directory, layer),
            saved_plan_digest=file_digest(temporary_plan, "saved Terraform plan"),
            rendered_plan_digest=file_digest(temporary_rendered, "rendered Terraform plan"),
            terraform_version=terraform_version,
            provider_versions={str(key): str(value) for key, value in provider_versions.items()},
            resource_action_counts=resource_counts,
            validated_at=datetime.now(UTC),
        )
        try:
            os.replace(temporary_plan, plan_path)
            os.replace(temporary_rendered, rendered_path)
        except OSError as error:
            raise TerraformOperatorError(
                "validated Terraform plan could not be installed"
            ) from error
    store.write_validated_plan(deployment_directory, record)
    return record


def apply_layer_plan(
    *,
    store: OperatorRecordStore,
    deployment_directory: Path,
    layer: TerraformLayer,
    runner: CommandRunner,
    bootstrap_inspector: BootstrapStateInspector | None = None,
    prepare_legacy_retirement: Callable[[ValidatedTerraformPlanRecord], None] | None = None,
) -> TerraformApplyRecord:
    """Apply or reuse only the previously validated exact saved plan."""

    existing = load_apply_result_if_present(
        store=store,
        deployment_directory=deployment_directory,
        layer=layer,
    )
    if existing is not None:
        return existing
    intent = store.load_intent(deployment_directory)
    plan_record = load_validated_plan_if_present(
        store=store,
        deployment_directory=deployment_directory,
        layer=layer,
    )
    if plan_record is None:
        raise TerraformOperatorError("Terraform apply requires an exact validated plan")
    plan_path = deployment_directory / "terraform" / layer / "plan.tfplan"
    if plan_record.saved_plan_digest != file_digest(plan_path, "saved Terraform plan"):
        raise TerraformOperatorError("saved Terraform plan no longer matches its review")
    if plan_record.resource_action_counts.get("delete"):
        if prepare_legacy_retirement is None:
            raise TerraformOperatorError(
                "legacy owner-bootstrap database retirement was not prepared"
            )
        prepare_legacy_retirement(plan_record)
    environment = _terraform_environment(deployment_directory / "terraform" / layer)
    selection: TerraformBootstrapBackendSelection | None = None
    if layer == "bootstrap":
        selection = store.load_bootstrap_backend_selection(deployment_directory)
        root = _prepare_bootstrap_configuration(
            deployment_directory / "terraform" / layer,
            selection,
            require_existing=True,
        )
    else:
        root = ROOTS[layer]
    checkpoint: TerraformBootstrapLocalApplyCheckpoint | None = None
    checkpoint_path = deployment_directory / BOOTSTRAP_LOCAL_APPLY_CHECKPOINT_RELATIVE_PATH
    if layer == "bootstrap" and selection is not None and selection.backend_mode == "local_create":
        if _present(checkpoint_path):
            checkpoint = store.load_bootstrap_local_apply_checkpoint(deployment_directory)
            lineage, serial = _validated_local_bootstrap_state(
                deployment_directory=deployment_directory,
                project_id=intent.project_id,
                bucket_name=selection.state_bucket,
            )
            if lineage != checkpoint.state_lineage or serial != checkpoint.state_serial:
                raise TerraformOperatorError("bootstrap local apply checkpoint state disagrees")
        else:
            runner.run(
                [
                    "terraform",
                    "apply",
                    "-input=false",
                    "-lock-timeout=60s",
                    "-no-color",
                    str(plan_path),
                ],
                cwd=root,
                environment=environment,
                timeout_seconds=1800,
            )
            lineage, serial = _validated_local_bootstrap_state(
                deployment_directory=deployment_directory,
                project_id=intent.project_id,
                bucket_name=selection.state_bucket,
            )
            checkpoint = TerraformBootstrapLocalApplyCheckpoint(
                deployment_id=intent.deployment_id,
                saved_plan_digest=plan_record.saved_plan_digest,
                local_state_digest=file_digest(
                    deployment_directory / "terraform/bootstrap/terraform.tfstate",
                    "bootstrap local Terraform state",
                ),
                state_lineage=lineage,
                state_serial=serial,
                applied_at=datetime.now(UTC),
            )
            store.write_bootstrap_local_apply_checkpoint(deployment_directory, checkpoint)
        _migrate_bootstrap_state(
            runner=runner,
            inspector=bootstrap_inspector or GcloudBootstrapStateInspector(GcloudCommandRunner()),
            layer_directory=deployment_directory / "terraform" / layer,
            selection=selection,
            checkpoint=checkpoint,
        )
    else:
        runner.run(
            [
                "terraform",
                "apply",
                "-input=false",
                "-lock-timeout=60s",
                "-no-color",
                str(plan_path),
            ],
            cwd=root,
            environment=environment,
            timeout_seconds=1800,
        )
    if plan_record.resource_action_counts.get("delete"):
        state_addresses = frozenset(
            line.strip()
            for line in runner.run(
                ["terraform", "state", "list"],
                cwd=root,
                environment=environment,
                timeout_seconds=180,
            ).splitlines()
            if line.strip()
        )
        remaining = sorted(
            set(LEGACY_OWNER_BOOTSTRAP_RETIREMENT_RESOURCES).intersection(state_addresses)
        )
        if remaining:
            raise TerraformOperatorError(
                "legacy owner-bootstrap retirement remains in Terraform state"
            )
    record = TerraformApplyRecord(
        deployment_id=intent.deployment_id,
        plan_kind=layer,
        validated_plan_record_digest=document_digest(plan_record),
        saved_plan_digest=plan_record.saved_plan_digest,
        application_source_revision=intent.application_source_revision,
        applied_at=datetime.now(UTC),
    )
    store.write_apply_result(deployment_directory, record)
    return record


def record_layer_output(
    *,
    store: OperatorRecordStore,
    deployment_directory: Path,
    layer: TerraformLayer,
    runner: CommandRunner,
) -> TerraformOutputRecord:
    """Read and bind or reuse the layer's explicit non-secret output record."""

    existing = load_output_record_if_present(
        store=store,
        deployment_directory=deployment_directory,
        layer=layer,
    )
    if existing is not None:
        return existing
    intent = store.load_intent(deployment_directory)
    if (
        load_apply_result_if_present(
            store=store,
            deployment_directory=deployment_directory,
            layer=layer,
        )
        is None
    ):
        raise TerraformOperatorError("Terraform output requires an exact apply record")
    layer_directory = deployment_directory / "terraform" / layer
    root = ROOTS[layer]
    data_directory_name = ".terraform-data"
    if layer == "bootstrap":
        selection = store.load_bootstrap_backend_selection(deployment_directory)
        if selection.backend_mode == "local_create":
            data_directory_name = ".terraform-remote-data"
        else:
            root = _prepare_bootstrap_configuration(
                layer_directory,
                selection,
                require_existing=True,
            )
    environment = _terraform_environment(layer_directory, data_directory_name=data_directory_name)
    arguments = ["terraform", "output", "-json"]
    rendered = runner.run(
        arguments,
        cwd=root,
        environment=environment,
        timeout_seconds=180,
    )
    try:
        document = cast(dict[str, Any], json.loads(rendered))
    except (json.JSONDecodeError, TypeError) as error:
        raise TerraformOperatorError("Terraform output JSON is invalid") from error
    validate_output_document(
        document,
        layer,
        require_live_provider_metadata=intent.preflight_result_digest is not None,
    )
    output_path = layer_directory / "output.json"
    _private_write(output_path, json.dumps(document, indent=2, sort_keys=True))
    apply_record = TerraformApplyRecord.model_validate(
        read_private_json(
            deployment_directory / "records" / f"{layer}-apply-result.v1.json",
            "Terraform apply record",
        )
    )
    record = TerraformOutputRecord(
        deployment_id=intent.deployment_id,
        plan_kind=layer,
        apply_record_digest=document_digest(apply_record),
        output_digest=file_digest(output_path, "Terraform output"),
        recorded_at=datetime.now(UTC),
    )
    store.write_output_record(deployment_directory, record)
    return record


def _accept(prompt: str) -> bool:
    try:
        answer = read_approval(prompt)
    except (EOFError, KeyboardInterrupt):
        return False
    return answer.strip().lower() in {"y", "yes"}


def approve_legacy_owner_bootstrap_retirement(resources: tuple[str, ...]) -> bool:
    """Display and separately approve the one exact legacy foundation retirement."""

    if not resources or not set(resources).issubset(LEGACY_OWNER_BOOTSTRAP_RETIREMENT_RESOURCES):
        raise TerraformOperatorError("legacy owner-bootstrap retirement set is invalid")
    print("LEGACY OWNER-BOOTSTRAP RETIREMENT", file=sys.stderr)
    print(
        "The reviewed foundation plan will permanently remove these superseded resources:",
        file=sys.stderr,
    )
    for resource in resources:
        print(f"  - {resource}", file=sys.stderr)
    print(
        "This does not delete the Principal store or principal_bootstrap_state row. Future "
        "deployments do not repeat this retirement.",
        file=sys.stderr,
    )
    return _accept("Approve this exact one-time legacy retirement? [y/N] ")


def active_account_and_adc(gcloud: GcloudCommandRunner) -> str:
    account_result = gcloud.run(["auth", "list", "--filter=status:ACTIVE", "--format=json"])
    adc_result = gcloud.run(["auth", "application-default", "print-access-token"])
    if account_result.returncode != 0 or adc_result.returncode != 0:
        raise ProjectOperationError(
            "active gcloud account and application-default login are required"
        )
    try:
        accounts = json.loads(account_result.stdout)
        active = [
            item["account"]
            for item in accounts
            if isinstance(item, dict)
            and item.get("status") == "ACTIVE"
            and isinstance(item.get("account"), str)
        ]
    except (json.JSONDecodeError, KeyError, TypeError) as error:
        raise ProjectOperationError("active gcloud account readback failed") from error
    if len(active) != 1 or not adc_result.stdout.strip():
        raise ProjectOperationError("exactly one active gcloud account and valid ADC are required")
    return cast(str, active[0])


def main(arguments: Sequence[str] | None = None) -> int:
    """Plan, apply, or read back one exact transaction layer with explicit approval.

    Returns ``0`` on success and ``2`` after printing a bounded refusal for an expected
    failure. An exception that no boundary classified reaches the final safety net, which
    records it once and prints only its safe diagnostic ID, then returns ``3``.
    ``KeyboardInterrupt`` and ``SystemExit`` propagate unchanged.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("plan", "apply", "output"))
    parser.add_argument("--layer", choices=tuple(ROOTS), required=True)
    parser.add_argument("--deployment-id", required=True)
    parser.add_argument(
        "--project-environment-file",
        type=Path,
        default=DEFAULT_PROJECT_ENVIRONMENT_FILE,
    )
    parser.add_argument("--records-root", type=Path, default=DEFAULT_OPERATOR_RECORDS_ROOT)
    parser.add_argument(
        "--debug",
        action="store_true",
        help="emit bounded redacted Terraform command diagnostics",
    )
    selected = parser.parse_args(arguments)
    layer = cast(TerraformLayer, selected.layer)
    diagnostics: OperatorDiagnostics | None = None
    try:
        project_environment = load_project_environment(
            os.environ, selected.project_environment_file
        )
        project = ProjectConfiguration.from_environment(
            project_environment,
            require_number=True,
            require_name=False,
        )
        store = OperatorRecordStore(selected.records_root)
        deployment_directory = store.find_deployment(selected.deployment_id)
        intent = store.load_intent(deployment_directory)
        if (
            project.project_id != intent.project_id
            or project.project_number != intent.project_number
        ):
            raise TerraformOperatorError("project environment does not match deployment intent")
        expected_variables = build_layer_variables(
            store=store,
            deployment_directory=deployment_directory,
            layer=layer,
            project_environment=project_environment,
        )
        actual_variables = read_private_json(
            deployment_directory / "terraform" / layer / "variables.tfvars.json",
            "Terraform variables",
        )
        if actual_variables != expected_variables:
            raise TerraformOperatorError("Terraform variables disagree with current exact inputs")
        existing_record: object | None
        if selected.operation == "plan":
            existing_record = load_validated_plan_if_present(
                store=store,
                deployment_directory=deployment_directory,
                layer=layer,
            )
        elif selected.operation == "apply":
            existing_record = load_apply_result_if_present(
                store=store,
                deployment_directory=deployment_directory,
                layer=layer,
            )
        else:
            existing_record = load_output_record_if_present(
                store=store,
                deployment_directory=deployment_directory,
                layer=layer,
            )
        debug = debug_enabled(selected.debug, os.environ)
        diagnostics = OperatorDiagnostics("terraform", debug=debug)
        status: dict[str, object]
        print("FINANCE TERRAFORM OPERATION", file=sys.stderr)
        print(f"Operation: {selected.operation.title()}", file=sys.stderr)
        print(f"Layer: {layer}", file=sys.stderr)
        print(f"Project: {intent.project_id} ({intent.project_number})", file=sys.stderr)
        print(f"Source revision: {intent.application_source_revision}", file=sys.stderr)
        print(f"Deployment ID: {intent.deployment_id}", file=sys.stderr)
        print(
            "This operation is limited to the selected Finance layer and exact immutable "
            "transaction. It cannot register App Platform, change DNS/OAuth, or access the former "
            "project.",
            file=sys.stderr,
        )
        if existing_record is not None:
            print(
                "Exact stage evidence already exists and passed all immutable bindings; "
                "Terraform and provider inspection will be skipped.",
                file=sys.stderr,
            )
            outcome = "unchanged"
            if selected.operation == "plan":
                plan_record = cast(ValidatedTerraformPlanRecord, existing_record)
                status = {
                    "plan_digest": plan_record.saved_plan_digest,
                    "resource_action_counts": plan_record.resource_action_counts,
                }
            elif selected.operation == "apply":
                apply_record = cast(TerraformApplyRecord, existing_record)
                status = {
                    "applied": apply_record.status == "succeeded",
                    "plan_digest": apply_record.saved_plan_digest,
                }
            else:
                output_record = cast(TerraformOutputRecord, existing_record)
                status = {"output_digest": output_record.output_digest}
        else:
            outcome = "created"
            apply_plan_record: ValidatedTerraformPlanRecord | None = None
            if not _accept(
                "Inspect the active gcloud identity, ADC, project, and Terraform state? [y/N] "
            ):
                raise TerraformOperatorError("Terraform provider inspection was not approved")
            gcloud = GcloudCommandRunner(diagnostics=diagnostics)
            account = active_account_and_adc(gcloud)
            GcpProjectLifecycle(gcloud).check(project)
            print(f"Authenticated account: {account}", file=sys.stderr)
            if selected.operation == "apply":
                apply_plan_record = load_validated_plan_if_present(
                    store=store,
                    deployment_directory=deployment_directory,
                    layer=layer,
                )
                if apply_plan_record is None:
                    raise TerraformOperatorError("Terraform apply requires an exact validated plan")
                print(
                    "Apply uses the already reviewed saved plan without replanning.",
                    file=sys.stderr,
                )
                if apply_plan_record.resource_action_counts.get("delete"):
                    print(
                        "The saved plan contains the separately approved one-time legacy "
                        "owner-bootstrap retirement.",
                        file=sys.stderr,
                    )
            prompt = f"Proceed with exact Terraform {selected.operation}? [y/N] "
            if (
                selected.operation == "apply"
                and apply_plan_record is not None
                and apply_plan_record.resource_action_counts.get("delete")
            ):
                prompt = "Apply the exact approved legacy retirement plan? [y/N] "
            if not _accept(prompt):
                raise TerraformOperatorError("Terraform operation was not approved")
            runner = SubprocessCommandRunner(debug=debug)
            bootstrap_inspector = GcloudBootstrapStateInspector(gcloud)
            if selected.operation == "plan":
                plan_record = create_layer_plan(
                    store=store,
                    deployment_directory=deployment_directory,
                    layer=layer,
                    runner=runner,
                    bootstrap_inspector=bootstrap_inspector,
                    approve_legacy_retirement=approve_legacy_owner_bootstrap_retirement,
                )
                status = {
                    "plan_digest": plan_record.saved_plan_digest,
                    "resource_action_counts": plan_record.resource_action_counts,
                }
                if plan_record.resource_action_counts.get("delete"):
                    status["legacy_owner_bootstrap_retirement"] = "approved"
            elif selected.operation == "apply":
                apply_record = apply_layer_plan(
                    store=store,
                    deployment_directory=deployment_directory,
                    layer=layer,
                    runner=runner,
                    bootstrap_inspector=bootstrap_inspector,
                    prepare_legacy_retirement=(
                        lambda _record: prepare_legacy_owner_bootstrap_database_retirement(
                            project_id=intent.project_id,
                            project_number=intent.project_number,
                            operator_account=account,
                            runner=gcloud,
                            diagnostics=diagnostics,
                        )
                    ),
                )
                status = {
                    "applied": apply_record.status == "succeeded",
                    "plan_digest": apply_record.saved_plan_digest,
                }
                plan_record = cast(
                    ValidatedTerraformPlanRecord,
                    load_validated_plan_if_present(
                        store=store,
                        deployment_directory=deployment_directory,
                        layer=layer,
                    ),
                )
                if plan_record.resource_action_counts.get("delete"):
                    status["legacy_owner_bootstrap_retirement"] = "completed"
            else:
                output_record = record_layer_output(
                    store=store,
                    deployment_directory=deployment_directory,
                    layer=layer,
                    runner=runner,
                )
                status = {"output_digest": output_record.output_digest}
        if layer == "bootstrap":
            selection = store.load_bootstrap_backend_selection(deployment_directory)
            status["bootstrap_backend_mode"] = selection.backend_mode
            status["bootstrap_state_prefix"] = selection.state_prefix
    except UnexpectedInfrastructureError as error:
        print(f"Finance Terraform operation failed: {error}", file=sys.stderr)
        return 3
    except (
        LegacyOwnerBootstrapRetirementError,
        OperatorRecordError,
        OperatorDiagnosticsError,
        ProjectConfigurationError,
        ProjectOperationError,
        TerraformOperatorError,
        ValueError,
    ) as error:
        print(f"Finance Terraform operation refused: {error}", file=sys.stderr)
        return 2
    except Exception as error:
        unexpected = record_entrypoint_failure("terraform", error, diagnostics=diagnostics)
        print(f"Finance Terraform operation failed: {unexpected}", file=sys.stderr)
        return 3
    print(
        json.dumps(
            {
                "deployment_id": selected.deployment_id,
                "layer": layer,
                "operation": selected.operation,
                "outcome": outcome,
                "status": "passed",
                **status,
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
