"""Exact-plan Finance Terraform operator tests."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, cast

import pytest

from finance_assistant_infrastructure.operator_records import (
    DeploymentIntent,
    OperatorRecordStore,
    RepositoryState,
    RuntimeProfile,
    build_deployment_intent,
    build_runtime_profile,
)
from finance_assistant_infrastructure.terraform_operator import (
    EXPECTED_RESOURCE_TYPE_COUNTS,
    TerraformOperatorError,
    apply_layer_plan,
    create_layer_plan,
    record_layer_output,
    review_layer_plan,
    validate_output_document,
)

REVISION = "5" * 40


def _candidate_intent() -> tuple[DeploymentIntent, RuntimeProfile]:
    """Return one synthetic approved intent and its bound runtime profile."""

    profile = build_runtime_profile(
        qualification_kind="candidate",
        runtime_overrides={"AIFA_LOG_LEVEL": "INFO"},
    )
    intent = build_deployment_intent(
        qualification_kind="candidate",
        repository_state=RepositoryState(
            revision=REVISION,
            branch="feat/app-platform-migration",
            clean=True,
            pushed=True,
        ),
        project_id="finance-app-staging",
        project_number="123456789012",
        authenticated_gcloud_account="finance-operator@example.com",
        previous_attachment_revision=None,
        runtime_profile=profile,
        approved_at=datetime(2026, 12, 1, 21, 0, tzinfo=UTC),
    )
    return intent, profile


def _plan(
    layer: Literal["bootstrap", "delivery", "foundation", "attachments"],
) -> dict[str, object]:
    """Return the exact managed create family for one selected test layer."""

    changes: list[dict[str, object]] = []
    for resource_type, count in EXPECTED_RESOURCE_TYPE_COUNTS[layer].items():
        for index in range(count):
            changes.append(
                {
                    "address": f"test.{resource_type}.{index}",
                    "mode": "managed",
                    "type": resource_type,
                    "change": {"actions": ["create"], "after": {}},
                }
            )
    return {"format_version": "1.2", "resource_changes": changes}


class FakeTerraformRunner:
    """Create bounded local artifacts and deterministic Terraform JSON responses."""

    def __init__(self, plan: Mapping[str, object]) -> None:
        self.plan = plan
        self.calls: list[tuple[str, ...]] = []
        self.call_contexts: list[tuple[tuple[str, ...], Path, str]] = []
        self.local_state_path: Path | None = None

    def run(
        self,
        arguments: Sequence[str],
        *,
        cwd: Path,
        environment: Mapping[str, str],
        timeout_seconds: int,
    ) -> str:
        del timeout_seconds
        command = tuple(arguments)
        self.calls.append(command)
        self.call_contexts.append((command, cwd, environment["TF_DATA_DIR"]))
        assert environment["TF_INPUT"] == "0"
        if command[:2] == ("terraform", "init"):
            local_path = next(
                (
                    value.removeprefix("-backend-config=path=")
                    for value in command
                    if value.startswith("-backend-config=path=")
                ),
                None,
            )
            if local_path is not None:
                self.local_state_path = Path(local_path)
            return ""
        if command[:2] == ("terraform", "plan"):
            output = next(
                value.removeprefix("-out=") for value in command if value.startswith("-out=")
            )
            path = Path(output)
            path.write_bytes(b"synthetic-saved-plan")
            return ""
        if command[:2] == ("terraform", "apply"):
            if self.local_state_path is not None:
                self.local_state_path.write_text('{"version":4,"serial":1}\n', encoding="utf-8")
                self.local_state_path.chmod(0o600)
            return ""
        if command[:3] == ("terraform", "show", "-json"):
            return json.dumps(self.plan)
        if command[:3] == ("terraform", "version", "-json"):
            return json.dumps(
                {
                    "terraform_version": "1.17.1",
                    "provider_selections": {"registry.terraform.io/hashicorp/google": "8.9.0"},
                }
            )
        if command[:3] == ("terraform", "output", "-json"):
            return json.dumps(
                {
                    "staging_state_bucket": {
                        "sensitive": False,
                        "type": "string",
                        "value": "finance-app-staging-aifa-tf-staging",
                    }
                }
            )
        return ""


def test_plan_policy_requires_exact_create_or_noop_resource_family() -> None:
    """Reject destructive actions, unexpected resources, and stale-project material."""

    document = _plan("attachments")
    assert review_layer_plan(document, "attachments") == {
        "google_cloud_run_v2_service": 2,
        "google_cloud_run_v2_service_iam_member": 4,
        "terraform_data": 1,
    }

    destructive = _plan("attachments")
    destructive["resource_changes"][0]["change"]["actions"] = ["delete", "create"]  # type: ignore[index]
    with pytest.raises(TerraformOperatorError, match="successor action"):
        review_layer_plan(destructive, "attachments")

    incomplete = _plan("attachments")
    cast(list[object], incomplete["resource_changes"]).pop()
    with pytest.raises(TerraformOperatorError, match="resource family"):
        review_layer_plan(incomplete, "attachments")

    wrong_project = _plan("attachments")
    cast(list[dict[str, object]], wrong_project["resource_changes"])[0]["change"] = {
        "actions": ["create"],
        "after": {"project": "unselected-finance-project"},
    }
    with pytest.raises(TerraformOperatorError, match="non-Finance"):
        review_layer_plan(
            wrong_project,
            "attachments",
            expected_project_id="finance-app-staging",
        )


def test_output_policy_requires_one_non_sensitive_layer_interface() -> None:
    """Prevent sensitive or extra Terraform output from entering an operator record."""

    valid = {
        "delivery": {
            "sensitive": False,
            "type": ["object", {}],
            "value": {},
        }
    }
    validate_output_document(valid, "delivery")
    with pytest.raises(TerraformOperatorError, match="keys"):
        validate_output_document({**valid, "extra": valid["delivery"]}, "delivery")
    with pytest.raises(TerraformOperatorError, match="sensitive"):
        validate_output_document({"delivery": {**valid["delivery"], "sensitive": True}}, "delivery")


def test_exact_plan_apply_and_output_records_are_digest_bound(tmp_path: Path) -> None:
    """Apply only the reviewed saved plan and bind its explicit output without replanning."""

    store = OperatorRecordStore(tmp_path / ".operator-records")
    intent, profile = _candidate_intent()
    directory = store.write_intent(intent, profile)
    variables = directory / "terraform" / "bootstrap" / "variables.tfvars.json"
    variables.write_text(
        json.dumps({"project_id": intent.project_id, "region": "us-west1"}) + "\n",
        encoding="utf-8",
    )
    variables.chmod(0o600)
    runner = FakeTerraformRunner(_plan("bootstrap"))

    plan_record = create_layer_plan(
        store=store,
        deployment_directory=directory,
        layer="bootstrap",
        runner=runner,
    )
    apply_record = apply_layer_plan(
        store=store,
        deployment_directory=directory,
        layer="bootstrap",
        runner=runner,
    )
    output_record = record_layer_output(
        store=store,
        deployment_directory=directory,
        layer="bootstrap",
        runner=runner,
    )

    assert plan_record.plan_kind == "bootstrap"
    assert apply_record.saved_plan_digest == plan_record.saved_plan_digest
    assert output_record.plan_kind == "bootstrap"
    assert (directory / "records/bootstrap-output.v1.json").is_file()
    apply_commands = [command for command in runner.calls if command[:2] == ("terraform", "apply")]
    assert len(apply_commands) == 1
    assert all("plan" not in command for command in apply_commands)
    bootstrap_init = next(
        command
        for command in runner.calls
        if command[:2] == ("terraform", "init")
        and any(argument.startswith("-backend-config=path=") for argument in command)
    )
    assert "-backend=false" not in bootstrap_init
    assert all(
        not argument.startswith("-state=") for command in runner.calls for argument in command
    )
    bootstrap_context = next(
        context for context in runner.call_contexts if context[0] == bootstrap_init
    )
    assert (
        bootstrap_context[1]
        == directory / "terraform/bootstrap/configuration/app-platform-bootstrap"
    )
    assert (bootstrap_context[1] / "backend.tf").read_text(
        encoding="utf-8"
    ) == 'terraform {\n  backend "local" {}\n}\n'
    remote_init_context = next(
        context
        for context in runner.call_contexts
        if context[0][:2] == ("terraform", "init")
        and any(argument.startswith("-backend-config=bucket=") for argument in context[0])
    )
    assert remote_init_context[2].endswith("/.terraform-remote-data")

    (directory / "terraform/bootstrap/plan.tfplan").write_bytes(b"tampered")
    with pytest.raises(TerraformOperatorError, match="no longer matches"):
        apply_layer_plan(
            store=store,
            deployment_directory=directory,
            layer="bootstrap",
            runner=runner,
        )


def test_bootstrap_apply_refuses_transaction_configuration_drift(tmp_path: Path) -> None:
    """Reject an added Terraform file between review and exact-plan application."""

    store = OperatorRecordStore(tmp_path / ".operator-records")
    intent, profile = _candidate_intent()
    directory = store.write_intent(intent, profile)
    variables = directory / "terraform" / "bootstrap" / "variables.tfvars.json"
    variables.write_text(
        json.dumps({"project_id": intent.project_id, "region": "us-west1"}) + "\n",
        encoding="utf-8",
    )
    variables.chmod(0o600)
    runner = FakeTerraformRunner(_plan("bootstrap"))
    create_layer_plan(
        store=store,
        deployment_directory=directory,
        layer="bootstrap",
        runner=runner,
    )
    injected = directory / "terraform/bootstrap/configuration/app-platform-bootstrap/unreviewed.tf"
    injected.write_text('resource "terraform_data" "unreviewed" {}\n', encoding="utf-8")

    with pytest.raises(TerraformOperatorError, match="file set"):
        apply_layer_plan(
            store=store,
            deployment_directory=directory,
            layer="bootstrap",
            runner=runner,
        )
