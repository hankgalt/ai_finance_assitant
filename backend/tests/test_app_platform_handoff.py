"""Finance-owned App Platform handoff contract behavior."""

from __future__ import annotations

import json
import os
import subprocess
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import pytest

from ai_finance_assistant.deployment.app_platform import (
    HandoffSelection,
    PlatformIntegrationBundle,
    build_application_handoff_request,
    canonical_document_bytes,
    consume_platform_integration_bundle,
    document_digest,
)
from ai_finance_assistant.deployment.detachment import (
    DestructionExpectation,
    DetachmentRefusal,
    run_guarded_target_destruction,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE_ROOT = REPO_ROOT / "backend/data/qualification/deployment/app-platform"
COMPATIBILITY_CONTRACT = REPO_ROOT / "contracts/deployment/app-platform-compatibility.v1.json"
ADOPTION_CONTRACT = REPO_ROOT / "contracts/deployment/app-platform-adoption.v1.json"
DETACHMENT_GUARD = REPO_ROOT / "infrastructure/terraform/scripts/require-app-platform-detachment.sh"
DETACHMENT_SCHEMA = (
    REPO_ROOT / "contracts/deployment/app-platform-detachment-evidence.v1.schema.json"
)
DESTRUCTION_EXPECTATION_SCHEMA = (
    REPO_ROOT / "contracts/deployment/app-platform-destruction-expectation.v1.schema.json"
)


def _fixture(name: str) -> dict[str, Any]:
    return cast(
        dict[str, Any],
        json.loads((FIXTURE_ROOT / name).read_text(encoding="utf-8")),
    )


def _consume_bundle(document: dict[str, Any] | None = None) -> PlatformIntegrationBundle:
    selected = document or _fixture("platform-integration-bundle.staging.synthetic.v3.json")
    return consume_platform_integration_bundle(
        selected,
        expected_digest=document_digest(selected),
    )


def _destruction_expectation() -> DestructionExpectation:
    return DestructionExpectation(
        environment="staging",
        application_id="finance-assistant",
        platform_source_revision="1111111111111111111111111111111111111111",
        generation=2,
        generation_digest=(
            "sha256:6666666666666666666666666666666666666666666666666666666666666666"
        ),
        integration_bundle_digest=(
            "sha256:e9c0eb6534f62aaef2ad043e88f861d0d8de6c0d4745680ccdd492e9c1c50e03"
        ),
        attachments={
            "web": (
                "urn:comfforts:app-platform:gcp:cloud-run:123456789012:us-west1:finance-frontend"
            ),
            "api": (
                "urn:comfforts:app-platform:gcp:cloud-run:123456789012:us-west1:finance-backend"
            ),
        },
    )


def test_valid_readbacks_build_one_canonical_finance_handoff_request() -> None:
    bundle = _consume_bundle()
    selection = HandoffSelection.model_validate(
        _fixture("handoff-selection.staging.synthetic.v1.json")
    )

    request = build_application_handoff_request(bundle, selection)

    assert request.model_dump(mode="json", exclude_none=True) == _fixture(
        "application-handoff-request.staging.expected.v1.json"
    )


def test_handoff_selection_requires_consumed_owner_bootstrap_readback() -> None:
    missing = _fixture("handoff-selection.staging.synthetic.v1.json")
    missing.pop("owner_bootstrap", None)
    wrong_role = _fixture("handoff-selection.staging.synthetic.v1.json")
    wrong_role["owner_bootstrap"]["role"] = "viewer"
    unconsumed = _fixture("handoff-selection.staging.synthetic.v1.json")
    unconsumed["owner_bootstrap"]["bootstrap"] = "available"

    for invalid in (missing, wrong_role, unconsumed):
        with pytest.raises(ValueError):
            HandoffSelection.model_validate(invalid)


def test_bundle_and_request_use_platform_canonical_json_digests() -> None:
    bundle_document = _fixture("platform-integration-bundle.staging.synthetic.v3.json")
    bundle = _consume_bundle(bundle_document)
    selection = HandoffSelection.model_validate(
        _fixture("handoff-selection.staging.synthetic.v1.json")
    )
    request = build_application_handoff_request(bundle, selection)

    assert (
        canonical_document_bytes(bundle)
        .decode("utf-8")
        .startswith('{"access_mode":"restricted","application_id":"finance-assistant"')
    )
    assert document_digest(bundle) == (
        "sha256:e9c0eb6534f62aaef2ad043e88f861d0d8de6c0d4745680ccdd492e9c1c50e03"
    )
    assert document_digest(request) == (
        "sha256:599e1859ffdd5917e100c18cfbc6a9a8ea2044fd26194a9ca33b800beea9a8de"
    )


@pytest.mark.parametrize(
    ("field", "invalid_value"),
    [
        ("contract_version", 2),
        ("application_id", "another-application"),
        ("access_mode", "authenticated"),
        ("platform_source_authority", "candidate"),
        ("qualification_status", "unqualified"),
    ],
)
def test_bundle_consumer_refuses_wrong_version_application_or_authority(
    field: str, invalid_value: object
) -> None:
    bundle = _fixture("platform-integration-bundle.staging.synthetic.v3.json")
    bundle[field] = invalid_value

    with pytest.raises(ValueError):
        _consume_bundle(bundle)


def test_bundle_consumer_refuses_a_digest_mismatch() -> None:
    bundle = _fixture("platform-integration-bundle.staging.synthetic.v3.json")

    with pytest.raises(ValueError, match="integration bundle digest mismatch"):
        consume_platform_integration_bundle(
            bundle,
            expected_digest="sha256:" + "9" * 64,
        )


def test_bundle_and_selection_refuse_json_type_coercion() -> None:
    string_generation = _fixture("platform-integration-bundle.staging.synthetic.v3.json")
    string_generation["generation"] = "1"
    with pytest.raises(ValueError):
        _consume_bundle(string_generation)

    numeric_boolean = _fixture("platform-integration-bundle.staging.synthetic.v3.json")
    numeric_boolean["attachment_contract"]["root_attachment_required"] = 1
    with pytest.raises(ValueError):
        _consume_bundle(numeric_boolean)

    string_revision = _fixture("handoff-selection.staging.synthetic.v1.json")
    string_revision["attachment_revision"] = "1"
    with pytest.raises(ValueError):
        HandoffSelection.model_validate(string_revision)

    numeric_readiness = _fixture("handoff-selection.staging.synthetic.v1.json")
    numeric_readiness["targets"][0]["ready"] = 1
    with pytest.raises(ValueError):
        HandoffSelection.model_validate(numeric_readiness)


def test_bundle_consumer_and_request_builder_refuse_prohibited_material() -> None:
    credential_marker = _fixture("platform-integration-bundle.staging.synthetic.v3.json")
    credential_marker["identity"]["oauth_client_id"] = "ya29.not-a-client-id"
    with pytest.raises(ValueError, match="prohibited material"):
        _consume_bundle(credential_marker)

    bundle = _consume_bundle()
    placeholder = _fixture("handoff-selection.staging.synthetic.v1.json")
    placeholder["catalogue_summary"] = "TODO replace-me"
    selection = HandoffSelection.model_validate(placeholder)
    with pytest.raises(ValueError, match="prohibited material"):
        build_application_handoff_request(bundle, selection)


@pytest.mark.parametrize(
    ("field", "invalid_value"),
    [
        ("public_invoker", True),
        ("ready", False),
        ("application_project_id", "wrong-project"),
        ("network_reference", "projects/wrong-project/global/networks/wrong-network"),
        ("environment_label", "production"),
        ("audience", "urn:comfforts:app-platform:audience:another-application"),
    ],
)
def test_request_builder_refuses_target_posture_mismatches(
    field: str, invalid_value: object
) -> None:
    bundle = _consume_bundle()
    selection_value = _fixture("handoff-selection.staging.synthetic.v1.json")
    selection_value["targets"][0][field] = invalid_value
    selection = HandoffSelection.model_validate(selection_value)

    with pytest.raises(ValueError, match="target readback does not match integration bundle"):
        build_application_handoff_request(bundle, selection)


def test_request_builder_refuses_an_unapproved_finance_service_name() -> None:
    bundle = _consume_bundle()
    selection_value = _fixture("handoff-selection.staging.synthetic.v1.json")
    selection_value["targets"][0]["resource_reference"] = (
        "urn:comfforts:app-platform:gcp:cloud-run:123456789012:us-west1:alternate-backend"
    )
    selection = HandoffSelection.model_validate(selection_value)

    with pytest.raises(ValueError, match="target readback does not match integration bundle"):
        build_application_handoff_request(bundle, selection)


def test_request_builder_refuses_partial_duplicate_or_incorrect_attachment_sets() -> None:
    bundle = _consume_bundle()
    valid = _fixture("handoff-selection.staging.synthetic.v1.json")
    invalid_selections = []

    missing_api = deepcopy(valid)
    missing_api["targets"] = missing_api["targets"][1:]
    invalid_selections.append(missing_api)

    duplicate_web = deepcopy(valid)
    duplicate_web["targets"][0]["attachment_id"] = "web"
    invalid_selections.append(duplicate_web)

    duplicate_resource = deepcopy(valid)
    duplicate_resource["targets"][0]["resource_reference"] = duplicate_resource["targets"][1][
        "resource_reference"
    ]
    invalid_selections.append(duplicate_resource)

    wrong_api_route = deepcopy(valid)
    wrong_api_route["targets"][0]["forwarding_mode"] = "strip_attachment_mount"
    invalid_selections.append(wrong_api_route)

    stale_revision = deepcopy(valid)
    stale_revision["previous_attachment_revision"] = 1
    invalid_selections.append(stale_revision)

    for value in invalid_selections:
        with pytest.raises(ValueError):
            selection = HandoffSelection.model_validate(value)
            build_application_handoff_request(bundle, selection)


def test_adoption_manifests_pin_external_contracts_and_preserve_ownership() -> None:
    compatibility = cast(
        dict[str, Any], json.loads(COMPATIBILITY_CONTRACT.read_text(encoding="utf-8"))
    )
    adoption = cast(dict[str, Any], json.loads(ADOPTION_CONTRACT.read_text(encoding="utf-8")))

    assert compatibility["platform"]["review_revision"] == (
        "b408bdfbc496de9d992c75b1e3f983748b7d573f"
    )
    assert compatibility["platform"]["qualified_contract_revision"] == (
        "366c7bfe4a126869a867498acc282da834958ec1"
    )
    assert compatibility["schemas"] == {
        "application_attachment_bundle_v3": (
            "sha256:16557c7d67e1174f28a8f11bd0da2e76e938d932cb6ced899cd5f17cf4bc2266"
        ),
        "application_handoff_request_v1": (
            "sha256:5689c0eee50861f11cb61edd3d3b7d81822507f2dbdb3531c2e06af8731c9c2b"
        ),
        "platform_integration_bundle_v3": (
            "sha256:2d7b225688baa2b9be5e5c71bd1cc3340bf6ec7a9e6ec3d2853d1f6d96bbc844"
        ),
        "registration_generation_v2": (
            "sha256:45edc3e97b409e6bf98deefb965a34d41dc2e9bfc98390fc6c23f14b0dbccea0"
        ),
        "registration_intent_v3": (
            "sha256:103eb0dd40a371a01a187eef453828d2276d6386c9ebad93b3e3bcaca90ec774"
        ),
        "verified_identity_context_v2": (
            "sha256:76627ccf5c30b4aacfa2fce38b9a369bc46ea418a1ee457b2e53e7a8fad04f53"
        ),
    }
    assert compatibility["finance_schemas"] == {
        "detachment_evidence_v1": (
            "sha256:6438b1578906ee0f9831328e4e1edb36208b74735673d7027a10db97bbad60a3"
        ),
        "destruction_expectation_v1": (
            "sha256:9e5da91d05647f928985da86515af817d34aacaa741631280f93ee2c0f1b0e30"
        ),
    }
    assert compatibility["finance_outputs"] == ["application-handoff-request.v1"]
    assert compatibility["finance_inputs"] == [
        "platform-integration-bundle.v3",
        "exact-owner-bootstrap-readback",
        "exact-finance-target-readback",
    ]
    assert compatibility["platform_outputs_not_generated_by_finance"] == [
        "application-attachment-bundle.v3",
        "registration-intent.v3",
        "registration-generation.v2",
    ]
    assert adoption["application_id"] == "finance-assistant"
    assert adoption["attachments"] == [
        {
            "attachment_id": "web",
            "cloud_run_service": "finance-frontend",
            "forwarding_mode": "preserve",
            "mount_path": "/",
        },
        {
            "attachment_id": "api",
            "cloud_run_service": "finance-backend",
            "forwarding_mode": "strip_application_prefix",
            "mount_path": "/api",
        },
    ]
    assert adoption["ownership"]["finance"]["platform_state"] == "prohibited"
    assert adoption["ownership"]["app_platform"]["application_state"] == "prohibited"
    assert adoption["destruction_boundary"]["maximum_evidence_validity_seconds"] == 600
    assert adoption["external_mutation_authorized"] is False


def test_current_complete_detachment_evidence_allows_the_guarded_mutation() -> None:
    evidence = _fixture("detachment-evidence.staging.synthetic.v1.json")
    calls: list[str] = []

    def mutation() -> str:
        calls.append("terraform-init")
        return "allowed"

    result = run_guarded_target_destruction(
        evidence,
        _destruction_expectation(),
        now=datetime(2026, 11, 30, 0, 5, tzinfo=UTC),
        mutation=mutation,
    )

    assert result == "allowed"
    assert calls == ["terraform-init"]


def test_missing_active_stale_partial_or_mismatched_evidence_refuses_before_mutation() -> None:
    valid = _fixture("detachment-evidence.staging.synthetic.v1.json")
    invalid_documents: list[dict[str, Any]] = [{}]

    active = deepcopy(valid)
    active["registration_lifecycle"] = "active"
    active["routing_active"] = True
    invalid_documents.append(active)

    partial = deepcopy(valid)
    partial["attachments"] = partial["attachments"][:1]
    invalid_documents.append(partial)

    wrong_generation = deepcopy(valid)
    wrong_generation["generation"] = 1
    invalid_documents.append(wrong_generation)

    wrong_bundle = deepcopy(valid)
    wrong_bundle["integration_bundle_digest"] = "sha256:" + "9" * 64
    invalid_documents.append(wrong_bundle)

    wrong_target = deepcopy(valid)
    wrong_target["attachments"][0]["resource_reference"] = (
        "urn:comfforts:app-platform:gcp:cloud-run:123456789012:us-west1:wrong-backend"
    )
    invalid_documents.append(wrong_target)

    expired = deepcopy(valid)
    expired["expires_at"] = "2026-11-30T00:04:00Z"
    invalid_documents.append(expired)

    overlong = deepcopy(valid)
    overlong["expires_at"] = "2026-11-30T00:10:01Z"
    invalid_documents.append(overlong)

    def unexpected_mutation() -> None:
        raise AssertionError("mutation ran before detachment validation")

    for document in invalid_documents:
        with pytest.raises(DetachmentRefusal):
            run_guarded_target_destruction(
                document,
                _destruction_expectation(),
                now=datetime(2026, 11, 30, 0, 5, tzinfo=UTC),
                mutation=unexpected_mutation,
            )


def test_detachment_guard_refuses_json_type_coercion_before_mutation() -> None:
    evidence = _fixture("detachment-evidence.staging.synthetic.v1.json")
    evidence["generation"] = "2"

    def unexpected_mutation() -> None:
        raise AssertionError("mutation ran after a coerced evidence value")

    with pytest.raises(DetachmentRefusal):
        run_guarded_target_destruction(
            evidence,
            _destruction_expectation(),
            now=datetime(2026, 11, 30, 0, 5, tzinfo=UTC),
            mutation=unexpected_mutation,
        )

    expectation = _destruction_expectation().model_dump(mode="json")
    expectation["generation"] = "2"
    with pytest.raises(ValueError):
        DestructionExpectation.model_validate(expectation)


def test_shell_guard_refuses_before_a_substituted_terraform_command(
    tmp_path: Path,
) -> None:
    evidence = _fixture("detachment-evidence.staging.synthetic.v1.json")
    evidence["registration_lifecycle"] = "active"
    evidence["routing_active"] = True
    evidence_path = tmp_path / "detachment.json"
    evidence_path.write_text(json.dumps(evidence), encoding="utf-8")
    expectation_path = tmp_path / "expectation.json"
    expectation_path.write_text(_destruction_expectation().model_dump_json(), encoding="utf-8")

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    sentinel = tmp_path / "terraform-called"
    terraform = fake_bin / "terraform"
    terraform.write_text('#!/usr/bin/env bash\ntouch "$MUTATION_SENTINEL"\n', encoding="utf-8")
    terraform.chmod(0o755)
    environment = os.environ.copy()
    environment["PATH"] = f"{fake_bin}:{environment['PATH']}"
    environment["MUTATION_SENTINEL"] = str(sentinel)

    completed = subprocess.run(
        [
            "bash",
            "-c",
            '"$1" "$2" "$3" && terraform init',
            "guard-test",
            str(DETACHMENT_GUARD),
            str(evidence_path),
            str(expectation_path),
        ],
        cwd=REPO_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode != 0
    assert "detachment evidence refused before mutation" in completed.stderr
    assert not sentinel.exists()


def test_detachment_evidence_has_a_closed_finance_owned_machine_contract() -> None:
    schema = cast(dict[str, Any], json.loads(DETACHMENT_SCHEMA.read_text(encoding="utf-8")))

    assert schema["$id"] == (
        "urn:comfforts:finance-assistant:deployment:app-platform-detachment-evidence:v1"
    )
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == {
        "application_id",
        "attachments",
        "contract_version",
        "document_kind",
        "environment",
        "expires_at",
        "generation",
        "generation_digest",
        "integration_bundle_digest",
        "observed_at",
        "platform_source_revision",
        "readback_complete",
        "registration_lifecycle",
        "routing_active",
    }
    assert schema["properties"]["registration_lifecycle"] == {"const": "suspended"}
    assert schema["properties"]["routing_active"] == {"const": False}
    assert schema["properties"]["readback_complete"] == {"const": True}
    assert [
        item["properties"]["attachment_id"]["const"]
        for item in schema["properties"]["attachments"]["prefixItems"]
    ] == ["api", "web"]
    assert schema["properties"]["attachments"]["items"] is False

    expectation_schema = cast(
        dict[str, Any],
        json.loads(DESTRUCTION_EXPECTATION_SCHEMA.read_text(encoding="utf-8")),
    )
    assert expectation_schema["$id"] == (
        "urn:comfforts:finance-assistant:deployment:app-platform-destruction-expectation:v1"
    )
    assert expectation_schema["additionalProperties"] is False
    assert expectation_schema["properties"]["attachments"]["required"] == ["web", "api"]
    assert expectation_schema["properties"]["attachments"]["additionalProperties"] is False
