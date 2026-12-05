"""Resumable Finance Terraform layer-deployment tests."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import pytest

import finance_assistant_infrastructure.layer_deployment as layer_deployment_module
from finance_assistant_infrastructure.layer_deployment import (
    LayerDeploymentError,
    LayerProgress,
    deploy_layer,
    inspect_layer_progress,
)
from finance_assistant_infrastructure.operator_records import (
    OperatorRecordStore,
    RepositoryState,
    ValidatedTerraformPlanRecord,
    build_deployment_intent,
    build_runtime_profile,
)
from finance_assistant_infrastructure.platform_inputs import persist_platform_projection
from finance_assistant_infrastructure.terraform_operator import (
    EXPECTED_RESOURCE_TYPE_COUNTS,
    BootstrapStatePosture,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE = (
    REPO_ROOT / "backend/data/qualification/deployment/app-platform/"
    "finance-infrastructure-integration-input.staging.synthetic.v1.json"
)
REVISION = "5" * 40


class FakeTerraformRunner:
    """Materialize deterministic bootstrap Terraform artifacts without provider access."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.local_state_path: Path | None = None

    def run(
        self,
        arguments: Sequence[str],
        *,
        cwd: Path,
        environment: Mapping[str, str],
        timeout_seconds: int,
    ) -> str:
        del cwd, timeout_seconds
        assert environment["TF_INPUT"] == "0"
        command = tuple(arguments)
        self.calls.append(command)
        if command[:2] == ("terraform", "init"):
            local = next(
                (
                    value.removeprefix("-backend-config=path=")
                    for value in command
                    if value.startswith("-backend-config=path=")
                ),
                None,
            )
            if local is not None:
                self.local_state_path = Path(local)
            return ""
        if command[:2] == ("terraform", "plan"):
            output = next(
                value.removeprefix("-out=") for value in command if value.startswith("-out=")
            )
            Path(output).write_bytes(b"synthetic-saved-plan")
            return ""
        if command[:3] == ("terraform", "show", "-json"):
            changes: list[dict[str, object]] = []
            for resource_type, count in EXPECTED_RESOURCE_TYPE_COUNTS["bootstrap"].items():
                for index in range(count):
                    changes.append(
                        {
                            "address": f"test.{resource_type}.{index}",
                            "mode": "managed",
                            "type": resource_type,
                            "change": {
                                "actions": ["create"],
                                "after": {"project": "finance-app-staging"},
                            },
                        }
                    )
            return json.dumps({"format_version": "1.2", "resource_changes": changes})
        if command[:3] == ("terraform", "version", "-json"):
            return json.dumps(
                {
                    "terraform_version": "1.17.1",
                    "provider_selections": {"registry.terraform.io/hashicorp/google": "8.9.0"},
                }
            )
        if command[:2] == ("terraform", "apply"):
            assert self.local_state_path is not None
            self.local_state_path.write_text(
                json.dumps(
                    {
                        "version": 4,
                        "serial": 1,
                        "lineage": "11111111-1111-1111-1111-111111111111",
                        "outputs": {
                            "staging_state_bucket": {
                                "value": "finance-app-staging-aifa-tf-staging",
                                "type": "string",
                            }
                        },
                        "resources": [
                            {
                                "mode": "managed",
                                "type": "google_storage_bucket",
                                "name": "staging",
                                "instances": [
                                    {
                                        "attributes": {
                                            "name": "finance-app-staging-aifa-tf-staging",
                                            "project": "finance-app-staging",
                                        }
                                    }
                                ],
                            }
                        ],
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            self.local_state_path.chmod(0o600)
            return ""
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


class FakeBootstrapStateInspector:
    """Return first-bootstrap postures without provider access."""

    def __init__(self) -> None:
        self.postures = [
            BootstrapStatePosture(
                status="absent",
                bucket_name="finance-app-staging-aifa-tf-staging",
            ),
            BootstrapStatePosture(
                status="bucket_only",
                bucket_name="finance-app-staging-aifa-tf-staging",
            ),
            BootstrapStatePosture(
                status="managed",
                bucket_name="finance-app-staging-aifa-tf-staging",
                lineage="11111111-1111-1111-1111-111111111111",
                serial=2,
            ),
        ]

    def inspect(self, project_id: str, project_number: str) -> BootstrapStatePosture:
        assert project_id == "finance-app-staging"
        assert project_number == "123456789012"
        return self.postures.pop(0)


def _transaction(tmp_path: Path) -> tuple[OperatorRecordStore, Path]:
    profile = build_runtime_profile(qualification_kind="candidate", runtime_overrides={})
    intent = build_deployment_intent(
        qualification_kind="candidate",
        repository_state=RepositoryState(
            revision=REVISION,
            branch="feat/platform-application-attachments",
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
    store = OperatorRecordStore(tmp_path / ".operator-records")
    directory = store.write_intent(intent, profile)
    integration = cast(dict[str, Any], json.loads(FIXTURE.read_text(encoding="utf-8")))
    persist_platform_projection(
        store=store,
        deployment_directory=directory,
        bundle_bytes=b'{"application_validated":true}',
        integration_document=integration,
        integration_bundle_digest=cast(str, integration["integration_bundle_digest"]),
        imported_at=datetime(2026, 12, 1, 21, 1, tzinfo=UTC),
    )
    return store, directory


def _project_environment() -> dict[str, str]:
    return {
        "FA_GCP_PROJECT_ID": "finance-app-staging",
        "FA_GCP_PROJECT_NUMBER": "123456789012",
        "FA_GCP_BILLING_ACCOUNT_ID": "ABCDEF-123456-ABCDEF",
        "FA_GCP_MONTHLY_BUDGET_USD": "100",
    }


def test_layer_deployment_creates_all_stages_then_skips_the_exact_result(
    tmp_path: Path,
) -> None:
    """Run one command surface and make its exact rerun provider-operation free."""

    store, directory = _transaction(tmp_path)
    runner = FakeTerraformRunner()
    inspector = FakeBootstrapStateInspector()

    created = deploy_layer(
        store=store,
        deployment_directory=directory,
        layer="bootstrap",
        project_environment=_project_environment(),
        approve_plan=lambda: True,
        approve_apply=lambda _: True,
        runner=runner,
        bootstrap_inspector=inspector,
    )

    assert created.status == "created"
    assert created.stages == {
        "input": "created",
        "plan": "created",
        "apply": "created",
        "output": "created",
    }
    assert inspect_layer_progress(
        store=store,
        deployment_directory=directory,
        layer="bootstrap",
        project_environment=_project_environment(),
    ).complete
    calls_after_create = tuple(runner.calls)

    unchanged = deploy_layer(
        store=store,
        deployment_directory=directory,
        layer="bootstrap",
        project_environment=_project_environment(),
        approve_plan=lambda: pytest.fail("completed plan must be skipped"),
        approve_apply=lambda _: pytest.fail("completed apply must be skipped"),
        runner=runner,
        bootstrap_inspector=inspector,
    )

    assert unchanged.status == "unchanged"
    assert set(unchanged.stages.values()) == {"unchanged"}
    assert tuple(runner.calls) == calls_after_create


def test_layer_deployment_refuses_changed_input_and_replans_unrecorded_partial_plan(
    tmp_path: Path,
) -> None:
    """Never trust mere files, but permit explicit replanning of unrecorded partial assets."""

    store, directory = _transaction(tmp_path)
    variables = directory / "terraform/bootstrap/variables.tfvars.json"
    variables.write_text('{"project_id":"other","region":"us-west1"}\n', encoding="utf-8")
    variables.chmod(0o600)
    with pytest.raises(LayerDeploymentError, match="variables disagree"):
        inspect_layer_progress(
            store=store,
            deployment_directory=directory,
            layer="bootstrap",
            project_environment=_project_environment(),
        )

    variables.write_text(
        '{"project_id":"finance-app-staging","region":"us-west1"}\n',
        encoding="utf-8",
    )
    (directory / "terraform/bootstrap/plan.tfplan").write_bytes(b"orphaned")
    progress = inspect_layer_progress(
        store=store,
        deployment_directory=directory,
        layer="bootstrap",
        project_environment=_project_environment(),
    )
    assert progress.input is True
    assert progress.plan is False
    assert progress.apply is False
    assert progress.output is False


def test_layer_deployment_forwards_both_legacy_retirement_hooks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise the composite seam that standalone plan/apply commands do not cover."""

    store, directory = _transaction(tmp_path)
    intent = store.load_intent(directory)
    plan = ValidatedTerraformPlanRecord(
        deployment_id=intent.deployment_id,
        plan_kind="foundation",
        intent_digest="sha256:" + "1" * 64,
        input_record_digests={},
        saved_plan_digest="sha256:" + "2" * 64,
        rendered_plan_digest="sha256:" + "3" * 64,
        terraform_version="1.17.1",
        provider_versions={"registry.terraform.io/hashicorp/google": "8.9.0"},
        resource_action_counts={"create": 0, "delete": 2, "no-op": 33, "update": 0},
        validated_at=datetime(2026, 12, 4, 22, 0, tzinfo=UTC),
    )
    postures = iter(
        (
            LayerProgress(input=True, plan=False, apply=False, output=True),
            LayerProgress(input=True, plan=True, apply=True, output=True),
        )
    )
    monkeypatch.setattr(
        layer_deployment_module,
        "inspect_layer_progress",
        lambda **_kwargs: next(postures),
    )

    approved: list[tuple[str, ...]] = []
    prepared: list[str] = []

    def approve_retirement(resources: tuple[str, ...]) -> bool:
        approved.append(resources)
        return True

    def create_plan(**kwargs: object) -> ValidatedTerraformPlanRecord:
        approval = cast(Any, kwargs["approve_legacy_retirement"])
        resources = ("legacy.sql-user", "legacy.service-account")
        assert approval(resources)
        path = directory / "records/foundation-validated-plan.v1.json"
        path.write_text(plan.model_dump_json(indent=2) + "\n", encoding="utf-8")
        path.chmod(0o600)
        return plan

    def apply_plan(**kwargs: object) -> None:
        preparation = cast(Any, kwargs["prepare_legacy_retirement"])
        preparation(plan)

    monkeypatch.setattr(layer_deployment_module, "create_layer_plan", create_plan)
    monkeypatch.setattr(layer_deployment_module, "apply_layer_plan", apply_plan)

    result = deploy_layer(
        store=store,
        deployment_directory=directory,
        layer="foundation",
        project_environment=_project_environment(),
        approve_plan=lambda: True,
        approve_apply=lambda _: True,
        approve_legacy_retirement=approve_retirement,
        prepare_legacy_retirement=lambda record: prepared.append(record.saved_plan_digest),
        runner=FakeTerraformRunner(),
    )

    assert result.status == "resumed"
    assert approved == [("legacy.sql-user", "legacy.service-account")]
    assert prepared == [plan.saved_plan_digest]


def test_delivery_requires_complete_exact_bootstrap_evidence(tmp_path: Path) -> None:
    """Do not accept downstream or attachment layers before complete predecessors."""

    store, directory = _transaction(tmp_path)

    with pytest.raises(LayerDeploymentError, match="complete exact bootstrap"):
        inspect_layer_progress(
            store=store,
            deployment_directory=directory,
            layer="delivery",
            project_environment=_project_environment(),
        )
    with pytest.raises(LayerDeploymentError, match="complete exact bootstrap"):
        inspect_layer_progress(
            store=store,
            deployment_directory=directory,
            layer="attachments",
            project_environment=_project_environment(),
        )
