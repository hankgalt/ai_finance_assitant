"""M12-W6 owner-only live staging Release operator tests."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

from finance_assistant_infrastructure import release_qualification
from finance_assistant_infrastructure.candidate_qualification import (
    CandidateQualificationError,
)
from finance_assistant_infrastructure.deployment_profile import LiveProviderRequirements
from finance_assistant_infrastructure.operator_records import (
    RELEASE_QUALIFICATION_RESULT_RELATIVE_PATH,
)


class _Store:
    """Expose one valid Release selection without reading private operator records."""

    def __init__(self, root: Path) -> None:
        """Bind the test directory and minimal already-validated Release metadata."""

        self.directory = root / "staging/release/20261209T010203Z-777777777777-r43"
        result = self.directory / RELEASE_QUALIFICATION_RESULT_RELATIVE_PATH
        result.parent.mkdir(parents=True)
        result.write_text("{}\n", encoding="utf-8")
        self.intent = SimpleNamespace(
            application_source_revision="7" * 40,
            attachment_revision=43,
            qualification_kind="release",
        )
        self.profile = SimpleNamespace(provider_mode="live", model_mode="openai_live")
        self.preflight = SimpleNamespace(live_requirements=object())
        self.integration = SimpleNamespace(
            platform_source_authority="accepted",
            qualification_status="qualified",
            platform_source_revision="a" * 40,
            integration_bundle_digest="sha256:" + "b" * 64,
        )

    def find_deployment(self, deployment_id: str) -> Path:
        """Resolve only the fixed Release deployment identifier."""

        assert deployment_id == self.directory.name
        return self.directory

    def load_intent(self, directory: Path) -> object:
        """Return the fixed Release intent projection."""

        assert directory == self.directory
        return self.intent

    def load_runtime_profile(self, directory: Path) -> object:
        """Return the fixed complete-live profile projection."""

        assert directory == self.directory
        return self.profile

    def load_preflight_result(self, directory: Path) -> object:
        """Return the fixed live-provider preflight projection."""

        assert directory == self.directory
        return self.preflight

    def load_platform_integration(self, directory: Path) -> object:
        """Return the fixed accepted and qualified Platform source binding."""

        assert directory == self.directory
        return self.integration


def _arguments(store: _Store, tmp_path: Path) -> list[str]:
    """Return one absolute, non-mutating Release CLI invocation."""

    return [
        "--deployment-id",
        store.directory.name,
        "--apps-platform-repository",
        str((tmp_path / "apps-platform").resolve()),
        "--records-root",
        str(tmp_path),
    ]


def test_cli_keeps_expected_and_unexpected_release_failures_bounded(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Return distinct refusal/error codes without leaking an unexpected private detail."""

    monkeypatch.delenv("FA_DEBUG", raising=False)
    store = _Store(tmp_path)
    monkeypatch.setattr(release_qualification, "OperatorRecordStore", lambda _root: store)

    def expected(**kwargs: object) -> object:
        del kwargs
        raise CandidateQualificationError("Release registration changed during qualification")

    monkeypatch.setattr(release_qualification, "qualify_release", expected)
    assert release_qualification.main(_arguments(store, tmp_path)) == 2
    expected_error = capsys.readouterr().err
    assert "Release registration changed during qualification" in expected_error
    assert "diagnostic_id=" not in expected_error

    def unexpected(**kwargs: object) -> object:
        del kwargs
        raise RuntimeError("raw-private-release-detail")

    monkeypatch.setattr(release_qualification, "qualify_release", unexpected)
    assert release_qualification.main(_arguments(store, tmp_path)) == 3
    unexpected_error = capsys.readouterr().err
    assert "raw-private-release-detail" not in unexpected_error
    assert unexpected_error.count("event=unexpected-error") == 1
    assert "diagnostic_id=" in unexpected_error


def test_release_confirmation_displays_exact_public_bindings_without_private_metadata(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Show source, bundle, provider, budget, and mutation scope before approval."""

    requirements = cast(
        LiveProviderRequirements,
        SimpleNamespace(
            model=SimpleNamespace(model="gpt-6.1-sol", request_budget_per_run=10),
            market=SimpleNamespace(provider="massive", request_budget_per_operation=5),
            news=SimpleNamespace(request_budget_per_run=5),
        ),
    )
    monkeypatch.setattr("builtins.input", lambda _prompt: "yes")

    assert release_qualification._confirm(
        deployment_id="20261209T010203Z-777777777777-r43",
        source_revision="7" * 40,
        attachment_revision=43,
        apps_platform_repository=Path("/private/apps-platform"),
        platform_source_revision="a" * 40,
        integration_bundle_digest="sha256:" + "b" * 64,
        live_requirements=requirements,
    )

    output = capsys.readouterr().out
    assert "FINANCE APP PLATFORM RELEASE QUALIFICATION" in output
    assert "Accepted App Platform source revision: " + "a" * 40 in output
    assert "Platform Integration Bundle digest: sha256:" + "b" * 64 in output
    assert "Profile: live/openai_live" in output
    assert "generation rollback/restoration" in output
    assert "account_reference" not in output
    assert "secret" not in output.lower()


def test_cli_preserves_release_interrupt_control_flow(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Never convert an operator interrupt into an unexpected Release diagnostic."""

    store = _Store(tmp_path)
    monkeypatch.setattr(release_qualification, "OperatorRecordStore", lambda _root: store)

    def interrupted(**kwargs: object) -> object:
        del kwargs
        raise KeyboardInterrupt

    monkeypatch.setattr(release_qualification, "qualify_release", interrupted)
    with pytest.raises(KeyboardInterrupt):
        release_qualification.main(_arguments(store, tmp_path))
    assert "event=unexpected-error" not in capsys.readouterr().err
