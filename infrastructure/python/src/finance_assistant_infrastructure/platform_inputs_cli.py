"""Import one application-validated Platform projection into an immutable transaction."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, cast

from finance_assistant_infrastructure.operator_records import (
    DEFAULT_OPERATOR_RECORDS_ROOT,
    OperatorRecordError,
    OperatorRecordStore,
)
from finance_assistant_infrastructure.platform_inputs import persist_platform_projection


def _object(path: Path, description: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise OperatorRecordError(f"{description} is unavailable or invalid") from error
    if not isinstance(value, dict):
        raise OperatorRecordError(f"{description} must be one JSON object")
    return cast(dict[str, Any], value)


def main(arguments: Sequence[str] | None = None) -> int:
    """Persist exact local documents without provider, Platform State, or network access."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deployment-id", required=True)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--bundle-digest", required=True)
    parser.add_argument("--integration-input", type=Path, required=True)
    parser.add_argument("--records-root", type=Path, default=DEFAULT_OPERATOR_RECORDS_ROOT)
    selected = parser.parse_args(arguments)
    try:
        store = OperatorRecordStore(selected.records_root)
        directory = store.find_deployment(selected.deployment_id)
        bundle_bytes = selected.bundle.read_bytes()
        record = persist_platform_projection(
            store=store,
            deployment_directory=directory,
            bundle_bytes=bundle_bytes,
            integration_document=_object(
                selected.integration_input,
                "Finance infrastructure integration input",
            ),
            integration_bundle_digest=selected.bundle_digest,
        )
    except (OSError, OperatorRecordError, ValueError) as error:
        print(f"Finance Platform import refused: {error}", file=sys.stderr)
        return 2
    print(
        json.dumps(
            {
                "deployment_id": selected.deployment_id,
                "generation": record.generation,
                "operation": "platform-bundle-import",
                "platform_source_revision": record.platform_source_revision,
                "status": "created",
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
