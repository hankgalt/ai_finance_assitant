"""Pure application-owned Platform bundle projection and handoff compilation CLI."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, cast

from ai_finance_assistant.platform_integration.handoff import (
    HandoffIntent,
    build_application_handoff_request,
    build_infrastructure_integration_input,
    canonical_document_bytes,
    consume_finance_attachment_readback,
    consume_platform_integration_bundle,
)


class PlatformOperatorError(ValueError):
    """Raised when a local application-owned Platform document is unavailable or invalid."""


def _json_object(path: Path, description: str) -> dict[str, Any]:
    """Read one JSON object without reflecting its path or contents on failure."""

    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise PlatformOperatorError(f"{description} is unavailable or invalid") from error
    if not isinstance(value, dict):
        raise PlatformOperatorError(f"{description} must be one JSON object")
    return cast(dict[str, Any], value)


def project_bundle(document: Mapping[str, Any], expected_digest: str) -> bytes:
    """Validate one Platform bundle and return its canonical infrastructure projection."""

    bundle = consume_platform_integration_bundle(document, expected_digest=expected_digest)
    projection = build_infrastructure_integration_input(
        bundle,
        integration_bundle_digest=expected_digest,
    )
    return canonical_document_bytes(projection)


def compile_handoff(
    *,
    bundle_document: Mapping[str, Any],
    bundle_digest: str,
    intent_document: Mapping[str, Any],
    readback_document: Mapping[str, Any],
    readback_digest: str,
) -> bytes:
    """Compile one canonical complete-set request from already transferred local documents."""

    bundle = consume_platform_integration_bundle(bundle_document, expected_digest=bundle_digest)
    intent = HandoffIntent.model_validate(intent_document)
    readback = consume_finance_attachment_readback(
        readback_document,
        expected_digest=readback_digest,
    )
    return canonical_document_bytes(build_application_handoff_request(bundle, intent, readback))


def main(arguments: Sequence[str] | None = None) -> int:
    """Emit one canonical non-secret application projection without external access or mutation."""

    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="operation", required=True)
    projection = subparsers.add_parser("project-bundle")
    projection.add_argument("--bundle", type=Path, required=True)
    projection.add_argument("--bundle-digest", required=True)
    handoff = subparsers.add_parser("compile-handoff")
    handoff.add_argument("--bundle", type=Path, required=True)
    handoff.add_argument("--bundle-digest", required=True)
    handoff.add_argument("--intent", type=Path, required=True)
    handoff.add_argument("--readback", type=Path, required=True)
    handoff.add_argument("--readback-digest", required=True)
    selected = parser.parse_args(arguments)
    try:
        bundle_document = _json_object(selected.bundle, "Platform Integration Bundle")
        if selected.operation == "project-bundle":
            output = project_bundle(bundle_document, selected.bundle_digest)
        else:
            output = compile_handoff(
                bundle_document=bundle_document,
                bundle_digest=selected.bundle_digest,
                intent_document=_json_object(selected.intent, "Finance handoff intent"),
                readback_document=_json_object(selected.readback, "Finance attachment readback"),
                readback_digest=selected.readback_digest,
            )
    except (PlatformOperatorError, ValueError) as error:
        print(f"Finance Platform document operation refused: {error}", file=sys.stderr)
        return 2
    sys.stdout.buffer.write(output + b"\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
