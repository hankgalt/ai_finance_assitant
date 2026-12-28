"""Tests for global, secret-safe infrastructure operator diagnostics."""

from __future__ import annotations

import io
import sys
from datetime import UTC, datetime

import pytest

from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.operator_diagnostics import (
    OperatorDiagnostics,
    OperatorDiagnosticsError,
    debug_enabled,
    read_approval,
)

DIAGNOSTIC_ID = "a" * 32
DIAGNOSTIC_TIME = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)


def test_approval_prompt_has_blank_lines_and_preserves_the_reply(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keep the prompt and answer unchanged while spacing terminal output on both sides."""

    def reply(message: str) -> str:
        """Simulate a terminal displaying the prompt and echoing the answer."""

        print(f"{message}y", file=sys.stderr)
        return "y"

    monkeypatch.setattr("builtins.input", reply)
    assert read_approval("Publish this exact image set? [y/N] ") == "y"
    assert capsys.readouterr().err == "\nPublish this exact image set? [y/N] y\n\n"


def _deterministic_diagnostics(
    output: io.StringIO,
    *,
    debug: bool,
) -> OperatorDiagnostics:
    """Return one diagnostic recorder with stable correlation metadata."""

    return OperatorDiagnostics(
        "candidate-preflight",
        debug=debug,
        output=output,
        diagnostic_id_factory=lambda: DIAGNOSTIC_ID,
        clock=lambda: DIAGNOSTIC_TIME,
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


def test_provider_failure_reveals_original_error_only_in_development_debug() -> None:
    """Keep provider text private normally and expose the failing channel only in debug."""

    normal_output = io.StringIO()
    OperatorDiagnostics("gcloud-cli", output=normal_output).provider_failure(
        "execute command",
        returncode=1,
        stdout="",
        stderr="FAILED_PRECONDITION: billing project is not ready",
    )
    assert normal_output.getvalue() == ""

    debug_output = io.StringIO()
    OperatorDiagnostics("gcloud-cli", debug=True, output=debug_output).provider_failure(
        "execute command",
        returncode=1,
        stdout="",
        stderr="FAILED_PRECONDITION: billing project is not ready",
    )
    value = debug_output.getvalue()
    assert "operation=execute-command exit=1" in value
    assert "provider_codes=FAILED_PRECONDITION" in value
    assert "provider_stderr_begin" in value
    assert "FAILED_PRECONDITION: billing project is not ready" in value
    assert "provider_stderr_end" in value


def test_provider_failure_emits_nothing_for_success_even_in_debug() -> None:
    """Never reflect successful provider output through the failure-only debug interface."""

    output = io.StringIO()
    OperatorDiagnostics("gcloud-cli", debug=True, output=output).provider_failure(
        "execute command",
        returncode=0,
        stdout="private success payload",
        stderr="",
    )

    assert output.getvalue() == ""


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


def test_unexpected_error_records_one_safe_normal_diagnostic() -> None:
    """Expose correlation metadata without an exception message or stack in normal mode."""

    output = io.StringIO()
    diagnostics = _deterministic_diagnostics(output, debug=False)

    wrapped = diagnostics.unexpected("entry point", RuntimeError("credential=do-not-log"))

    assert wrapped.diagnostic_id == DIAGNOSTIC_ID
    assert wrapped.component == "candidate-preflight"
    assert wrapped.operation == "entry-point"
    assert DIAGNOSTIC_ID in str(wrapped)
    value = output.getvalue()
    assert value.count("event=unexpected-error") == 1
    assert "severity=error" in value
    assert "error_type=RuntimeError" in value
    assert "occurred_at=2026-12-03T12:00:00Z" in value
    assert "debug=false" in value
    assert "credential" not in value
    assert "trace=" not in value


def test_unexpected_error_debug_prints_original_exception_chain_and_messages() -> None:
    """Print Python's original chained traceback only when development debug is enabled."""

    output = io.StringIO()
    diagnostics = _deterministic_diagnostics(output, debug=True)
    try:
        try:
            raise OSError("token=do-not-log")
        except OSError as cause:
            raise RuntimeError("private provider response") from cause
    except RuntimeError as error:
        diagnostics.unexpected("entry point", error)

    value = output.getvalue()
    assert value.count("event=unexpected-error") == 1
    assert f"diagnostic_id={DIAGNOSTIC_ID}" in value
    assert "Traceback (most recent call last):" in value
    assert "The above exception was the direct cause" in value
    assert 'raise OSError("token=do-not-log")' in value
    assert "OSError: token=do-not-log" in value
    assert "RuntimeError: private provider response" in value


def test_unexpected_error_is_idempotent_for_recorded_wrapper() -> None:
    """Return an already-recorded canonical error without logging or translating it."""

    output = io.StringIO()
    diagnostics = _deterministic_diagnostics(output, debug=False)
    recorded = UnexpectedInfrastructureError(
        diagnostic_id=DIAGNOSTIC_ID,
        component="github-cli",
        operation="authentication-status",
    )

    returned = diagnostics.unexpected("entry point", recorded)

    assert returned is recorded
    assert output.getvalue() == ""


@pytest.mark.parametrize(
    ("diagnostic_id", "component", "operation"),
    (
        ("not-an-id", "github-cli", "authentication-status"),
        (DIAGNOSTIC_ID, "GitHub CLI", "authentication-status"),
        (DIAGNOSTIC_ID, "github-cli", "authentication_status"),
    ),
)
def test_unexpected_error_rejects_unsafe_public_metadata(
    diagnostic_id: str,
    component: str,
    operation: str,
) -> None:
    """Keep canonical public error fields machine-bounded and injection-safe."""

    with pytest.raises(ValueError, match="metadata is invalid"):
        UnexpectedInfrastructureError(
            diagnostic_id=diagnostic_id,
            component=component,
            operation=operation,
        )
