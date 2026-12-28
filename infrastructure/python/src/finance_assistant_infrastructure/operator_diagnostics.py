"""Secret-safe diagnostics shared by Finance infrastructure operator flows."""

from __future__ import annotations

import os
import re
import sys
import traceback
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, TextIO

from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError

SAFE_PROVIDER_ERROR_CODES = (
    "ALREADY_EXISTS",
    "CANCELLED",
    "DEADLINE_EXCEEDED",
    "FAILED_PRECONDITION",
    "INTERNAL",
    "INVALID_ARGUMENT",
    "NOT_FOUND",
    "PERMISSION_DENIED",
    "RESOURCE_EXHAUSTED",
    "UNAUTHENTICATED",
    "UNAVAILABLE",
)
_COMPONENT_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_LABEL_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_DIAGNOSTIC_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")
_ERROR_TYPE_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]{0,127}$")


def read_approval(message: str, *, read: Callable[[str], str] | None = None) -> str:
    """Read one operator response with blank lines around the prompt on the terminal.

    Keep the caller's prompt text, input adapter, and validation. Write spacing to stderr and
    return the raw answer unchanged. EOF and interruption propagate to the caller's approval gate.
    """

    print(file=sys.stderr, flush=True)
    try:
        return (input if read is None else read)(message)
    finally:
        print(file=sys.stderr, flush=True)


def confirm_approval(message: str, expected: str) -> bool:
    """Require a terminal response, treating an omitted answer or EOF as a decline."""

    if not sys.stdin.isatty():
        return False
    try:
        answer = read_approval(message).strip()
    except EOFError:
        return False
    return answer.lower() in {"y", "yes"} if expected == "y" else answer == expected


def _diagnostic_id() -> str:
    """Return one opaque correlation identifier without external access."""

    return uuid.uuid4().hex


def _utc_now() -> datetime:
    """Return the current aware UTC time for one diagnostic record."""

    return datetime.now(UTC)


class OperatorDiagnosticsError(ValueError):
    """Raised when the shared diagnostics interface is configured incorrectly."""


def debug_enabled(argument: bool, environment: Mapping[str, str]) -> bool:
    """Resolve the one global debug control without accepting ambiguous values."""

    if argument:
        return True
    value = environment.get("FA_DEBUG", "").strip().lower()
    if value in {"", "0", "false", "no", "off"}:
        return False
    if value in {"1", "true", "yes", "on"}:
        return True
    raise OperatorDiagnosticsError("FA_DEBUG must be one of 1/true/yes/on or 0/false/no/off")


@dataclass(frozen=True, slots=True)
class OperatorDiagnostics:
    """Emit bounded execution metadata while keeping payloads and identities private."""

    component: str
    debug: bool = False
    output: TextIO | None = None
    diagnostic_id_factory: Callable[[], str] = _diagnostic_id
    clock: Callable[[], datetime] = _utc_now

    def __post_init__(self) -> None:
        if not _COMPONENT_PATTERN.fullmatch(self.component):
            raise OperatorDiagnosticsError("diagnostic component is invalid")

    def _write(self, message: str) -> None:
        print(message, file=self.output if self.output is not None else sys.stderr)

    @staticmethod
    def _label(value: str, description: str) -> str:
        normalized = value.strip().lower().replace("_", "-").replace(" ", "-")
        if not _LABEL_PATTERN.fullmatch(normalized):
            raise OperatorDiagnosticsError(f"diagnostic {description} is invalid")
        return normalized

    @staticmethod
    def _type_name(value: object) -> str:
        """Return one bounded class name without reflecting mutable object text."""

        name = type(value).__name__
        return name if _ERROR_TYPE_PATTERN.fullmatch(name) else "Exception"

    def phase(self, name: str, message: str) -> None:
        """Always identify the current bounded phase with a static operator message."""

        phase = self._label(name, "phase")
        if "\n" in message or "\r" in message or len(message) > 160:
            raise OperatorDiagnosticsError("diagnostic phase message is invalid")
        self._write(f"[{self.component}] phase={phase} {message}")

    def provider_result(
        self,
        operation: str,
        *,
        returncode: int,
        stdout: str,
        stderr: str,
    ) -> None:
        """Report only exit, size, and allow-listed provider error-code metadata."""

        if not self.debug:
            return
        label = self._label(operation, "operation")
        normalized_stderr = stderr.upper().replace(" ", "_")
        codes = [code for code in SAFE_PROVIDER_ERROR_CODES if code in normalized_stderr]
        provider_codes = ",".join(codes) if codes else "NONE"
        self._write(
            f"[{self.component}-debug] operation={label} exit={returncode} "
            f"stdout_chars={len(stdout)} stderr_chars={len(stderr)} "
            f"provider_codes={provider_codes}"
        )

    def provider_failure(
        self,
        operation: str,
        *,
        returncode: int,
        stdout: str,
        stderr: str,
    ) -> None:
        """Print one failed provider response verbatim only in development debug mode.

        The bounded provider-result frame remains the normal diagnostic interface. A nonzero
        result may additionally expose its original stderr (or stdout when stderr is empty) after
        an operator explicitly enables unsanitized development debug output. Successful output is
        never reflected through this failure-only method.
        """

        if not self.debug or returncode == 0:
            return
        self.provider_result(
            operation,
            returncode=returncode,
            stdout=stdout,
            stderr=stderr,
        )
        label = self._label(operation, "operation")
        channel = "stderr" if stderr else "stdout"
        payload = stderr if stderr else stdout
        self._write(
            f"[{self.component}-debug] operation={label} unsanitized=true provider_{channel}_begin"
        )
        stream = self.output if self.output is not None else sys.stderr
        stream.write(payload)
        if not payload.endswith("\n"):
            stream.write("\n")
        self._write(f"[{self.component}-debug] operation={label} provider_{channel}_end")

    def response_shape(self, operation: str, document: Any) -> None:
        """Report collection shape without reporting keys or values."""

        if not self.debug:
            return
        label = self._label(operation, "operation")
        if isinstance(document, Mapping):
            shape = f"mapping_keys={len(document)}"
        elif isinstance(document, list):
            shape = f"items={len(document)}"
        else:
            shape = f"type={self._type_name(document)}"
        self._write(f"[{self.component}-debug] operation={label} response={shape}")

    def attempt(self, phase: str, current: int, total: int, result: str) -> None:
        """Report a bounded retry result selected by the operator implementation."""

        if not self.debug:
            return
        phase_label = self._label(phase, "phase")
        result_label = self._label(result, "attempt result")
        if current < 1 or total < current:
            raise OperatorDiagnosticsError("diagnostic attempt bounds are invalid")
        self._write(
            f"[{self.component}-debug] phase={phase_label} "
            f"attempt={current}/{total} result={result_label}"
        )

    def failure(self, phase: str, error: BaseException) -> None:
        """Report only the failure phase and exception type, never its message."""

        if not self.debug:
            return
        phase_label = self._label(phase, "phase")
        self._write(
            f"[{self.component}-debug] failure phase={phase_label} "
            f"error_type={self._type_name(error)}"
        )

    def unexpected(
        self,
        operation: str,
        error: Exception,
    ) -> UnexpectedInfrastructureError:
        """Record one unexpected exception and return its safe chained wrapper.

        The normal record contains only bounded metadata. Debug mode additionally prints Python's
        original chained traceback, including the raw exception message. The caller must raise the
        returned error with ``raise ... from error`` and higher layers must not record it again.
        """

        if isinstance(error, UnexpectedInfrastructureError):
            return error
        operation_label = self._label(operation, "operation")
        diagnostic_id = self.diagnostic_id_factory()
        if not isinstance(diagnostic_id, str) or not _DIAGNOSTIC_ID_PATTERN.fullmatch(
            diagnostic_id
        ):
            raise OperatorDiagnosticsError("diagnostic identifier is invalid")
        occurred_at = self.clock()
        if (
            not isinstance(occurred_at, datetime)
            or occurred_at.tzinfo is None
            or occurred_at.utcoffset() is None
        ):
            raise OperatorDiagnosticsError("diagnostic timestamp must be timezone-aware")
        timestamp = occurred_at.astimezone(UTC).isoformat().replace("+00:00", "Z")
        self._write(
            f"[{self.component}] severity=error event=unexpected-error "
            f"diagnostic_id={diagnostic_id} operation={operation_label} "
            f"error_type={self._type_name(error)} occurred_at={timestamp} "
            f"debug={str(self.debug).lower()}"
        )
        if self.debug:
            traceback.print_exception(
                error,
                file=self.output if self.output is not None else sys.stderr,
            )
        return UnexpectedInfrastructureError(
            diagnostic_id=diagnostic_id,
            component=self.component,
            operation=operation_label,
        )


def record_entrypoint_failure(
    component: str,
    error: Exception,
    *,
    diagnostics: OperatorDiagnostics | None = None,
    environment: Mapping[str, str] | None = None,
) -> UnexpectedInfrastructureError:
    """Act as an operator CLI's final safety net for one exception nobody classified.

    This implements entry-point rules 2 and 3 of
    ``docs/engineering/error_handling_and_diagnostic_logging.md``. An entry point calls it from
    its last ``except Exception`` clause, after its expected-refusal clauses, prints the
    returned error, and exits with its documented unexpected-failure code. ``BaseException``
    signals such as ``KeyboardInterrupt`` and ``SystemExit`` never reach an ``except Exception``
    clause, so they keep their native control flow.

    Args:
        component: Diagnostic component label, used only when ``diagnostics`` is ``None``.
        error: The exception that reached the entry point.
        diagnostics: The entry point's configured diagnostics, if it already built one, so the
            record keeps the operator's chosen debug posture.
        environment: Variables used to resolve ``FA_DEBUG`` when ``diagnostics`` is ``None``.
            ``None`` reads :data:`os.environ`. An invalid ``FA_DEBUG`` falls back to normal mode,
            because the safety net must not fail.

    Returns:
        ``error`` itself, without a new record, when it is already an
        :class:`UnexpectedInfrastructureError`. Otherwise a new safe wrapper whose message
        holds only the component, the ``entrypoint`` operation and a diagnostic ID.

    Side effects:
        Writes exactly one error-severity record to standard error for a newly recorded
        exception, plus the original chained traceback only in debug mode. Normal mode never
        prints the raw exception message or a stack.
    """

    if isinstance(error, UnexpectedInfrastructureError):
        return error
    if diagnostics is None:
        try:
            debug = debug_enabled(False, os.environ if environment is None else environment)
        except OperatorDiagnosticsError:
            debug = False
        diagnostics = OperatorDiagnostics(component, debug=debug)
    return diagnostics.unexpected("entrypoint", error)
