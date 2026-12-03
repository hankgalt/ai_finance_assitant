"""Derive private Terraform layer variables from immutable Finance operator records."""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, cast

from finance_assistant_infrastructure.attachments import (
    build_attachment_variables,
    load_attachment_configuration_from_project_environment,
)
from finance_assistant_infrastructure.gcp_project import (
    BILLING_ACCOUNT_PATTERN,
    load_project_environment,
)
from finance_assistant_infrastructure.integration_input import (
    FinanceInfrastructureIntegrationInput,
    consume_infrastructure_integration_input,
)
from finance_assistant_infrastructure.operator_records import (
    IMAGE_PUBLICATION_RELATIVE_PATH,
    INTEGRATION_INPUT_RELATIVE_PATH,
    ImagePublicationRecord,
    OperatorRecordError,
    OperatorRecordStore,
    PlatformIntegrationRecord,
    read_private_json,
)

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_PROJECT_ENVIRONMENT_FILE = REPO_ROOT / ".env" / ".gcp.env"
IMAGE_POLICY_PATH = REPO_ROOT / "contracts/deployment/app-platform-images.v1.json"
LayerWithInputs = Literal["bootstrap", "delivery", "foundation", "attachments"]


@dataclass(frozen=True, slots=True)
class LayerInputResult:
    """Created-or-reused result for one exact private Terraform variable file."""

    path: Path
    status: Literal["created", "unchanged"]


def _model(path: Path, model: type[Any], description: str) -> Any:
    try:
        return model.model_validate(read_private_json(path, description))
    except ValueError as error:
        raise OperatorRecordError(f"{description} is invalid") from error


def _integration(
    deployment_directory: Path,
) -> tuple[PlatformIntegrationRecord, FinanceInfrastructureIntegrationInput]:
    record = cast(
        PlatformIntegrationRecord,
        _model(
            deployment_directory / "records/platform-integration.v1.json",
            PlatformIntegrationRecord,
            "Platform integration record",
        ),
    )
    document = read_private_json(
        deployment_directory / INTEGRATION_INPUT_RELATIVE_PATH,
        "Finance infrastructure integration input",
    )
    try:
        integration = consume_infrastructure_integration_input(
            document,
            expected_digest=record.infrastructure_input_digest,
        )
    except ValueError as error:
        raise OperatorRecordError("Finance infrastructure integration input is invalid") from error
    return record, integration


def _output_value(
    deployment_directory: Path,
    layer: Literal["bootstrap", "delivery"],
) -> Mapping[str, Any] | str:
    document = read_private_json(
        deployment_directory / "terraform" / layer / "output.json",
        f"{layer} Terraform output",
    )
    entry = document.get("staging_state_bucket" if layer == "bootstrap" else "delivery")
    if not isinstance(entry, Mapping) or entry.get("sensitive") is not False:
        raise OperatorRecordError(f"{layer} Terraform output is invalid")
    value = entry.get("value")
    if not isinstance(value, (str, Mapping)):
        raise OperatorRecordError(f"{layer} Terraform output is invalid")
    return value


def _image_policy() -> dict[str, Any]:
    try:
        value = json.loads(IMAGE_POLICY_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise OperatorRecordError("App Platform image policy is unavailable or invalid") from error
    if not isinstance(value, dict):
        raise OperatorRecordError("App Platform image policy is unavailable or invalid")
    return cast(dict[str, Any], value)


def build_layer_variables(
    *,
    store: OperatorRecordStore,
    deployment_directory: Path,
    layer: LayerWithInputs,
    project_environment: Mapping[str, str],
) -> dict[str, object]:
    """Return one complete Terraform variable object without provider access or mutation."""

    intent = store.load_intent(deployment_directory)
    if layer == "attachments":
        configuration = load_attachment_configuration_from_project_environment(
            project_environment=project_environment,
            records_root=store.root,
            deployment_directory=deployment_directory,
        )
        integration_document = read_private_json(
            configuration.integration_input_path,
            "Finance infrastructure integration input",
        )
        migration_document = read_private_json(
            configuration.migration_readback_path,
            "Finance migration readback",
        )
        return build_attachment_variables(
            configuration,
            integration_document,
            migration_document,
        )
    platform_record, integration = _integration(deployment_directory)
    if (
        platform_record.deployment_id != intent.deployment_id
        or integration.application_project.project_id != intent.project_id
        or integration.application_project.project_number != intent.project_number
    ):
        raise OperatorRecordError("Platform integration does not match deployment intent")
    if layer == "bootstrap":
        return {"project_id": intent.project_id, "region": integration.network.region}

    state_bucket = _output_value(deployment_directory, "bootstrap")
    expected_bucket = f"{intent.project_id}-aifa-tf-staging"
    if state_bucket != expected_bucket:
        raise OperatorRecordError("bootstrap output does not identify the selected state bucket")
    if layer == "delivery":
        policy = _image_policy()
        identity = policy.get("repository_identity")
        repository = policy.get("source_repository")
        if not isinstance(identity, Mapping) or not isinstance(repository, str):
            raise OperatorRecordError("App Platform image policy is invalid")
        repository_id = identity.get("repository_id")
        repository_owner_id = identity.get("repository_owner_id")
        if not all(
            isinstance(value, str) and value.isdigit()
            for value in (repository_id, repository_owner_id)
        ):
            raise OperatorRecordError("App Platform repository identity policy is invalid")
        return {
            "project_id": intent.project_id,
            "region": integration.network.region,
            "state_bucket_name": state_bucket,
            "repository": repository,
            "repository_id": repository_id,
            "repository_owner_id": repository_owner_id,
            "ref": f"refs/heads/{intent.source_branch}",
        }

    project_id = project_environment.get("FA_GCP_PROJECT_ID", "").strip()
    project_number = project_environment.get("FA_GCP_PROJECT_NUMBER", "").strip()
    billing_account_id = project_environment.get("FA_GCP_BILLING_ACCOUNT_ID", "").strip()
    budget_value = project_environment.get("FA_GCP_MONTHLY_BUDGET_USD", "").strip()
    if project_id != intent.project_id or project_number != intent.project_number:
        raise OperatorRecordError("project environment does not match deployment intent")
    if BILLING_ACCOUNT_PATTERN.fullmatch(billing_account_id) is None:
        raise OperatorRecordError("Finance billing account selection is invalid")
    if not budget_value.isdigit() or not 1 <= int(budget_value) <= 10_000:
        raise OperatorRecordError("FA_GCP_MONTHLY_BUDGET_USD must be between 1 and 10000")
    delivery = _output_value(deployment_directory, "delivery")
    if not isinstance(delivery, Mapping):
        raise OperatorRecordError("delivery Terraform output is invalid")
    delivery_identity = delivery.get("delivery_identity")
    if not isinstance(delivery_identity, Mapping):
        raise OperatorRecordError("delivery Terraform output has no identity")
    delivery_email = delivery_identity.get("service_account_email")
    expected_email = f"finance-staging-plan@{intent.project_id}.iam.gserviceaccount.com"
    if delivery_email != expected_email:
        raise OperatorRecordError("delivery identity does not match the selected Finance project")
    images = cast(
        ImagePublicationRecord,
        _model(
            deployment_directory / IMAGE_PUBLICATION_RELATIVE_PATH,
            ImagePublicationRecord,
            "image publication record",
        ),
    )
    if (
        images.deployment_id != intent.deployment_id
        or images.application_source_revision != intent.application_source_revision
        or images.project_id != intent.project_id
        or images.region != integration.network.region
    ):
        raise OperatorRecordError("image publication does not match deployment intent")
    return {
        "project_id": intent.project_id,
        "project_number": intent.project_number,
        "region": integration.network.region,
        "billing_account_id": billing_account_id,
        "monthly_budget_usd": int(budget_value),
        "delivery_service_account_email": delivery_email,
        "integration_bundle_digest": integration.integration_bundle_digest,
        "platform_network": {
            "host_project_id": integration.network.host_project_id,
            "host_project_number": integration.network.host_project_number,
            "network_reference": integration.network.network_reference,
            "subnetwork_reference": integration.network.subnetwork_reference,
            "egress_mode": integration.network.egress_mode,
        },
        "backend_image": images.backend_image,
        "cloud_sql_proxy_image": images.cloud_sql_proxy_image,
        "database_tier": "db-g1-small",
    }


def ensure_layer_variables(
    *,
    store: OperatorRecordStore,
    deployment_directory: Path,
    layer: LayerWithInputs,
    project_environment: Mapping[str, str],
) -> LayerInputResult:
    """Create or reuse one exact private Terraform variable file for a transaction layer."""

    variables = build_layer_variables(
        store=store,
        deployment_directory=deployment_directory,
        layer=layer,
        project_environment=project_environment,
    )
    path = deployment_directory / "terraform" / layer / "variables.tfvars.json"
    if path.exists() or path.is_symlink():
        existing = read_private_json(path, "Terraform variables")
        if existing != variables:
            raise OperatorRecordError("Terraform variables disagree with current exact inputs")
        return LayerInputResult(path=path, status="unchanged")
    rendered = json.dumps(variables, indent=2, sort_keys=True, allow_nan=False) + "\n"
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            output.write(rendered)
    except OSError as error:
        raise OperatorRecordError("Terraform variables could not be created") from error
    return LayerInputResult(path=path, status="created")


def write_layer_variables(
    *,
    store: OperatorRecordStore,
    deployment_directory: Path,
    layer: LayerWithInputs,
    project_environment: Mapping[str, str],
) -> Path:
    """Compatibility interface returning the created-or-reused exact variable-file path."""

    return ensure_layer_variables(
        store=store,
        deployment_directory=deployment_directory,
        layer=layer,
        project_environment=project_environment,
    ).path


def load_layer_project_environment(
    path: Path = DEFAULT_PROJECT_ENVIRONMENT_FILE,
) -> dict[str, str]:
    """Load the shared project/budget selection without shell evaluation."""

    return load_project_environment(os.environ, path)
