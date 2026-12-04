"""Append-only owner-bootstrap database privilege amendment tests."""

from __future__ import annotations

import pytest

from finance_assistant_infrastructure.database_privilege_amendment import (
    OWNER_BOOTSTRAP_SCHEMA_READ_VERIFICATION_MARKER,
    validate_amendment_readback,
)
from finance_assistant_infrastructure.database_privileges_operator import (
    DatabasePrivilegeOperatorError,
)


def test_amendment_readback_requires_the_exact_verification_marker() -> None:
    document = {
        "results": [
            {"rows": [{"values": [{"value": OWNER_BOOTSTRAP_SCHEMA_READ_VERIFICATION_MARKER}]}]}
        ]
    }

    validate_amendment_readback(document)
    with pytest.raises(DatabasePrivilegeOperatorError, match="amendment verification readback"):
        validate_amendment_readback({"results": []})
