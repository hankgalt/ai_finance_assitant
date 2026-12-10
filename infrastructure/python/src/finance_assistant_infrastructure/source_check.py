"""Verify current repository source against one immutable deployment intent."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from finance_assistant_infrastructure.operator_diagnostics import record_entrypoint_failure
from finance_assistant_infrastructure.operator_records import (
    DEFAULT_OPERATOR_RECORDS_ROOT,
    REPO_ROOT,
    OperatorRecordError,
    OperatorRecordStore,
    verify_repository_source,
)


def main(arguments: Sequence[str] | None = None) -> int:
    """Return a bounded success document without exposing local changed paths.

    Returns ``0`` on success and ``2`` after printing a bounded refusal for an expected
    failure. An exception that no boundary classified reaches the final safety net, which
    records it once and prints only its safe diagnostic ID, then returns ``3``.
    ``KeyboardInterrupt`` and ``SystemExit`` propagate unchanged.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deployment-id", required=True)
    parser.add_argument("--records-root", type=Path, default=DEFAULT_OPERATOR_RECORDS_ROOT)
    selected = parser.parse_args(arguments)
    try:
        store = OperatorRecordStore(selected.records_root)
        directory = store.find_deployment(selected.deployment_id)
        intent = store.load_intent(directory)
        state = verify_repository_source(intent, repository_root=REPO_ROOT)
    except (OperatorRecordError, ValueError) as error:
        print(f"Finance deployment source check refused: {error}", file=sys.stderr)
        return 2
    except Exception as error:
        unexpected = record_entrypoint_failure("deployment-source-check", error)
        print(f"Finance deployment source check failed: {unexpected}", file=sys.stderr)
        return 3
    print(
        json.dumps(
            {
                "deployment_id": intent.deployment_id,
                "operation": "deployment-source-check",
                "qualification_kind": intent.qualification_kind,
                "source_clean": state.clean,
                "source_pushed": state.pushed,
                "source_revision": state.revision,
                "source_snapshot_digest": state.source_snapshot_digest,
                "status": "matched",
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
