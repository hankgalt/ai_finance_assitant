"""Canonical unexpected-error interface for Finance infrastructure packages."""

from __future__ import annotations

import re

_DIAGNOSTIC_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")
_LABEL_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class UnexpectedInfrastructureError(RuntimeError):
    """Carry safe correlation metadata for one already-recorded unexpected failure."""

    def __init__(self, *, diagnostic_id: str, component: str, operation: str) -> None:
        if (
            _DIAGNOSTIC_ID_PATTERN.fullmatch(diagnostic_id) is None
            or _LABEL_PATTERN.fullmatch(component) is None
            or _LABEL_PATTERN.fullmatch(operation) is None
        ):
            raise ValueError("unexpected infrastructure error metadata is invalid")
        self.diagnostic_id = diagnostic_id
        self.component = component
        self.operation = operation
        super().__init__(
            f"Unexpected infrastructure failure during {component}/{operation} "
            f"[diagnostic_id={diagnostic_id}]"
        )
