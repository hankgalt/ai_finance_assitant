"""Finance-owned App Platform handoff contract behavior."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any, cast

import pytest

from ai_finance_assistant.platform_integration import (
    HandoffSelection,
    PlatformIntegrationBundle,
    build_application_handoff_request,
    build_infrastructure_integration_input,
    canonical_document_bytes,
    consume_platform_integration_bundle,
    document_digest,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE_ROOT = REPO_ROOT / "backend/data/qualification/deployment/app-platform"
COMPATIBILITY_CONTRACT = REPO_ROOT / "contracts/deployment/app-platform-compatibility.v1.json"
ADOPTION_CONTRACT = REPO_ROOT / "contracts/deployment/app-platform-adoption.v1.json"
INFRASTRUCTURE_INPUT = (
    FIXTURE_ROOT / "finance-infrastructure-integration-input.staging.synthetic.v1.json"
)
INFRASTRUCTURE_INPUT_SCHEMA = (
    REPO_ROOT / "contracts/deployment/finance-infrastructure-integration-input.v1.schema.json"
)


def _fixture(name: str) -> dict[str, Any]:
    """Load one committed synthetic object without provider access or mutation."""

    return cast(
        dict[str, Any],
        json.loads((FIXTURE_ROOT / name).read_text(encoding="utf-8")),
    )


def _consume_bundle(document: dict[str, Any] | None = None) -> PlatformIntegrationBundle:
    """Validate a supplied or default synthetic bundle against its canonical digest."""

    selected = document or _fixture("platform-integration-bundle.staging.synthetic.v3.json")
    return consume_platform_integration_bundle(
        selected,
        expected_digest=document_digest(selected),
    )


def test_valid_readbacks_build_one_canonical_finance_handoff_request() -> None:
    """Build the exact complete request from two valid synthetic target readbacks."""

    bundle = _consume_bundle()
    selection = HandoffSelection.model_validate(
        _fixture("handoff-selection.staging.synthetic.v1.json")
    )

    request = build_application_handoff_request(bundle, selection)

    assert request.model_dump(mode="json", exclude_none=True) == _fixture(
        "application-handoff-request.staging.expected.v1.json"
    )


def test_handoff_selection_excludes_post_registration_owner_bootstrap_state() -> None:
    """Reject owner-bootstrap state before request construction or platform interaction."""

    invalid = _fixture("handoff-selection.staging.synthetic.v1.json")
    invalid["owner_bootstrap"] = {"bootstrap": "consumed"}

    with pytest.raises(ValueError):
        HandoffSelection.model_validate(invalid)


def test_bundle_and_request_use_platform_canonical_json_digests() -> None:
    """Keep bundle and request serialization compatible with the pinned platform digest rules."""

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


def test_validated_bundle_projects_one_bounded_infrastructure_input() -> None:
    """The application interface emits the exact closed document consumed by infrastructure."""

    bundle_document = _fixture("platform-integration-bundle.staging.synthetic.v3.json")
    bundle_digest = document_digest(bundle_document)
    bundle = consume_platform_integration_bundle(
        bundle_document,
        expected_digest=bundle_digest,
    )

    integration_input = build_infrastructure_integration_input(
        bundle,
        integration_bundle_digest=bundle_digest,
    )

    assert integration_input.model_dump(mode="json") == _fixture(INFRASTRUCTURE_INPUT.name)
    assert document_digest(integration_input) == (
        "sha256:7b48aed9269efdd283e2fb3f52f259f8cee7eed4598693701714fcf30612c3e4"
    )
    schema = cast(
        dict[str, Any],
        json.loads(INFRASTRUCTURE_INPUT_SCHEMA.read_text(encoding="utf-8")),
    )
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(type(integration_input).model_fields)
    assert "oauth_client_id" not in integration_input.model_dump(mode="json")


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
    """Reject bundle contract, application, source, qualification, or policy drift in memory."""

    bundle = _fixture("platform-integration-bundle.staging.synthetic.v3.json")
    bundle[field] = invalid_value

    with pytest.raises(ValueError):
        _consume_bundle(bundle)


def test_bundle_consumer_refuses_a_digest_mismatch() -> None:
    """Reject a changed bundle before returning validated application integration facts."""

    bundle = _fixture("platform-integration-bundle.staging.synthetic.v3.json")

    with pytest.raises(ValueError, match="integration bundle digest mismatch"):
        consume_platform_integration_bundle(
            bundle,
            expected_digest="sha256:" + "9" * 64,
        )


def test_bundle_and_selection_refuse_json_type_coercion() -> None:
    """Reject coerced bundle and selection values before a handoff request can exist."""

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
    """Keep secrets, state, member data, payloads, and placeholders out of integration documents."""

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
    """Reject any target posture that differs from the exact validated bundle facts."""

    bundle = _consume_bundle()
    selection_value = _fixture("handoff-selection.staging.synthetic.v1.json")
    selection_value["targets"][0][field] = invalid_value
    selection = HandoffSelection.model_validate(selection_value)

    with pytest.raises(ValueError, match="target readback does not match integration bundle"):
        build_application_handoff_request(bundle, selection)


def test_request_builder_refuses_an_unapproved_finance_service_name() -> None:
    """Reject a provider reference that names a service outside the accepted attachment mapping."""

    bundle = _consume_bundle()
    selection_value = _fixture("handoff-selection.staging.synthetic.v1.json")
    selection_value["targets"][0]["resource_reference"] = (
        "urn:comfforts:app-platform:gcp:cloud-run:123456789012:us-west1:alternate-backend"
    )
    selection = HandoffSelection.model_validate(selection_value)

    with pytest.raises(ValueError, match="target readback does not match integration bundle"):
        build_application_handoff_request(bundle, selection)


def test_request_builder_refuses_partial_duplicate_or_incorrect_attachment_sets() -> None:
    """Reject partial, duplicate, stale, or incorrectly routed attachment selections."""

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
    """Keep external digests and Finance/App Platform ownership claims exact and non-mutating."""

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
        "infrastructure_integration_input_v1": (
            "sha256:f19b2b9e1c4612863610f0025f05d61162ea053c70eb9382ab01b0c1b4f2ae93"
        ),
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
        "exact-finance-target-readback",
    ]
    assert compatibility["finance_internal_interfaces"] == [
        "finance-infrastructure-integration-input.v1",
        "exact-finance-attachment-readback",
    ]
    assert compatibility["finance_candidate_qualification_inputs"] == [
        "exact-owner-bootstrap-readback"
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
