"""Finance-owned App Platform handoff contract behavior."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any, cast

import pytest

from ai_finance_assistant.platform_integration import (
    FinanceAttachmentReadback,
    HandoffIntent,
    PlatformIntegrationBundle,
    build_application_handoff_request,
    build_infrastructure_integration_input,
    canonical_document_bytes,
    consume_finance_attachment_readback,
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
ATTACHMENT_READBACK = FIXTURE_ROOT / "attachment-readback.staging.expected.v1.json"


def _fixture(name: str) -> dict[str, Any]:
    """Load one committed synthetic object without provider access or mutation."""

    return cast(
        dict[str, Any],
        json.loads((FIXTURE_ROOT / name).read_text(encoding="utf-8")),
    )


def _consume_bundle(
    document: dict[str, Any] | None = None,
    *,
    qualification_kind: str = "release",
) -> PlatformIntegrationBundle:
    """Validate a supplied or default synthetic bundle against its canonical digest."""

    selected = document or _fixture("platform-integration-bundle.staging.synthetic.v3.json")
    return consume_platform_integration_bundle(
        selected,
        expected_digest=document_digest(selected),
        qualification_kind=cast(Any, qualification_kind),
    )


def _intent(document: dict[str, Any] | None = None) -> HandoffIntent:
    """Validate a supplied or default application-owned handoff intent."""

    selected = document or _fixture("handoff-intent.staging.synthetic.v1.json")
    return HandoffIntent.model_validate(selected)


def _readback(document: dict[str, Any] | None = None) -> FinanceAttachmentReadback:
    """Digest-validate a supplied or default infrastructure attachment readback."""

    selected = document or _fixture(ATTACHMENT_READBACK.name)
    return consume_finance_attachment_readback(
        selected,
        expected_digest=document_digest(selected),
    )


def test_valid_readbacks_build_one_canonical_finance_handoff_request() -> None:
    """Build the exact complete request from two valid synthetic target readbacks."""

    bundle = _consume_bundle()
    intent = _intent()
    readback = _readback()

    request = build_application_handoff_request(bundle, intent, readback)

    assert request.model_dump(mode="json", exclude_none=True) == _fixture(
        "application-handoff-request.staging.expected.v1.json"
    )


def test_handoff_intent_excludes_post_registration_owner_bootstrap_state() -> None:
    """Reject owner-bootstrap state before request construction or platform interaction."""

    invalid = _fixture("handoff-intent.staging.synthetic.v1.json")
    invalid["owner_bootstrap"] = {"bootstrap": "consumed"}

    with pytest.raises(ValueError):
        HandoffIntent.model_validate(invalid)


def test_bundle_and_request_use_platform_canonical_json_digests() -> None:
    """Keep bundle and request serialization compatible with the pinned platform digest rules."""

    bundle_document = _fixture("platform-integration-bundle.staging.synthetic.v3.json")
    bundle = _consume_bundle(bundle_document)
    intent = _intent()
    request = build_application_handoff_request(bundle, intent, _readback())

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
        "sha256:47cf93231931def33491de2cc2a5a731039fcf881e998d4239f2a8fd2442fa57"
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


def test_candidate_qualification_accepts_and_preserves_candidate_platform_posture() -> None:
    """Allow joint Candidate qualification without silently promoting Platform authority."""

    bundle = _fixture("platform-integration-bundle.staging.synthetic.v3.json")
    bundle["platform_source_authority"] = "candidate"
    bundle["qualification_status"] = "unqualified"

    consumed = _consume_bundle(bundle, qualification_kind="candidate")
    projection = build_infrastructure_integration_input(
        consumed,
        integration_bundle_digest=document_digest(bundle),
    )

    assert projection.platform_source_authority == "candidate"
    assert projection.qualification_status == "unqualified"


def test_dirty_staging_test_accepts_candidate_platform_posture_without_release_authority() -> None:
    """Use the Candidate-compatible bundle only for an explicitly nonqualifying dirty test."""

    bundle = _fixture("platform-integration-bundle.staging.synthetic.v3.json")
    bundle["platform_source_authority"] = "candidate"
    bundle["qualification_status"] = "unqualified"

    consumed = _consume_bundle(bundle, qualification_kind="dirty")

    assert consumed.platform_source_authority == "candidate"
    assert consumed.qualification_status == "unqualified"


@pytest.mark.parametrize(
    ("field", "invalid_value"),
    [
        ("platform_source_authority", "candidate"),
        ("qualification_status", "unqualified"),
    ],
)
def test_release_qualification_requires_accepted_qualified_platform_source(
    field: str, invalid_value: str
) -> None:
    """Prevent Candidate Platform posture from acquiring Finance Release authority."""

    bundle = _fixture("platform-integration-bundle.staging.synthetic.v3.json")
    bundle[field] = invalid_value

    with pytest.raises(ValueError, match="release qualification requires"):
        _consume_bundle(bundle)


def test_bundle_consumer_refuses_a_digest_mismatch() -> None:
    """Reject a changed bundle before returning validated application integration facts."""

    bundle = _fixture("platform-integration-bundle.staging.synthetic.v3.json")

    with pytest.raises(ValueError, match="integration bundle digest mismatch"):
        consume_platform_integration_bundle(
            bundle,
            expected_digest="sha256:" + "9" * 64,
        )


def test_bundle_consumer_refuses_an_unknown_qualification_kind() -> None:
    """Fail closed when a caller attempts to bypass the Candidate/Release policy choice."""

    bundle = _fixture("platform-integration-bundle.staging.synthetic.v3.json")

    with pytest.raises(ValueError, match="qualification kind is unsupported"):
        consume_platform_integration_bundle(
            bundle,
            expected_digest=document_digest(bundle),
            qualification_kind=cast(Any, "unknown"),
        )


def test_bundle_intent_and_readback_refuse_json_type_coercion() -> None:
    """Reject coerced bundle, intent, and readback values before a request can exist."""

    string_generation = _fixture("platform-integration-bundle.staging.synthetic.v3.json")
    string_generation["generation"] = "1"
    with pytest.raises(ValueError):
        _consume_bundle(string_generation)

    numeric_boolean = _fixture("platform-integration-bundle.staging.synthetic.v3.json")
    numeric_boolean["attachment_contract"]["root_attachment_required"] = 1
    with pytest.raises(ValueError):
        _consume_bundle(numeric_boolean)

    string_revision = _fixture("handoff-intent.staging.synthetic.v1.json")
    string_revision["attachment_revision"] = "1"
    with pytest.raises(ValueError):
        HandoffIntent.model_validate(string_revision)

    numeric_readiness = _fixture(ATTACHMENT_READBACK.name)
    numeric_readiness["targets"][0]["ready"] = 1
    with pytest.raises(ValueError):
        _readback(numeric_readiness)

    with pytest.raises(ValueError, match="attachment readback digest mismatch"):
        consume_finance_attachment_readback(
            _fixture(ATTACHMENT_READBACK.name),
            expected_digest="sha256:" + "9" * 64,
        )


def test_bundle_consumer_and_request_builder_refuse_prohibited_material() -> None:
    """Keep secrets, state, member data, payloads, and placeholders out of integration documents."""

    credential_marker = _fixture("platform-integration-bundle.staging.synthetic.v3.json")
    credential_marker["identity"]["oauth_client_id"] = "ya29.not-a-client-id"
    with pytest.raises(ValueError, match="prohibited material"):
        _consume_bundle(credential_marker)

    bundle = _consume_bundle()
    placeholder = _fixture("handoff-intent.staging.synthetic.v1.json")
    placeholder["catalogue_summary"] = "TODO replace-me"
    intent = HandoffIntent.model_validate(placeholder)
    with pytest.raises(ValueError, match="prohibited material"):
        build_application_handoff_request(bundle, intent, _readback())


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
def test_readback_and_request_builder_refuse_target_posture_mismatches(
    field: str, invalid_value: object
) -> None:
    """Reject invalid literal or bundle-mismatched posture before a request can exist."""

    readback_value = _fixture(ATTACHMENT_READBACK.name)
    readback_value["targets"][0][field] = invalid_value

    with pytest.raises(ValueError):
        build_application_handoff_request(_consume_bundle(), _intent(), _readback(readback_value))


def test_request_builder_refuses_an_unapproved_finance_service_name() -> None:
    """Reject a provider reference that names a service outside the accepted attachment mapping."""

    bundle = _consume_bundle()
    readback_value = _fixture(ATTACHMENT_READBACK.name)
    readback_value["targets"][0]["resource_reference"] = (
        "urn:comfforts:app-platform:gcp:cloud-run:123456789012:us-west1:alternate-backend"
    )
    readback = _readback(readback_value)

    with pytest.raises(ValueError, match="target readback does not match integration bundle"):
        build_application_handoff_request(bundle, _intent(), readback)


def test_request_builder_refuses_partial_duplicate_or_incorrect_attachment_sets() -> None:
    """Reject partial, duplicate, stale, or incorrectly routed readback and intent input."""

    bundle = _consume_bundle()
    valid = _fixture(ATTACHMENT_READBACK.name)
    invalid_readbacks = []

    missing_api = deepcopy(valid)
    missing_api["targets"] = missing_api["targets"][1:]
    invalid_readbacks.append(missing_api)

    duplicate_web = deepcopy(valid)
    duplicate_web["targets"][0]["attachment_id"] = "web"
    invalid_readbacks.append(duplicate_web)

    duplicate_resource = deepcopy(valid)
    duplicate_resource["targets"][0]["resource_reference"] = duplicate_resource["targets"][1][
        "resource_reference"
    ]
    invalid_readbacks.append(duplicate_resource)

    wrong_api_route = deepcopy(valid)
    wrong_api_route["targets"][0]["forwarding_mode"] = "preserve"
    invalid_readbacks.append(wrong_api_route)

    for value in invalid_readbacks:
        with pytest.raises(ValueError):
            readback = _readback(value)
            build_application_handoff_request(bundle, _intent(), readback)

    stale_intent = _fixture("handoff-intent.staging.synthetic.v1.json")
    stale_intent["previous_attachment_revision"] = 1
    with pytest.raises(ValueError):
        HandoffIntent.model_validate(stale_intent)

    mismatched_readback = _fixture(ATTACHMENT_READBACK.name)
    mismatched_readback["application_source_revision"] = "6" * 40
    with pytest.raises(ValueError, match="does not match handoff intent"):
        build_application_handoff_request(bundle, _intent(), _readback(mismatched_readback))


def test_adoption_manifests_pin_external_contracts_and_preserve_ownership() -> None:
    """Pin the qualified live Candidate and preserve exact non-mutating ownership claims."""

    compatibility = cast(
        dict[str, Any], json.loads(COMPATIBILITY_CONTRACT.read_text(encoding="utf-8"))
    )
    adoption = cast(dict[str, Any], json.loads(ADOPTION_CONTRACT.read_text(encoding="utf-8")))

    assert compatibility["status"] == "m12_w6_successor_qualification_pending"
    assert compatibility["qualification_claim"] == ("m12_w5_live_candidate_exact_revision_only")
    assert adoption["status"] == "m12_w6_successor_qualification_pending"
    assert adoption["default_catalogue_visibility"] == "unlisted"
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
        "attachment_readback_v1": (
            "sha256:2b0aa0284c9159e5a5bf9aa4d3ec64f94f71e7a9b950c0ffa11d151987880c30"
        ),
        "infrastructure_integration_input_v1": (
            "sha256:e573ea8512472a8ca3f0b5924f6f622b7e95e52aca348ba8bff887db2f03a721"
        ),
        "migration_readback_v1": (
            "sha256:e0c9738f6a8793f55ad5017cfdc4f75e35d8c5c2e462e84d8eb85ded9ef40ec0"
        ),
        "migration_readback_v2": (
            "sha256:b57a917ad891d7b3a5d2c8f807cc1a2bf85112c01baf9588c078ba248f36a933"
        ),
        "finance_schema_v1": (
            "sha256:df1cbb4be8a149df16cc97d0341cd6e612f647c74b0f38a7a9b92cfa0e1e2438"
        ),
        "deployment_operator_records_v1": (
            "sha256:db1d148e3cf6363c49a50b725b85f728b08ec29c334bf35994271d9a66d887e5"
        ),
        "detachment_evidence_v1": (
            "sha256:6438b1578906ee0f9831328e4e1edb36208b74735673d7027a10db97bbad60a3"
        ),
        "destruction_expectation_v1": (
            "sha256:9e5da91d05647f928985da86515af817d34aacaa741631280f93ee2c0f1b0e30"
        ),
    }
    assert compatibility["finance_policy_inputs"] == {
        "live_provider_configuration_v1": (
            "sha256:c40200cbb753860b55a642d77876d706f4c2a9d4505c326eaf2c1def96f82b69"
        ),
        "provider_activation_policy_v6": (
            "sha256:c16ba4647e42e41c3fbd14ae8995bc049c1b1f2a612257d7d73cf81af2e4bb44"
        ),
    }
    assert compatibility["finance_outputs"] == ["application-handoff-request.v1"]
    assert compatibility["finance_inputs"] == [
        "platform-integration-bundle.v3",
        "finance-attachment-readback.v1",
    ]
    assert compatibility["finance_internal_interfaces"] == [
        "finance-infrastructure-integration-input.v1",
        "finance-migration-readback.v1",
        "finance-migration-readback.v2",
        "finance-schema.v1",
        "finance-attachment-readback.v1",
        "finance-deployment-operator-records.v1",
    ]
    assert compatibility["finance_candidate_qualification_inputs"] == [
        "exact-owner-bootstrap-readback",
        "application-activation.v1",
        "live-provider-capability-activation.v1",
        "finance-migration-readback.v2",
        "finance-attachment-readback.v1",
        "current-provider-version-readback",
    ]
    assert compatibility["qualified_candidate_reference"] == {
        "deployment_id": "20261208T012152Z-8b6a26586457-r42",
        "application_source_revision": "8b6a2658645700f6825c9b744464c1c71c3db680",
        "platform_source_revision": "a2b789ad52db18caf034db569e88cae36c20e824",
        "provider_mode": "live",
        "model_mode": "openai_live",
        "active_registration_generation": 30,
        "active_revision_name": "app-platform-edge-g30-a4eac891e397",
        "qualification_result_digest": (
            "sha256:0ca975352d5ed82871f570eb02e7decbaf20f10496c223d20ecfd5dfeed76f80"
        ),
        "status": "qualified",
        "qualification_inherited": False,
    }
    assert (
        "backend/data/qualification/deployment/app-platform/"
        "attachment-plan-input.staging.live.synthetic.v1.json" in compatibility["fixtures"]
    )
    assert compatibility["platform_outputs_not_generated_by_finance"] == [
        "application-attachment-bundle.v3",
        "registration-intent.v3",
        "registration-generation.v2",
    ]
    assert adoption["application_id"] == "finance-assistant"
    assert adoption["compatibility_manifest"] == (
        "contracts/deployment/app-platform-compatibility.v1.json"
    )
    assert adoption["deployment_profile_progression"] == {
        "credential_free_candidate": "qualified",
        "live_provider_candidate": "qualified",
        "accepted_source_live_release": "pending_m12_w6",
        "desired_provider_mode": "live",
        "qualification_inherited": False,
        "feature_entitlement": "not_implemented_out_of_scope",
    }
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
    assert compatibility["external_mutation_authorized"] is False
    assert adoption["external_mutation_authorized"] is False
