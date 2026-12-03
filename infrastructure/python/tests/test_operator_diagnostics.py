"""Tests for global, secret-safe infrastructure operator diagnostics."""

from __future__ import annotations

import io

import pytest

from finance_assistant_infrastructure.operator_diagnostics import (
    OperatorDiagnostics,
    OperatorDiagnosticsError,
    debug_enabled,
)


def test_global_debug_selection_is_strict_and_cli_override_wins() -> None:
    assert debug_enabled(False, {}) is False
    assert debug_enabled(False, {"FA_DEBUG": "yes"}) is True
    assert debug_enabled(True, {"FA_DEBUG": "off"}) is True
    assert debug_enabled(False, {"FA_TERRAFORM_DEBUG": "on"}) is False
    assert debug_enabled(False, {"FA_DATABASE_PRIVILEGES_DEBUG": "on"}) is False
    with pytest.raises(OperatorDiagnosticsError, match="FA_DEBUG"):
        debug_enabled(False, {"FA_DEBUG": "sometimes"})


def test_provider_diagnostics_emit_only_bounded_safe_metadata() -> None:
    output = io.StringIO()
    diagnostics = OperatorDiagnostics("migration", debug=True, output=output)

    diagnostics.provider_result(
        "execute migration",
        returncode=1,
        stdout='{"account":"finance-operator@example.com"}',
        stderr="PERMISSION_DENIED credential=do-not-log",
    )

    value = output.getvalue()
    assert "operation=execute-migration exit=1" in value
    assert "provider_codes=PERMISSION_DENIED" in value
    assert "finance-operator@example.com" not in value
    assert "do-not-log" not in value


def test_response_attempt_and_failure_diagnostics_omit_values_and_messages() -> None:
    output = io.StringIO()
    diagnostics = OperatorDiagnostics("database-privileges", debug=True, output=output)

    diagnostics.response_shape("owner readback", {"secret": "do-not-log"})
    diagnostics.attempt("verify owner", 1, 3, "provider refused")
    diagnostics.failure("verify owner", RuntimeError("credential=do-not-log"))

    value = output.getvalue()
    assert "response=mapping_keys=1" in value
    assert "attempt=1/3 result=provider-refused" in value
    assert "error_type=RuntimeError" in value
    assert "secret" not in value
    assert "do-not-log" not in value


def test_normal_phase_remains_visible_when_debug_is_disabled() -> None:
    output = io.StringIO()
    diagnostics = OperatorDiagnostics("migration", output=output)

    diagnostics.phase("load transaction", "reading immutable deployment inputs")
    diagnostics.provider_result("read job", returncode=1, stdout="private", stderr="private")
    diagnostics.failure("read job", RuntimeError("private"))

    assert output.getvalue() == (
        "[migration] phase=load-transaction reading immutable deployment inputs\n"
    )
