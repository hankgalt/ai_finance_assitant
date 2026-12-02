"""Exact-plan Terraform execution for one immutable Finance deployment transaction."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol, cast

from finance_assistant_infrastructure.gcp_project import (
    GcloudCommandRunner,
    GcpProjectLifecycle,
    ProjectConfiguration,
    ProjectConfigurationError,
    ProjectOperationError,
    load_project_environment,
)
from finance_assistant_infrastructure.integration_input import document_digest
from finance_assistant_infrastructure.operator_records import (
    DEFAULT_OPERATOR_RECORDS_ROOT,
    REPO_ROOT,
    OperatorRecordError,
    OperatorRecordStore,
    TerraformApplyRecord,
    TerraformOutputRecord,
    ValidatedTerraformPlanRecord,
    file_digest,
    read_private_json,
)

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
        "google_secret_manager_secret": 2,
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


class TerraformOperatorError(RuntimeError):
    """Raised before or after a bounded Terraform operation without leaking provider output."""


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


class SubprocessCommandRunner:
    """Execute Terraform without reflecting provider output, credentials, or local paths."""

    def run(
        self,
        arguments: Sequence[str],
        *,
        cwd: Path,
        environment: Mapping[str, str],
        timeout_seconds: int,
    ) -> str:
        try:
            completed = subprocess.run(
                list(arguments),
                cwd=cwd,
                env=dict(environment),
                check=False,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise TerraformOperatorError("Terraform operation did not complete") from error
        if completed.returncode != 0:
            raise TerraformOperatorError("Terraform operation failed")
        return completed.stdout


def review_layer_plan(
    plan: Mapping[str, Any],
    layer: TerraformLayer,
    *,
    expected_project_id: str | None = None,
) -> dict[str, int]:
    """Require the exact create/no-op resource family for one Slice 4 Terraform layer."""

    changes = plan.get("resource_changes")
    if not isinstance(changes, list) or not changes:
        raise TerraformOperatorError("Terraform plan contains no reviewable resources")
    counts: Counter[str] = Counter()
    for raw_change in changes:
        if not isinstance(raw_change, Mapping) or raw_change.get("mode", "managed") != "managed":
            raise TerraformOperatorError("Terraform plan contains an unsupported resource")
        resource_type = raw_change.get("type")
        change = raw_change.get("change")
        if not isinstance(resource_type, str) or not isinstance(change, Mapping):
            raise TerraformOperatorError("Terraform plan contains a malformed resource")
        actions = change.get("actions")
        if (
            not isinstance(actions, list)
            or not actions
            or any(action not in {"create", "no-op"} for action in actions)
        ):
            raise TerraformOperatorError("Terraform plan contains a mutating successor action")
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
        counts[resource_type] += 1
    expected = EXPECTED_RESOURCE_TYPE_COUNTS[layer]
    if dict(counts) != expected:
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
    return dict(sorted(counts.items()))


def validate_output_document(document: Mapping[str, Any], layer: TerraformLayer) -> None:
    """Accept only the explicit non-sensitive output interface for one layer."""

    if set(document) != EXPECTED_OUTPUT_KEYS[layer]:
        raise TerraformOperatorError("Terraform output keys do not match the selected layer")
    for value in document.values():
        if not isinstance(value, Mapping) or value.get("sensitive") is not False:
            raise TerraformOperatorError("Terraform output is malformed or sensitive")
        if "value" not in value:
            raise TerraformOperatorError("Terraform output has no value")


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


def _bootstrap_configuration_files() -> dict[Path, bytes]:
    """Return the exact source files for one transaction-local bootstrap configuration."""

    source_root = ROOTS["bootstrap"]
    files = {
        Path("app-platform-bootstrap") / path.name: path.read_bytes()
        for path in source_root.iterdir()
        if path.is_file()
        and (path.suffix == ".tf" or path.name == ".terraform.lock.hcl")
        and path.name != "backend.tf"
    }
    files[Path("app-platform-bootstrap/backend.tf")] = b'terraform {\n  backend "local" {}\n}\n'
    module_root = REPO_ROOT / "infrastructure/terraform/modules/terraform_state"
    for path in module_root.rglob("*"):
        if path.is_file():
            files[Path("modules/terraform_state") / path.relative_to(module_root)] = (
                path.read_bytes()
            )
    return files


def _prepare_bootstrap_configuration(layer_directory: Path) -> Path:
    """Materialize or verify the immutable local-backend bootstrap working configuration."""

    configuration_root = layer_directory / "configuration"
    bootstrap_root = configuration_root / "app-platform-bootstrap"
    expected = _bootstrap_configuration_files()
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


def _init_arguments(layer: TerraformLayer, project_id: str, layer_directory: Path) -> list[str]:
    if layer == "bootstrap":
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


def _migrate_bootstrap_state(
    *,
    runner: CommandRunner,
    layer_directory: Path,
    project_id: str,
) -> None:
    """Push the newly created state-bucket state into its own remote backend exactly once."""

    local_state = layer_directory / "terraform.tfstate"
    try:
        local_state.chmod(0o600)
    except OSError as error:
        raise TerraformOperatorError("bootstrap Terraform state could not be protected") from error
    file_digest(local_state, "bootstrap Terraform state")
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
            f"-backend-config=bucket={project_id}-aifa-tf-staging",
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


def create_layer_plan(
    *,
    store: OperatorRecordStore,
    deployment_directory: Path,
    layer: TerraformLayer,
    runner: CommandRunner,
) -> ValidatedTerraformPlanRecord:
    """Create, policy-review, and bind one exact saved Terraform plan without applying it."""

    intent = store.load_intent(deployment_directory)
    layer_directory = deployment_directory / "terraform" / layer
    variables_path = layer_directory / "variables.tfvars.json"
    read_private_json(variables_path, "Terraform variables")
    plan_path = layer_directory / "plan.tfplan"
    rendered_path = layer_directory / "plan.json"
    if plan_path.exists() or rendered_path.exists():
        raise TerraformOperatorError("Terraform plan assets already exist")
    root = (
        _prepare_bootstrap_configuration(layer_directory) if layer == "bootstrap" else ROOTS[layer]
    )
    environment = _terraform_environment(layer_directory)
    runner.run(
        _init_arguments(layer, intent.project_id, layer_directory),
        cwd=root,
        environment=environment,
        timeout_seconds=180,
    )
    arguments = [
        "terraform",
        "plan",
        "-input=false",
        "-lock-timeout=60s",
        "-no-color",
        f"-out={plan_path}",
        f"-var-file={variables_path}",
    ]
    runner.run(arguments, cwd=root, environment=environment, timeout_seconds=900)
    try:
        plan_path.chmod(0o600)
    except OSError as error:
        raise TerraformOperatorError("saved Terraform plan could not be protected") from error
    rendered = runner.run(
        ["terraform", "show", "-json", str(plan_path)],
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
    _private_write(rendered_path, json.dumps(plan_document, indent=2, sort_keys=True))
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
        input_record_digests={"variables": file_digest(variables_path, "Terraform variables")},
        saved_plan_digest=file_digest(plan_path, "saved Terraform plan"),
        rendered_plan_digest=file_digest(rendered_path, "rendered Terraform plan"),
        terraform_version=terraform_version,
        provider_versions={str(key): str(value) for key, value in provider_versions.items()},
        resource_action_counts=resource_counts,
        validated_at=datetime.now(UTC),
    )
    store.write_validated_plan(deployment_directory, record)
    return record


def apply_layer_plan(
    *,
    store: OperatorRecordStore,
    deployment_directory: Path,
    layer: TerraformLayer,
    runner: CommandRunner,
) -> TerraformApplyRecord:
    """Apply only the previously validated saved plan and append its immutable result."""

    intent = store.load_intent(deployment_directory)
    plan_record_path = deployment_directory / "records" / f"{layer}-validated-plan.v1.json"
    plan_record = ValidatedTerraformPlanRecord.model_validate(
        read_private_json(plan_record_path, "validated Terraform plan record")
    )
    plan_path = deployment_directory / "terraform" / layer / "plan.tfplan"
    if plan_record.saved_plan_digest != file_digest(plan_path, "saved Terraform plan"):
        raise TerraformOperatorError("saved Terraform plan no longer matches its review")
    environment = _terraform_environment(deployment_directory / "terraform" / layer)
    root = (
        _prepare_bootstrap_configuration(deployment_directory / "terraform" / layer)
        if layer == "bootstrap"
        else ROOTS[layer]
    )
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
    if layer == "bootstrap":
        _migrate_bootstrap_state(
            runner=runner,
            layer_directory=deployment_directory / "terraform" / layer,
            project_id=intent.project_id,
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
    """Read and bind the selected layer's explicit post-apply non-secret outputs."""

    intent = store.load_intent(deployment_directory)
    layer_directory = deployment_directory / "terraform" / layer
    environment = _terraform_environment(
        layer_directory,
        data_directory_name=(
            ".terraform-remote-data" if layer == "bootstrap" else ".terraform-data"
        ),
    )
    arguments = ["terraform", "output", "-json"]
    rendered = runner.run(
        arguments,
        cwd=ROOTS[layer],
        environment=environment,
        timeout_seconds=180,
    )
    try:
        document = cast(dict[str, Any], json.loads(rendered))
    except (json.JSONDecodeError, TypeError) as error:
        raise TerraformOperatorError("Terraform output JSON is invalid") from error
    validate_output_document(document, layer)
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
        answer = input(prompt)
    except (EOFError, KeyboardInterrupt):
        return False
    return answer.strip().lower() in {"y", "yes"}


def _active_account_and_adc(gcloud: GcloudCommandRunner) -> str:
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
    """Plan, apply, or read back one exact transaction layer with explicit approval."""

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
    selected = parser.parse_args(arguments)
    layer = cast(TerraformLayer, selected.layer)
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
        if not _accept(
            "Inspect the active gcloud identity, ADC, project, and Terraform state? [y/N] "
        ):
            raise TerraformOperatorError("Terraform provider inspection was not approved")
        gcloud = GcloudCommandRunner()
        account = _active_account_and_adc(gcloud)
        GcpProjectLifecycle(gcloud).check(project)
        print(f"Authenticated account: {account}", file=sys.stderr)
        if selected.operation == "apply":
            print("Apply uses the already reviewed saved plan without replanning.", file=sys.stderr)
        if not _accept(f"Proceed with exact Terraform {selected.operation}? [y/N] "):
            raise TerraformOperatorError("Terraform operation was not approved")
        runner = SubprocessCommandRunner()
        status: dict[str, object]
        if selected.operation == "plan":
            plan_record = create_layer_plan(
                store=store,
                deployment_directory=deployment_directory,
                layer=layer,
                runner=runner,
            )
            status = {"plan_digest": plan_record.saved_plan_digest}
        elif selected.operation == "apply":
            apply_record = apply_layer_plan(
                store=store,
                deployment_directory=deployment_directory,
                layer=layer,
                runner=runner,
            )
            status = {"applied": apply_record.status == "succeeded"}
        else:
            output_record = record_layer_output(
                store=store,
                deployment_directory=deployment_directory,
                layer=layer,
                runner=runner,
            )
            status = {"output_digest": output_record.output_digest}
    except (
        OperatorRecordError,
        ProjectConfigurationError,
        ProjectOperationError,
        TerraformOperatorError,
        ValueError,
    ) as error:
        print(f"Finance Terraform operation refused: {error}", file=sys.stderr)
        return 2
    print(
        json.dumps(
            {
                "deployment_id": selected.deployment_id,
                "layer": layer,
                "operation": selected.operation,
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
