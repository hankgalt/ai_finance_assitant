"""Resume one exact Finance Terraform layer through input, plan, apply, and output."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast

from finance_assistant_infrastructure.attachments import (
    build_attachment_variables,
    load_attachment_configuration,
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
from finance_assistant_infrastructure.layer_inputs import (
    DEFAULT_PROJECT_ENVIRONMENT_FILE,
    build_layer_variables,
    write_layer_variables,
)
from finance_assistant_infrastructure.operator_records import (
    DEFAULT_OPERATOR_RECORDS_ROOT,
    OperatorRecordError,
    OperatorRecordStore,
    TerraformApplyRecord,
    TerraformOutputRecord,
    ValidatedTerraformPlanRecord,
    file_digest,
    read_private_json,
)
from finance_assistant_infrastructure.terraform_operator import (
    CommandRunner as TerraformCommandRunner,
)
from finance_assistant_infrastructure.terraform_operator import (
    SubprocessCommandRunner,
    TerraformOperatorError,
    active_account_and_adc,
    apply_layer_plan,
    create_layer_plan,
    record_layer_output,
    review_layer_plan,
    validate_output_document,
)

LayerStage = Literal["input", "plan", "apply", "output"]
StageStatus = Literal["created", "unchanged"]
DeployableLayer = Literal["bootstrap", "delivery", "foundation", "attachments"]


class LayerDeploymentError(RuntimeError):
    """Raised when a layer cannot safely resume from its immutable transaction state."""


@dataclass(frozen=True, slots=True)
class LayerProgress:
    """Validated completion posture for the four ordered layer stages."""

    input: bool
    plan: bool
    apply: bool
    output: bool

    @property
    def complete(self) -> bool:
        """Return whether every exact layer stage already has valid evidence."""

        return self.input and self.plan and self.apply and self.output

    def as_dict(self) -> dict[LayerStage, bool]:
        """Return the ordered machine-readable stage posture."""

        return {
            "input": self.input,
            "plan": self.plan,
            "apply": self.apply,
            "output": self.output,
        }


@dataclass(frozen=True, slots=True)
class LayerDeploymentResult:
    """Created-or-reused outcome for one complete layer transaction."""

    stages: dict[LayerStage, StageStatus]
    status: Literal["created", "resumed", "unchanged"]


def _present(path: Path) -> bool:
    return path.exists() or path.is_symlink()


def _complete_set(paths: tuple[Path, ...], description: str) -> bool:
    present = tuple(_present(path) for path in paths)
    if any(present) and not all(present):
        raise LayerDeploymentError(f"{description} is incomplete")
    return all(present)


def _expected_layer_variables(
    *,
    store: OperatorRecordStore,
    deployment_directory: Path,
    layer: DeployableLayer,
    project_environment: Mapping[str, str],
) -> dict[str, object]:
    if layer != "attachments":
        return build_layer_variables(
            store=store,
            deployment_directory=deployment_directory,
            layer=layer,
            project_environment=project_environment,
        )
    configuration = load_attachment_configuration(
        environment=project_environment,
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


def _write_attachment_variables(path: Path, variables: Mapping[str, object]) -> None:
    rendered = json.dumps(variables, indent=2, sort_keys=True, allow_nan=False) + "\n"
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            output.write(rendered)
    except OSError as error:
        raise LayerDeploymentError("attachment Terraform variables could not be created") from error


def inspect_layer_progress(
    *,
    store: OperatorRecordStore,
    deployment_directory: Path,
    layer: DeployableLayer,
    project_environment: Mapping[str, str],
) -> LayerProgress:
    """Validate every existing stage against current immutable inputs and return its posture."""

    prerequisite: DeployableLayer | None = {
        "bootstrap": None,
        "delivery": "bootstrap",
        "foundation": "delivery",
        "attachments": "foundation",
    }[layer]
    if prerequisite is not None:
        prerequisite_progress = inspect_layer_progress(
            store=store,
            deployment_directory=deployment_directory,
            layer=prerequisite,
            project_environment=project_environment,
        )
        if not prerequisite_progress.complete:
            raise LayerDeploymentError(f"{layer} requires a complete exact {prerequisite} layer")
    intent = store.load_intent(deployment_directory)
    expected_variables = _expected_layer_variables(
        store=store,
        deployment_directory=deployment_directory,
        layer=layer,
        project_environment=project_environment,
    )
    layer_directory = deployment_directory / "terraform" / layer
    variables_path = layer_directory / "variables.tfvars.json"
    input_complete = _present(variables_path)
    if input_complete:
        actual_variables = read_private_json(variables_path, "Terraform variables")
        if actual_variables != expected_variables:
            raise LayerDeploymentError("Terraform variables disagree with current exact inputs")

    plan_record_path = deployment_directory / "records" / f"{layer}-validated-plan.v1.json"
    saved_plan_path = layer_directory / "plan.tfplan"
    rendered_plan_path = layer_directory / "plan.json"
    plan_complete = _complete_set(
        (plan_record_path, saved_plan_path, rendered_plan_path),
        "Terraform plan stage",
    )
    plan_record: ValidatedTerraformPlanRecord | None = None
    if plan_complete:
        if not input_complete:
            raise LayerDeploymentError("Terraform plan exists without exact layer input")
        try:
            plan_record = ValidatedTerraformPlanRecord.model_validate(
                read_private_json(plan_record_path, "validated Terraform plan record")
            )
        except ValueError as error:
            raise LayerDeploymentError("validated Terraform plan record is invalid") from error
        rendered_plan = read_private_json(rendered_plan_path, "rendered Terraform plan")
        observed_counts = review_layer_plan(
            rendered_plan,
            layer,
            expected_project_id=intent.project_id,
        )
        plan_checks = {
            "deployment": plan_record.deployment_id == intent.deployment_id,
            "layer": plan_record.plan_kind == layer,
            "intent": plan_record.intent_digest == document_digest(intent),
            "input": plan_record.input_record_digests
            == {"variables": file_digest(variables_path, "Terraform variables")},
            "saved plan": plan_record.saved_plan_digest
            == file_digest(saved_plan_path, "saved Terraform plan"),
            "rendered plan": plan_record.rendered_plan_digest
            == file_digest(rendered_plan_path, "rendered Terraform plan"),
            "policy": plan_record.resource_action_counts == observed_counts,
        }
        failures = sorted(name for name, valid in plan_checks.items() if not valid)
        if failures:
            raise LayerDeploymentError(f"validated Terraform plan disagrees: {', '.join(failures)}")

    apply_record_path = deployment_directory / "records" / f"{layer}-apply-result.v1.json"
    apply_complete = _present(apply_record_path)
    apply_record: TerraformApplyRecord | None = None
    if apply_complete:
        if plan_record is None:
            raise LayerDeploymentError("Terraform apply exists without an exact validated plan")
        try:
            apply_record = TerraformApplyRecord.model_validate(
                read_private_json(apply_record_path, "Terraform apply record")
            )
        except ValueError as error:
            raise LayerDeploymentError("Terraform apply record is invalid") from error
        apply_checks = {
            "deployment": apply_record.deployment_id == intent.deployment_id,
            "layer": apply_record.plan_kind == layer,
            "source": apply_record.application_source_revision
            == intent.application_source_revision,
            "plan record": apply_record.validated_plan_record_digest
            == document_digest(plan_record),
            "saved plan": apply_record.saved_plan_digest == plan_record.saved_plan_digest,
        }
        failures = sorted(name for name, valid in apply_checks.items() if not valid)
        if failures:
            raise LayerDeploymentError(f"Terraform apply disagrees: {', '.join(failures)}")

    output_path = layer_directory / "output.json"
    output_record_path = deployment_directory / "records" / f"{layer}-output.v1.json"
    output_complete = _complete_set(
        (output_path, output_record_path),
        "Terraform output stage",
    )
    if output_complete:
        if apply_record is None:
            raise LayerDeploymentError("Terraform output exists without an exact apply record")
        output_document = read_private_json(output_path, "Terraform output")
        validate_output_document(output_document, layer)
        try:
            output_record = TerraformOutputRecord.model_validate(
                read_private_json(output_record_path, "Terraform output record")
            )
        except ValueError as error:
            raise LayerDeploymentError("Terraform output record is invalid") from error
        output_checks = {
            "deployment": output_record.deployment_id == intent.deployment_id,
            "layer": output_record.plan_kind == layer,
            "apply": output_record.apply_record_digest == document_digest(apply_record),
            "output": output_record.output_digest == file_digest(output_path, "Terraform output"),
        }
        failures = sorted(name for name, valid in output_checks.items() if not valid)
        if failures:
            raise LayerDeploymentError(f"Terraform output disagrees: {', '.join(failures)}")

    return LayerProgress(
        input=input_complete,
        plan=plan_complete,
        apply=apply_complete,
        output=output_complete,
    )


def deploy_layer(
    *,
    store: OperatorRecordStore,
    deployment_directory: Path,
    layer: DeployableLayer,
    project_environment: Mapping[str, str],
    approve_plan: Callable[[], bool],
    approve_apply: Callable[[ValidatedTerraformPlanRecord], bool],
    runner: TerraformCommandRunner | None = None,
) -> LayerDeploymentResult:
    """Create missing stages in order while revalidating and skipping exact completed stages."""

    selected_runner = runner or SubprocessCommandRunner()
    progress = inspect_layer_progress(
        store=store,
        deployment_directory=deployment_directory,
        layer=layer,
        project_environment=project_environment,
    )
    statuses: dict[LayerStage, StageStatus] = {
        stage: "unchanged" if complete else "created"
        for stage, complete in progress.as_dict().items()
    }
    initially_complete = sum(progress.as_dict().values())

    if not progress.input:
        if layer == "attachments":
            _write_attachment_variables(
                deployment_directory / "terraform/attachments/variables.tfvars.json",
                _expected_layer_variables(
                    store=store,
                    deployment_directory=deployment_directory,
                    layer=layer,
                    project_environment=project_environment,
                ),
            )
        else:
            write_layer_variables(
                store=store,
                deployment_directory=deployment_directory,
                layer=layer,
                project_environment=project_environment,
            )
    if not progress.plan:
        if not approve_plan():
            raise LayerDeploymentError("Terraform plan creation was not approved")
        create_layer_plan(
            store=store,
            deployment_directory=deployment_directory,
            layer=layer,
            runner=selected_runner,
        )
    plan_record = ValidatedTerraformPlanRecord.model_validate(
        read_private_json(
            deployment_directory / "records" / f"{layer}-validated-plan.v1.json",
            "validated Terraform plan record",
        )
    )
    if not progress.apply:
        if not approve_apply(plan_record):
            raise LayerDeploymentError("Terraform apply was not approved")
        apply_layer_plan(
            store=store,
            deployment_directory=deployment_directory,
            layer=layer,
            runner=selected_runner,
        )
    if not progress.output:
        record_layer_output(
            store=store,
            deployment_directory=deployment_directory,
            layer=layer,
            runner=selected_runner,
        )

    completed = inspect_layer_progress(
        store=store,
        deployment_directory=deployment_directory,
        layer=layer,
        project_environment=project_environment,
    )
    if not completed.complete:
        raise LayerDeploymentError("Terraform layer deployment did not complete")
    if initially_complete == 4:
        overall: Literal["created", "resumed", "unchanged"] = "unchanged"
    elif initially_complete == 0:
        overall = "created"
    else:
        overall = "resumed"
    return LayerDeploymentResult(stages=statuses, status=overall)


def _accept(prompt: str) -> bool:
    try:
        answer = input(prompt)
    except (EOFError, KeyboardInterrupt):
        return False
    return answer.strip().lower() in {"y", "yes"}


def main(arguments: Sequence[str] | None = None) -> int:
    """Resume one Finance-owned Terraform layer with explicit approval."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--layer",
        choices=("bootstrap", "delivery", "foundation", "attachments"),
        required=True,
    )
    parser.add_argument("--deployment-id", required=True)
    parser.add_argument(
        "--project-environment-file",
        type=Path,
        default=DEFAULT_PROJECT_ENVIRONMENT_FILE,
    )
    parser.add_argument("--records-root", type=Path, default=DEFAULT_OPERATOR_RECORDS_ROOT)
    selected = parser.parse_args(arguments)
    layer = cast(DeployableLayer, selected.layer)
    try:
        project_environment = load_project_environment(
            os.environ,
            selected.project_environment_file,
        )
        project = ProjectConfiguration.from_environment(
            project_environment,
            require_number=True,
            require_name=False,
        )
        store = OperatorRecordStore(selected.records_root)
        directory = store.find_deployment(selected.deployment_id)
        intent = store.load_intent(directory)
        if (
            project.project_id != intent.project_id
            or project.project_number != intent.project_number
        ):
            raise LayerDeploymentError("project environment does not match deployment intent")
        progress = inspect_layer_progress(
            store=store,
            deployment_directory=directory,
            layer=layer,
            project_environment=project_environment,
        )
        print("FINANCE TERRAFORM LAYER DEPLOYMENT", file=sys.stderr)
        print(f"Layer: {layer}", file=sys.stderr)
        print(f"Project: {intent.project_id} ({intent.project_number})", file=sys.stderr)
        print(f"Source revision: {intent.application_source_revision}", file=sys.stderr)
        print(f"Deployment ID: {intent.deployment_id}", file=sys.stderr)
        print(
            "Stages: "
            + ", ".join(
                f"{stage}={'complete' if complete else 'pending'}"
                for stage, complete in progress.as_dict().items()
            ),
            file=sys.stderr,
        )
        if layer == "foundation":
            print(
                "The exact source-bound image publication record is required and revalidated "
                "before any foundation stage can run.",
                file=sys.stderr,
            )
        if layer == "attachments":
            print(
                "The complete attachment resolution, migration readback, Platform input, and "
                "foundation output are required and revalidated before attachment input can run.",
                file=sys.stderr,
            )
        if progress.complete:
            result = LayerDeploymentResult(
                stages=cast(
                    dict[LayerStage, StageStatus],
                    {stage: "unchanged" for stage in progress.as_dict()},
                ),
                status="unchanged",
            )
        else:
            print(
                "This invocation creates only missing stages in input → plan → apply → output "
                "order. Exact completed stages are revalidated and skipped.",
                file=sys.stderr,
            )
            if not _accept(
                "Inspect the active gcloud identity, ADC, project, and Terraform state? [y/N] "
            ):
                raise LayerDeploymentError("Terraform provider inspection was not approved")
            gcloud = GcloudCommandRunner()
            account = active_account_and_adc(gcloud)
            GcpProjectLifecycle(gcloud).check(project)
            print(f"Authenticated account: {account}", file=sys.stderr)

            def approve_plan() -> bool:
                return _accept("Create and policy-review the exact saved Terraform plan? [y/N] ")

            def approve_apply(plan: ValidatedTerraformPlanRecord) -> bool:
                print(f"Saved plan digest: {plan.saved_plan_digest}", file=sys.stderr)
                print(
                    "Reviewed resource counts: "
                    + json.dumps(plan.resource_action_counts, sort_keys=True),
                    file=sys.stderr,
                )
                return _accept("Apply this exact reviewed saved plan without replanning? [y/N] ")

            result = deploy_layer(
                store=store,
                deployment_directory=directory,
                layer=layer,
                project_environment=project_environment,
                approve_plan=approve_plan,
                approve_apply=approve_apply,
            )
    except (
        LayerDeploymentError,
        OperatorRecordError,
        ProjectConfigurationError,
        ProjectOperationError,
        TerraformOperatorError,
        ValueError,
    ) as error:
        print(f"Finance Terraform layer deployment refused: {error}", file=sys.stderr)
        return 2
    print(
        json.dumps(
            {
                "deployment_id": selected.deployment_id,
                "layer": layer,
                "operation": "terraform-layer-deploy",
                "stages": result.stages,
                "status": result.status,
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
