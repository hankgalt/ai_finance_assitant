"""Application-owned Platform document operator tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

import pytest

from ai_finance_assistant.platform_integration.handoff import document_digest
from ai_finance_assistant.platform_integration.operator_cli import (
    compile_handoff,
    handoff_intent_from_deployment,
    main,
    project_bundle,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE_ROOT = REPO_ROOT / "backend/data/qualification/deployment/app-platform"


def _fixture(name: str) -> dict[str, Any]:
    return cast(dict[str, Any], json.loads((FIXTURE_ROOT / name).read_text(encoding="utf-8")))


def test_bundle_projection_matches_the_canonical_infrastructure_fixture() -> None:
    """Keep source-bundle validation in the application package, outside infrastructure code."""

    bundle = _fixture("platform-integration-bundle.staging.synthetic.v3.json")
    expected = _fixture("finance-infrastructure-integration-input.staging.synthetic.v1.json")

    output = project_bundle(bundle, document_digest(bundle))

    assert json.loads(output) == expected
    assert (
        output
        == json.dumps(
            expected,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode()
    )


def test_handoff_compiler_matches_the_complete_canonical_request_fixture() -> None:
    """Compile both attachments together without a provider or Platform State call."""

    bundle = _fixture("platform-integration-bundle.staging.synthetic.v3.json")
    intent = _fixture("handoff-intent.staging.synthetic.v1.json")
    readback = _fixture("attachment-readback.staging.expected.v1.json")
    expected = _fixture("application-handoff-request.staging.expected.v1.json")

    output = compile_handoff(
        bundle_document=bundle,
        bundle_digest=document_digest(bundle),
        intent_document=intent,
        readback_document=readback,
        readback_digest=document_digest(readback),
    )

    assert json.loads(output) == expected


def test_cli_failure_does_not_reflect_private_path_or_document(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Return bounded corrective output for an invalid local bundle."""

    path = tmp_path / "private-platform-bundle.json"
    path.write_text("not-json", encoding="utf-8")

    assert main(["project-bundle", "--bundle", str(path), "--bundle-digest", "invalid"]) == 2
    output = capsys.readouterr().err
    assert str(path) not in output
    assert "not-json" not in output


def test_deployment_intent_projects_default_catalogue_choices() -> None:
    """Derive handoff choices without asking the operator to restate transaction values."""

    intent = handoff_intent_from_deployment(
        {
            "contract_version": 1,
            "document_kind": "finance-deployment-intent",
            "application_id": "finance-assistant",
            "target_environment": "staging",
            "qualification_kind": "candidate",
            "application_source_revision": "5" * 40,
            "attachment_revision": 2,
            "previous_attachment_revision": 1,
        }
    )

    assert intent.catalogue_visibility == "unlisted"
    assert intent.catalogue_title == "Finance Assistant"
    assert intent.attachment_revision == 2


def test_cli_creates_private_immutable_projection_output(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Keep bundle projections owner-private and refuse an accidental overwrite."""

    bundle = _fixture("platform-integration-bundle.staging.synthetic.v3.json")
    bundle_path = tmp_path / "bundle.json"
    bundle_path.write_text(json.dumps(bundle), encoding="utf-8")
    output_path = tmp_path / "projection.json"
    arguments = [
        "project-bundle",
        "--bundle",
        str(bundle_path),
        "--bundle-digest",
        document_digest(bundle),
        "--output",
        str(output_path),
    ]

    assert main(arguments) == 0
    assert output_path.stat().st_mode & 0o777 == 0o600
    assert main(arguments) == 2
    assert str(output_path) not in capsys.readouterr().err


def test_cli_derives_candidate_bundle_policy_from_deployment_intent(tmp_path: Path) -> None:
    """Use immutable transaction authority instead of a second operator-supplied assertion."""

    bundle = _fixture("platform-integration-bundle.staging.synthetic.v3.json")
    bundle["platform_source_authority"] = "candidate"
    bundle["qualification_status"] = "unqualified"
    bundle_path = tmp_path / "bundle.json"
    intent_path = tmp_path / "intent.json"
    output_path = tmp_path / "projection.json"
    bundle_path.write_text(json.dumps(bundle), encoding="utf-8")
    intent_path.write_text(
        json.dumps(
            {
                "contract_version": 1,
                "document_kind": "finance-deployment-intent",
                "application_id": "finance-assistant",
                "target_environment": "staging",
                "qualification_kind": "candidate",
            }
        ),
        encoding="utf-8",
    )

    assert (
        main(
            [
                "project-bundle",
                "--bundle",
                str(bundle_path),
                "--bundle-digest",
                document_digest(bundle),
                "--deployment-intent",
                str(intent_path),
                "--output",
                str(output_path),
            ]
        )
        == 0
    )
    projected = json.loads(output_path.read_text(encoding="utf-8"))
    assert projected["platform_source_authority"] == "candidate"
    assert projected["qualification_status"] == "unqualified"


@pytest.mark.parametrize("visibility", [None, "listed"])
def test_cli_compiles_private_handoff_from_deployment_intent(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    visibility: str | None,
) -> None:
    """Emit one private complete-set handoff with the default or requested visibility."""

    bundle = _fixture("platform-integration-bundle.staging.synthetic.v3.json")
    readback = _fixture("attachment-readback.staging.expected.v1.json")
    paths = {
        "bundle": tmp_path / "bundle.json",
        "readback": tmp_path / "readback.json",
        "intent": tmp_path / "intent.json",
        "output": tmp_path / "handoff.json",
    }
    paths["bundle"].write_text(json.dumps(bundle), encoding="utf-8")
    paths["readback"].write_text(json.dumps(readback), encoding="utf-8")
    paths["intent"].write_text(
        json.dumps(
            {
                "contract_version": 1,
                "document_kind": "finance-deployment-intent",
                "application_id": "finance-assistant",
                "target_environment": "staging",
                "qualification_kind": "candidate",
                "application_source_revision": readback["application_source_revision"],
                "attachment_revision": readback["attachment_revision"],
                "previous_attachment_revision": None,
            }
        ),
        encoding="utf-8",
    )

    selection = ["--catalogue-visibility", visibility] if visibility is not None else []
    assert (
        main(
            [
                "compile-handoff",
                "--bundle",
                str(paths["bundle"]),
                "--bundle-digest",
                document_digest(bundle),
                "--deployment-intent",
                str(paths["intent"]),
                "--readback",
                str(paths["readback"]),
                "--readback-digest",
                document_digest(readback),
                "--output",
                str(paths["output"]),
                *selection,
            ]
        )
        == 0
    )
    request = json.loads(paths["output"].read_text(encoding="utf-8"))
    assert request["application_id"] == "finance-assistant"
    assert request["catalogue_visibility"] == (visibility or "unlisted")
    assert main(["document-digest", "--document", str(paths["output"])]) == 0
    assert capsys.readouterr().out.rstrip().endswith(document_digest(request))
