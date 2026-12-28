"""Pure application-owned Platform bundle projection and handoff compilation CLI."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, cast

from ai_finance_assistant.platform_integration.handoff import (
    CatalogueVisibility,
    HandoffIntent,
    QualificationKind,
    build_application_handoff_request,
    build_infrastructure_integration_input,
    canonical_document_bytes,
    consume_finance_attachment_readback,
    consume_platform_integration_bundle,
    document_digest,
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


def project_bundle(
    document: Mapping[str, Any],
    expected_digest: str,
    *,
    qualification_kind: QualificationKind = "release",
) -> bytes:
    """Validate one Platform bundle and return its canonical infrastructure projection."""

    bundle = consume_platform_integration_bundle(
        document,
        expected_digest=expected_digest,
        qualification_kind=qualification_kind,
    )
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
    qualification_kind: QualificationKind = "release",
) -> bytes:
    """Compile one canonical complete-set request from already transferred local documents."""

    bundle = consume_platform_integration_bundle(
        bundle_document,
        expected_digest=bundle_digest,
        qualification_kind=qualification_kind,
    )
    intent = HandoffIntent.model_validate(intent_document)
    readback = consume_finance_attachment_readback(
        readback_document,
        expected_digest=readback_digest,
    )
    return canonical_document_bytes(build_application_handoff_request(bundle, intent, readback))


def qualification_kind_from_deployment(document: Mapping[str, Any]) -> QualificationKind:
    """Return the qualification policy selected by one immutable Finance Deployment Intent."""

    if (
        document.get("contract_version") != 1
        or document.get("document_kind") != "finance-deployment-intent"
        or document.get("application_id") != "finance-assistant"
        or document.get("target_environment") != "staging"
        or document.get("qualification_kind") not in {"candidate", "release", "dirty"}
    ):
        raise PlatformOperatorError("Finance deployment intent is unavailable or invalid")
    return cast(QualificationKind, document["qualification_kind"])


def handoff_intent_from_deployment(
    document: Mapping[str, Any],
    *,
    catalogue_visibility: CatalogueVisibility = CatalogueVisibility.UNLISTED,
) -> HandoffIntent:
    """Combine exact deployment bindings with the selected visibility for the local handoff.

    Default visibility to unlisted. Validate the deployment kind, source and attachment revisions,
    and visibility before returning a handoff intent. Malformed values raise PlatformOperatorError.
    The projection does not modify the deployment intent or register the application.
    """

    qualification_kind_from_deployment(document)
    try:
        return HandoffIntent(
            application_source_revision=document["application_source_revision"],
            attachment_revision=document["attachment_revision"],
            previous_attachment_revision=document["previous_attachment_revision"],
            catalogue_visibility=catalogue_visibility,
            catalogue_title="Finance Assistant",
            catalogue_summary=("Private multi-agent financial education and portfolio analysis."),
        )
    except (KeyError, ValueError) as error:
        raise PlatformOperatorError(
            "Finance deployment intent is unavailable or invalid"
        ) from error


def _write_private(path: Path, content: bytes) -> None:
    """Create one owner-private immutable application document without replacing it."""

    if not path.is_absolute():
        raise PlatformOperatorError("application output path must be absolute")
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as output:
            output.write(content)
            if not content.endswith(b"\n"):
                output.write(b"\n")
    except OSError as error:
        raise PlatformOperatorError("application output could not be created") from error


def main(arguments: Sequence[str] | None = None) -> int:
    """Emit one canonical non-secret application projection without external access or mutation."""

    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="operation", required=True)
    projection = subparsers.add_parser("project-bundle")
    projection.add_argument("--bundle", type=Path, required=True)
    projection.add_argument("--bundle-digest", required=True)
    projection.add_argument("--deployment-intent", type=Path)
    projection.add_argument("--qualification-kind", choices=("candidate", "release", "dirty"))
    projection.add_argument("--output", type=Path)
    digest = subparsers.add_parser("document-digest")
    digest.add_argument("--document", type=Path, required=True)
    handoff = subparsers.add_parser("compile-handoff")
    handoff.add_argument("--bundle", type=Path, required=True)
    handoff.add_argument("--bundle-digest", required=True)
    handoff.add_argument("--intent", type=Path)
    handoff.add_argument("--readback", type=Path, required=True)
    handoff.add_argument("--readback-digest", required=True)
    handoff.add_argument("--deployment-intent", type=Path)
    handoff.add_argument("--qualification-kind", choices=("candidate", "release", "dirty"))
    handoff.add_argument(
        "--catalogue-visibility",
        type=CatalogueVisibility,
        choices=tuple(CatalogueVisibility),
        help="catalogue visibility for a deployment-derived request (default: unlisted)",
    )
    handoff.add_argument("--output", type=Path)
    selected = parser.parse_args(arguments)
    try:
        if selected.operation == "document-digest":
            print(document_digest(_json_object(selected.document, "application document")))
            return 0
        bundle_document = _json_object(selected.bundle, "Platform Integration Bundle")
        if selected.operation == "project-bundle":
            if selected.deployment_intent is not None and selected.qualification_kind is not None:
                raise PlatformOperatorError(
                    "deployment intent and explicit qualification kind are mutually exclusive"
                )
            qualification_kind: QualificationKind = selected.qualification_kind or "release"
            if selected.deployment_intent is not None:
                qualification_kind = qualification_kind_from_deployment(
                    _json_object(selected.deployment_intent, "Finance deployment intent")
                )
            output = project_bundle(
                bundle_document,
                selected.bundle_digest,
                qualification_kind=qualification_kind,
            )
        else:
            if (selected.intent is None) == (selected.deployment_intent is None):
                raise PlatformOperatorError(
                    "exactly one handoff intent or deployment intent is required"
                )
            if selected.deployment_intent is not None:
                if selected.qualification_kind is not None:
                    raise PlatformOperatorError(
                        "deployment intent and explicit qualification kind are mutually exclusive"
                    )
                deployment_document = _json_object(
                    selected.deployment_intent, "Finance deployment intent"
                )
                qualification_kind = qualification_kind_from_deployment(deployment_document)
                visibility = selected.catalogue_visibility or CatalogueVisibility.UNLISTED
                intent_document = handoff_intent_from_deployment(
                    deployment_document, catalogue_visibility=visibility
                ).model_dump(mode="json")
            else:
                if selected.catalogue_visibility is not None:
                    raise PlatformOperatorError(
                        "catalogue visibility is already set in the handoff intent"
                    )
                qualification_kind = selected.qualification_kind or "release"
                intent_document = _json_object(selected.intent, "Finance handoff intent")
            output = compile_handoff(
                bundle_document=bundle_document,
                bundle_digest=selected.bundle_digest,
                intent_document=intent_document,
                readback_document=_json_object(selected.readback, "Finance attachment readback"),
                readback_digest=selected.readback_digest,
                qualification_kind=qualification_kind,
            )
    except (PlatformOperatorError, ValueError) as error:
        print(f"Finance Platform document operation refused: {error}", file=sys.stderr)
        return 2
    if selected.output is not None:
        try:
            _write_private(selected.output, output)
        except PlatformOperatorError as error:
            print(f"Finance Platform document operation refused: {error}", file=sys.stderr)
            return 2
        print(
            json.dumps(
                {
                    "operation": selected.operation,
                    "output": selected.output.name,
                    "status": "created",
                },
                sort_keys=True,
            )
        )
    else:
        sys.stdout.buffer.write(output + b"\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
