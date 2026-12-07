"""Credential-free App Platform foundation plan and private-connectivity policy tests."""

from __future__ import annotations

import json
import re
import stat
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import cast

import pytest

from finance_assistant_infrastructure.foundation_plan import (
    DEFAULT_INPUT,
    DEFAULT_LIVE_PROVIDER_CONFIGURATION,
    DEFAULT_POLICY,
    DEFAULT_TERRAFORM_ROOT,
    FoundationPlanError,
    build_foundation_variables,
    qualify_foundation_plan,
    review_foundation_plan,
)
from finance_assistant_infrastructure.terraform_operator import EXPECTED_RESOURCE_TYPE_COUNTS

REPO_ROOT = Path(__file__).resolve().parents[3]
INTEGRATION_INPUT = (
    REPO_ROOT / "backend/data/qualification/deployment/app-platform/"
    "finance-infrastructure-integration-input.staging.synthetic.v1.json"
)
FOUNDATION_MODULE = REPO_ROOT / "infrastructure/terraform/modules/app_platform_foundation/main.tf"
FOUNDATION_OUTPUTS = (
    REPO_ROOT / "infrastructure/terraform/modules/app_platform_foundation/outputs.tf"
)
MANAGED_STATE_MODULE = REPO_ROOT / "infrastructure/terraform/modules/managed_state_psc/main.tf"
MANAGED_JOBS_MODULE = REPO_ROOT / "infrastructure/terraform/modules/managed_state_jobs/main.tf"
MAKEFILE = REPO_ROOT / "Makefile"
TERRAFORM_WORKFLOW = REPO_ROOT / ".github/workflows/terraform.yml"
FOUNDATION_EVIDENCE = (
    REPO_ROOT
    / "backend/artifacts/release/deployment/app-platform-foundation-plan.synthetic.v1.json"
)


def _document(path: Path) -> dict[str, object]:
    """Load one committed JSON object used by deterministic foundation tests."""

    value = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return value


def _variables() -> dict[str, object]:
    """Return Terraform variables derived through the validated bundle seam."""

    return build_foundation_variables(
        _document(DEFAULT_INPUT),
        _document(INTEGRATION_INPUT),
        _document(DEFAULT_LIVE_PROVIDER_CONFIGURATION),
    )


def _plan_document(*, extra: Mapping[str, object] | None = None) -> dict[str, object]:
    """Build a minimal Terraform plan with every required Finance resource type."""

    policy = _document(DEFAULT_POLICY)
    variables = _variables()
    platform_network = variables["platform_network"]
    assert isinstance(platform_network, dict)
    project_id = variables["project_id"]
    changes: list[dict[str, object]] = []
    required_type_counts = cast(dict[str, int], policy["required_resource_type_counts"])
    required_iam_role_counts = cast(
        dict[str, dict[str, int]],
        policy["required_iam_role_counts"],
    )
    iam_roles = {
        resource_type: [role for role, count in role_counts.items() for _ in range(count)]
        for resource_type, role_counts in required_iam_role_counts.items()
    }
    resource_type_offsets: dict[str, int] = {}
    for index, resource_type in enumerate(
        resource_type for resource_type, count in required_type_counts.items() for _ in range(count)
    ):
        assert isinstance(resource_type, str)
        after: dict[str, object] = {"project": project_id}
        resource_type_offset = resource_type_offsets.get(resource_type, 0)
        resource_type_offsets[resource_type] = resource_type_offset + 1
        if resource_type in iam_roles:
            after["role"] = iam_roles[resource_type][resource_type_offset]
        if resource_type == "google_artifact_registry_repository":
            after.update(
                {
                    "deletion_policy": "ABANDON",
                    "docker_config": [{"immutable_tags": True}],
                }
            )
        elif resource_type == "google_compute_address":
            after.update(
                {
                    "address_type": "INTERNAL",
                    "subnetwork": platform_network["subnetwork_reference"],
                }
            )
        elif resource_type == "google_compute_forwarding_rule":
            after.update(
                {
                    "allow_psc_global_access": True,
                    "network": platform_network["network_reference"],
                    "subnetwork": platform_network["subnetwork_reference"],
                }
            )
        elif resource_type == "google_dns_managed_zone":
            after.update(
                {
                    "visibility": "private",
                    "private_visibility_config": [
                        {
                            "networks": [
                                {
                                    "network_url": (
                                        "https://www.googleapis.com/compute/v1/"
                                        f"{platform_network['network_reference']}"
                                    )
                                }
                            ]
                        }
                    ],
                }
            )
        elif resource_type == "google_dns_record_set":
            after["type"] = "A"
        elif resource_type == "google_sql_database_instance":
            after["settings"] = [
                {
                    "ip_configuration": [
                        {
                            "ipv4_enabled": False,
                            "ssl_mode": "ENCRYPTED_ONLY",
                            "psc_config": [
                                {
                                    "allowed_consumer_projects": [variables["project_number"]],
                                    "psc_enabled": True,
                                }
                            ],
                        }
                    ]
                }
            ]
        elif resource_type == "google_secret_manager_secret":
            live_secret_ids = cast(dict[str, str], variables["live_provider_secret_ids"])
            secret_entries = (
                ("knowledge-runtime", "finance-staging-qdrant-runtime-api-key"),
                ("knowledge-release", "finance-staging-qdrant-release-api-key"),
                *(("live-provider", secret_id) for secret_id in live_secret_ids.values()),
            )
            capability, secret_id = secret_entries[resource_type_offset]
            after.update(
                {
                    "deletion_protection": capability == "live-provider",
                    "labels": {
                        "application": "finance-assistant",
                        "capability": capability,
                        "environment": "staging",
                        "managed-by": "terraform",
                        **(
                            {
                                "provider-role": next(
                                    provider
                                    for provider, selected_id in live_secret_ids.items()
                                    if selected_id == secret_id
                                )
                            }
                            if capability == "live-provider"
                            else {}
                        ),
                        "state-owner": "application",
                    },
                    "replication": [
                        {"user_managed": [{"replicas": [{"location": variables["region"]}]}]}
                    ],
                    "secret_id": secret_id,
                }
            )
        elif resource_type == "google_storage_bucket":
            after.update(
                {
                    "force_destroy": False,
                    "public_access_prevention": "enforced",
                    "soft_delete_policy": [{"retention_duration_seconds": 604800}],
                    "uniform_bucket_level_access": True,
                    "versioning": [{"enabled": True}],
                }
            )
        changes.append(
            {
                "address": f"module.foundation.resource_{index}",
                "mode": "managed",
                "type": resource_type,
                "change": {"actions": ["create"], "after": after},
            }
        )
    if extra is not None:
        changes.append(dict(extra))
    return {"format_version": "1.2", "resource_changes": changes}


class FakeTerraformRunner:
    """Return a deterministic plan while recording the non-mutating Terraform sequence."""

    def __init__(self, plan: Mapping[str, object]) -> None:
        """Store one JSON plan and initialize the observable command history."""

        self.plan = plan
        self.calls: list[tuple[str, ...]] = []

    def run(
        self,
        arguments: Sequence[str],
        *,
        cwd: Path,
        environment: Mapping[str, str],
    ) -> str:
        """Record the exact command and return plan JSON only for ``terraform show``."""

        self.calls.append(tuple(arguments))
        assert cwd == DEFAULT_TERRAFORM_ROOT
        assert environment["TF_IN_AUTOMATION"] == "1"
        assert environment["GOOGLE_OAUTH_ACCESS_TOKEN"] == "credential-free-plan-only"
        assert "GOOGLE_APPLICATION_CREDENTIALS" not in environment
        assert "apply" not in arguments
        if arguments[0] == "plan":
            variable_argument = next(value for value in arguments if value.startswith("-var-file="))
            variable_path = Path(variable_argument.removeprefix("-var-file="))
            assert variable_path.is_file()
            assert stat.S_IMODE(variable_path.stat().st_mode) == 0o600
        if arguments[:2] == ("show", "-json"):
            return json.dumps(self.plan)
        return ""


def test_foundation_variables_are_bound_to_the_validated_bundle() -> None:
    """The Terraform interface contains exact Finance and Platform bundle facts only."""

    variables = _variables()

    assert variables["project_id"] == "finance-app-staging"
    assert variables["project_number"] == "123456789012"
    assert variables["region"] == "us-west1"
    assert variables["platform_network"] == {
        "host_project_id": "platform-staging",
        "host_project_number": "234567890123",
        "network_reference": ("projects/platform-staging/global/networks/app-platform-shared"),
        "subnetwork_reference": (
            "projects/platform-staging/regions/us-west1/subnetworks/app-platform-applications"
        ),
        "egress_mode": "all-traffic",
    }
    assert "oauth_client_id" not in variables
    assert "edge_caller_reference" not in variables
    assert variables["live_provider_secret_ids"] == {
        "market": "aifa-staging-massive-api-key",
        "model": "aifa-staging-openai-api-key",
        "news": "aifa-staging-tavily-api-key",
    }


@pytest.mark.parametrize(
    "field",
    ["project_id", "project_number", "infrastructure_integration_input_digest"],
)
def test_foundation_variables_reject_bundle_binding_drift(field: str) -> None:
    """A project or digest mismatch fails before any Terraform variable set exists."""

    plan_input = _document(DEFAULT_INPUT)
    plan_input[field] = "wrong-value"

    with pytest.raises(FoundationPlanError):
        build_foundation_variables(
            plan_input,
            _document(INTEGRATION_INPUT),
            _document(DEFAULT_LIVE_PROVIDER_CONFIGURATION),
        )


def test_foundation_plan_policy_accepts_only_reviewed_finance_resources() -> None:
    """The stable summary proves the permitted create-only Finance resource set."""

    summary = review_foundation_plan(
        _plan_document(),
        _document(DEFAULT_POLICY),
        _variables(),
    )

    assert summary["status"] == "passed"
    assertions = summary["assertions"]
    assert isinstance(assertions, dict)
    assert assertions == {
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
    }
    assert "billing_account" not in json.dumps(summary)
    assert "platform-staging" not in json.dumps(summary)


@pytest.mark.parametrize(
    "extra",
    [
        {
            "address": "google_cloud_run_v2_service.web",
            "mode": "managed",
            "type": "google_cloud_run_v2_service",
            "change": {
                "actions": ["create"],
                "after": {"project": "finance-app-staging"},
            },
        },
        {
            "address": "google_service_account.platform",
            "mode": "managed",
            "type": "google_service_account",
            "change": {"actions": ["create"], "after": {"project": "platform-staging"}},
        },
        {
            "address": "google_service_account.deleted",
            "mode": "managed",
            "type": "google_service_account",
            "change": {"actions": ["delete"], "after": {"project": "finance-app-staging"}},
        },
    ],
)
def test_foundation_plan_policy_rejects_attachment_platform_and_destructive_changes(
    extra: Mapping[str, object],
) -> None:
    """Later-slice, cross-owner, or destructive changes fail the Slice 3 policy review."""

    with pytest.raises(FoundationPlanError):
        review_foundation_plan(
            _plan_document(extra=extra),
            _document(DEFAULT_POLICY),
            _variables(),
        )


def test_foundation_plan_policy_rejects_public_database_connectivity() -> None:
    """A plan that enables public Cloud SQL IPv4 cannot qualify the selected topology."""

    plan = _plan_document()
    changes = cast(list[dict[str, object]], plan["resource_changes"])
    sql_change = next(
        change for change in changes if change["type"] == "google_sql_database_instance"
    )
    change_values = cast(dict[str, object], sql_change["change"])
    after = cast(dict[str, object], change_values["after"])
    settings = cast(list[dict[str, object]], after["settings"])
    ip_configurations = cast(
        list[dict[str, object]],
        settings[0]["ip_configuration"],
    )
    ip_configurations[0]["ipv4_enabled"] = True

    with pytest.raises(FoundationPlanError, match="disable public IPv4"):
        review_foundation_plan(plan, _document(DEFAULT_POLICY), _variables())


def test_foundation_plan_policy_rejects_database_connections_without_required_tls() -> None:
    """A plan that relaxes Cloud SQL TLS cannot qualify the selected topology."""

    plan = _plan_document()
    changes = cast(list[dict[str, object]], plan["resource_changes"])
    sql_change = next(
        change for change in changes if change["type"] == "google_sql_database_instance"
    )
    change_values = cast(dict[str, object], sql_change["change"])
    after = cast(dict[str, object], change_values["after"])
    settings = cast(list[dict[str, object]], after["settings"])
    ip_configurations = cast(
        list[dict[str, object]],
        settings[0]["ip_configuration"],
    )
    ip_configurations[0]["ssl_mode"] = "ALLOW_UNENCRYPTED_AND_ENCRYPTED"

    with pytest.raises(FoundationPlanError, match="require TLS"):
        review_foundation_plan(plan, _document(DEFAULT_POLICY), _variables())


@pytest.mark.parametrize("drift", ["deletion_protection", "labels", "replication"])
def test_foundation_plan_policy_rejects_live_provider_metadata_drift(drift: str) -> None:
    """A provider container must retain exact durable metadata without profile-specific IAM."""

    variables = _variables()
    plan = _plan_document()
    changes = cast(list[dict[str, object]], plan["resource_changes"])
    model_secret_id = cast(dict[str, str], variables["live_provider_secret_ids"])["model"]
    model_secret = next(
        change
        for change in changes
        if change["type"] == "google_secret_manager_secret"
        and cast(dict[str, object], cast(dict[str, object], change["change"])["after"])["secret_id"]
        == model_secret_id
    )
    after = cast(dict[str, object], cast(dict[str, object], model_secret["change"])["after"])
    if drift == "deletion_protection":
        after["deletion_protection"] = False
    elif drift == "labels":
        cast(dict[str, str], after["labels"])["provider-role"] = "wrong"
    else:
        after["replication"] = [{"user_managed": [{"replicas": [{"location": "us-east1"}]}]}]

    with pytest.raises(FoundationPlanError, match="live-provider secret metadata"):
        review_foundation_plan(plan, _document(DEFAULT_POLICY), variables)


def test_qualification_runner_uses_refresh_free_plan_and_never_apply() -> None:
    """The executable journey retains only a reviewed summary and never invokes apply."""

    runner = FakeTerraformRunner(_plan_document())

    summary = qualify_foundation_plan(
        input_path=DEFAULT_INPUT,
        policy_path=DEFAULT_POLICY,
        terraform_root=DEFAULT_TERRAFORM_ROOT,
        runner=runner,
    )

    assert summary["status"] == "passed"
    assert [call[0] for call in runner.calls] == ["init", "plan", "show"]
    plan = runner.calls[1]
    assert "-refresh=false" in plan
    assert "-input=false" in plan
    assert not any("apply" in value for call in runner.calls for value in call)


def test_selected_psc_topology_is_finance_owned_and_bundle_bound() -> None:
    """The selected topology uses a manual Finance endpoint without a Finance VPC or peering."""

    foundation = FOUNDATION_MODULE.read_text(encoding="utf-8")
    managed_state = MANAGED_STATE_MODULE.read_text(encoding="utf-8")
    jobs = MANAGED_JOBS_MODULE.read_text(encoding="utf-8")

    assert 'resource "google_sql_database_instance" "postgres"' in managed_state
    assert 'resource "google_compute_address" "database_psc"' in managed_state
    assert 'resource "google_compute_forwarding_rule" "database_psc"' in managed_state
    assert 'resource "google_dns_managed_zone" "database_psc"' in managed_state
    assert "psc_enabled               = true" in managed_state
    assert "ipv4_enabled = false" in managed_state
    assert re.search(r'ssl_mode\s*=\s*"ENCRYPTED_ONLY"', managed_state)
    assert "var.platform_network.network_reference" in managed_state
    assert "var.platform_network.subnetwork_reference" in managed_state
    assert 'visibility  = "private"' in managed_state
    assert 'resource "google_compute_network"' not in managed_state
    assert 'resource "google_compute_subnetwork"' not in managed_state
    assert 'resource "google_service_networking_connection"' not in managed_state
    assert re.search(r'cloud_sql_proxy_ip_type\s*=\s*"psc"', foundation)
    assert re.search(r'vpc_egress\s*=\s*"ALL_TRAFFIC"', foundation)
    assert 'psc     = "--psc"' in jobs
    assert 'resource "google_cloud_run_v2_service"' not in foundation
    assert 'resource "google_cloud_run_v2_service"' not in managed_state


def test_owner_bootstrap_uses_no_durable_foundation_capability() -> None:
    """Initial-owner creation owns temporary access outside the durable foundation."""

    foundation = FOUNDATION_MODULE.read_text(encoding="utf-8")
    jobs = MANAGED_JOBS_MODULE.read_text(encoding="utf-8")

    combined = foundation + jobs
    assert "finance-owner-bootstrap" not in combined
    assert "owner_bootstrap" not in combined
    assert "owner-bootstrap-challenge" not in combined
    assert "deployed-bootstrap-owner" not in combined
    assert "bootstrap_token" not in combined


def test_live_provider_containers_are_durable_foundation_metadata_only() -> None:
    """Keep three protected provider containers while excluding versions and runtime grants."""

    foundation = FOUNDATION_MODULE.read_text(encoding="utf-8")
    outputs = FOUNDATION_OUTPUTS.read_text(encoding="utf-8")

    assert 'resource "google_secret_manager_secret" "live_provider"' in foundation
    assert "for_each = var.live_provider_secret_ids" in foundation
    assert "deletion_protection = true" in foundation
    assert "prevent_destroy = true" in foundation
    assert re.search(r'capability\s*=\s*"live-provider"', foundation)
    assert "provider-role = each.key" in foundation
    assert "location = var.region" in foundation
    assert 'resource "google_secret_manager_secret_version"' not in foundation
    assert (
        "live_provider.secret_id"
        not in foundation.split('resource "google_secret_manager_secret_iam_member"', maxsplit=1)[
            -1
        ]
    )
    assert 'output "live_provider_secret_metadata"' in outputs
    assert "resource_name      = secret.name" in outputs
    assert "replication_region = var.region" in outputs


def test_committed_foundation_evidence_matches_reviewed_resource_policy() -> None:
    """The compatibility record retains the exact reviewed type counts and negative claims."""

    policy = _document(DEFAULT_POLICY)
    evidence = _document(FOUNDATION_EVIDENCE)

    assert evidence["status"] == "compatibility_qualified"
    assert evidence["resource_type_counts"] == policy["required_resource_type_counts"]
    assert evidence["resource_count"] == sum(
        cast(dict[str, int], policy["required_resource_type_counts"]).values()
    )
    assertions = cast(dict[str, bool], evidence["assertions"])
    assert assertions["terraform_apply"] is False
    assert assertions["cloud_run_attachment_services"] is False
    assert assertions["application_registration"] is False
    assert assertions["database_tls_required"] is True


def test_layer_operator_resource_families_match_the_reviewed_foundation_contract() -> None:
    """Keep live exact-plan policy synchronized with the reviewed Slice 4 foundation family."""

    policy = _document(DEFAULT_POLICY)
    expected = cast(dict[str, int], policy["required_resource_type_counts"])
    actual: dict[str, int] = {}
    for layer in ("bootstrap", "delivery", "foundation"):
        for resource_type, count in EXPECTED_RESOURCE_TYPE_COUNTS[layer].items():
            actual[resource_type] = actual.get(resource_type, 0) + count

    assert actual == expected


def test_foundation_qualification_replaces_the_historical_remote_plan_job() -> None:
    """CI separates current M12 qualification from retained M11 regression coverage."""

    makefile = MAKEFILE.read_text(encoding="utf-8")
    workflow = TERRAFORM_WORKFLOW.read_text(encoding="utf-8")
    current_gate = makefile.split("app-platform-infrastructure-check:", maxsplit=1)[1].split(
        "\n\n", maxsplit=1
    )[0]
    historical_gate = makefile.split("historical-infrastructure-check:", maxsplit=1)[1].split(
        "\n\n", maxsplit=1
    )[0]

    assert "app-platform-foundation-check:" in makefile
    assert "infrastructure-check: historical-infrastructure-check " in makefile
    assert "app-platform-infrastructure-check" in makefile
    assert "terraform/app-platform-bootstrap" in current_gate
    assert "terraform/environments/app-platform-staging-delivery" in current_gate
    assert "terraform/environments/app-platform-staging-foundation" in current_gate
    assert "terraform/qualification/app-platform-foundation-plan" in current_gate
    assert "finance_assistant_infrastructure.foundation_plan" in current_gate
    assert "terraform/environments/staging &&" not in current_gate
    assert "terraform/environments/staging-edge" not in current_gate
    assert "terraform/environments/staging-workloads" not in current_gate
    assert "terraform/environments/staging-edge" in historical_gate
    assert "terraform/environments/staging-workloads" in historical_gate
    assert "make app-platform-infrastructure-check" in workflow
    assert "make historical-infrastructure-check" in workflow
    assert "staging-plan:" not in workflow
    assert "google-github-actions/auth" not in workflow


def test_delivery_identity_accepts_only_the_exact_candidate_ref_or_main() -> None:
    """Keep one staging identity usable for Candidate and its later accepted Release revision."""

    identity = (REPO_ROOT / "infrastructure/terraform/modules/delivery_identity/main.tf").read_text(
        encoding="utf-8"
    )
    policy = _document(REPO_ROOT / "contracts/deployment/app-platform-images.v1.json")

    assert "assertion.repository_id == '${var.repository_id}'" in identity
    assert "assertion.repository_owner_id == '${var.repository_owner_id}'" in identity
    assert "(assertion.ref == '${var.ref}' || assertion.ref == 'refs/heads/main')" in identity
    assert policy["repository_identity"] == {
        "repository_id": "1435001816",
        "repository_owner_id": "2118128",
        "github_environment": "staging",
        "immutable_subject_claims": True,
    }
