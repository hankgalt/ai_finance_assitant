"""Canonical unexpected-error recording for the Finance application package."""

from __future__ import annotations

import json
import os
import sys
import traceback
import uuid
from datetime import UTC, datetime


class UnexpectedApplicationError(RuntimeError):
    """Operator-safe reference to one already-recorded unexpected application error."""

    def __init__(self, *, diagnostic_id: str, component: str, operation: str) -> None:
        self.diagnostic_id = diagnostic_id
        self.component = component
        self.operation = operation
        super().__init__(
            f"Unexpected application failure during {component}/{operation} "
            f"[diagnostic_id={diagnostic_id}]"
        )


def debug_enabled() -> bool:
    """Return whether unsanitized development diagnostics are explicitly enabled."""

    return os.environ.get("FA_DEBUG", "").strip().lower() in {"1", "true", "yes", "on"}


def record_unexpected(
    error: Exception,
    *,
    component: str,
    operation: str,
    correlation_id: str | None = None,
) -> UnexpectedApplicationError:
    """Record one unexpected error and return its safe canonical wrapper."""

    if isinstance(error, UnexpectedApplicationError):
        return error
    diagnostic_id = uuid.uuid4().hex
    debug = debug_enabled()
    print(
        json.dumps(
            {
                "component": component,
                "correlation_id": correlation_id,
                "debug": debug,
                "diagnostic_id": diagnostic_id,
                "error_type": type(error).__name__,
                "event": "unexpected_error",
                "operation": operation,
                "timestamp": datetime.now(UTC).isoformat(),
            },
            separators=(",", ":"),
            sort_keys=True,
        ),
        file=sys.stderr,
    )
    if debug:
        traceback.print_exception(error, file=sys.stderr)
    return UnexpectedApplicationError(
        diagnostic_id=diagnostic_id,
        component=component,
        operation=operation,
    )
