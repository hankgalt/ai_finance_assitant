"""Application-owned Platform document operator tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

import pytest

from ai_finance_assistant.platform_integration.handoff import document_digest
from ai_finance_assistant.platform_integration.operator_cli import (
    compile_handoff,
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
