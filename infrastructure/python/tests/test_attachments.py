"""Finance App Platform attachment configuration, plan, and readback tests."""

from __future__ import annotations

import io
import json
import subprocess
from collections.abc import Mapping, Sequence
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import pytest

from finance_assistant_infrastructure import attachment_cli
from finance_assistant_infrastructure.attachment_cli import _write_readback
from finance_assistant_infrastructure.attachment_plan import (
    AttachmentPlanError,
    _write_private_qualification_variables,
    build_qualification_variables,
    review_attachment_plan,
)
from finance_assistant_infrastructure.attachments import (
    AttachmentConfiguration,
    FinanceAttachmentReadback,
    load_attachment_configuration,
)
from finance_assistant_infrastructure.cloud_run_readback import (
    CloudRunReadbackError,
    GcloudCloudRunProvider,
    ProviderTargetDocuments,
    SubprocessCommandRunner,
    compile_attachment_readback,
)
from finance_assistant_infrastructure.environment import (
    FinanceEnvironmentError,
    load_finance_environment,
)
from finance_assistant_infrastructure.integration_input import (
    consume_infrastructure_integration_input,
    document_digest,
)
from finance_assistant_infrastructure.layer_inputs import ensure_layer_variables
from finance_assistant_infrastructure.operator_diagnostics import OperatorDiagnostics
from finance_assistant_infrastructure.operator_records import (
    INTEGRATION_INPUT_RELATIVE_PATH,
    MIGRATION_READBACK_RELATIVE_PATH,
    RESOLUTION_RELATIVE_PATH,
    AttachmentResolution,
    OperatorRecordStore,
    RepositoryState,
    build_deployment_intent,
    build_runtime_profile,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE_ROOT = REPO_ROOT / "backend/data/qualification/deployment/app-platform"
PLAN_INPUT = FIXTURE_ROOT / "attachment-plan-input.staging.synthetic.v1.json"
PROVIDER_READBACK = FIXTURE_ROOT / "cloud-run-provider-readback.staging.synthetic.v1.json"
EXPECTED_READBACK = FIXTURE_ROOT / "attachment-readback.staging.expected.v1.json"


def _object(path: Path) -> dict[str, Any]:
    """Load one committed synthetic JSON object."""

    value = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return cast(dict[str, Any], value)


def _plan_input() -> dict[str, Any]:
    """Return a mutable copy of the synthetic qualification envelope."""

    return _object(PLAN_INPUT)


def _live_plan_input() -> dict[str, Any]:
    """Return the synthetic envelope upgraded to one complete live-provider projection."""

    document = _plan_input()
    configuration = document["configuration"]
    configuration.update(
        {
            "provider_mode": "live",
            "model_mode": "openai_live",
            "provider_secret_metadata": {
                "model": "aifa-staging-openai-api-key",
                "market": "aifa-staging-massive-api-key",
                "news": "aifa-staging-tavily-api-key",
            },
            "live_provider_capability_activation_digest": f"sha256:{'9' * 64}",
            "live_provider_runtime": {
                "model_provider": "openai",
                "model": "gpt-6.1-sol",
                "market_provider": "massive",
                "news_provider": "tavily",
                "model_request_budget": 10,
                "market_request_budget": 5,
                "market_requests_per_minute": 5,
                "news_request_budget": 5,
                "news_requests_per_minute": 10,
                "run_deadline_seconds": 180,
                "market_entitlement": "owner-only delayed and real-time market data",
                "news_entitlement": "owner-only search results",
                "model_secret": {
                    "environment_variable": "AIFA_OPENAI_API_KEY",
                    "id": "aifa-staging-openai-api-key",
                    "version": "11",
                },
                "market_secret": {
                    "environment_variable": "AIFA_MASSIVE_API_KEY",
                    "id": "aifa-staging-massive-api-key",
                    "version": "12",
                },
                "news_secret": {
                    "environment_variable": "AIFA_TAVILY_API_KEY",
                    "id": "aifa-staging-tavily-api-key",
                    "version": "13",
                },
                "durable_provider_cache_allowed": False,
                "automatic_fallback_allowed": False,
                "feature_entitlement_status": "not_implemented_out_of_scope",
                "secret_payloads_recorded": False,
            },
        }
    )
    return document


def _configuration(document: dict[str, Any] | None = None) -> AttachmentConfiguration:
    """Return the strict configuration from one qualification envelope."""

    selected = document or _plan_input()
    return AttachmentConfiguration.model_validate(selected["configuration"])


def _integration(document: dict[str, Any] | None = None):  # type: ignore[no-untyped-def]
    """Return the independently validated infrastructure integration input."""

    selected = document or _plan_input()
    configuration = _configuration(selected)
    return consume_infrastructure_integration_input(
        selected["infrastructure_integration_input"],
        expected_digest=configuration.integration_input_digest,
    )


def _provider_documents(
    document: dict[str, Any] | None = None,
) -> dict[str, ProviderTargetDocuments]:
    """Return normalized ephemeral provider input documents for both targets."""

    selected = document or _object(PROVIDER_READBACK)
    return {
        attachment_id: ProviderTargetDocuments(
            service=value["service"],
            iam_policy=value["iam_policy"],
        )
        for attachment_id, value in selected.items()
    }


def _knative_provider_readback() -> dict[str, Any]:
    """Project the v2 fixture into the Knative shape returned by ``gcloud run describe``."""

    selected = deepcopy(_object(PROVIDER_READBACK))
    for value in selected.values():
        service = cast(dict[str, Any], value["service"])
        name = cast(str, service["name"]).rsplit("/", maxsplit=1)[-1]
        template = cast(dict[str, Any], service["template"])
        vpc_access = cast(dict[str, Any], template["vpcAccess"])
        revision_annotations = {
            "run.googleapis.com/network-interfaces": json.dumps(vpc_access["networkInterfaces"]),
            "run.googleapis.com/vpc-access-egress": vpc_access["egress"],
        }
        service_annotations = cast(dict[str, Any], service["annotations"])
        value["service"] = {
            "apiVersion": "serving.knative.dev/v1",
            "kind": "Service",
            "metadata": {
                "annotations": {
                    "comfforts.com/identity-audience": service_annotations[
                        "comfforts.com/identity-audience"
                    ],
                    "run.googleapis.com/ingress": "internal",
                },
                "labels": service["labels"],
                "name": name,
            },
            "spec": {
                "template": {
                    "metadata": {"annotations": revision_annotations},
                    "spec": {
                        "containers": template["containers"],
                        "serviceAccountName": template["serviceAccount"],
                    },
                }
            },
            "status": {
                "conditions": [{"status": "True", "type": "Ready"}],
                "latestReadyRevisionName": service["latestReadyRevision"],
                "url": service["uri"],
            },
        }
    return selected


def _plan_document(variables: dict[str, object]) -> dict[str, Any]:
    """Build the minimal exact Terraform JSON shape consumed by the plan reviewer."""

    identity = cast(dict[str, object], variables["platform_identity"])
    network = cast(dict[str, object], variables["platform_network"])

    def service(name: str, attachment: str, container: str, image_key: str, identity_key: str):  # type: ignore[no-untyped-def]
        """Return one planned Cloud Run service change."""

        return {
            "type": "google_cloud_run_v2_service",
            "change": {
                "actions": ["create"],
                "after": {
                    "name": name,
                    "ingress": "INGRESS_TRAFFIC_INTERNAL_ONLY",
                    "default_uri_disabled": False,
                    "annotations": {"comfforts.com/identity-audience": identity["audience"]},
                    "labels": {
                        "application_id": "finance-assistant",
                        "attachment": attachment,
                        "attachment-rev": str(variables["attachment_revision"]),
                        "environment": variables["deployment_stage"],
                        "managed-by": "terraform",
                        "source-revision": variables["application_source_revision"],
                        "state_owner": "application",
                        "tier": container,
                    },
                    "template": [
                        {
                            "service_account": variables[identity_key],
                            "containers": [
                                {
                                    "name": container,
                                    "image": variables[image_key],
                                    "env": [
                                        *(
                                            [
                                                {"name": key, "value": value}
                                                for key, value in cast(
                                                    dict[str, str],
                                                    variables["provider_literal_environment"],
                                                ).items()
                                            ]
                                            if name == "finance-backend"
                                            else []
                                        ),
                                        *(
                                            [
                                                {
                                                    "name": binding["environment_variable"],
                                                    "value_source": [
                                                        {
                                                            "secret_key_ref": [
                                                                {
                                                                    "secret": binding["id"],
                                                                    "version": binding["version"],
                                                                }
                                                            ]
                                                        }
                                                    ],
                                                }
                                                for role in ("model", "market", "news")
                                                if isinstance(
                                                    runtime := variables.get(
                                                        "live_provider_runtime"
                                                    ),
                                                    Mapping,
                                                )
                                                and isinstance(
                                                    binding := runtime.get(f"{role}_secret"),
                                                    Mapping,
                                                )
                                            ]
                                            if name == "finance-backend"
                                            else []
                                        ),
                                        {
                                            "name": "AIFA_APP_PLATFORM_ISSUER",
                                            "value": identity["issuer"],
                                        },
                                        {
                                            "name": "AIFA_APP_PLATFORM_AUDIENCE",
                                            "value": identity["audience"],
                                        },
                                        {
                                            "name": "APP_PLATFORM_ASSERTION_AUDIENCE",
                                            "value": identity["audience"],
                                        },
                                        {
                                            "name": "AIFA_APP_PLATFORM_JWKS_URI",
                                            "value": identity["jwks_uri"],
                                        },
                                    ],
                                }
                            ],
                            "vpc_access": [
                                {
                                    "egress": "ALL_TRAFFIC",
                                    "network_interfaces": [
                                        {
                                            "network": network["network_reference"],
                                            "subnetwork": network["subnetwork_reference"],
                                        }
                                    ],
                                }
                            ],
                        }
                    ],
                },
            },
        }

    changes = [
        service(
            "finance-backend",
            "api",
            "backend",
            "backend_image",
            "backend_service_account_email",
        ),
        service(
            "finance-frontend",
            "web",
            "frontend",
            "frontend_image",
            "frontend_service_account_email",
        ),
        *[
            {
                "type": "google_cloud_run_v2_service_iam_member",
                "change": {
                    "actions": ["create"],
                    "after": {
                        "name": service_name,
                        "role": role,
                        "member": identity["edge_caller_reference"],
                    },
                },
            }
            for service_name in ("finance-backend", "finance-frontend")
            for role in ("roles/run.invoker", "roles/run.viewer")
        ],
        *[
            {
                "type": "google_secret_manager_secret_iam_member",
                "change": {
                    "actions": ["create"],
                    "after": {
                        "secret_id": binding["id"],
                        "role": "roles/secretmanager.secretAccessor",
                        "member": (f"serviceAccount:{variables['backend_service_account_email']}"),
                    },
                },
            }
            for role in ("model", "market", "news")
            if isinstance(runtime := variables.get("live_provider_runtime"), Mapping)
            and isinstance(binding := runtime.get(f"{role}_secret"), Mapping)
        ],
        {
            "type": "terraform_data",
            "change": {"actions": ["create"], "after": {"input": {"status": "succeeded"}}},
        },
    ]
    return {"resource_changes": changes}


def test_runtime_configuration_comes_from_immutable_operator_records(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Only project identity remains environmental; workload values come from records."""

    input_document = _plan_input()
    configuration = _configuration(input_document)
    project_file = tmp_path / ".gcp.env"
    project_file.write_text(
        "\n".join(
            [
                f"FA_GCP_PROJECT_ID={configuration.project_id}",
                f"FA_GCP_PROJECT_NUMBER={configuration.project_number}",
                "FA_GCP_PROJECT_NAME='Finance Assistant Staging'",
                "FA_GCP_BILLING_ACCOUNT_ID=ABCDEF-123456-ABCDEF",
                "FA_GCP_FOLDER_ID=123456789012",
                "FA_GCP_ORGANIZATION_ID=",
            ]
        ),
        encoding="utf-8",
    )
    integration_document = cast(dict[str, Any], input_document["infrastructure_integration_input"])
    migration_document = cast(dict[str, Any], input_document["migration_readback"])
    migration_document["observed_at"] = datetime(
        2026,
        12,
        1,
        20,
        0,
        0,
        123456,
        tzinfo=UTC,
    ).isoformat()
    records_root = tmp_path / ".operator-records"
    store = OperatorRecordStore(records_root)
    runtime_profile = build_runtime_profile(
        qualification_kind="candidate",
        runtime_overrides={"AIFA_LOG_LEVEL": "INFO"},
    )
    intent = build_deployment_intent(
        qualification_kind="candidate",
        repository_state=RepositoryState(
            revision=configuration.application_source_revision,
            branch="feat/app-platform-migration",
            clean=True,
            pushed=True,
        ),
        project_id=configuration.project_id,
        project_number=configuration.project_number,
        authenticated_gcloud_account="finance-operator@example.com",
        previous_attachment_revision=None,
        runtime_profile=runtime_profile,
        approved_at=datetime(2026, 12, 1, 20, 0, tzinfo=UTC),
    )
    deployment_directory = store.write_intent(intent, runtime_profile)
    integration_path = deployment_directory / INTEGRATION_INPUT_RELATIVE_PATH
    integration_path.write_text(json.dumps(integration_document), encoding="utf-8")
    integration_path.chmod(0o600)
    migration_path = deployment_directory / MIGRATION_READBACK_RELATIVE_PATH
    migration_path.write_text(json.dumps(migration_document), encoding="utf-8")
    migration_path.chmod(0o600)
    resolution = AttachmentResolution(
        deployment_id=intent.deployment_id,
        intent_digest=document_digest(intent),
        runtime_profile_digest=document_digest(runtime_profile),
        integration_input_digest=document_digest(integration_document),
        knowledge_release_evidence_digest=f"sha256:{'f' * 64}",
        migration_readback_digest=document_digest(migration_document),
        backend_image=configuration.backend_image,
        frontend_image=configuration.frontend_image,
        cloud_sql_proxy_image=configuration.cloud_sql_proxy_image,
        backend_service_account_email=configuration.backend_service_account_email,
        frontend_service_account_email=configuration.frontend_service_account_email,
        instance_connection_name=configuration.instance_connection_name,
        database_name=configuration.database_name,
        qdrant_url=configuration.qdrant_url,
        qdrant_secret_id=configuration.qdrant_secret_id,
        qdrant_secret_version=configuration.qdrant_secret_version,
        resolved_at=datetime(2026, 12, 1, 20, 1, tzinfo=UTC),
    )
    resolution_path = deployment_directory / RESOLUTION_RELATIVE_PATH
    resolution_path.write_text(json.dumps(resolution.model_dump(mode="json")), encoding="utf-8")
    resolution_path.chmod(0o600)

    loaded = load_attachment_configuration(
        environment={},
        project_environment_file=project_file,
        records_root=records_root,
        deployment_directory=deployment_directory,
    )

    assert loaded.project_id == configuration.project_id
    assert loaded.project_number == configuration.project_number
    assert loaded.deployment_stage == "qualification"
    assert loaded.backend_image == configuration.backend_image
    assert loaded.backend_service_account_email == configuration.backend_service_account_email
    assert loaded.instance_connection_name == configuration.instance_connection_name
    assert loaded.backend_runtime_overrides == {"AIFA_LOG_LEVEL": "INFO"}

    def refuse_project_file_reread(
        environment: Mapping[str, str],
        environment_file: Path,
    ) -> dict[str, str]:
        del environment, environment_file
        raise AssertionError("resolved project environment must not reread the default file")

    monkeypatch.setattr(
        "finance_assistant_infrastructure.attachments.load_project_environment",
        refuse_project_file_reread,
    )
    created = ensure_layer_variables(
        store=store,
        deployment_directory=deployment_directory,
        layer="attachments",
        project_environment={
            "FA_GCP_PROJECT_ID": configuration.project_id,
            "FA_GCP_PROJECT_NUMBER": configuration.project_number,
        },
    )
    reused = ensure_layer_variables(
        store=store,
        deployment_directory=deployment_directory,
        layer="attachments",
        project_environment={
            "FA_GCP_PROJECT_ID": configuration.project_id,
            "FA_GCP_PROJECT_NUMBER": configuration.project_number,
        },
    )
    assert created.status == "created"
    assert reused.status == "unchanged"
    assert reused.path == created.path

    finance_file = tmp_path / ".finance.env"
    finance_file.write_text("FA_GCP_PROJECT_ID=wrong-project\n", encoding="utf-8")
    with pytest.raises(FinanceEnvironmentError, match="unsupported key"):
        load_finance_environment({}, finance_file)

    monkeypatch.undo()
    provider_document = _object(PROVIDER_READBACK)

    def provider_read(
        command: Sequence[str],
        **kwargs: object,
    ) -> subprocess.CompletedProcess[str]:
        del kwargs
        attachment_id = "api" if "finance-backend" in command else "web"
        document_kind = "service" if "describe" in command else "iam_policy"
        target = cast(dict[str, Any], provider_document[attachment_id])
        return subprocess.CompletedProcess(
            args=list(command),
            returncode=0,
            stdout=json.dumps(target[document_kind]),
            stderr="",
        )

    monkeypatch.setattr(
        "finance_assistant_infrastructure.cloud_run_readback.subprocess.run",
        provider_read,
    )
    arguments = [
        "readback",
        "--project-environment-file",
        str(project_file),
        "--records-root",
        str(records_root),
        "--deployment-id",
        intent.deployment_id,
    ]
    assert attachment_cli.main(arguments) == 0
    created = json.loads(capsys.readouterr().out)
    readback_path = deployment_directory / "attachments/readback.v1.json"
    first_readback = readback_path.read_bytes()

    assert attachment_cli.main(arguments) == 0
    unchanged = json.loads(capsys.readouterr().out)
    assert created["outcome"] == "created"
    assert unchanged["outcome"] == "unchanged"
    assert readback_path.read_bytes() == first_readback


def test_readback_output_is_new_absolute_and_owner_readable(tmp_path: Path) -> None:
    """Create or exactly reuse normalized output without replacing an earlier observation."""

    output = tmp_path / "attachment-readback.json"

    created = _write_readback(output, '{"status":"passed"}')
    unchanged = _write_readback(output, '{"status":"passed"}')

    assert created == "created"
    assert unchanged == "unchanged"
    assert output.read_text(encoding="utf-8") == '{"status":"passed"}\n'
    assert output.stat().st_mode & 0o777 == 0o600
    with pytest.raises(ValueError, match="disagrees"):
        _write_readback(output, '{"status":"replacement"}')
    with pytest.raises(ValueError, match="must be absolute"):
        _write_readback(Path("relative.json"), '{"status":"passed"}')


def test_qualification_variables_are_temporary_owner_only_references(tmp_path: Path) -> None:
    """Protect exact Terraform selectors without treating them as credential payloads."""

    output = tmp_path / "variables.tfvars.json"
    variables = {
        "qdrant_secret_id": "finance-staging-qdrant-runtime-api-key",
        "qdrant_secret_version": "3",
    }

    _write_private_qualification_variables(output, variables)

    assert json.loads(output.read_text(encoding="utf-8")) == variables
    assert output.stat().st_mode & 0o777 == 0o600
    with pytest.raises(AttachmentPlanError, match="could not be protected"):
        _write_private_qualification_variables(output, variables)


def test_attachment_variables_require_exact_migration_and_bundle_bindings() -> None:
    """Generate variables only when project, source, image, stage, and document digests agree."""

    document = _plan_input()
    variables = build_qualification_variables(document)

    assert variables["project_id"] == "finance-app-staging"
    assert variables["deployment_stage"] == "qualification"
    assert cast(dict[str, object], variables["platform_identity"])["audience"] == (
        "urn:comfforts:app-platform:audience:finance-assistant"
    )
    assert cast(dict[str, object], variables["migration_readback"])["status"] == "succeeded"

    for field, value in (
        ("project_number", "999999999999"),
        ("deployment_stage", "production"),
        ("backend_image", str(document["configuration"]["backend_image"]).replace("a", "d")),
    ):
        invalid = deepcopy(document)
        invalid["migration_readback"][field] = value
        with pytest.raises(AttachmentPlanError):
            build_qualification_variables(invalid)


def test_exact_attachment_plan_passes_and_policy_drift_fails() -> None:
    """Accept only the two private services, exact caller grants, and migration gate."""

    variables = build_qualification_variables(_plan_input())
    plan = _plan_document(variables)

    summary = review_attachment_plan(plan, variables)

    assert summary["status"] == "passed"
    assert summary["resource_count"] == 7
    assert summary["services"] == ["finance-backend", "finance-frontend"]

    invalid_plans: list[dict[str, Any]] = []
    public = deepcopy(plan)
    public["resource_changes"][2]["change"]["after"]["member"] = "allUsers"
    invalid_plans.append(public)
    public_ingress = deepcopy(plan)
    public_ingress["resource_changes"][0]["change"]["after"]["ingress"] = "INGRESS_TRAFFIC_ALL"
    invalid_plans.append(public_ingress)
    disabled_target = deepcopy(plan)
    disabled_target["resource_changes"][0]["change"]["after"]["default_uri_disabled"] = True
    invalid_plans.append(disabled_target)
    load_balancer_ingress = deepcopy(plan)
    load_balancer_ingress["resource_changes"][0]["change"]["after"]["ingress"] = (
        "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER"
    )
    invalid_plans.append(load_balancer_ingress)
    template_only_audience = deepcopy(plan)
    backend_service = template_only_audience["resource_changes"][0]["change"]["after"]
    backend_service["template"][0]["annotations"] = backend_service.pop("annotations")
    invalid_plans.append(template_only_audience)
    missing_web = deepcopy(plan)
    missing_web["resource_changes"].pop(1)
    invalid_plans.append(missing_web)
    for invalid in invalid_plans:
        with pytest.raises(AttachmentPlanError):
            review_attachment_plan(invalid, variables)


def test_live_attachment_plan_requires_complete_backend_bindings_and_grants() -> None:
    """Accept exactly three live secret references and backend-only accessor grants."""

    variables = build_qualification_variables(_live_plan_input())
    plan = _plan_document(variables)

    summary = review_attachment_plan(plan, variables)

    assert summary["resource_count"] == 10
    resource_counts = cast(dict[str, int], summary["resource_type_counts"])
    assert resource_counts["google_secret_manager_secret_iam_member"] == 3
    partial = deepcopy(plan)
    partial["resource_changes"] = [
        change
        for change in partial["resource_changes"]
        if not (
            change["type"] == "google_secret_manager_secret_iam_member"
            and change["change"]["after"]["secret_id"] == "aifa-staging-tavily-api-key"
        )
    ]
    with pytest.raises(AttachmentPlanError):
        review_attachment_plan(partial, variables)


def test_live_provider_readback_requires_exact_backend_only_complete_set() -> None:
    """Retain live proof only after exact literals, numeric refs, and three IAM policies pass."""

    document = _live_plan_input()
    configuration = _configuration(document)
    provider_document = deepcopy(_object(PROVIDER_READBACK))
    backend = provider_document["api"]["service"]["template"]["containers"][0]
    literal_environment = cast(
        dict[str, str],
        build_qualification_variables(document)["provider_literal_environment"],
    )
    backend["env"].extend(
        {"name": key, "value": value} for key, value in literal_environment.items()
    )
    assert configuration.live_provider_runtime is not None
    runtime = configuration.live_provider_runtime.model_dump(mode="json")
    backend["env"].extend(
        {
            "name": binding["environment_variable"],
            "valueSource": {
                "secretKeyRef": {"secret": binding["id"], "version": binding["version"]}
            },
        }
        for binding in (runtime["model_secret"], runtime["market_secret"], runtime["news_secret"])
    )
    backend["env"][-1]["valueSource"]["secretKeyRef"]["secret"] = (
        "projects/finance-app-staging/secrets/aifa-staging-tavily-api-key"
    )
    policies = {
        role: {
            "bindings": [
                {
                    "role": "roles/secretmanager.secretAccessor",
                    "members": [
                        "serviceAccount:finance-backend@finance-app-staging.iam.gserviceaccount.com"
                    ],
                }
            ]
        }
        for role in ("model", "market", "news")
    }

    readback = compile_attachment_readback(
        configuration,
        _integration(document),
        _provider_documents(provider_document),
        provider_secret_policies=policies,
        observed_at=datetime(2026, 12, 1, 19, 0, tzinfo=UTC),
    )

    assert readback.provider_mode == "live"
    assert [binding.role for binding in readback.provider_secret_bindings] == [
        "model",
        "market",
        "news",
    ]
    assert all(binding.backend_secret_accessor for binding in readback.provider_secret_bindings)
    partial = deepcopy(policies)
    partial.pop("news")
    with pytest.raises(CloudRunReadbackError, match="incomplete"):
        compile_attachment_readback(
            configuration,
            _integration(document),
            _provider_documents(provider_document),
            provider_secret_policies=partial,
            observed_at=datetime(2026, 12, 1, 19, 0, tzinfo=UTC),
        )


def test_credential_free_successor_readback_proves_provider_access_removed() -> None:
    """Retain three negative IAM facts after a new credential-free profile removes live access."""

    document = _plan_input()
    document["configuration"]["provider_secret_metadata"] = {
        "model": "aifa-staging-openai-api-key",
        "market": "aifa-staging-massive-api-key",
        "news": "aifa-staging-tavily-api-key",
    }
    configuration = _configuration(document)
    provider_document = deepcopy(_object(PROVIDER_READBACK))
    provider_document["api"]["service"]["template"]["containers"][0]["env"].extend(
        [
            {"name": "AIFA_PROVIDER_MODE", "value": "credential_free"},
            {"name": "AIFA_MODEL_MODE", "value": "credential_free"},
        ]
    )
    policies: dict[str, dict[str, list[object]]] = {
        role: {"bindings": []} for role in ("model", "market", "news")
    }

    readback = compile_attachment_readback(
        configuration,
        _integration(document),
        _provider_documents(provider_document),
        provider_secret_policies=policies,
        observed_at=datetime(2026, 12, 1, 19, 0, tzinfo=UTC),
    )

    assert [binding.role for binding in readback.provider_secret_bindings] == [
        "model",
        "market",
        "news",
    ]
    assert all(
        binding.environment_variable is None
        and binding.version is None
        and not binding.backend_secret_accessor
        for binding in readback.provider_secret_bindings
    )
    unexpected = deepcopy(provider_document)
    unexpected["api"]["service"]["template"]["containers"][0]["env"].append(
        {"name": "AIFA_UNSELECTED_API_KEY", "value": "must-not-be-recorded"}
    )
    with pytest.raises(CloudRunReadbackError, match="unexpected credential variable"):
        compile_attachment_readback(
            configuration,
            _integration(document),
            _provider_documents(unexpected),
            provider_secret_policies=policies,
            observed_at=datetime(2026, 12, 1, 19, 0, tzinfo=UTC),
        )


def test_provider_readback_emits_complete_canonical_pair_only() -> None:
    """Two valid provider targets produce the exact retained readback fixture."""

    readback = compile_attachment_readback(
        _configuration(),
        _integration(),
        _provider_documents(),
        observed_at=datetime(2026, 12, 1, 19, 0, tzinfo=UTC),
    )

    assert readback.model_dump(mode="json") == _object(EXPECTED_READBACK)

    template_only_audience = deepcopy(_object(PROVIDER_READBACK))
    for target in template_only_audience.values():
        service = cast(dict[str, Any], target["service"])
        template = cast(dict[str, Any], service["template"])
        template["annotations"] = service["annotations"]
        service["annotations"] = {}
    with pytest.raises(CloudRunReadbackError, match="platform audience annotation"):
        compile_attachment_readback(
            _configuration(),
            _integration(),
            _provider_documents(template_only_audience),
            observed_at=datetime(2026, 12, 1, 19, 0, tzinfo=UTC),
        )

    load_balancer_ingress = deepcopy(_object(PROVIDER_READBACK))
    load_balancer_ingress["web"]["service"]["ingress"] = "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER"
    with pytest.raises(CloudRunReadbackError, match="not restricted to the shared edge"):
        compile_attachment_readback(
            _configuration(),
            _integration(),
            _provider_documents(load_balancer_ingress),
            observed_at=datetime(2026, 12, 1, 19, 0, tzinfo=UTC),
        )

    disabled_target = deepcopy(_object(PROVIDER_READBACK))
    disabled_target["api"]["service"]["defaultUriDisabled"] = True
    with pytest.raises(CloudRunReadbackError, match="default target URI is disabled"):
        compile_attachment_readback(
            _configuration(),
            _integration(),
            _provider_documents(disabled_target),
            observed_at=datetime(2026, 12, 1, 19, 0, tzinfo=UTC),
        )

    missing_target_uri = deepcopy(_object(PROVIDER_READBACK))
    missing_target_uri["api"]["service"].pop("uri")
    with pytest.raises(CloudRunReadbackError, match="target URI is unavailable"):
        compile_attachment_readback(
            _configuration(),
            _integration(),
            _provider_documents(missing_target_uri),
            observed_at=datetime(2026, 12, 1, 19, 0, tzinfo=UTC),
        )

    wrong_route = _object(EXPECTED_READBACK)
    wrong_route["targets"][0]["forwarding_mode"] = "preserve"
    with pytest.raises(ValueError, match="routes do not match"):
        FinanceAttachmentReadback.model_validate(wrong_route)


def test_provider_readback_requires_knative_service_metadata_audience() -> None:
    """Read the audience from service metadata in the shape returned by gcloud."""

    document = _knative_provider_readback()
    readback = compile_attachment_readback(
        _configuration(),
        _integration(),
        _provider_documents(document),
        observed_at=datetime(2026, 12, 1, 19, 0, tzinfo=UTC),
    )

    assert readback.model_dump(mode="json") == _object(EXPECTED_READBACK)

    document["api"]["service"]["metadata"]["annotations"]["comfforts.com/identity-audience"] = (
        "urn:comfforts:app-platform:audience:another-application"
    )
    with pytest.raises(CloudRunReadbackError, match="platform audience annotation"):
        compile_attachment_readback(
            _configuration(),
            _integration(),
            _provider_documents(document),
            observed_at=datetime(2026, 12, 1, 19, 0, tzinfo=UTC),
        )


def test_cloud_run_provider_failure_is_raw_only_in_development_debug(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep normal readback bounded while exposing the original failed channel in debug."""

    def failed_process(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        del args, kwargs
        return subprocess.CompletedProcess(
            args=["gcloud"],
            returncode=1,
            stdout="",
            stderr="PERMISSION_DENIED: target readback is unavailable",
        )

    monkeypatch.setattr(
        "finance_assistant_infrastructure.cloud_run_readback.subprocess.run",
        failed_process,
    )
    normal_output = io.StringIO()
    with pytest.raises(CloudRunReadbackError, match="failed"):
        SubprocessCommandRunner(
            diagnostics=OperatorDiagnostics("cloud-run-cli", output=normal_output)
        ).run(["run", "services", "describe", "finance-backend"])
    assert normal_output.getvalue() == ""

    debug_output = io.StringIO()
    with pytest.raises(CloudRunReadbackError, match="failed"):
        SubprocessCommandRunner(
            diagnostics=OperatorDiagnostics(
                "cloud-run-cli",
                debug=True,
                output=debug_output,
            )
        ).run(["run", "services", "describe", "finance-backend"])
    assert "PERMISSION_DENIED: target readback is unavailable" in debug_output.getvalue()


def test_provider_secret_iam_readback_uses_metadata_only_command() -> None:
    """Read one exact secret IAM policy without requesting a version, payload, or mutation."""

    class Runner:
        def __init__(self) -> None:
            self.calls: list[tuple[str, ...]] = []

        def run(self, arguments: Sequence[str]) -> str:
            self.calls.append(tuple(arguments))
            return json.dumps({"bindings": []})

    runner = Runner()
    policy = GcloudCloudRunProvider(runner).read_secret_iam_policy(
        secret_id="aifa-staging-openai-api-key",
        project_id="finance-app-staging",
    )

    assert policy == {"bindings": []}
    assert runner.calls == [
        (
            "secrets",
            "get-iam-policy",
            "aifa-staging-openai-api-key",
            "--project=finance-app-staging",
            "--format=json",
        )
    ]


@pytest.mark.parametrize(
    ("target", "path", "value"),
    [
        ("api", ("service", "terminalCondition", "state"), "CONDITION_FAILED"),
        ("web", ("service", "template", "containers", 0, "image"), "wrong-image"),
        ("api", ("service", "labels", "attachment-rev"), "2"),
        ("api", ("iam_policy", "bindings", 0, "members", 0), "allUsers"),
        ("web", ("service", "template", "vpcAccess", "egress"), "PRIVATE_RANGES_ONLY"),
    ],
)
def test_provider_readback_rejects_one_invalid_target_without_partial_output(
    target: str,
    path: tuple[str | int, ...],
    value: object,
) -> None:
    """Any stale, public, unready, wrong-image, or wrong-network target rejects the pair."""

    document = _object(PROVIDER_READBACK)
    cursor: Any = document[target]
    for segment in path[:-1]:
        cursor = cursor[segment]
    cursor[path[-1]] = value

    with pytest.raises(CloudRunReadbackError):
        compile_attachment_readback(
            _configuration(),
            _integration(),
            _provider_documents(document),
            observed_at=datetime(2026, 12, 1, 19, 0, tzinfo=UTC),
        )

    partial = _provider_documents()
    partial.pop("web")
    with pytest.raises(CloudRunReadbackError, match="exactly api and web"):
        compile_attachment_readback(
            _configuration(),
            _integration(),
            partial,
            observed_at=datetime(2026, 12, 1, 19, 0, tzinfo=UTC),
        )


class FakeGcloudRunner:
    """Return deterministic JSON documents while recording bounded read-only commands."""

    def __init__(self) -> None:
        """Prepare service and IAM responses from the committed API fixture."""

        self.calls: list[tuple[str, ...]] = []
        self.documents = cast(dict[str, Any], _object(PROVIDER_READBACK)["api"])

    def run(self, arguments: Sequence[str]) -> str:
        """Return a service or policy response for the exact read-only command."""

        self.calls.append(tuple(arguments))
        key = "iam_policy" if "get-iam-policy" in arguments else "service"
        return json.dumps(self.documents[key])


def test_gcloud_provider_uses_read_only_explicit_project_and_region_commands() -> None:
    """Provider acquisition never changes active gcloud configuration or calls a mutation."""

    runner = FakeGcloudRunner()
    provider = GcloudCloudRunProvider(runner)

    documents = provider.read_target(
        service_name="finance-backend",
        project_id="finance-app-staging",
        region="us-west1",
    )

    assert documents.service["name"].endswith("/finance-backend")
    assert [call[:3] for call in runner.calls] == [
        ("run", "services", "describe"),
        ("run", "services", "get-iam-policy"),
    ]
    assert all("--project=finance-app-staging" in call for call in runner.calls)
    assert all("--region=us-west1" in call for call in runner.calls)
    assert not any(
        token in {"deploy", "update", "delete", "add-iam-policy-binding"}
        for call in runner.calls
        for token in call
    )
