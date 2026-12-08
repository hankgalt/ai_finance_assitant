"""Record-derived Terraform layer input tests."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

import finance_assistant_infrastructure.layer_inputs as layer_inputs_module
from finance_assistant_infrastructure.deployment_profile import LiveProviderConfiguration
from finance_assistant_infrastructure.layer_inputs import (
    build_layer_variables,
    ensure_layer_variables,
    write_layer_variables,
)
from finance_assistant_infrastructure.operator_records import (
    DeploymentIntent,
    ImagePublicationRecord,
    OperatorRecordError,
    OperatorRecordStore,
    RepositoryState,
    build_deployment_intent,
    build_runtime_profile,
)
from finance_assistant_infrastructure.platform_inputs import persist_platform_projection

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE_ROOT = REPO_ROOT / "backend/data/qualification/deployment/app-platform"
REVISION = "5" * 40


def _fixture(name: str) -> dict[str, Any]:
    return cast(dict[str, Any], json.loads((FIXTURE_ROOT / name).read_text(encoding="utf-8")))


def _private_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value) + "\n", encoding="utf-8")
    path.chmod(0o600)


def _transaction(tmp_path: Path) -> tuple[OperatorRecordStore, Path, DeploymentIntent]:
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
    integration = _fixture("finance-infrastructure-integration-input.staging.synthetic.v1.json")
    persist_platform_projection(
        store=store,
        deployment_directory=directory,
        bundle_bytes=b'{"application_validated":true}',
        integration_document=integration,
        integration_bundle_digest=cast(str, integration["integration_bundle_digest"]),
        imported_at=datetime(2026, 12, 1, 21, 1, tzinfo=UTC),
    )
    return store, directory, intent


def _project_environment() -> dict[str, str]:
    return {
        "FA_GCP_PROJECT_ID": "finance-app-staging",
        "FA_GCP_PROJECT_NUMBER": "123456789012",
        "FA_GCP_BILLING_ACCOUNT_ID": "ABCDEF-123456-ABCDEF",
        "FA_GCP_MONTHLY_BUDGET_USD": "100",
    }


def test_bootstrap_and_delivery_inputs_are_derived_from_platform_and_source_records(
    tmp_path: Path,
) -> None:
    """Bind the state and delivery layers to the bundle region and exact Candidate branch."""

    store, directory, _ = _transaction(tmp_path)

    bootstrap = build_layer_variables(
        store=store,
        deployment_directory=directory,
        layer="bootstrap",
        project_environment=_project_environment(),
    )
    _private_json(
        directory / "terraform/bootstrap/output.json",
        {
            "staging_state_bucket": {
                "sensitive": False,
                "value": "finance-app-staging-aifa-tf-staging",
            }
        },
    )
    delivery = build_layer_variables(
        store=store,
        deployment_directory=directory,
        layer="delivery",
        project_environment=_project_environment(),
    )

    assert bootstrap == {"project_id": "finance-app-staging", "region": "us-west1"}
    assert delivery["state_bucket_name"] == "finance-app-staging-aifa-tf-staging"
    assert delivery["repository_id"] == "1435001816"
    assert delivery["repository_owner_id"] == "2118128"
    assert delivery["ref"] == "refs/heads/feat/platform-application-attachments"


def test_foundation_inputs_bind_delivery_images_budget_and_platform_network(tmp_path: Path) -> None:
    """Derive all foundation variables without ambient images, identities, or document paths."""

    store, directory, intent = _transaction(tmp_path)
    _private_json(
        directory / "terraform/bootstrap/output.json",
        {
            "staging_state_bucket": {
                "sensitive": False,
                "value": "finance-app-staging-aifa-tf-staging",
            }
        },
    )
    _private_json(
        directory / "terraform/delivery/output.json",
        {
            "delivery": {
                "sensitive": False,
                "value": {
                    "artifact_registry_repository": (
                        "projects/finance-app-staging/locations/us-west1/"
                        "repositories/finance-containers"
                    ),
                    "delivery_identity": {
                        "service_account_email": (
                            "finance-staging-plan@finance-app-staging.iam.gserviceaccount.com"
                        ),
                        "workload_identity_provider": "provider-ref",
                    },
                    "required_services": [],
                },
            }
        },
    )
    registry = "us-west1-docker.pkg.dev/finance-app-staging/finance-containers"
    images = ImagePublicationRecord(
        deployment_id=intent.deployment_id,
        application_source_revision=intent.application_source_revision,
        project_id="finance-app-staging",
        region="us-west1",
        backend_source_image=f"ghcr.io/hankgalt/ai-finance-assitant-backend@sha256:{'a' * 64}",
        frontend_source_image=f"ghcr.io/hankgalt/ai-finance-assitant-frontend@sha256:{'b' * 64}",
        cloud_sql_proxy_source_image=(
            f"gcr.io/cloud-sql-connectors/cloud-sql-proxy@sha256:{'c' * 64}"
        ),
        backend_image=f"{registry}/finance-assistant-backend@sha256:{'a' * 64}",
        frontend_image=f"{registry}/finance-assistant-frontend@sha256:{'b' * 64}",
        cloud_sql_proxy_image=f"{registry}/cloud-sql-proxy@sha256:{'c' * 64}",
        published_at=datetime(2026, 12, 1, 21, 2, tzinfo=UTC),
    )
    store.write_image_publication(directory, images)

    variables = build_layer_variables(
        store=store,
        deployment_directory=directory,
        layer="foundation",
        project_environment=_project_environment(),
    )

    assert variables["monthly_budget_usd"] == 100
    assert variables["delivery_service_account_email"] == (
        "finance-staging-plan@finance-app-staging.iam.gserviceaccount.com"
    )
    assert variables["backend_image"] == images.backend_image
    assert variables["cloud_sql_proxy_image"] == images.cloud_sql_proxy_image
    assert cast(dict[str, object], variables["platform_network"])["egress_mode"] == "all-traffic"
    assert variables["live_provider_secret_ids"] == {
        "market": "aifa-staging-massive-api-key",
        "model": "aifa-staging-openai-api-key",
        "news": "aifa-staging-tavily-api-key",
    }

    created = ensure_layer_variables(
        store=store,
        deployment_directory=directory,
        layer="foundation",
        project_environment=_project_environment(),
    )
    assert created.path.stat().st_mode & 0o777 == 0o600
    assert created.status == "created"
    reused = ensure_layer_variables(
        store=store,
        deployment_directory=directory,
        layer="foundation",
        project_environment=_project_environment(),
    )
    assert reused.path == created.path
    assert reused.status == "unchanged"
    assert (
        write_layer_variables(
            store=store,
            deployment_directory=directory,
            layer="foundation",
            project_environment=_project_environment(),
        )
        == created.path
    )

    created.path.write_text('{"project_id":"other-project"}\n', encoding="utf-8")
    with pytest.raises(OperatorRecordError, match="disagree"):
        ensure_layer_variables(
            store=store,
            deployment_directory=directory,
            layer="foundation",
            project_environment=_project_environment(),
        )


def test_foundation_refuses_missing_or_out_of_range_budget(tmp_path: Path) -> None:
    """Fail before a variable file exists when the owner has not selected a bounded budget."""

    store, directory, _ = _transaction(tmp_path)
    _private_json(
        directory / "terraform/bootstrap/output.json",
        {
            "staging_state_bucket": {
                "sensitive": False,
                "value": "finance-app-staging-aifa-tf-staging",
            }
        },
    )
    environment = _project_environment()
    environment["FA_GCP_MONTHLY_BUDGET_USD"] = "0"

    with pytest.raises(OperatorRecordError):
        build_layer_variables(
            store=store,
            deployment_directory=directory,
            layer="foundation",
            project_environment=environment,
        )


def test_live_foundation_secret_ids_must_match_the_bound_preflight_contract() -> None:
    """Refuse live foundation input when stable provider metadata drifts after intent creation."""

    contents = layer_inputs_module.LIVE_PROVIDER_CONFIGURATION_PATH.read_bytes()
    configuration = LiveProviderConfiguration.model_validate_json(contents)
    digest = f"sha256:{hashlib.sha256(contents).hexdigest()}"
    requirements = SimpleNamespace(
        market=SimpleNamespace(
            secret=SimpleNamespace(secret_id=configuration.secrets.market_secret_id)
        ),
        model=SimpleNamespace(
            secret=SimpleNamespace(secret_id=configuration.secrets.model_secret_id)
        ),
        news=SimpleNamespace(
            secret=SimpleNamespace(secret_id=configuration.secrets.news_secret_id)
        ),
    )
    intent = SimpleNamespace(
        provider_mode="live",
        live_provider_configuration_digest=digest,
    )
    preflight = SimpleNamespace(
        live_requirements=requirements,
        live_provider_configuration_digest=digest,
    )
    store = SimpleNamespace(
        load_intent=lambda _directory: intent,
        load_preflight_result=lambda _directory: preflight,
    )

    assert layer_inputs_module._live_provider_secret_ids(
        store=cast(Any, store),
        deployment_directory=Path("unused"),
    ) == {
        "market": configuration.secrets.market_secret_id,
        "model": configuration.secrets.model_secret_id,
        "news": configuration.secrets.news_secret_id,
    }

    drifted = SimpleNamespace(
        live_requirements=SimpleNamespace(
            market=SimpleNamespace(secret=SimpleNamespace(secret_id="wrong-market-secret")),
            model=requirements.model,
            news=requirements.news,
        ),
        live_provider_configuration_digest=digest,
    )
    drifted_store = SimpleNamespace(
        load_intent=lambda _directory: intent,
        load_preflight_result=lambda _directory: drifted,
    )
    with pytest.raises(OperatorRecordError, match="disagrees"):
        layer_inputs_module._live_provider_secret_ids(
            store=cast(Any, drifted_store),
            deployment_directory=Path("unused"),
        )
