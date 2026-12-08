"""M12-W5 durable live-provider capability activation tests."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

import pytest

from finance_assistant_infrastructure import capability_activation
from finance_assistant_infrastructure.attachments import FinanceMigrationReadback
from finance_assistant_infrastructure.candidate_preflight import _requirements_from_configuration
from finance_assistant_infrastructure.capability_activation import (
    CapabilityActivationError,
    activate_live_provider_capability,
    resolve_enabled_secret_version,
)
from finance_assistant_infrastructure.deployment_profile import (
    DeploymentProfileEffects,
    DeploymentProfilePreflightResult,
    LiveProviderConfiguration,
    SecretVersionCheck,
    SecretVersionSelection,
)
from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.gcp_project import CommandResult
from finance_assistant_infrastructure.integration_input import document_digest
from finance_assistant_infrastructure.operator_diagnostics import OperatorDiagnostics
from finance_assistant_infrastructure.operator_records import (
    LIVE_PROVIDER_CAPABILITY_ACTIVATION_RELATIVE_PATH,
    MIGRATION_READBACK_RELATIVE_PATH,
    REPO_ROOT,
    OperatorRecordError,
    OperatorRecordStore,
    RepositoryState,
    TerraformOutputRecord,
    build_deployment_intent,
    build_runtime_profile,
    file_digest,
)

REVISION = "a" * 40
PROJECT_ID = "finance-app-staging"
PROJECT_NUMBER = "123456789012"
IMAGE = f"us-west1-docker.pkg.dev/{PROJECT_ID}/finance-containers/backend@sha256:" + "b" * 64
ACTIVATED_AT = datetime(2026, 12, 6, 21, 30, tzinfo=UTC)
CONFIGURATION_PATH = REPO_ROOT / "contracts/deployment/live-provider-configuration.v1.json"
POLICY_PATH = REPO_ROOT / "docs/policies/provider_activation.md"


def _digest(path: Path) -> str:
    """Return one exact repository-file digest without mutation."""

    return f"sha256:{hashlib.sha256(path.read_bytes()).hexdigest()}"


def _write_private(path: Path, document: object) -> None:
    """Write one owner-private synthetic operator input for a temporary transaction."""

    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    path.chmod(0o600)


class MetadataRunner:
    """Return metadata-only version list/description results for three synthetic secrets."""

    def __init__(
        self,
        versions: dict[str, list[str]],
        *,
        resource_project: str | None = None,
    ) -> None:
        """Configure enabled versions and the provider-returned project selector.

        ``resource_project`` models GCP's accepted project-ID and canonical project-number resource
        names. The runner retains only synthetic metadata and performs no provider access or
        mutation.
        """

        self.versions = versions
        self.resource_project = resource_project
        self.calls: list[tuple[str, ...]] = []

    def run(self, arguments: Sequence[str]) -> CommandResult:
        """Return exact names/states plus a sentinel that production output must never reflect."""

        command = tuple(arguments)
        self.calls.append(command)
        project_id = command[command.index("--project") + 1]
        if command[:3] == ("secrets", "versions", "list"):
            secret_id = command[3]
            resource_project = self.resource_project or project_id
            document = [
                {
                    "name": f"projects/{resource_project}/secrets/{secret_id}/versions/{version}",
                    "state": "ENABLED",
                    "provider_private_payload": "must-never-be-reflected",
                }
                for version in self.versions[secret_id]
            ]
            return CommandResult(0, json.dumps(document), "")
        if command[:3] == ("secrets", "versions", "describe"):
            version = command[3]
            secret_id = command[command.index("--secret") + 1]
            resource_project = self.resource_project or project_id
            state = "ENABLED" if version in self.versions[secret_id] else "DISABLED"
            return CommandResult(
                0,
                json.dumps(
                    {
                        "name": (
                            f"projects/{resource_project}/secrets/{secret_id}/versions/{version}"
                        ),
                        "state": state,
                        "provider_private_payload": "must-never-be-reflected",
                    }
                ),
                "",
            )
        raise AssertionError(f"unexpected metadata command: {command}")


class MaterializingRunner(MetadataRunner):
    """Expose no version on the first list and one enabled version after the operator pause."""

    def __init__(self, secret_id: str) -> None:
        super().__init__({secret_id: []})
        self.secret_id = secret_id
        self.list_count = 0

    def run(self, arguments: Sequence[str]) -> CommandResult:
        command = tuple(arguments)
        if command[:3] == ("secrets", "versions", "list"):
            self.list_count += 1
            if self.list_count == 2:
                self.versions[self.secret_id] = ["7"]
        return super().run(arguments)


def _live_transaction(
    tmp_path: Path,
    *,
    preselected_versions: bool = False,
) -> tuple[OperatorRecordStore, str, Path, LiveProviderConfiguration]:
    """Create one complete local live transaction through successful migration."""

    configuration = LiveProviderConfiguration.model_validate_json(CONFIGURATION_PATH.read_bytes())
    model_version = "1" if preselected_versions else None
    market_version = "2" if preselected_versions else None
    news_version = "3" if preselected_versions else None
    requirements = _requirements_from_configuration(
        configuration=configuration,
        reviewed_at=datetime(2026, 12, 6, 20, 0, tzinfo=UTC),
        model_secret=SecretVersionSelection(
            secret_id=configuration.secrets.model_secret_id,
            version=model_version,
        ),
        market_secret=SecretVersionSelection(
            secret_id=configuration.secrets.market_secret_id,
            version=market_version,
        ),
        news_secret=SecretVersionSelection(
            secret_id=configuration.secrets.news_secret_id,
            version=news_version,
        ),
    )
    checks = tuple(
        SecretVersionCheck(
            provider=provider,
            secret_id=secret_id,
            version=version,
            status="enabled" if version is not None else "not_materialized",
        )
        for provider, secret_id, version in (
            ("openai", requirements.model.secret.secret_id, model_version),
            (requirements.market.provider, requirements.market.secret.secret_id, market_version),
            ("tavily", requirements.news.secret.secret_id, news_version),
        )
    )
    preflight = DeploymentProfilePreflightResult(
        qualification_kind="candidate",
        application_source_revision=REVISION,
        project_id=PROJECT_ID,
        project_number=PROJECT_NUMBER,
        provider_mode="live",
        model_mode="openai_live",
        resolution_source="environment",
        live_requirements=requirements,
        predecessor_activation_digest="sha256:" + "c" * 64,
        predecessor_deployment_id="20261205T070416Z-ab52a1bfca82-r35",
        predecessor_source_revision="d" * 40,
        secret_version_checks=checks,
        effects=DeploymentProfileEffects(
            foundation_secret_metadata="create_or_reuse_three_provider_secrets",
            runtime_secret_bindings="attach_three_exact_numeric_versions",
            backend_secret_accessor_iam="grant_three_selected_secrets",
            provider_runtime_configuration="complete_live",
        ),
        provider_policy_digest=_digest(POLICY_PATH),
        live_provider_configuration_digest=_digest(CONFIGURATION_PATH),
        resolved_at=datetime(2026, 12, 6, 20, 0, tzinfo=UTC),
    )
    profile = build_runtime_profile(
        qualification_kind="candidate",
        runtime_overrides={},
        preflight_result=preflight,
        preflight_result_digest=document_digest(preflight),
    )
    intent = build_deployment_intent(
        qualification_kind="candidate",
        repository_state=RepositoryState(
            revision=REVISION,
            branch="feat/platform-adoption-qualification",
            clean=True,
            pushed=True,
        ),
        project_id=PROJECT_ID,
        project_number=PROJECT_NUMBER,
        authenticated_gcloud_account="finance-operator@example.com",
        previous_attachment_revision=35,
        runtime_profile=profile,
        approved_at=datetime(2026, 12, 6, 20, 5, tzinfo=UTC),
        preflight_result=preflight,
    )
    records_root = tmp_path / "operator-records"
    store = OperatorRecordStore(records_root)
    directory = store.write_intent(intent, profile, preflight)
    live_provider_secrets = {
        "model": {
            "resource_name": (
                f"projects/{PROJECT_NUMBER}/secrets/{requirements.model.secret.secret_id}"
            ),
            "secret_id": requirements.model.secret.secret_id,
            "replication_region": "us-west1",
        },
        "market": {
            "resource_name": (
                f"projects/{PROJECT_NUMBER}/secrets/{requirements.market.secret.secret_id}"
            ),
            "secret_id": requirements.market.secret.secret_id,
            "replication_region": "us-west1",
        },
        "news": {
            "resource_name": (
                f"projects/{PROJECT_NUMBER}/secrets/{requirements.news.secret.secret_id}"
            ),
            "secret_id": requirements.news.secret.secret_id,
            "replication_region": "us-west1",
        },
    }
    foundation_output_path = directory / "terraform/foundation/output.json"
    _write_private(
        foundation_output_path,
        {
            "foundation": {
                "sensitive": False,
                "type": ["object", {}],
                "value": {"live_provider_secrets": live_provider_secrets},
            }
        },
    )
    foundation_record = TerraformOutputRecord(
        deployment_id=intent.deployment_id,
        plan_kind="foundation",
        apply_record_digest="sha256:" + "e" * 64,
        output_digest=file_digest(foundation_output_path, "foundation Terraform output"),
        recorded_at=datetime(2026, 12, 6, 20, 30, tzinfo=UTC),
    )
    _write_private(
        directory / "records/foundation-output.v1.json",
        foundation_record.model_dump(mode="json"),
    )
    migration = FinanceMigrationReadback(
        contract_version=1,
        document_kind="finance-migration-readback",
        project_id=PROJECT_ID,
        project_number=PROJECT_NUMBER,
        region="us-west1",
        deployment_stage="qualification",
        application_source_revision=REVISION,
        backend_image=IMAGE,
        database_privilege_result_digest="sha256:" + "f" * 64,
        job_name="aifa-staging-migrate",
        execution_name="aifa-staging-migrate-abc12",
        schema_version=6,
        status="succeeded",
        observed_at=datetime(2026, 12, 6, 21, 0, tzinfo=UTC),
    )
    _write_private(
        directory / MIGRATION_READBACK_RELATIVE_PATH,
        migration.model_dump(mode="json"),
    )
    return store, intent.deployment_id, directory, configuration


def _yes_prompts(prompts: list[str]) -> Callable[[str], str]:
    """Return one adapter that records every bounded prompt and approves it."""

    def approve(prompt: str) -> str:
        prompts.append(prompt)
        return "yes"

    return approve


def test_first_install_pauses_for_direct_secret_manager_entry_without_accepting_payload(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Recheck metadata once after an operator performs the external payload-entry step."""

    secret_id = "aifa-staging-openai-api-key"
    runner = MaterializingRunner(secret_id)
    prompts: list[str] = []
    opened_urls: list[str] = []

    def open_browser(url: str) -> bool:
        opened_urls.append(url)
        return True

    version = resolve_enabled_secret_version(
        provider="openai",
        secret_id=secret_id,
        preselected_version=None,
        project_id=PROJECT_ID,
        project_number=PROJECT_NUMBER,
        runner=runner,
        prompt=_yes_prompts(prompts),
        open_browser=open_browser,
        diagnostics=OperatorDiagnostics("capability-activation"),
    )

    captured = capsys.readouterr()
    assert version == "7"
    assert runner.list_count == 2
    assert prompts == [
        "Open the exact openai GCP Secret Manager versions page in your browser? [y/N] ",
        "Continue after creating an enabled openai Secret Manager version? [y/N] ",
    ]
    assert opened_urls == [
        "https://console.cloud.google.com/security/secret-manager/secret/"
        f"{secret_id}/versions?project={PROJECT_ID}"
    ]
    assert "do not paste it into this process" in captured.err
    assert secret_id not in captured.err
    assert all("access" not in call and "add" not in call for call in runner.calls)
    assert runner.calls[0][:4] == ("secrets", "versions", "list", secret_id)
    assert "--secret" not in runner.calls[0]
    assert runner.calls[-1][:4] == ("secrets", "versions", "describe", "7")
    assert runner.calls[-1][4:6] == ("--secret", secret_id)


def test_first_install_requires_console_approval_and_a_successful_browser_open() -> None:
    """Refuse before metadata recheck when the exact console handoff is not completed."""

    secret_id = "aifa-staging-openai-api-key"
    declined_runner = MaterializingRunner(secret_id)
    with pytest.raises(CapabilityActivationError, match="opening was not approved"):
        resolve_enabled_secret_version(
            provider="openai",
            secret_id=secret_id,
            preselected_version=None,
            project_id=PROJECT_ID,
            project_number=PROJECT_NUMBER,
            runner=declined_runner,
            prompt=lambda _: "no",
            open_browser=lambda _: pytest.fail("declined approval must not open a browser"),
            diagnostics=OperatorDiagnostics("capability-activation"),
        )
    assert declined_runner.list_count == 1

    failed_runner = MaterializingRunner(secret_id)
    prompts: list[str] = []
    with pytest.raises(CapabilityActivationError, match="could not be opened"):
        resolve_enabled_secret_version(
            provider="openai",
            secret_id=secret_id,
            preselected_version=None,
            project_id=PROJECT_ID,
            project_number=PROJECT_NUMBER,
            runner=failed_runner,
            prompt=_yes_prompts(prompts),
            open_browser=lambda _: False,
            diagnostics=OperatorDiagnostics("capability-activation"),
        )
    assert len(prompts) == 1
    assert failed_runner.list_count == 1


def test_browser_adapter_records_an_unexpected_error_at_its_boundary(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Record a browser dependency exception once without reflecting its private detail."""

    def fail(_url: str) -> bool:
        raise RuntimeError("private browser failure")

    monkeypatch.setattr("webbrowser.open", fail)
    diagnostics = OperatorDiagnostics(
        "capability-activation",
        diagnostic_id_factory=lambda: "7" * 32,
    )

    with pytest.raises(UnexpectedInfrastructureError) as raised:
        capability_activation._open_browser("https://console.cloud.google.com", diagnostics)

    assert isinstance(raised.value.__cause__, RuntimeError)
    output = capsys.readouterr().err
    assert output.count("event=unexpected-error") == 1
    assert "private browser failure" not in output


def test_activation_records_a_newly_materialized_exact_version(
    tmp_path: Path,
) -> None:
    """Bind the post-console numeric version only in the final immutable activation record."""

    store, deployment_id, directory, configuration = _live_transaction(tmp_path)
    model_secret_id = configuration.secrets.model_secret_id

    class FirstInstallRunner(MetadataRunner):
        """Materialize the model version only after the approved console pause."""

        def __init__(self) -> None:
            super().__init__(
                {
                    model_secret_id: [],
                    configuration.secrets.market_secret_id: ["2"],
                    configuration.secrets.news_secret_id: ["3"],
                }
            )
            self.model_list_count = 0

        def run(self, arguments: Sequence[str]) -> CommandResult:
            """Expose model version 7 on the second metadata list and delegate all readback."""

            command = tuple(arguments)
            if command[:4] == ("secrets", "versions", "list", model_secret_id):
                self.model_list_count += 1
                if self.model_list_count == 2:
                    self.versions[model_secret_id] = ["7"]
            return super().run(arguments)

    runner = FirstInstallRunner()
    prompts: list[str] = []
    opened_urls: list[str] = []

    def open_browser(url: str) -> bool:
        opened_urls.append(url)
        return True

    result = activate_live_provider_capability(
        store=store,
        deployment_id=deployment_id,
        runner=runner,
        prompt=_yes_prompts(prompts),
        open_browser=open_browser,
        diagnostics=OperatorDiagnostics("capability-activation"),
        clock=lambda: ACTIVATED_AT,
    )

    assert result.outcome == "created"
    assert result.record is not None
    assert result.record.model_secret.version == "7"
    assert runner.model_list_count == 2
    assert len(opened_urls) == 1
    assert prompts[-1] == "Create this live-provider capability activation record? [y/N] "
    assert store.load_live_provider_capability_activation(directory) == result.record


def test_version_selection_requires_an_enabled_exact_choice() -> None:
    """Keep ambiguous enabled metadata behind one positive numeric operator selection."""

    secret_id = "aifa-staging-tavily-api-key"
    runner = MetadataRunner({secret_id: ["1", "3"]})
    prompts: list[str] = []

    def select_latest(prompt: str) -> str:
        prompts.append(prompt)
        return "3"

    version = resolve_enabled_secret_version(
        provider="tavily",
        secret_id=secret_id,
        preselected_version=None,
        project_id=PROJECT_ID,
        project_number=PROJECT_NUMBER,
        runner=runner,
        prompt=select_latest,
        open_browser=lambda _: pytest.fail("existing versions must not open a browser"),
        diagnostics=OperatorDiagnostics("capability-activation"),
    )

    assert version == "3"
    assert prompts == ["Select enabled tavily secret version (1, 3): "]
    with pytest.raises(CapabilityActivationError, match="not enabled"):
        resolve_enabled_secret_version(
            provider="tavily",
            secret_id=secret_id,
            preselected_version="2",
            project_id=PROJECT_ID,
            project_number=PROJECT_NUMBER,
            runner=runner,
            prompt=lambda _: pytest.fail("preselected version must not prompt"),
            open_browser=lambda _: pytest.fail("preselected version must not open a browser"),
            diagnostics=OperatorDiagnostics("capability-activation"),
        )


def test_activation_writes_one_private_payload_free_record_and_reuses_it(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Bind policy, foundation, migration, versions, and rights without runtime effects."""

    store, deployment_id, directory, configuration = _live_transaction(tmp_path)
    versions = {
        configuration.secrets.model_secret_id: ["1"],
        configuration.secrets.market_secret_id: ["2"],
        configuration.secrets.news_secret_id: ["3"],
    }
    runner = MetadataRunner(versions, resource_project=PROJECT_NUMBER)
    prompts: list[str] = []

    created = activate_live_provider_capability(
        store=store,
        deployment_id=deployment_id,
        runner=runner,
        prompt=_yes_prompts(prompts),
        diagnostics=OperatorDiagnostics("capability-activation"),
        clock=lambda: ACTIVATED_AT,
    )

    captured = capsys.readouterr()
    path = directory / LIVE_PROVIDER_CAPABILITY_ACTIVATION_RELATIVE_PATH
    assert created.outcome == "created"
    assert created.record is not None
    assert path.stat().st_mode & 0o777 == 0o600
    assert store.load_live_provider_capability_activation(directory) == created.record
    assert created.record.runtime_bindings_created is False
    assert created.record.runtime_iam_grants_created is False
    assert created.record.secret_payloads_recorded is False
    assert created.record.provider_payloads_recorded is False
    assert [created.record.model_secret.version, created.record.market_secret.version] == [
        "1",
        "2",
    ]
    assert created.record.news_secret.version == "3"
    assert len(prompts) == 4
    assert "LIVE PROVIDER CAPABILITY ACTIVATION REVIEW" in captured.err
    for protected_value in (
        configuration.model.account_reference,
        configuration.market.account_reference,
        configuration.news.account_reference,
        configuration.secrets.model_secret_id,
        configuration.secrets.market_secret_id,
        configuration.secrets.news_secret_id,
        '"version": "1"',
        '"version": "2"',
        '"version": "3"',
    ):
        assert protected_value not in captured.err
    assert "must-never-be-reflected" not in captured.err
    assert "must-never-be-reflected" not in path.read_text(encoding="utf-8")
    assert all("access" not in call and "add" not in call for call in runner.calls)

    existing_calls = len(runner.calls)
    unchanged = activate_live_provider_capability(
        store=store,
        deployment_id=deployment_id,
        runner=runner,
        prompt=lambda _: pytest.fail("an exact existing activation must not prompt"),
        diagnostics=OperatorDiagnostics("capability-activation"),
    )
    assert unchanged.outcome == "unchanged"
    assert unchanged.record == created.record
    assert len(runner.calls) == existing_calls + 3
    assert all(call[:3] == ("secrets", "versions", "describe") for call in runner.calls[-3:])


def test_activation_refuses_missing_migration_and_preselected_version_drift(
    tmp_path: Path,
) -> None:
    """Fail closed before record creation when local or provider prerequisites drift."""

    store, deployment_id, directory, configuration = _live_transaction(
        tmp_path,
        preselected_versions=True,
    )
    migration_path = directory / MIGRATION_READBACK_RELATIVE_PATH
    migration_path.rename(directory / "migration/readback.missing.json")
    runner = MetadataRunner(
        {
            configuration.secrets.model_secret_id: ["9"],
            configuration.secrets.market_secret_id: ["2"],
            configuration.secrets.news_secret_id: ["3"],
        }
    )
    with pytest.raises(OperatorRecordError, match="migration readback"):
        activate_live_provider_capability(
            store=store,
            deployment_id=deployment_id,
            runner=runner,
            prompt=lambda _: "yes",
            diagnostics=OperatorDiagnostics("capability-activation"),
        )
    migration_path.parent.joinpath("readback.missing.json").rename(migration_path)
    with pytest.raises(CapabilityActivationError, match="not enabled"):
        activate_live_provider_capability(
            store=store,
            deployment_id=deployment_id,
            runner=runner,
            prompt=lambda _: "yes",
            diagnostics=OperatorDiagnostics("capability-activation"),
        )
    assert not (directory / LIVE_PROVIDER_CAPABILITY_ACTIVATION_RELATIVE_PATH).exists()


def test_credential_free_transaction_skips_without_provider_access(tmp_path: Path) -> None:
    """Keep the shared deployment-preparation sequence unchanged for credential-free intent."""

    profile = build_runtime_profile(qualification_kind="candidate", runtime_overrides={})
    intent = build_deployment_intent(
        qualification_kind="candidate",
        repository_state=RepositoryState(
            revision=REVISION,
            branch="feat/platform-adoption-qualification",
            clean=True,
            pushed=True,
        ),
        project_id=PROJECT_ID,
        project_number=PROJECT_NUMBER,
        authenticated_gcloud_account="finance-operator@example.com",
        previous_attachment_revision=None,
        runtime_profile=profile,
        approved_at=ACTIVATED_AT,
    )
    store = OperatorRecordStore(tmp_path / "operator-records")
    store.write_intent(intent, profile)

    class RefusingRunner:
        def run(self, arguments: Sequence[str]) -> CommandResult:
            del arguments
            raise AssertionError("credential-free capability step must not access a provider")

    result = activate_live_provider_capability(
        store=store,
        deployment_id=intent.deployment_id,
        runner=RefusingRunner(),
        prompt=lambda _: pytest.fail("credential-free capability step must not prompt"),
        diagnostics=OperatorDiagnostics("capability-activation"),
    )

    assert result.outcome == "skipped"
    assert result.record is None


def test_public_operator_record_schema_includes_closed_capability_activation() -> None:
    """Keep the public JSON schema synchronized with the checkpoint-4 record model."""

    schema = json.loads(
        (
            REPO_ROOT / "contracts/deployment/finance-deployment-operator-records.v1.schema.json"
        ).read_text(encoding="utf-8")
    )
    assert {"$ref": "#/$defs/live_provider_capability_activation"} in schema["oneOf"]
    activation = schema["$defs"]["live_provider_capability_activation"]
    assert activation["properties"]["runtime_bindings_created"] == {"const": False}
    assert activation["properties"]["runtime_iam_grants_created"] == {"const": False}
    assert activation["properties"]["secret_payloads_recorded"] == {"const": False}


def test_cli_keeps_expected_and_unexpected_failures_bounded(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Return distinct normal-mode failure codes without leaking unclassified detail."""

    monkeypatch.delenv("FA_DEBUG", raising=False)

    def expected(**kwargs: object) -> capability_activation.CapabilityActivationResult:
        del kwargs
        raise CapabilityActivationError("selected Secret Manager version is not enabled")

    monkeypatch.setattr(capability_activation, "activate_live_provider_capability", expected)
    assert (
        capability_activation.main(["--deployment-id", "invalid", "--records-root", str(tmp_path)])
        == 2
    )
    expected_error = capsys.readouterr().err
    assert "selected Secret Manager version is not enabled" in expected_error
    assert "diagnostic_id=" not in expected_error

    def unexpected(**kwargs: object) -> capability_activation.CapabilityActivationResult:
        del kwargs
        raise RuntimeError("raw-private-provider-detail")

    monkeypatch.setattr(capability_activation, "activate_live_provider_capability", unexpected)
    assert (
        capability_activation.main(["--deployment-id", "invalid", "--records-root", str(tmp_path)])
        == 1
    )
    unexpected_error = capsys.readouterr().err
    assert "raw-private-provider-detail" not in unexpected_error
    assert "diagnostic_id=" in unexpected_error
