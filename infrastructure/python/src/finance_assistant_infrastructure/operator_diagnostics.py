"""Secret-safe diagnostics shared by Finance infrastructure operator flows."""

from __future__ import annotations

import re
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, TextIO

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
            shape = f"type={type(document).__name__}"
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
            f"error_type={type(error).__name__}"
        )
