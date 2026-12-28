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

from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.gcp_project import (
    GcloudCommandRunner,
    GcpProjectLifecycle,
    ProjectConfiguration,
    ProjectConfigurationError,
    ProjectOperationError,
    load_project_environment,
)
from finance_assistant_infrastructure.layer_inputs import (
    DEFAULT_PROJECT_ENVIRONMENT_FILE,
    build_layer_variables,
    ensure_layer_variables,
)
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
    DEFAULT_OPERATOR_RECORDS_ROOT,
    OperatorRecordError,
    OperatorRecordStore,
    ValidatedTerraformPlanRecord,
    read_private_json,
)
from finance_assistant_infrastructure.terraform_operator import (
    BootstrapStateInspector,
    GcloudBootstrapStateInspector,
    SubprocessCommandRunner,
    TerraformOperatorError,
    active_account_and_adc,
    apply_layer_plan,
    approve_legacy_owner_bootstrap_retirement,
    create_layer_plan,
    load_apply_result_if_present,
    load_output_record_if_present,
    load_validated_plan_if_present,
    record_layer_output,
)
from finance_assistant_infrastructure.terraform_operator import (
    CommandRunner as TerraformCommandRunner,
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


def _expected_layer_variables(
    *,
    store: OperatorRecordStore,
    deployment_directory: Path,
    layer: DeployableLayer,
    project_environment: Mapping[str, str],
) -> dict[str, object]:
    return build_layer_variables(
        store=store,
        deployment_directory=deployment_directory,
        layer=layer,
        project_environment=project_environment,
    )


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

    try:
        plan_record = load_validated_plan_if_present(
            store=store,
            deployment_directory=deployment_directory,
            layer=layer,
        )
        plan_complete = plan_record is not None
        if plan_complete and not input_complete:
            raise LayerDeploymentError("Terraform plan exists without exact layer input")
        apply_complete = (
            load_apply_result_if_present(
                store=store,
                deployment_directory=deployment_directory,
                layer=layer,
            )
            is not None
        )
        output_complete = (
            load_output_record_if_present(
                store=store,
                deployment_directory=deployment_directory,
                layer=layer,
            )
            is not None
        )
    except TerraformOperatorError as error:
        raise LayerDeploymentError(str(error)) from error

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
    approve_legacy_retirement: Callable[[tuple[str, ...]], bool] | None = None,
    prepare_legacy_retirement: Callable[[ValidatedTerraformPlanRecord], None] | None = None,
    runner: TerraformCommandRunner | None = None,
    bootstrap_inspector: BootstrapStateInspector | None = None,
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
        ensure_layer_variables(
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
            bootstrap_inspector=bootstrap_inspector,
            approve_legacy_retirement=approve_legacy_retirement,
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
            bootstrap_inspector=bootstrap_inspector,
            prepare_legacy_retirement=prepare_legacy_retirement,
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
        answer = read_approval(prompt)
    except (EOFError, KeyboardInterrupt):
        return False
    return answer.strip().lower() in {"y", "yes"}


def main(arguments: Sequence[str] | None = None) -> int:
    """Resume one Finance-owned Terraform layer with explicit approval.

    Returns ``0`` on success and ``2`` after printing a bounded refusal for an expected
    failure. An exception that no boundary classified reaches the final safety net, which
    records it once and prints only its safe diagnostic ID, then returns ``3``.
    ``KeyboardInterrupt`` and ``SystemExit`` propagate unchanged.
    """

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
    parser.add_argument(
        "--debug",
        action="store_true",
        help="emit bounded redacted Terraform command diagnostics",
    )
    selected = parser.parse_args(arguments)
    layer = cast(DeployableLayer, selected.layer)
    diagnostics: OperatorDiagnostics | None = None
    try:
        debug = debug_enabled(selected.debug, os.environ)
        diagnostics = OperatorDiagnostics("terraform-layer-deployment", debug=debug)
        project_environment = load_project_environment(
            os.environ,
            selected.project_environment_file,
            diagnostics=diagnostics,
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
            gcloud = GcloudCommandRunner(diagnostics=diagnostics)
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
                prompt = "Apply this exact reviewed saved plan without replanning? [y/N] "
                if plan.resource_action_counts.get("delete"):
                    print(
                        "Apply first revokes the obsolete database-role dependencies with "
                        "temporary, cleanup-verified access, then retires only the exact saved "
                        "legacy resources.",
                        file=sys.stderr,
                    )
                    prompt = "Prepare the database role and apply this legacy retirement? [y/N] "
                return _accept(prompt)

            result = deploy_layer(
                store=store,
                deployment_directory=directory,
                layer=layer,
                project_environment=project_environment,
                approve_plan=approve_plan,
                approve_apply=approve_apply,
                approve_legacy_retirement=approve_legacy_owner_bootstrap_retirement,
                prepare_legacy_retirement=(
                    lambda _record: prepare_legacy_owner_bootstrap_database_retirement(
                        project_id=intent.project_id,
                        project_number=intent.project_number,
                        operator_account=account,
                        runner=gcloud,
                        diagnostics=diagnostics,
                    )
                ),
                runner=SubprocessCommandRunner(debug=debug),
                bootstrap_inspector=GcloudBootstrapStateInspector(gcloud),
            )
    except UnexpectedInfrastructureError as error:
        print(f"Finance Terraform layer deployment failed: {error}", file=sys.stderr)
        return 3
    except (
        LegacyOwnerBootstrapRetirementError,
        LayerDeploymentError,
        OperatorRecordError,
        OperatorDiagnosticsError,
        ProjectConfigurationError,
        ProjectOperationError,
        TerraformOperatorError,
        ValueError,
    ) as error:
        print(f"Finance Terraform layer deployment refused: {error}", file=sys.stderr)
        return 2
    except Exception as error:
        unexpected = record_entrypoint_failure(
            "terraform-layer-deployment", error, diagnostics=diagnostics
        )
        print(f"Finance Terraform layer deployment failed: {unexpected}", file=sys.stderr)
        return 3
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
