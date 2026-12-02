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
    load_layer_project_environment,
    write_layer_variables,
)
from finance_assistant_infrastructure.operator_records import (
    DEFAULT_OPERATOR_RECORDS_ROOT,
    OperatorRecordError,
    OperatorRecordStore,
)


def main(arguments: Sequence[str] | None = None) -> int:
    """Write a local immutable layer input or return a bounded refusal."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layer", choices=("bootstrap", "delivery", "foundation"), required=True)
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
        path = write_layer_variables(
            store=store,
            deployment_directory=directory,
            layer=cast(LayerWithInputs, selected.layer),
            project_environment=load_layer_project_environment(selected.project_environment_file),
        )
    except (OperatorRecordError, ProjectConfigurationError, ValueError) as error:
        print(f"Finance layer input operation refused: {error}", file=sys.stderr)
        return 2
    print(
        json.dumps(
            {
                "deployment_id": selected.deployment_id,
                "layer": selected.layer,
                "operation": "terraform-layer-input-create",
                "record": path.name,
                "status": "created",
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
