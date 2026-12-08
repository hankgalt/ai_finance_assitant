"""Exact-plan Finance Terraform operator tests."""

from __future__ import annotations

import json
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, cast

import pytest

from finance_assistant_infrastructure.gcp_project import CommandResult
from finance_assistant_infrastructure.operator_records import (
    DeploymentIntent,
    OperatorRecordStore,
    RepositoryState,
    RuntimeProfile,
    build_deployment_intent,
    build_runtime_profile,
)
from finance_assistant_infrastructure.terraform_operator import (
    ATTACHMENT_PROVIDER_ACCESS_RESOURCES,
    EXPECTED_RESOURCE_TYPE_COUNTS,
    LEGACY_OWNER_BOOTSTRAP_RETIREMENT_RESOURCES,
    SAFE_UPDATE_RESOURCE_TYPES,
    BootstrapStatePosture,
    GcloudBootstrapStateInspector,
    SubprocessCommandRunner,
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


def _legacy_owner_bootstrap_retirement_plan() -> dict[str, object]:
    """Return one successor foundation plus its exact one-time legacy retirement."""

    project_id = "finance-app-staging"
    owner_email = f"finance-owner-bootstrap@{project_id}.iam.gserviceaccount.com"
    owner_member = f"serviceAccount:{owner_email}"

    def identity(address: str) -> dict[str, object]:
        before: dict[str, object] = {"project": project_id}
        if address.endswith('database_roles["owner_bootstrap_client"]'):
            before.update(role="roles/cloudsql.client", member=owner_member)
        elif address.endswith('database_roles["owner_bootstrap_instance_user"]'):
            before.update(role="roles/cloudsql.instanceUser", member=owner_member)
        elif address.endswith("google_secret_manager_secret.owner_bootstrap_challenge"):
            before["secret_id"] = "finance-staging-owner-bootstrap-challenge"
        elif address.endswith("secret_iam_member.owner_bootstrap_challenge"):
            before.update(
                secret_id=(
                    f"projects/{project_id}/secrets/finance-staging-owner-bootstrap-challenge"
                ),
                role="roles/secretmanager.secretAccessor",
                member=owner_member,
            )
        elif address.endswith('service_account.workload["owner_bootstrap"]'):
            before.update(account_id="finance-owner-bootstrap", email=owner_email)
        elif address.endswith('delivery_workload_user["owner_bootstrap"]'):
            before.update(
                service_account_id=f"projects/{project_id}/serviceAccounts/{owner_email}",
                role="roles/iam.serviceAccountUser",
                member=(
                    f"serviceAccount:finance-staging-plan@{project_id}.iam.gserviceaccount.com"
                ),
            )
        elif address.endswith("google_sql_user.owner_bootstrap"):
            before.update(
                instance="aifa-staging-postgres",
                name=f"finance-owner-bootstrap@{project_id}.iam",
                type="CLOUD_IAM_SERVICE_ACCOUNT",
            )
        elif address.endswith('google_cloud_run_v2_job.operator["owner_bootstrap"]'):
            before.update(location="us-west1", name="aifa-staging-bootstrap-owner")
        return before

    plan = _plan("foundation")
    changes = cast(list[dict[str, object]], plan["resource_changes"])
    for change in changes:
        cast(dict[str, object], change["change"])["actions"] = ["no-op"]
    for address, resource_type in LEGACY_OWNER_BOOTSTRAP_RETIREMENT_RESOURCES.items():
        changes.append(
            {
                "address": address,
                "mode": "managed",
                "type": resource_type,
                "change": {
                    "actions": ["delete"],
                    "before": identity(address),
                    "after": None,
                },
            }
        )
    return plan


class FakeTerraformRunner:
    """Create bounded local artifacts and deterministic Terraform JSON responses."""

    def __init__(
        self,
        plan: Mapping[str, object],
        *,
        output_layer: Literal["bootstrap", "delivery", "foundation", "attachments"] = "bootstrap",
    ) -> None:
        self.plan = plan
        self.output_layer = output_layer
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
                                                "name": ("finance-app-staging-aifa-tf-staging"),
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
            if self.output_layer != "bootstrap":
                value: dict[str, object] = {}
                if self.output_layer == "foundation":
                    value["live_provider_secrets"] = {
                        provider: {
                            "resource_name": (f"projects/finance-app-staging/secrets/{secret_id}"),
                            "secret_id": secret_id,
                            "replication_region": "us-west1",
                        }
                        for provider, secret_id in {
                            "market": "aifa-staging-massive-api-key",
                            "model": "aifa-staging-openai-api-key",
                            "news": "aifa-staging-tavily-api-key",
                        }.items()
                    }
                return json.dumps(
                    {
                        self.output_layer: {
                            "sensitive": False,
                            "type": ["object", {}],
                            "value": value,
                        }
                    }
                )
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
    """Return a deterministic sequence of read-only bootstrap-state observations."""

    def __init__(self, *postures: BootstrapStatePosture) -> None:
        self.postures = list(postures)
        self.calls: list[tuple[str, str]] = []

    def inspect(self, project_id: str, project_number: str) -> BootstrapStatePosture:
        self.calls.append((project_id, project_number))
        if not self.postures:
            raise AssertionError("unexpected bootstrap-state inspection")
        return self.postures.pop(0)


class FakeGcloudRunner:
    """Return ordered bounded gcloud results to the production state inspector."""

    def __init__(self, *results: CommandResult) -> None:
        self.results = list(results)
        self.calls: list[tuple[str, ...]] = []

    def run(self, arguments: Sequence[str]) -> CommandResult:
        self.calls.append(tuple(arguments))
        return self.results.pop(0)


def test_plan_policy_requires_exact_create_or_noop_resource_family() -> None:
    """Reject destructive actions, unexpected resources, and stale-project material."""

    document = _plan("attachments")
    assert review_layer_plan(document, "attachments") == {
        "create": 7,
        "delete": 0,
        "no-op": 0,
        "update": 0,
    }

    safe_update = _plan("attachments")
    safe_update["resource_changes"][0]["change"]["actions"] = ["update"]  # type: ignore[index]
    assert review_layer_plan(safe_update, "attachments")["update"] == 1

    unsafe_update = _plan("attachments")
    unsafe_update["resource_changes"][2]["change"]["actions"] = ["update"]  # type: ignore[index]
    with pytest.raises(TerraformOperatorError, match="unsafe in-place update"):
        review_layer_plan(unsafe_update, "attachments")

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


def test_attachment_policy_requires_complete_provider_access_transition() -> None:
    """Allow exactly three live grants or their complete credential-free removal, never partial."""

    project_id = "finance-app-staging"
    member = f"serviceAccount:finance-backend@{project_id}.iam.gserviceaccount.com"
    live = _plan("attachments")
    live_changes = cast(list[dict[str, object]], live["resource_changes"])
    for role in ("model", "market", "news"):
        live_changes.append(
            {
                "address": (
                    "module.attachments.google_secret_manager_secret_iam_member."
                    f'live_provider_runtime["{role}"]'
                ),
                "mode": "managed",
                "type": "google_secret_manager_secret_iam_member",
                "change": {
                    "actions": ["create"],
                    "after": {
                        "project": project_id,
                        "secret_id": f"finance-{role}",
                        "role": "roles/secretmanager.secretAccessor",
                        "member": member,
                    },
                },
            }
        )
    assert review_layer_plan(live, "attachments", expected_project_id=project_id)["create"] == 10

    removal = _plan("attachments")
    removal_changes = cast(list[dict[str, object]], removal["resource_changes"])
    for change in removal_changes:
        cast(dict[str, object], change["change"])["actions"] = ["no-op"]
    for address in ATTACHMENT_PROVIDER_ACCESS_RESOURCES:
        removal_changes.append(
            {
                "address": address,
                "mode": "managed",
                "type": "google_secret_manager_secret_iam_member",
                "change": {
                    "actions": ["delete"],
                    "before": {
                        "project": project_id,
                        "secret_id": "finance-provider",
                        "role": "roles/secretmanager.secretAccessor",
                        "member": member,
                    },
                    "after": None,
                },
            }
        )
    assert (
        review_layer_plan(
            removal,
            "attachments",
            expected_project_id=project_id,
        )["delete"]
        == 3
    )

    partial = cast(dict[str, object], json.loads(json.dumps(removal)))
    cast(list[object], partial["resource_changes"]).pop()
    with pytest.raises(TerraformOperatorError, match="partial provider runtime access removal"):
        review_layer_plan(partial, "attachments", expected_project_id=project_id)


def test_foundation_policy_allows_exact_legacy_bootstrap_retirement_and_recovery() -> None:
    """Permit the complete retirement or its exact residual after a partial provider apply."""

    retirement = _legacy_owner_bootstrap_retirement_plan()
    assert review_layer_plan(
        retirement,
        "foundation",
        expected_project_id="finance-app-staging",
    ) == {
        "create": 0,
        "delete": 8,
        "no-op": 36,
        "update": 0,
    }

    partial = _legacy_owner_bootstrap_retirement_plan()
    cast(list[object], partial["resource_changes"]).pop()
    assert review_layer_plan(
        partial,
        "foundation",
        expected_project_id="finance-app-staging",
    ) == {
        "create": 0,
        "delete": 7,
        "no-op": 36,
        "update": 0,
    }

    mixed_create = _legacy_owner_bootstrap_retirement_plan()
    cast(
        dict[str, object],
        cast(list[dict[str, object]], mixed_create["resource_changes"])[0]["change"],
    )["actions"] = ["create"]
    with pytest.raises(TerraformOperatorError, match="mixes legacy"):
        review_layer_plan(mixed_create, "foundation", expected_project_id="finance-app-staging")

    wrong_identity = _legacy_owner_bootstrap_retirement_plan()
    delete = cast(list[dict[str, object]], wrong_identity["resource_changes"])[-1]
    cast(dict[str, object], cast(dict[str, object], delete["change"])["before"])["name"] = (
        "unrelated-job"
    )
    with pytest.raises(TerraformOperatorError, match="mismatched legacy"):
        review_layer_plan(
            wrong_identity,
            "foundation",
            expected_project_id="finance-app-staging",
        )

    unrelated = _plan("foundation")
    cast(list[dict[str, object]], unrelated["resource_changes"]).append(
        {
            "address": "module.foundation.google_secret_manager_secret.unrelated",
            "mode": "managed",
            "type": "google_secret_manager_secret",
            "change": {"actions": ["delete"], "before": {}, "after": None},
        }
    )
    with pytest.raises(TerraformOperatorError, match="successor action"):
        review_layer_plan(unrelated, "foundation")


def test_legacy_bootstrap_retirement_requires_separate_plan_approval_and_state_readback(
    tmp_path: Path,
) -> None:
    """Persist no destructive plan without approval and verify retired state after apply."""

    store = OperatorRecordStore(tmp_path / ".operator-records")
    intent, profile = _candidate_intent()
    directory = store.write_intent(intent, profile)
    variables = directory / "terraform/foundation/variables.tfvars.json"
    variables.write_text(json.dumps({"project_id": intent.project_id}) + "\n", encoding="utf-8")
    variables.chmod(0o600)
    rejected_runner = FakeTerraformRunner(
        _legacy_owner_bootstrap_retirement_plan(), output_layer="foundation"
    )

    with pytest.raises(TerraformOperatorError, match="retirement was not approved"):
        create_layer_plan(
            store=store,
            deployment_directory=directory,
            layer="foundation",
            runner=rejected_runner,
            approve_legacy_retirement=lambda resources: False,
        )
    assert not (directory / "terraform/foundation/plan.tfplan").exists()
    assert not (directory / "records/foundation-validated-plan.v1.json").exists()

    approved: list[tuple[str, ...]] = []

    def approve(resources: tuple[str, ...]) -> bool:
        approved.append(resources)
        return True

    runner = FakeTerraformRunner(
        _legacy_owner_bootstrap_retirement_plan(), output_layer="foundation"
    )
    plan = create_layer_plan(
        store=store,
        deployment_directory=directory,
        layer="foundation",
        runner=runner,
        approve_legacy_retirement=approve,
    )
    prepared: list[str] = []
    applied = apply_layer_plan(
        store=store,
        deployment_directory=directory,
        layer="foundation",
        runner=runner,
        prepare_legacy_retirement=lambda record: prepared.append(record.saved_plan_digest),
    )

    assert approved == [tuple(sorted(LEGACY_OWNER_BOOTSTRAP_RETIREMENT_RESOURCES))]
    assert plan.resource_action_counts["delete"] == 8
    assert prepared == [plan.saved_plan_digest]
    assert applied.status == "succeeded"
    assert ("terraform", "state", "list") in runner.calls


def test_rejected_plan_does_not_leave_an_incomplete_retry_blocker(tmp_path: Path) -> None:
    """A failed policy review must leave no unvalidated saved-plan stage behind."""

    store = OperatorRecordStore(tmp_path / ".operator-records")
    intent, profile = _candidate_intent()
    directory = store.write_intent(intent, profile)
    variables = directory / "terraform/foundation/variables.tfvars.json"
    variables.write_text(json.dumps({"project_id": intent.project_id}) + "\n", encoding="utf-8")
    variables.chmod(0o600)
    rejected = _plan("foundation")
    cast(list[object], rejected["resource_changes"]).pop()

    with pytest.raises(TerraformOperatorError, match="resource family"):
        create_layer_plan(
            store=store,
            deployment_directory=directory,
            layer="foundation",
            runner=FakeTerraformRunner(rejected, output_layer="foundation"),
        )

    assert not (directory / "terraform/foundation/plan.tfplan").exists()
    assert not (directory / "terraform/foundation/plan.json").exists()
    assert not (directory / "records/foundation-validated-plan.v1.json").exists()


def test_plan_creation_replaces_only_unrecorded_partial_assets(tmp_path: Path) -> None:
    """Recover an orphaned saved plan while refusing damage to durable validation evidence."""

    store = OperatorRecordStore(tmp_path / ".operator-records")
    intent, profile = _candidate_intent()
    directory = store.write_intent(intent, profile)
    variables = directory / "terraform/foundation/variables.tfvars.json"
    variables.write_text(json.dumps({"project_id": intent.project_id}) + "\n", encoding="utf-8")
    variables.chmod(0o600)
    plan_path = directory / "terraform/foundation/plan.tfplan"
    plan_path.write_bytes(b"orphaned-unvalidated-plan")

    created = create_layer_plan(
        store=store,
        deployment_directory=directory,
        layer="foundation",
        runner=FakeTerraformRunner(_plan("foundation"), output_layer="foundation"),
    )

    assert created.plan_kind == "foundation"
    assert plan_path.read_bytes() == b"synthetic-saved-plan"
    record_path = directory / "records/foundation-validated-plan.v1.json"
    assert record_path.is_file()
    plan_path.unlink()
    with pytest.raises(TerraformOperatorError, match="plan stage is incomplete"):
        create_layer_plan(
            store=store,
            deployment_directory=directory,
            layer="foundation",
            runner=FakeTerraformRunner(_plan("foundation"), output_layer="foundation"),
        )
    assert record_path.is_file()


def test_gcloud_bootstrap_state_inspector_distinguishes_absent_partial_and_managed() -> None:
    """Select remote reuse only after the exact one-bucket state is independently read back."""

    bucket = "finance-app-staging-aifa-tf-staging"
    absent_runner = FakeGcloudRunner(CommandResult(1, "", "NOT_FOUND"))
    assert GcloudBootstrapStateInspector(absent_runner).inspect(
        "finance-app-staging", "123456789012"
    ) == BootstrapStatePosture(status="absent", bucket_name=bucket)

    partial_runner = FakeGcloudRunner(
        CommandResult(0, json.dumps({"name": bucket}), ""),
        CommandResult(1, "", "NOT_FOUND"),
    )
    assert GcloudBootstrapStateInspector(partial_runner).inspect(
        "finance-app-staging", "123456789012"
    ) == BootstrapStatePosture(status="bucket_only", bucket_name=bucket)

    state = {
        "version": 4,
        "serial": 9,
        "lineage": "22222222-2222-2222-2222-222222222222",
        "outputs": {"staging_state_bucket": {"value": bucket, "type": "string"}},
        "resources": [
            {
                "mode": "managed",
                "type": "google_storage_bucket",
                "name": "staging",
                "instances": [{"attributes": {"name": bucket, "project": "finance-app-staging"}}],
            }
        ],
    }
    managed_runner = FakeGcloudRunner(
        CommandResult(0, json.dumps({"name": bucket}), ""),
        CommandResult(0, json.dumps({"name": "bootstrap/default.tfstate"}), ""),
        CommandResult(0, json.dumps(state), ""),
    )
    assert GcloudBootstrapStateInspector(managed_runner).inspect(
        "finance-app-staging", "123456789012"
    ) == BootstrapStatePosture(
        status="managed",
        bucket_name=bucket,
        lineage="22222222-2222-2222-2222-222222222222",
        serial=9,
    )


def test_each_layer_allows_only_its_explicit_in_place_successor_updates() -> None:
    """Permit reconciliation while retaining a fail-closed replacement and IAM posture."""

    for layer, allowed_types in SAFE_UPDATE_RESOURCE_TYPES.items():
        for allowed_type in allowed_types:
            safe = _plan(layer)
            change = next(
                item
                for item in cast(list[dict[str, object]], safe["resource_changes"])
                if item["type"] == allowed_type
            )
            cast(dict[str, object], change["change"])["actions"] = ["update"]
            assert review_layer_plan(safe, layer)["update"] == 1

        unsafe_type = next(
            (
                resource_type
                for resource_type in EXPECTED_RESOURCE_TYPE_COUNTS[layer]
                if resource_type not in allowed_types
            ),
            None,
        )
        if unsafe_type is not None:
            unsafe = _plan(layer)
            change = next(
                item
                for item in cast(list[dict[str, object]], unsafe["resource_changes"])
                if item["type"] == unsafe_type
            )
            cast(dict[str, object], change["change"])["actions"] = ["update"]
            with pytest.raises(TerraformOperatorError, match="unsafe in-place update"):
                review_layer_plan(unsafe, layer)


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


def test_foundation_output_requires_complete_non_secret_provider_metadata() -> None:
    """Bind stable provider container readback without accepting versions or payload fields."""

    provider_secrets = {
        provider: {
            "resource_name": f"projects/finance-app-staging/secrets/{secret_id}",
            "secret_id": secret_id,
            "replication_region": "us-west1",
        }
        for provider, secret_id in {
            "market": "aifa-staging-massive-api-key",
            "model": "aifa-staging-openai-api-key",
            "news": "aifa-staging-tavily-api-key",
        }.items()
    }
    valid = {
        "foundation": {
            "sensitive": False,
            "type": ["object", {}],
            "value": {
                "integration_bundle_digest": "sha256:" + "a" * 64,
                "live_provider_secrets": provider_secrets,
                "managed_state": {},
                "service_account_emails": {},
            },
        }
    }

    validate_output_document(valid, "foundation", require_live_provider_metadata=True)
    partial = json.loads(json.dumps(valid))
    del partial["foundation"]["value"]["live_provider_secrets"]["news"]
    with pytest.raises(TerraformOperatorError, match="complete"):
        validate_output_document(
            partial,
            "foundation",
            require_live_provider_metadata=True,
        )
    payload_bearing = json.loads(json.dumps(valid))
    payload_bearing["foundation"]["value"]["live_provider_secrets"]["model"]["version"] = "1"
    with pytest.raises(TerraformOperatorError, match="malformed"):
        validate_output_document(
            payload_bearing,
            "foundation",
            require_live_provider_metadata=True,
        )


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
    inspector = FakeBootstrapStateInspector(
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
    )

    plan_record = create_layer_plan(
        store=store,
        deployment_directory=directory,
        layer="bootstrap",
        runner=runner,
        bootstrap_inspector=inspector,
    )
    apply_record = apply_layer_plan(
        store=store,
        deployment_directory=directory,
        layer="bootstrap",
        runner=runner,
        bootstrap_inspector=inspector,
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
    calls_after_create = tuple(runner.calls)
    assert (
        create_layer_plan(
            store=store,
            deployment_directory=directory,
            layer="bootstrap",
            runner=runner,
            bootstrap_inspector=inspector,
        )
        == plan_record
    )
    assert (
        apply_layer_plan(
            store=store,
            deployment_directory=directory,
            layer="bootstrap",
            runner=runner,
            bootstrap_inspector=inspector,
        )
        == apply_record
    )
    assert (
        record_layer_output(
            store=store,
            deployment_directory=directory,
            layer="bootstrap",
            runner=runner,
        )
        == output_record
    )
    assert tuple(runner.calls) == calls_after_create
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
    with pytest.raises(TerraformOperatorError, match="saved plan"):
        apply_layer_plan(
            store=store,
            deployment_directory=directory,
            layer="bootstrap",
            runner=runner,
            bootstrap_inspector=inspector,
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
    inspector = FakeBootstrapStateInspector(
        BootstrapStatePosture(
            status="absent",
            bucket_name="finance-app-staging-aifa-tf-staging",
        )
    )
    create_layer_plan(
        store=store,
        deployment_directory=directory,
        layer="bootstrap",
        runner=runner,
        bootstrap_inspector=inspector,
    )
    injected = directory / "terraform/bootstrap/configuration/app-platform-bootstrap/unreviewed.tf"
    injected.write_text('resource "terraform_data" "unreviewed" {}\n', encoding="utf-8")

    with pytest.raises(TerraformOperatorError, match="file set"):
        apply_layer_plan(
            store=store,
            deployment_directory=directory,
            layer="bootstrap",
            runner=runner,
            bootstrap_inspector=inspector,
        )


def test_existing_bootstrap_state_uses_remote_backend_without_migration(tmp_path: Path) -> None:
    """Plan and apply successor transactions directly against validated remote state."""

    store = OperatorRecordStore(tmp_path / ".operator-records")
    intent, profile = _candidate_intent()
    directory = store.write_intent(intent, profile)
    variables = directory / "terraform/bootstrap/variables.tfvars.json"
    variables.write_text(
        json.dumps({"project_id": intent.project_id, "region": "us-west1"}) + "\n",
        encoding="utf-8",
    )
    variables.chmod(0o600)
    plan = _plan("bootstrap")
    plan["resource_changes"][0]["change"]["actions"] = ["no-op"]  # type: ignore[index]
    runner = FakeTerraformRunner(plan)
    inspector = FakeBootstrapStateInspector(
        BootstrapStatePosture(
            status="managed",
            bucket_name="finance-app-staging-aifa-tf-staging",
            lineage="22222222-2222-2222-2222-222222222222",
            serial=9,
        )
    )

    create_layer_plan(
        store=store,
        deployment_directory=directory,
        layer="bootstrap",
        runner=runner,
        bootstrap_inspector=inspector,
    )
    apply_layer_plan(
        store=store,
        deployment_directory=directory,
        layer="bootstrap",
        runner=runner,
        bootstrap_inspector=inspector,
    )

    init = next(command for command in runner.calls if command[:2] == ("terraform", "init"))
    assert "-backend-config=bucket=finance-app-staging-aifa-tf-staging" in init
    assert "-backend-config=prefix=bootstrap" in init
    assert not any(command[:3] == ("terraform", "state", "push") for command in runner.calls)
    configuration = directory / "terraform/bootstrap/configuration/app-platform-bootstrap"
    assert (configuration / "backend.tf").read_text(encoding="utf-8") == (
        'terraform {\n  backend "gcs" {}\n}\n'
    )


@pytest.mark.parametrize("layer", ["delivery", "foundation", "attachments"])
def test_remote_layer_plan_apply_and_output_are_exactly_idempotent(
    tmp_path: Path,
    layer: Literal["delivery", "foundation", "attachments"],
) -> None:
    """Reuse exact completed stages for every remote-state layer without provider reruns."""

    store = OperatorRecordStore(tmp_path / ".operator-records")
    intent, profile = _candidate_intent()
    directory = store.write_intent(intent, profile)
    variables = directory / "terraform" / layer / "variables.tfvars.json"
    variables.write_text(json.dumps({"project_id": intent.project_id}) + "\n", encoding="utf-8")
    variables.chmod(0o600)
    runner = FakeTerraformRunner(_plan(layer), output_layer=layer)

    plan = create_layer_plan(
        store=store,
        deployment_directory=directory,
        layer=layer,
        runner=runner,
    )
    applied = apply_layer_plan(
        store=store,
        deployment_directory=directory,
        layer=layer,
        runner=runner,
    )
    output = record_layer_output(
        store=store,
        deployment_directory=directory,
        layer=layer,
        runner=runner,
    )
    calls = tuple(runner.calls)

    assert (
        create_layer_plan(
            store=store,
            deployment_directory=directory,
            layer=layer,
            runner=runner,
        )
        == plan
    )
    assert (
        apply_layer_plan(
            store=store,
            deployment_directory=directory,
            layer=layer,
            runner=runner,
        )
        == applied
    )
    assert (
        record_layer_output(
            store=store,
            deployment_directory=directory,
            layer=layer,
            runner=runner,
        )
        == output
    )
    assert tuple(runner.calls) == calls


def test_bootstrap_plan_refuses_bucket_without_managed_remote_state(tmp_path: Path) -> None:
    """Do not adopt an existing bucket when its exact Terraform ownership is absent."""

    store = OperatorRecordStore(tmp_path / ".operator-records")
    intent, profile = _candidate_intent()
    directory = store.write_intent(intent, profile)
    variables = directory / "terraform/bootstrap/variables.tfvars.json"
    variables.write_text(
        json.dumps({"project_id": intent.project_id, "region": "us-west1"}) + "\n",
        encoding="utf-8",
    )
    variables.chmod(0o600)
    inspector = FakeBootstrapStateInspector(
        BootstrapStatePosture(
            status="bucket_only",
            bucket_name="finance-app-staging-aifa-tf-staging",
        )
    )

    with pytest.raises(TerraformOperatorError, match="without managed bootstrap state"):
        create_layer_plan(
            store=store,
            deployment_directory=directory,
            layer="bootstrap",
            runner=FakeTerraformRunner(_plan("bootstrap")),
            bootstrap_inspector=inspector,
        )


def test_terraform_failure_reports_redacted_detail_and_debug_context(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Keep provider diagnostics useful without reflecting credential-like values."""

    runner = SubprocessCommandRunner(executable=sys.executable, debug=True)
    with pytest.raises(TerraformOperatorError) as failure:
        runner.run(
            [
                "terraform",
                "-c",
                (
                    "import sys; "
                    "sys.stdout.write('provider-' + 'payload-must-not-be-logged'); "
                    "sys.stderr.write('Error: bucket already exists\\napi_key=do-not-log\\n'); "
                    "raise SystemExit(7)"
                ),
            ],
            cwd=tmp_path,
            environment={},
            timeout_seconds=30,
        )

    assert "exit 7" in str(failure.value)
    assert "bucket already exists" in str(failure.value)
    assert "do-not-log" not in str(failure.value)
    assert "provider-payload-must-not-be-logged" not in str(failure.value)
    assert "<REDACTED>" in str(failure.value)
    debug = capsys.readouterr().err
    assert "[terraform-debug]" in debug
    assert "do-not-log" not in debug
    assert "provider-payload-must-not-be-logged" not in debug
