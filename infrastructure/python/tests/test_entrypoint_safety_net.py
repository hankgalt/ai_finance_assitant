"""Final unclassified-exception safety net for Finance infrastructure operator CLIs.

Each case makes the first collaborator a ``main()`` calls raise, then checks the entry-point
rules of ``docs/engineering/error_handling_and_diagnostic_logging.md``: one record, a safe
message, exit code 3, no raw detail or stack in normal mode, and interrupts left alone.
"""

from __future__ import annotations

import io
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import NoReturn

import pytest

from finance_assistant_infrastructure import (
    attachment_plan,
    database_privileges_operator,
    detachment_cli,
    foundation_plan,
    layer_deployment,
    layer_inputs_cli,
    platform_inputs_cli,
    source_check,
    source_images,
    terraform_operator,
)
from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.operator_diagnostics import (
    OperatorDiagnostics,
    record_entrypoint_failure,
)

RAW_DETAIL = "raw-detail-that-must-stay-private"
RECORD_PATTERN = re.compile(
    r"^\[(?P<component>[a-z0-9-]+)\] severity=error event=unexpected-error "
    r"diagnostic_id=(?P<id>[0-9a-f]{32}) operation=entrypoint error_type=KeyError ",
    re.MULTILINE,
)


@dataclass(frozen=True)
class EntryPoint:
    """One operator CLI, the collaborator to break, and arguments that reach it."""

    module: ModuleType
    collaborator: str
    component: str
    arguments: Callable[[Path], Sequence[str]]


def _file(directory: Path) -> str:
    path = directory / "input.json"
    path.write_text("{}", encoding="utf-8")
    return str(path)


ENTRY_POINTS = {
    "source_check": EntryPoint(
        source_check,
        "OperatorRecordStore",
        "deployment-source-check",
        lambda d: ["--deployment-id", "d1", "--records-root", str(d)],
    ),
    "layer_inputs_cli": EntryPoint(
        layer_inputs_cli,
        "OperatorRecordStore",
        "terraform-layer-input",
        lambda d: ["--layer", "foundation", "--deployment-id", "d1", "--records-root", str(d)],
    ),
    "detachment_cli": EntryPoint(
        detachment_cli,
        "_load_object",
        "detachment-guard",
        lambda d: ["--evidence", _file(d), "--expectation", _file(d)],
    ),
    "platform_inputs_cli": EntryPoint(
        platform_inputs_cli,
        "OperatorRecordStore",
        "platform-import",
        lambda d: [
            "--deployment-id",
            "d1",
            "--bundle",
            _file(d),
            "--bundle-digest",
            "sha256:" + "0" * 64,
            "--integration-input",
            _file(d),
            "--records-root",
            str(d),
        ],
    ),
    "attachment_plan": EntryPoint(
        attachment_plan, "qualify_attachment_plan", "attachment-qualification", lambda d: []
    ),
    "foundation_plan": EntryPoint(
        foundation_plan, "qualify_foundation_plan", "foundation-plan", lambda d: []
    ),
    "source_images": EntryPoint(
        source_images,
        "resolve_source_image_context",
        "source-images",
        lambda d: ["--records-root", str(d)],
    ),
    "database_privileges_operator": EntryPoint(
        database_privileges_operator,
        "OperatorRecordStore",
        "database-privileges",
        lambda d: [
            "--deployment-id",
            "d1",
            "--policy-file",
            _file(d),
            "--verification-file",
            _file(d),
            "--records-root",
            str(d),
        ],
    ),
    "layer_deployment": EntryPoint(
        layer_deployment,
        "load_project_environment",
        "terraform-layer-deployment",
        lambda d: ["--layer", "foundation", "--deployment-id", "d1", "--records-root", str(d)],
    ),
    "terraform_operator": EntryPoint(
        terraform_operator,
        "load_project_environment",
        "terraform",
        lambda d: [
            "plan",
            "--layer",
            "foundation",
            "--deployment-id",
            "d1",
            "--records-root",
            str(d),
        ],
    ),
}


def _raiser(error: BaseException) -> Callable[..., NoReturn]:
    def fail(*_args: object, **_kwargs: object) -> NoReturn:
        raise error

    return fail


@pytest.fixture(autouse=True)
def _normal_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FA_DEBUG", raising=False)


@pytest.mark.parametrize("entry", ENTRY_POINTS.values(), ids=ENTRY_POINTS.keys())
def test_unclassified_exception_is_recorded_once_with_safe_output(
    entry: EntryPoint,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Turn an unforeseen exception into one record, a safe message and exit code 3."""

    monkeypatch.setattr(entry.module, entry.collaborator, _raiser(KeyError(RAW_DETAIL)))

    status = entry.module.main(list(entry.arguments(tmp_path)))

    captured = capsys.readouterr()
    records = list(RECORD_PATTERN.finditer(captured.err))
    assert status == 3
    assert len(records) == 1
    assert records[0]["component"] == entry.component
    assert f"[diagnostic_id={records[0]['id']}]" in captured.err
    assert " failed: Unexpected infrastructure failure" in captured.err
    assert RAW_DETAIL not in captured.err + captured.out
    assert "Traceback" not in captured.err
    assert captured.out == ""


@pytest.mark.parametrize("entry", ENTRY_POINTS.values(), ids=ENTRY_POINTS.keys())
def test_already_recorded_error_is_presented_without_a_second_record(
    entry: EntryPoint,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Show an already-recorded error's safe message and identifier without logging it again."""

    recorded = UnexpectedInfrastructureError(
        diagnostic_id="a" * 32, component="earlier-boundary", operation="read"
    )
    monkeypatch.setattr(entry.module, entry.collaborator, _raiser(recorded))

    status = entry.module.main(list(entry.arguments(tmp_path)))

    err = capsys.readouterr().err
    assert status == 3
    assert "event=unexpected-error" not in err
    assert f"diagnostic_id={'a' * 32}" in err
    assert "earlier-boundary/read" in err


@pytest.mark.parametrize("signal", [KeyboardInterrupt, SystemExit])
@pytest.mark.parametrize("entry", ENTRY_POINTS.values(), ids=ENTRY_POINTS.keys())
def test_interrupt_and_exit_signals_keep_native_control_flow(
    entry: EntryPoint,
    signal: type[BaseException],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Let Ctrl-C and intentional exits pass through the safety net unrecorded."""

    monkeypatch.setattr(entry.module, entry.collaborator, _raiser(signal()))

    with pytest.raises(signal):
        entry.module.main(list(entry.arguments(tmp_path)))

    assert "event=unexpected-error" not in capsys.readouterr().err


def test_debug_mode_adds_the_original_traceback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Print the raw chained traceback only when FA_DEBUG is enabled."""

    monkeypatch.setenv("FA_DEBUG", "1")
    monkeypatch.setattr(source_check, "OperatorRecordStore", _raiser(KeyError(RAW_DETAIL)))

    status = source_check.main(["--deployment-id", "d1", "--records-root", str(tmp_path)])

    err = capsys.readouterr().err
    assert status == 3
    assert "debug=true" in err
    assert "Traceback" in err
    assert RAW_DETAIL in err


def test_invalid_debug_setting_does_not_break_the_safety_net() -> None:
    """Fall back to normal mode when FA_DEBUG holds an unsupported value."""

    output = io.StringIO()
    diagnostics = OperatorDiagnostics("safety-net", output=output)
    error = KeyError(RAW_DETAIL)

    with_explicit = record_entrypoint_failure("ignored", error, diagnostics=diagnostics)
    assert with_explicit.component == "safety-net"
    assert RAW_DETAIL not in output.getvalue()

    from_environment = record_entrypoint_failure(
        "safety-net", error, environment={"FA_DEBUG": "maybe"}
    )
    assert from_environment.component == "safety-net"
    assert from_environment.operation == "entrypoint"
    assert RAW_DETAIL not in str(from_environment)


def test_recorded_error_is_returned_unchanged() -> None:
    """Return an already-recorded error itself, emitting nothing."""

    output = io.StringIO()
    recorded = UnexpectedInfrastructureError(
        diagnostic_id="b" * 32, component="earlier-boundary", operation="read"
    )

    result = record_entrypoint_failure(
        "safety-net", recorded, diagnostics=OperatorDiagnostics("safety-net", output=output)
    )

    assert result is recorded
    assert output.getvalue() == ""
