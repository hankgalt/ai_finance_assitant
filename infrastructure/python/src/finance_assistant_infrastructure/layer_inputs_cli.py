"""Create one record-derived private Terraform variable file without provider access."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import cast

from finance_assistant_infrastructure.gcp_project import ProjectConfigurationError
from finance_assistant_infrastructure.layer_inputs import (
    DEFAULT_PROJECT_ENVIRONMENT_FILE,
    LayerWithInputs,
    ensure_layer_variables,
    load_layer_project_environment,
)
from finance_assistant_infrastructure.operator_diagnostics import record_entrypoint_failure
from finance_assistant_infrastructure.operator_records import (
    DEFAULT_OPERATOR_RECORDS_ROOT,
    OperatorRecordError,
    OperatorRecordStore,
)


def main(arguments: Sequence[str] | None = None) -> int:
    """Write a local immutable layer input or return a bounded refusal.

    Returns ``0`` on success and ``2`` after printing a bounded refusal for an expected
    failure. An exception that no boundary classified reaches the final safety net, which
    records it once and prints only its safe diagnostic ID, then returns ``3``.
    ``KeyboardInterrupt`` and ``SystemExit`` propagate unchanged.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--layer",
        choices=("bootstrap", "delivery", "foundation", "attachments"),
        required=True,
    )
    parser.add_argument("--deployment-id", required=True)
    parser.add_argument(
        "--project-environment-file",
        type=Path,
        default=DEFAULT_PROJECT_ENVIRONMENT_FILE,
    )
    parser.add_argument("--records-root", type=Path, default=DEFAULT_OPERATOR_RECORDS_ROOT)
    selected = parser.parse_args(arguments)
    try:
        store = OperatorRecordStore(selected.records_root)
        directory = store.find_deployment(selected.deployment_id)
        result = ensure_layer_variables(
            store=store,
            deployment_directory=directory,
            layer=cast(LayerWithInputs, selected.layer),
            project_environment=load_layer_project_environment(selected.project_environment_file),
        )
    except (OperatorRecordError, ProjectConfigurationError, ValueError) as error:
        print(f"Finance layer input operation refused: {error}", file=sys.stderr)
        return 2
    except Exception as error:
        unexpected = record_entrypoint_failure("terraform-layer-input", error)
        print(f"Finance layer input operation failed: {unexpected}", file=sys.stderr)
        return 3
    print(
        json.dumps(
            {
                "deployment_id": selected.deployment_id,
                "layer": selected.layer,
                "operation": "terraform-layer-input-create",
                "record": result.path.name,
                "status": result.status,
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
