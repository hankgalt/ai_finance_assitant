"""Finance application-project operator and exact-readback tests."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from ai_finance_assistant.deployment.gcp_project import (
    BOOTSTRAP_SERVICES,
    CommandResult,
    GcpProjectLifecycle,
    ProjectConfiguration,
    ProjectConfigurationError,
    ProjectOperationError,
)

PROJECT_ID = "finance-assistant-staging"
PROJECT_NUMBER = "123456789012"
BILLING_ACCOUNT = "ABCDEF-123456-ABCDEF"
PARENT_ID = "123456789012"
REPO_ROOT = Path(__file__).resolve().parents[2]


def _environment(**overrides: str) -> dict[str, str]:
    values = {
        "FA_GCP_PROJECT_ID": PROJECT_ID,
        "FA_GCP_PROJECT_NUMBER": PROJECT_NUMBER,
        "FA_GCP_PROJECT_NAME": "Finance Assistant Staging",
        "FA_GCP_BILLING_ACCOUNT_ID": BILLING_ACCOUNT,
        "FA_GCP_FOLDER_ID": PARENT_ID,
    }
    values.update(overrides)
    return values


class FakeGcloudRunner:
    """Stateful provider double for project lifecycle behavior."""

    def __init__(
        self,
        *,
        exists: bool = True,
        project_number: str = PROJECT_NUMBER,
        parent: str = f"folders/{PARENT_ID}",
        billing_account: str | None = f"billingAccounts/{BILLING_ACCOUNT}",
        billing_enabled: bool = True,
        services: frozenset[str] = BOOTSTRAP_SERVICES,
    ) -> None:
        self.exists = exists
        self.project_number = project_number
        self.parent = parent
        self.billing_account = billing_account
        self.billing_enabled = billing_enabled
        self.services = services
        self.calls: list[tuple[str, ...]] = []

    def run(self, arguments: Sequence[str]) -> CommandResult:
        command = tuple(arguments)
        self.calls.append(command)
        if command[:2] == ("projects", "describe"):
            if not self.exists:
                return CommandResult(1, "", "NOT_FOUND: project does not exist")
            parent_kind, parent_id = self.parent.split("/", maxsplit=1)
            parent_type = "folder" if parent_kind == "folders" else "organization"
            return CommandResult(
                0,
                json.dumps(
                    {
                        "projectId": PROJECT_ID,
                        "projectNumber": self.project_number,
                        "lifecycleState": "ACTIVE",
                        "parent": {"type": parent_type, "id": parent_id},
                    }
                ),
                "",
            )
        if command[:3] == ("billing", "projects", "describe"):
            document: dict[str, object] = {"billingEnabled": self.billing_enabled}
            if self.billing_account is not None:
                document["billingAccountName"] = self.billing_account
            return CommandResult(0, json.dumps(document), "")
        if command[:2] == ("services", "list"):
            return CommandResult(
                0,
                json.dumps(
                    [
                        {"name": f"projects/{PROJECT_NUMBER}/services/{service}"}
                        for service in sorted(self.services)
                    ]
                ),
                "",
            )
        if command[:2] == ("projects", "create"):
            self.exists = True
            return CommandResult(0, "", "")
        if command[:3] == ("billing", "projects", "link"):
            self.billing_enabled = True
            self.billing_account = f"billingAccounts/{BILLING_ACCOUNT}"
            return CommandResult(0, "", "")
        if command[:2] == ("services", "enable"):
            self.services = BOOTSTRAP_SERVICES
            return CommandResult(0, "", "")
        raise AssertionError(f"unexpected fake gcloud command: {command}")


def _configuration(
    environment: Mapping[str, str] | None = None,
    *,
    require_number: bool = True,
    require_name: bool = True,
) -> ProjectConfiguration:
    return ProjectConfiguration.from_environment(
        environment or _environment(),
        require_number=require_number,
        require_name=require_name,
    )


def test_project_configuration_requires_exact_id_number_billing_and_one_parent() -> None:
    with pytest.raises(ProjectConfigurationError, match="FA_GCP_PROJECT_ID"):
        _configuration(_environment(FA_GCP_PROJECT_ID=""))
    with pytest.raises(ProjectConfigurationError, match="FA_GCP_PROJECT_NUMBER"):
        _configuration(_environment(FA_GCP_PROJECT_NUMBER=""))
    with pytest.raises(ProjectConfigurationError, match="FA_GCP_BILLING_ACCOUNT_ID"):
        _configuration(_environment(FA_GCP_BILLING_ACCOUNT_ID="billingAccounts/invalid"))
    with pytest.raises(ProjectConfigurationError, match="exactly one"):
        _configuration(_environment(FA_GCP_ORGANIZATION_ID="987654321098"))


def test_read_only_check_requires_matching_project_identity_and_posture() -> None:
    runner = FakeGcloudRunner()
    result = GcpProjectLifecycle(runner).check(_configuration(require_name=False))

    assert result.outcome == "verified"
    assert result.readback.project_id == PROJECT_ID
    assert result.readback.project_number == PROJECT_NUMBER
    assert not any(
        call[:2] in {("projects", "create"), ("services", "enable")} for call in runner.calls
    )


def test_read_only_check_rejects_project_number_mismatch() -> None:
    runner = FakeGcloudRunner(project_number="999999999999")

    with pytest.raises(ProjectOperationError, match="project number readback mismatch"):
        GcpProjectLifecycle(runner).check(_configuration(require_name=False))


def test_bootstrap_creates_missing_project_and_returns_provider_number() -> None:
    runner = FakeGcloudRunner(
        exists=False,
        billing_account=None,
        billing_enabled=False,
        services=frozenset(),
    )
    environment = _environment(FA_GCP_PROJECT_NUMBER="")
    configuration = _configuration(environment, require_number=False)
    prompts: list[str] = []

    def approve(prompt: str) -> bool:
        prompts.append(prompt)
        return True

    result = GcpProjectLifecycle(runner).bootstrap(
        configuration,
        confirm=approve,
    )

    assert result.outcome == "bootstrapped"
    assert result.readback.project_number == PROJECT_NUMBER
    assert len(prompts) == 1
    assert (
        "projects",
        "create",
        PROJECT_ID,
        f"--folder={PARENT_ID}",
        "--name=Finance Assistant Staging",
    ) in runner.calls
    assert any(call[:3] == ("billing", "projects", "link") for call in runner.calls)
    assert any(call[:2] == ("services", "enable") for call in runner.calls)


def test_bootstrap_is_unchanged_when_exact_readback_is_already_complete() -> None:
    runner = FakeGcloudRunner()
    result = GcpProjectLifecycle(runner).bootstrap(
        _configuration(),
        confirm=lambda _prompt: pytest.fail("unchanged bootstrap must not request approval"),
    )

    assert result.outcome == "unchanged"
    assert len(runner.calls) == 3


def test_bootstrap_refuses_wrong_existing_parent_before_any_mutation() -> None:
    runner = FakeGcloudRunner(parent="folders/999999999999")

    with pytest.raises(ProjectOperationError, match="different parent"):
        GcpProjectLifecycle(runner).bootstrap(_configuration(), confirm=lambda _prompt: True)

    assert not any(
        call[:2] in {("projects", "create"), ("services", "enable")}
        or call[:3] == ("billing", "projects", "link")
        for call in runner.calls
    )


def test_bootstrap_refuses_when_operator_declines_mutation() -> None:
    runner = FakeGcloudRunner(
        billing_account=None,
        billing_enabled=False,
        services=frozenset(),
    )

    with pytest.raises(ProjectOperationError, match="was not approved"):
        GcpProjectLifecycle(runner).bootstrap(_configuration(), confirm=lambda _prompt: False)

    assert len(runner.calls) == 3


def test_active_infrastructure_contains_no_former_project_identifier() -> None:
    active_paths = [
        REPO_ROOT / ".env.example",
        REPO_ROOT / ".github/workflows",
        REPO_ROOT / "infrastructure/terraform",
    ]
    findings: list[str] = []
    for root in active_paths:
        paths = [root] if root.is_file() else sorted(root.rglob("*"))
        for path in paths:
            if not path.is_file() or ".terraform" in path.parts or path.suffix == ".tfplan":
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            if "comfforts-369117" in text or "730340912967" in text:
                findings.append(str(path.relative_to(REPO_ROOT)))

    assert findings == []


def test_makefile_exposes_explicit_project_bootstrap_and_check() -> None:
    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")

    assert "gcp-project-bootstrap:" in makefile
    assert "gcp_project_cli bootstrap" in makefile
    assert "gcp-project-check:" in makefile
    assert "gcp_project_cli check" in makefile
