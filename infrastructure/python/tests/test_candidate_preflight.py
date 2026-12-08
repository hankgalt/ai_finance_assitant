"""Exact-source App Platform Candidate and Release preflight tests."""

from __future__ import annotations

import hashlib
import io
import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import pytest

from finance_assistant_infrastructure import candidate_preflight
from finance_assistant_infrastructure.application_activation import (
    ApplicationActivationResult,
)
from finance_assistant_infrastructure.candidate_preflight import (
    DEFAULT_LIVE_PROVIDER_CONFIGURATION_FILE,
    CandidatePreflightError,
    CandidatePreflightResult,
    GhCommandRunner,
    SubprocessSourceRevisionVerifier,
    run_candidate_preflight,
)
from finance_assistant_infrastructure.deployment_profile import (
    ApplicationActivationRecord,
    DeploymentProfileEffects,
    DeploymentProfilePreflightResult,
    LiveProviderConfiguration,
    ResolvedDeploymentProfile,
)
from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.gcp_project import (
    BOOTSTRAP_SERVICES,
    CommandResult,
    ProjectOperationError,
    cloud_run_service_agent_email,
)
from finance_assistant_infrastructure.operator_diagnostics import OperatorDiagnostics
from finance_assistant_infrastructure.operator_records import (
    QualificationKind,
    RepositoryState,
    SubprocessGitRunner,
)

PROJECT_ID = "finance-assistant-staging"
PROJECT_NUMBER = "123456789012"
BILLING_ACCOUNT = "ABCDEF-123456-ABCDEF"
PARENT_ID = "123456789012"
REVISION = "5" * 40
DIAGNOSTIC_ID = "b" * 32
POLICY_DIGEST = "sha256:" + "c" * 64
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
PREDECESSOR_DEPLOYMENT_ID = "20261205T070416Z-ab52a1bfca82-r35"


def test_default_live_configuration_comes_from_version_controlled_deployment_contracts() -> None:
    """Keep Stage 1 independent of unchecked operator-record configuration."""

    assert DEFAULT_LIVE_PROVIDER_CONFIGURATION_FILE == (
        REPOSITORY_ROOT / "contracts/deployment/live-provider-configuration.v1.json"
    )


@pytest.fixture(autouse=True)
def _clear_deployment_profile_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep profile tests independent of operator-exported deployment selectors."""

    for key in (
        "AIFA_PROVIDER_MODE",
        "AIFA_MODEL_PROVIDER",
        "AIFA_MODEL_MODE",
        "AIFA_MODEL",
        "AIFA_PREDECESSOR_DEPLOYMENT_ID",
        "AIFA_OPENAI_SECRET_VERSION",
        "AIFA_MARKET_SECRET_VERSION",
        "AIFA_NEWS_SECRET_VERSION",
    ):
        monkeypatch.delenv(key, raising=False)


def _project_environment() -> dict[str, str]:
    """Return one exact synthetic Finance project selection."""

    return {
        "FA_GCP_PROJECT_ID": PROJECT_ID,
        "FA_GCP_PROJECT_NUMBER": PROJECT_NUMBER,
        "FA_GCP_BILLING_ACCOUNT_ID": BILLING_ACCOUNT,
        "FA_GCP_FOLDER_ID": PARENT_ID,
    }


def _credential_free_profile() -> ResolvedDeploymentProfile:
    """Return one explicitly selected credential-free deployment profile."""

    return ResolvedDeploymentProfile(
        provider_mode="credential_free",
        model_mode="credential_free",
        resolution_source="environment",
    )


def _credential_free_profile_result() -> DeploymentProfilePreflightResult:
    """Return one bounded successful credential-free Stage 1 result."""

    return DeploymentProfilePreflightResult(
        qualification_kind="dirty",
        application_source_revision=REVISION,
        source_snapshot_digest="sha256:" + "a" * 64,
        project_id=PROJECT_ID,
        project_number=PROJECT_NUMBER,
        provider_mode="credential_free",
        model_mode="credential_free",
        resolution_source="environment",
        effects=DeploymentProfileEffects(
            foundation_secret_metadata="create_or_reuse_three_provider_secrets",
            runtime_secret_bindings="none",
            backend_secret_accessor_iam="none",
            provider_runtime_configuration="credential_free",
        ),
        provider_policy_digest=POLICY_DIGEST,
        resolved_at=datetime(2026, 12, 6, 12, 0, tzinfo=UTC),
    )


class FakeGitRunner:
    """Return deterministic local repository and upstream state."""

    def __init__(
        self,
        branch: str,
        *,
        dirty: bool = False,
        upstream: str = REVISION,
    ) -> None:
        self.branch = branch
        self.dirty = dirty
        self.upstream = upstream

    def run(self, arguments: Sequence[str], *, cwd: Path) -> str:
        """Return the requested synthetic Git fact without external access."""

        del cwd
        responses = {
            ("rev-parse", "HEAD"): REVISION,
            ("symbolic-ref", "--quiet", "--short", "HEAD"): self.branch,
            ("status", "--porcelain", "--untracked-files=all"): (
                " M infrastructure/python/operator.py" if self.dirty else ""
            ),
            ("rev-parse", "@{upstream}"): self.upstream,
            (
                "diff",
                "--binary",
                "HEAD",
                "--",
                ".",
                ":(exclude)backend/artifacts/knowledge/**",
            ): "local operator change" if self.dirty else "",
            (
                "ls-files",
                "--others",
                "--exclude-standard",
                "-z",
                "--",
                ".",
                ":(exclude)backend/artifacts/knowledge/**",
            ): "",
        }
        return responses[tuple(arguments)]


class FakeGitHubRunner:
    """Model one GitHub CLI authentication status."""

    def __init__(self, returncode: int = 0) -> None:
        self.returncode = returncode
        self.calls: list[tuple[str, ...]] = []

    def run(self, arguments: Sequence[str]) -> CommandResult:
        """Return the selected status and retain the bounded command."""

        self.calls.append(tuple(arguments))
        return CommandResult(self.returncode, "", "synthetic failure")


class FakeGcloudRunner:
    """Return authenticated exact-project readback for preflight."""

    def __init__(
        self,
        *,
        active_project_id: str = PROJECT_ID,
        adc_ready: bool = True,
        project_number: str = PROJECT_NUMBER,
    ) -> None:
        self.active_project_id = active_project_id
        self.adc_ready = adc_ready
        self.project_number = project_number
        self.calls: list[tuple[str, ...]] = []

    def run(self, arguments: Sequence[str]) -> CommandResult:
        """Return one deterministic gcloud response without provider access."""

        command = tuple(arguments)
        self.calls.append(command)
        if command[:2] == ("auth", "list"):
            return CommandResult(
                0,
                json.dumps([{"account": "operator@example.test", "status": "ACTIVE"}]),
                "",
            )
        if command[:3] == ("auth", "application-default", "print-access-token"):
            return CommandResult(
                0 if self.adc_ready else 1, "test-token" if self.adc_ready else "", ""
            )
        if command[:3] == ("config", "get-value", "project"):
            return CommandResult(0, self.active_project_id, "")
        if command[:2] == ("projects", "describe"):
            return CommandResult(
                0,
                json.dumps(
                    {
                        "projectId": PROJECT_ID,
                        "projectNumber": self.project_number,
                        "lifecycleState": "ACTIVE",
                        "parent": {"type": "folder", "id": PARENT_ID},
                    }
                ),
                "",
            )
        if command[:3] == ("billing", "projects", "describe"):
            return CommandResult(
                0,
                json.dumps(
                    {
                        "billingAccountName": f"billingAccounts/{BILLING_ACCOUNT}",
                        "billingEnabled": True,
                    }
                ),
                "",
            )
        if command[:2] == ("services", "list"):
            return CommandResult(
                0,
                json.dumps([{"name": service} for service in sorted(BOOTSTRAP_SERVICES)]),
                "",
            )
        if command[:2] == ("projects", "get-iam-policy"):
            email = cloud_run_service_agent_email(self.project_number)
            return CommandResult(
                0,
                json.dumps(
                    {
                        "bindings": [
                            {
                                "role": "roles/run.serviceAgent",
                                "members": [f"serviceAccount:{email}"],
                            }
                        ]
                    }
                ),
                "",
            )
        raise AssertionError(f"unexpected command: {command}")


class FakeLiveGcloudRunner(FakeGcloudRunner):
    """Extend exact-project readback with metadata-only Secret Manager responses."""

    def __init__(
        self,
        secret_states: dict[str, dict[str, str] | None],
        *,
        resource_project: str = PROJECT_ID,
    ) -> None:
        """Configure synthetic secret states and the provider resource-name project selector."""

        super().__init__()
        self.secret_states = secret_states
        self.resource_project = resource_project

    def run(self, arguments: Sequence[str]) -> CommandResult:
        """Return selected secret metadata without exposing or accepting any payload access."""

        command = tuple(arguments)
        if command[:2] == ("secrets", "list"):
            self.calls.append(command)
            filter_value = command[command.index("--filter") + 1]
            secret_id = filter_value.removeprefix("name=")
            versions = self.secret_states[secret_id]
            name = (
                f"projects/{self.resource_project}/secrets/{secret_id}\n"
                if versions is not None
                else ""
            )
            return CommandResult(0, name, "")
        if command[:3] == ("secrets", "versions", "list"):
            self.calls.append(command)
            secret_id = command[3]
            versions = self.secret_states[secret_id]
            if versions is None:
                raise AssertionError("an absent secret must not receive version-list readback")
            return CommandResult(
                0,
                json.dumps(
                    [
                        {
                            "name": (
                                f"projects/{self.resource_project}/secrets/{secret_id}/versions/"
                                f"{version}"
                            ),
                            "state": state,
                        }
                        for version, state in versions.items()
                        if state == "ENABLED"
                    ]
                ),
                "",
            )
        if command[:3] == ("secrets", "versions", "describe"):
            self.calls.append(command)
            version = command[3]
            secret_id = command[command.index("--secret") + 1]
            versions = self.secret_states[secret_id]
            if versions is None:
                raise AssertionError("an absent secret must not receive version readback")
            state = versions.get(version)
            return CommandResult(
                0,
                json.dumps(
                    {
                        "name": (
                            f"projects/{self.resource_project}/secrets/{secret_id}/versions/"
                            f"{version}"
                        ),
                        "state": state,
                    }
                ),
                "",
            )
        if command[:3] == ("secrets", "versions", "access"):
            raise AssertionError("preflight must never access a secret payload")
        return super().run(arguments)


class FakeSourceRevisionVerifier:
    """Return one deterministic predecessor-source existence result."""

    def __init__(self, exists: bool = True) -> None:
        self.source_exists = exists
        self.calls: list[tuple[str, Path]] = []

    def exists(self, revision: str, *, cwd: Path) -> bool:
        """Record the exact source and repository without external access."""

        self.calls.append((revision, cwd))
        return self.source_exists


def _write_private_json(path: Path, document: object) -> Path:
    """Write one mode-0600 JSON fixture without production filesystem helpers."""

    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    path.chmod(0o600)
    return path


def _live_configuration() -> LiveProviderConfiguration:
    """Return one configuration-only owner-private live-provider baseline."""

    policy_digest = hashlib.sha256(
        (REPOSITORY_ROOT / "docs/policies/provider_activation.md").read_bytes()
    ).hexdigest()
    return LiveProviderConfiguration.model_validate(
        {
            "provider_policy": {
                "path": "docs/policies/provider_activation.md",
                "version": "provider-policy-v6",
                "digest": f"sha256:{policy_digest}",
            },
            "selection": {
                "model": "gpt-6.1-sol",
                "market_provider": "massive",
            },
            "model": {
                "account_reference": "owner-selected API project",
                "usage_tier": "Build",
                "terms_confirmation_required": True,
                "intended_use": "owner_only",
                "real_application_prompts_allowed": True,
                "retrieved_finance_tax_context_allowed": True,
                "portfolio_goal_facts_allowed": True,
                "provider_storage_enabled": False,
                "api_training_opt_in_approved": False,
                "default_abuse_monitoring_retention_accepted": True,
                "outbound_data_policy": "approved_finance_context_only",
                "provider_hard_limit_attestation_required": True,
            },
            "market": {
                "provider": "massive",
                "account_reference": "massive:personal",
                "plan": "Stocks Basic",
                "entitlement": "owner-only end-of-day market data",
                "terms_confirmation_required": True,
                "intended_use": "owner_only",
                "display_policy": "owner_only_no_redistribution",
                "retention_policy": "process_local_cache_only",
                "redistribution_allowed": False,
                "durable_provider_cache_allowed": False,
                "outbound_data_policy": "public_symbols_and_date_ranges_only",
                "overage_enabled": False,
            },
            "news": {
                "account_reference": "tavily:Researcher",
                "plan": "Researcher",
                "entitlement": "owner-only public finance-news discovery",
                "terms_confirmation_required": True,
                "intended_use": "owner_only",
                "display_policy": "owner_only_attributed_links_and_bounded_snippets",
                "retention_policy": "process_local_cache_only",
                "personal_financial_context_allowed": False,
                "generated_answers_enabled": False,
                "raw_content_enabled": False,
                "durable_cache_allowed": False,
                "outbound_data_policy": "public_topics_and_security_symbols_only",
                "source_rights_remain_separate": True,
                "pay_as_you_go_enabled": False,
            },
            "operational_limits": {
                "model_requests_per_run": 10,
                "market_requests_per_operation": 5,
                "market_requests_per_minute": 5,
                "news_requests_per_run": 5,
                "news_requests_per_minute": 10,
                "run_deadline_seconds": 180,
                "model_monthly_usd_hard_limit": 20,
                "market_monthly_usd_hard_limit": 0,
                "news_monthly_credits": 1000,
                "news_monthly_usd_hard_limit": 0,
            },
            "secrets": {
                "metadata_owner": "foundation",
                "payload_owner": "operator",
                "model_secret_id": "aifa-staging-openai-api-key",
                "market_secret_id": "aifa-staging-massive-api-key",
                "news_secret_id": "aifa-staging-tavily-api-key",
            },
            "safety": {
                "current_rights_confirmation_required": True,
                "automatic_fallback_allowed": False,
                "feature_entitlement_status": "not_implemented_out_of_scope",
                "qualification_inherited": False,
                "cloud_state_inherited": False,
            },
            "extraction": {
                "source_path": "contracts/providers/live-mode.v1.json",
                "source_digest": "sha256:" + "b" * 64,
                "scope": "configuration_only",
            },
        }
    )


def _live_profile_inputs(
    tmp_path: Path,
) -> tuple[ResolvedDeploymentProfile, LiveProviderConfiguration, Path]:
    """Create one repository-contract baseline and private discoverable activation fixture."""

    configuration = _live_configuration()
    configuration_path = _write_private_json(
        tmp_path / "contracts/live-provider-configuration.v1.json",
        configuration.model_dump(mode="json"),
    )
    configuration_path.chmod(0o644)
    activation = ApplicationActivationRecord(
        deployment_id=PREDECESSOR_DEPLOYMENT_ID,
        application_source_revision=REVISION,
        qualification_kind="candidate",
        project_id=PROJECT_ID,
        project_number=PROJECT_NUMBER,
        intent_digest="sha256:" + "1" * 64,
        runtime_profile_digest="sha256:" + "2" * 64,
        attachment_readback_digest="sha256:" + "3" * 64,
        handoff_digest="sha256:" + "4" * 64,
        registration_generation=30,
        registration_generation_digest="sha256:" + "5" * 64,
        activated_at=datetime(2026, 12, 5, 8, 0, tzinfo=UTC),
    )
    _write_private_json(
        tmp_path
        / "staging/candidate"
        / activation.deployment_id
        / "records/application-activation.v1.json",
        activation.model_dump(mode="json"),
    )
    return (
        ResolvedDeploymentProfile(
            provider_mode="live",
            model_mode="openai_live",
            resolution_source="environment",
        ),
        configuration,
        configuration_path,
    )


@pytest.mark.parametrize(
    ("qualification_kind", "branch"),
    (("candidate", "feat/app-platform-attachments"), ("release", "main")),
)
def test_preflight_accepts_only_the_branch_for_qualification_kind(
    tmp_path: Path,
    qualification_kind: QualificationKind,
    branch: str,
) -> None:
    """Accept a clean pushed feature Candidate or clean pushed main Release."""

    github = FakeGitHubRunner()
    gcloud = FakeGcloudRunner()
    result = run_candidate_preflight(
        qualification_kind=qualification_kind,
        resolved_profile=_credential_free_profile(),
        project_environment=_project_environment(),
        repository_root=tmp_path,
        git_runner=FakeGitRunner(branch),
        github_runner=github,
        gcloud_runner=gcloud,
    )

    assert result.repository.branch == branch
    assert result.repository.revision == REVISION
    assert result.project_id == PROJECT_ID
    assert result.project_number == PROJECT_NUMBER
    assert github.calls == [("auth", "status")]
    assert ("config", "get-value", "project") in gcloud.calls


@pytest.mark.parametrize(
    ("branch", "dirty", "upstream"),
    (
        ("feat/app-platform-attachments", True, REVISION),
        ("main", False, "6" * 40),
    ),
)
def test_preflight_accepts_dirty_staging_test_without_granting_qualification(
    tmp_path: Path,
    branch: str,
    dirty: bool,
    upstream: str,
) -> None:
    """Accept clean or modified source on any branch without qualification authority."""

    result = run_candidate_preflight(
        qualification_kind="dirty",
        resolved_profile=_credential_free_profile(),
        project_environment=_project_environment(),
        repository_root=tmp_path,
        git_runner=FakeGitRunner(branch, dirty=dirty, upstream=upstream),
        github_runner=FakeGitHubRunner(),
        gcloud_runner=FakeGcloudRunner(),
    )

    assert result.qualification_kind == "dirty"
    assert result.repository.branch == branch
    assert result.repository.clean is not dirty
    assert result.repository.pushed is (upstream == REVISION)
    assert result.repository.source_snapshot_digest is not None


def test_live_preflight_validates_lineage_and_only_secret_metadata(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Bind complete live input and mark only absent containers as foundation prerequisites."""

    _profile, configuration, configuration_path = _live_profile_inputs(tmp_path)
    profile = ResolvedDeploymentProfile(
        provider_mode="live",
        model_provider="openai",
        model_mode="openai_live",
        model="gpt-6.1-sol-override",
        resolution_source="environment",
    )
    states = {
        configuration.secrets.model_secret_id: {"1": "ENABLED"},
        configuration.secrets.market_secret_id: None,
        configuration.secrets.news_secret_id: {"3": "ENABLED"},
    }
    gcloud = FakeLiveGcloudRunner(states, resource_project=PROJECT_NUMBER)
    source = FakeSourceRevisionVerifier()
    prompts: list[str] = []

    def approve(message: str) -> str:
        prompts.append(message)
        return "yes"

    result = run_candidate_preflight(
        qualification_kind="candidate",
        resolved_profile=profile,
        project_environment=_project_environment(),
        deployment_environment={"AIFA_PREDECESSOR_DEPLOYMENT_ID": PREDECESSOR_DEPLOYMENT_ID},
        repository_root=tmp_path,
        records_root=tmp_path,
        live_provider_configuration_file=configuration_path,
        git_runner=FakeGitRunner("feat/app-platform-live-provider"),
        source_verifier=source,
        github_runner=FakeGitHubRunner(),
        gcloud_runner=gcloud,
        prompt=approve,
        clock=lambda: datetime(2026, 12, 6, 14, 0, tzinfo=UTC),
    )

    assert result.profile.provider_mode == "live"
    assert result.profile.model_mode == "openai_live"
    assert result.profile.live_requirements is not None
    assert result.profile.live_requirements.model.model == "gpt-6.1-sol-override"
    assert result.profile.predecessor_deployment_id == PREDECESSOR_DEPLOYMENT_ID
    assert result.profile.predecessor_source_revision == REVISION
    assert [check.status for check in result.profile.secret_version_checks] == [
        "enabled",
        "not_materialized",
        "enabled",
    ]
    assert [check.version for check in result.profile.secret_version_checks] == ["1", None, "3"]
    assert result.profile.live_provider_configuration_digest is not None
    assert prompts == [
        "Confirm these provider accounts, current rights, terms, policies, budgets, and cost "
        "limits? [y/N] "
    ]
    assert source.calls == [(REVISION, tmp_path)]
    assert all("access" not in command[:3] for command in gcloud.calls)
    version_lists = [
        command for command in gcloud.calls if command[:3] == ("secrets", "versions", "list")
    ]
    assert all(command[3] in states and "--secret" not in command for command in version_lists)
    version_descriptions = [
        command for command in gcloud.calls if command[:3] == ("secrets", "versions", "describe")
    ]
    assert all(command[4] == "--secret" for command in version_descriptions)
    rendered = json.dumps(result.profile.model_dump(mode="json"), sort_keys=True)
    assert "api_key" not in rendered
    assert "credential_value" not in rendered

    candidate_preflight._display_profile(result.profile)
    operator_output = capsys.readouterr().err
    assert "Provider credential metadata: openai (enabled; selector configured)" in operator_output
    assert "Provider credential metadata: massive (not_materialized; selector unavailable)" in (
        operator_output
    )
    for protected_value in (
        "owner-selected API project",
        "massive:personal",
        "tavily:Researcher",
        configuration.secrets.model_secret_id,
        configuration.secrets.market_secret_id,
        configuration.secrets.news_secret_id,
        '"version": "1"',
        '"version": "3"',
    ):
        assert protected_value not in operator_output


@pytest.mark.parametrize(
    "configured_id",
    (None, "not-a-deployment-id", "20261205T070416Z-aaaaaaaaaaaa-r99"),
)
def test_live_preflight_prompts_when_the_configured_predecessor_is_unusable(
    tmp_path: Path,
    configured_id: str | None,
) -> None:
    """Fall back to an exact deployment-ID prompt without choosing newest activation state."""

    profile, configuration, configuration_path = _live_profile_inputs(tmp_path)
    gcloud = FakeLiveGcloudRunner(
        {
            configuration.secrets.model_secret_id: {"1": "ENABLED"},
            configuration.secrets.market_secret_id: None,
            configuration.secrets.news_secret_id: {"3": "ENABLED"},
        }
    )
    prompts: list[str] = []

    def answer(message: str) -> str:
        prompts.append(message)
        if message == "Select credential-free predecessor deployment ID: ":
            return PREDECESSOR_DEPLOYMENT_ID
        return "yes"

    environment = {} if configured_id is None else {"AIFA_PREDECESSOR_DEPLOYMENT_ID": configured_id}
    result = run_candidate_preflight(
        qualification_kind="candidate",
        resolved_profile=profile,
        project_environment=_project_environment(),
        deployment_environment=environment,
        repository_root=tmp_path,
        records_root=tmp_path,
        live_provider_configuration_file=configuration_path,
        git_runner=FakeGitRunner("feat/app-platform-live-provider"),
        source_verifier=FakeSourceRevisionVerifier(),
        github_runner=FakeGitHubRunner(),
        gcloud_runner=gcloud,
        prompt=answer,
        clock=lambda: datetime(2026, 12, 6, 14, 0, tzinfo=UTC),
    )

    assert result.profile.predecessor_deployment_id == PREDECESSOR_DEPLOYMENT_ID
    assert prompts == [
        "Select credential-free predecessor deployment ID: ",
        "Confirm these provider accounts, current rights, terms, policies, budgets, and cost "
        "limits? [y/N] ",
    ]


def test_live_preflight_creates_a_missing_prompted_predecessor_activation(tmp_path: Path) -> None:
    """Normalize a qualified historical predecessor and continue the same preflight run."""

    profile, configuration, configuration_path = _live_profile_inputs(tmp_path)
    activation_path = (
        tmp_path
        / "staging/candidate"
        / PREDECESSOR_DEPLOYMENT_ID
        / "records/application-activation.v1.json"
    )
    activation = ApplicationActivationRecord.model_validate_json(
        activation_path.read_text(encoding="utf-8")
    )
    activation_path.unlink()
    calls: list[str] = []

    def normalize_activation(**kwargs: object) -> ApplicationActivationResult:
        calls.append(str(kwargs["deployment_id"]))
        _write_private_json(activation_path, activation.model_dump(mode="json"))
        return ApplicationActivationResult(record=activation, status="created")

    prompts: list[str] = []

    def answer(message: str) -> str:
        prompts.append(message)
        if message == "Select credential-free predecessor deployment ID: ":
            return PREDECESSOR_DEPLOYMENT_ID
        return "yes"

    result = run_candidate_preflight(
        qualification_kind="candidate",
        resolved_profile=profile,
        project_environment=_project_environment(),
        repository_root=tmp_path,
        records_root=tmp_path,
        live_provider_configuration_file=configuration_path,
        git_runner=FakeGitRunner("feat/app-platform-live-provider"),
        source_verifier=FakeSourceRevisionVerifier(),
        github_runner=FakeGitHubRunner(),
        gcloud_runner=FakeLiveGcloudRunner(
            {
                configuration.secrets.model_secret_id: {"1": "ENABLED"},
                configuration.secrets.market_secret_id: None,
                configuration.secrets.news_secret_id: {"3": "ENABLED"},
            }
        ),
        activation_recorder=normalize_activation,
        prompt=answer,
        clock=lambda: datetime(2026, 12, 6, 14, 0, tzinfo=UTC),
    )

    assert calls == [PREDECESSOR_DEPLOYMENT_ID]
    assert activation_path.stat().st_mode & 0o777 == 0o600
    assert result.profile.predecessor_deployment_id == PREDECESSOR_DEPLOYMENT_ID
    assert prompts == [
        "Select credential-free predecessor deployment ID: ",
        "Confirm these provider accounts, current rights, terms, policies, budgets, and cost "
        "limits? [y/N] ",
    ]


def test_live_preflight_does_not_recreate_an_existing_predecessor_activation(
    tmp_path: Path,
) -> None:
    """Keep an existing valid activation record immutable and skip normalization."""

    profile, configuration, configuration_path = _live_profile_inputs(tmp_path)

    def reject_normalization(**kwargs: object) -> ApplicationActivationResult:
        pytest.fail(f"existing activation unexpectedly normalized: {kwargs['deployment_id']}")

    result = run_candidate_preflight(
        qualification_kind="candidate",
        resolved_profile=profile,
        project_environment=_project_environment(),
        deployment_environment={"AIFA_PREDECESSOR_DEPLOYMENT_ID": PREDECESSOR_DEPLOYMENT_ID},
        repository_root=tmp_path,
        records_root=tmp_path,
        live_provider_configuration_file=configuration_path,
        git_runner=FakeGitRunner("feat/app-platform-live-provider"),
        source_verifier=FakeSourceRevisionVerifier(),
        github_runner=FakeGitHubRunner(),
        gcloud_runner=FakeLiveGcloudRunner(
            {
                configuration.secrets.model_secret_id: {"1": "ENABLED"},
                configuration.secrets.market_secret_id: None,
                configuration.secrets.news_secret_id: {"3": "ENABLED"},
            }
        ),
        activation_recorder=reject_normalization,
        prompt=lambda message: "yes",
        clock=lambda: datetime(2026, 12, 6, 14, 0, tzinfo=UTC),
    )

    assert result.profile.predecessor_deployment_id == PREDECESSOR_DEPLOYMENT_ID


def test_live_preflight_rejects_a_live_activation_as_its_predecessor(tmp_path: Path) -> None:
    """A configured live activation prompts but cannot satisfy the predecessor gate."""

    profile, configuration, configuration_path = _live_profile_inputs(tmp_path)
    activation_path = (
        tmp_path
        / "staging/candidate"
        / PREDECESSOR_DEPLOYMENT_ID
        / "records/application-activation.v1.json"
    )
    activation = ApplicationActivationRecord.model_validate_json(
        activation_path.read_text(encoding="utf-8")
    ).model_copy(update={"provider_mode": "live", "model_mode": "openai_live"})
    _write_private_json(activation_path, activation.model_dump(mode="json"))
    gcloud = FakeLiveGcloudRunner(
        {
            configuration.secrets.model_secret_id: {"1": "ENABLED"},
            configuration.secrets.market_secret_id: {"2": "ENABLED"},
            configuration.secrets.news_secret_id: {"3": "ENABLED"},
        }
    )

    prompts: list[str] = []

    def answer(message: str) -> str:
        prompts.append(message)
        return PREDECESSOR_DEPLOYMENT_ID

    with pytest.raises(CandidatePreflightError, match="cannot create an Application Activation"):
        run_candidate_preflight(
            qualification_kind="candidate",
            resolved_profile=profile,
            project_environment=_project_environment(),
            deployment_environment={"AIFA_PREDECESSOR_DEPLOYMENT_ID": PREDECESSOR_DEPLOYMENT_ID},
            repository_root=tmp_path,
            records_root=tmp_path,
            live_provider_configuration_file=configuration_path,
            git_runner=FakeGitRunner("feat/app-platform-live-provider"),
            source_verifier=FakeSourceRevisionVerifier(),
            github_runner=FakeGitHubRunner(),
            gcloud_runner=gcloud,
            prompt=answer,
        )

    assert prompts == ["Select credential-free predecessor deployment ID: "]
    assert all(call[:2] != ("secrets", "versions") for call in gcloud.calls)


def test_live_preflight_refuses_missing_predecessor_source_before_secret_reads(
    tmp_path: Path,
) -> None:
    """Require the exact predecessor SHA to exist before inspecting live secret metadata."""

    profile, configuration, configuration_path = _live_profile_inputs(tmp_path)
    gcloud = FakeLiveGcloudRunner(
        {
            configuration.secrets.model_secret_id: {"1": "ENABLED"},
            configuration.secrets.market_secret_id: {"2": "ENABLED"},
            configuration.secrets.news_secret_id: {"3": "ENABLED"},
        }
    )

    with pytest.raises(CandidatePreflightError, match="does not exist"):
        run_candidate_preflight(
            qualification_kind="candidate",
            resolved_profile=profile,
            project_environment=_project_environment(),
            deployment_environment={"AIFA_PREDECESSOR_DEPLOYMENT_ID": PREDECESSOR_DEPLOYMENT_ID},
            repository_root=tmp_path,
            records_root=tmp_path,
            live_provider_configuration_file=configuration_path,
            git_runner=FakeGitRunner("feat/app-platform-live-provider"),
            source_verifier=FakeSourceRevisionVerifier(exists=False),
            github_runner=FakeGitHubRunner(),
            gcloud_runner=gcloud,
            prompt=lambda message: "yes",
            clock=lambda: datetime(2026, 12, 6, 14, 0, tzinfo=UTC),
        )

    assert not any(command[:2] == ("secrets", "list") for command in gcloud.calls)


def test_live_preflight_refuses_an_existing_non_enabled_secret_version(tmp_path: Path) -> None:
    """Treat a disabled selected version as an error rather than a configuration variant."""

    profile, configuration, configuration_path = _live_profile_inputs(tmp_path)
    gcloud = FakeLiveGcloudRunner(
        {
            configuration.secrets.model_secret_id: {"1": "ENABLED"},
            configuration.secrets.market_secret_id: {"2": "DISABLED"},
            configuration.secrets.news_secret_id: {"3": "ENABLED"},
        }
    )

    with pytest.raises(CandidatePreflightError, match="not enabled"):
        run_candidate_preflight(
            qualification_kind="candidate",
            resolved_profile=profile,
            project_environment=_project_environment(),
            deployment_environment={
                "AIFA_PREDECESSOR_DEPLOYMENT_ID": PREDECESSOR_DEPLOYMENT_ID,
                "AIFA_MARKET_SECRET_VERSION": "2",
            },
            repository_root=tmp_path,
            records_root=tmp_path,
            live_provider_configuration_file=configuration_path,
            git_runner=FakeGitRunner("feat/app-platform-live-provider"),
            source_verifier=FakeSourceRevisionVerifier(),
            github_runner=FakeGitHubRunner(),
            gcloud_runner=gcloud,
            prompt=lambda message: "yes",
            clock=lambda: datetime(2026, 12, 6, 14, 0, tzinfo=UTC),
        )

    assert all("access" not in command[:3] for command in gcloud.calls)


@pytest.mark.parametrize(
    ("qualification_kind", "branch", "message"),
    (
        ("candidate", "main", "non-main"),
        ("release", "feat/app-platform-attachments", "main branch"),
    ),
)
def test_preflight_refuses_the_wrong_qualification_branch(
    tmp_path: Path,
    qualification_kind: QualificationKind,
    branch: str,
    message: str,
) -> None:
    """Fail before provider access when qualifying source branch posture is reversed."""

    github = FakeGitHubRunner()
    with pytest.raises(CandidatePreflightError, match=message):
        run_candidate_preflight(
            qualification_kind=qualification_kind,
            resolved_profile=_credential_free_profile(),
            project_environment=_project_environment(),
            repository_root=tmp_path,
            git_runner=FakeGitRunner(branch),
            github_runner=github,
            gcloud_runner=FakeGcloudRunner(),
        )
    assert github.calls == []


def test_preflight_requires_github_and_gcp_authentication(tmp_path: Path) -> None:
    """Refuse before project readback when either authenticated CLI is unavailable."""

    with pytest.raises(CandidatePreflightError, match="GitHub CLI authentication"):
        run_candidate_preflight(
            qualification_kind="candidate",
            resolved_profile=_credential_free_profile(),
            project_environment=_project_environment(),
            repository_root=tmp_path,
            git_runner=FakeGitRunner("feat/app-platform-attachments"),
            github_runner=FakeGitHubRunner(returncode=1),
            gcloud_runner=FakeGcloudRunner(),
        )
    with pytest.raises(CandidatePreflightError, match="application-default authentication"):
        run_candidate_preflight(
            qualification_kind="candidate",
            resolved_profile=_credential_free_profile(),
            project_environment=_project_environment(),
            repository_root=tmp_path,
            git_runner=FakeGitRunner("feat/app-platform-attachments"),
            github_runner=FakeGitHubRunner(),
            gcloud_runner=FakeGcloudRunner(adc_ready=False),
        )


def test_preflight_requires_project_number_to_match_gcp_env(tmp_path: Path) -> None:
    """Reject an authenticated but different project identity before Terraform checks."""

    with pytest.raises(ProjectOperationError, match="project number readback mismatch"):
        run_candidate_preflight(
            qualification_kind="candidate",
            resolved_profile=_credential_free_profile(),
            project_environment=_project_environment(),
            repository_root=tmp_path,
            git_runner=FakeGitRunner("feat/app-platform-attachments"),
            github_runner=FakeGitHubRunner(),
            gcloud_runner=FakeGcloudRunner(project_number="999999999999"),
        )


def test_preflight_requires_active_gcloud_project_to_match_gcp_env(tmp_path: Path) -> None:
    """Reject a valid login whose active gcloud configuration selects another project."""

    gcloud = FakeGcloudRunner(active_project_id="unrelated-project")
    with pytest.raises(CandidatePreflightError, match="gcloud config set project"):
        run_candidate_preflight(
            qualification_kind="candidate",
            resolved_profile=_credential_free_profile(),
            project_environment=_project_environment(),
            repository_root=tmp_path,
            git_runner=FakeGitRunner("feat/app-platform-attachments"),
            github_runner=FakeGitHubRunner(),
            gcloud_runner=gcloud,
        )
    assert ("projects", "describe", PROJECT_ID, "--format=json") not in gcloud.calls


@pytest.mark.parametrize("exception_type", (OSError, RuntimeError))
def test_github_runner_records_and_chains_every_process_exception(
    monkeypatch: pytest.MonkeyPatch,
    exception_type: type[Exception],
) -> None:
    """Classify known and unforeseen exceptions at the GitHub boundary exactly once."""

    output = io.StringIO()
    diagnostics = OperatorDiagnostics(
        "github-cli",
        output=output,
        diagnostic_id_factory=lambda: DIAGNOSTIC_ID,
        clock=lambda: datetime(2026, 12, 3, 12, 0, tzinfo=UTC),
    )

    def fail_process(*args: object, **kwargs: object) -> None:
        del args, kwargs
        raise exception_type("credential=do-not-log")

    monkeypatch.setattr(
        "finance_assistant_infrastructure.candidate_preflight.subprocess.run",
        fail_process,
    )

    with pytest.raises(UnexpectedInfrastructureError) as captured:
        GhCommandRunner(diagnostics).run(["auth", "status"])

    assert isinstance(captured.value.__cause__, exception_type)
    assert captured.value.diagnostic_id == DIAGNOSTIC_ID
    value = output.getvalue()
    assert value.count("event=unexpected-error") == 1
    assert "operation=authentication-status" in value
    assert "credential" not in value
    assert "do-not-log" not in value


@pytest.mark.parametrize("exception_type", (OSError, RuntimeError))
def test_git_runner_records_and_chains_every_process_exception(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    exception_type: type[Exception],
) -> None:
    """Classify known and unforeseen exceptions at the Git boundary exactly once."""

    output = io.StringIO()
    diagnostics = OperatorDiagnostics(
        "git-cli",
        output=output,
        diagnostic_id_factory=lambda: DIAGNOSTIC_ID,
        clock=lambda: datetime(2026, 12, 3, 12, 0, tzinfo=UTC),
    )

    def fail_process(*args: object, **kwargs: object) -> None:
        del args, kwargs
        raise exception_type("credential=do-not-log")

    monkeypatch.setattr(
        "finance_assistant_infrastructure.operator_records.subprocess.run",
        fail_process,
    )

    with pytest.raises(UnexpectedInfrastructureError) as captured:
        SubprocessGitRunner(diagnostics).run(["rev-parse", "HEAD"], cwd=tmp_path)

    assert isinstance(captured.value.__cause__, exception_type)
    assert captured.value.diagnostic_id == DIAGNOSTIC_ID
    value = output.getvalue()
    assert value.count("event=unexpected-error") == 1
    assert "operation=inspect-repository" in value
    assert "credential" not in value
    assert "do-not-log" not in value


@pytest.mark.parametrize("exception_type", (OSError, RuntimeError))
def test_predecessor_source_runner_records_and_chains_every_process_exception(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    exception_type: type[Exception],
) -> None:
    """Classify every new predecessor Git boundary exception without leaking its message."""

    output = io.StringIO()
    diagnostics = OperatorDiagnostics(
        "git-source-cli",
        output=output,
        diagnostic_id_factory=lambda: DIAGNOSTIC_ID,
        clock=lambda: datetime(2026, 12, 6, 12, 0, tzinfo=UTC),
    )

    def fail_process(*args: object, **kwargs: object) -> None:
        del args, kwargs
        raise exception_type("credential=do-not-log")

    monkeypatch.setattr(
        "finance_assistant_infrastructure.candidate_preflight.subprocess.run",
        fail_process,
    )

    with pytest.raises(UnexpectedInfrastructureError) as captured:
        SubprocessSourceRevisionVerifier(diagnostics).exists(REVISION, cwd=tmp_path)

    assert isinstance(captured.value.__cause__, exception_type)
    assert captured.value.diagnostic_id == DIAGNOSTIC_ID
    value = output.getvalue()
    assert value.count("event=unexpected-error") == 1
    assert "operation=verify-predecessor-source" in value
    assert "credential" not in value
    assert "do-not-log" not in value


def _replace_main_dependencies(
    monkeypatch: pytest.MonkeyPatch,
    failure: BaseException,
) -> None:
    """Keep a CLI presentation test isolated from repository and provider access."""

    def load_environment(*args: object, **kwargs: object) -> dict[str, str]:
        del args, kwargs
        return _project_environment()

    def run_preflight(**kwargs: object) -> None:
        del kwargs
        raise failure

    monkeypatch.setattr(candidate_preflight, "load_project_environment", load_environment)
    monkeypatch.setattr(candidate_preflight, "run_candidate_preflight", run_preflight)


def _main_arguments(tmp_path: Path) -> list[str]:
    """Return bounded CLI input that requires no real local configuration."""

    finance_environment = tmp_path / ".finance.env"
    finance_environment.write_text(
        "AIFA_PROVIDER_MODE=credential_free\nAIFA_MODEL_MODE=credential_free\n",
        encoding="utf-8",
    )

    return [
        "--qualification-kind",
        "dirty",
        "--project-environment-file",
        str(tmp_path / ".gcp.env"),
        "--finance-environment-file",
        str(finance_environment),
        "--records-root",
        str(tmp_path / ".operator-records"),
        "--result-write-approved",
    ]


def _successful_main_result() -> CandidatePreflightResult:
    """Return one bounded credential-free result for entry-point presentation tests."""

    return CandidatePreflightResult(
        qualification_kind="dirty",
        repository=RepositoryState(
            revision=REVISION,
            branch="main",
            clean=True,
            pushed=False,
            source_snapshot_digest="sha256:" + "a" * 64,
        ),
        project_id=PROJECT_ID,
        project_number=PROJECT_NUMBER,
        profile=_credential_free_profile_result(),
    )


def test_main_presents_expected_failure_without_unexpected_record(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Keep documented refusals on their bounded exit path."""

    monkeypatch.delenv("FA_DEBUG", raising=False)
    _replace_main_dependencies(monkeypatch, CandidatePreflightError("GitHub is not ready"))

    assert candidate_preflight.main(_main_arguments(tmp_path)) == 2

    captured = capsys.readouterr()
    assert "Finance App Platform preflight refused: GitHub is not ready" in captured.err
    assert "event=unexpected-error" not in captured.err


def test_main_resolves_the_deployment_profile_before_other_preflight_inputs(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Keep profile and required-selector resolution first in the executable preflight order."""

    events: list[str] = []

    def resolve_profile(**kwargs: object) -> ResolvedDeploymentProfile:
        del kwargs
        events.append("resolve-profile")
        return _credential_free_profile()

    def load_environment(*args: object, **kwargs: object) -> dict[str, str]:
        del args, kwargs
        events.append("load-project-environment")
        return _project_environment()

    def load_finance(*args: object, **kwargs: object) -> dict[str, str]:
        del args, kwargs
        events.append("load-finance-environment")
        return {
            "AIFA_PROVIDER_MODE": "credential_free",
            "AIFA_MODEL_MODE": "credential_free",
        }

    def run_preflight(**kwargs: object) -> None:
        del kwargs
        events.append("run-profile-specific-preflight")
        raise CandidatePreflightError("stop after order capture")

    monkeypatch.delenv("FA_DEBUG", raising=False)
    monkeypatch.setattr(candidate_preflight, "load_finance_environment", load_finance)
    monkeypatch.setattr(candidate_preflight, "resolve_deployment_profile", resolve_profile)
    monkeypatch.setattr(candidate_preflight, "load_project_environment", load_environment)
    monkeypatch.setattr(candidate_preflight, "run_candidate_preflight", run_preflight)

    assert candidate_preflight.main(_main_arguments(tmp_path)) == 2

    assert events == [
        "load-finance-environment",
        "resolve-profile",
        "load-project-environment",
        "run-profile-specific-preflight",
    ]
    assert "stop after order capture" in capsys.readouterr().err


def test_main_prints_bounded_success_document(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Preserve the documented successful CLI result while injecting diagnostic adapters."""

    monkeypatch.delenv("FA_DEBUG", raising=False)
    monkeypatch.setattr(
        "builtins.input",
        lambda message: pytest.fail(f"full-wizard approval unexpectedly prompted: {message}"),
    )

    def load_environment(*args: object, **kwargs: object) -> dict[str, str]:
        del args, kwargs
        return _project_environment()

    def run_preflight(**kwargs: object) -> CandidatePreflightResult:
        del kwargs
        return CandidatePreflightResult(
            qualification_kind="dirty",
            repository=RepositoryState(
                revision=REVISION,
                branch="main",
                clean=True,
                pushed=False,
                source_snapshot_digest="sha256:" + "a" * 64,
            ),
            project_id=PROJECT_ID,
            project_number=PROJECT_NUMBER,
            profile=_credential_free_profile_result(),
        )

    monkeypatch.setattr(candidate_preflight, "load_project_environment", load_environment)
    monkeypatch.setattr(candidate_preflight, "run_candidate_preflight", run_preflight)

    assert candidate_preflight.main(_main_arguments(tmp_path)) == 0

    captured = capsys.readouterr()
    document = json.loads(captured.out)
    assert document["status"] == "profile-source-and-provider-checks-passed"
    assert document["qualification_kind"] == "dirty"
    assert document["project_id"] == PROJECT_ID
    assert document["provider_mode"] == "credential_free"
    assert document["preflight_record_status"] == "recorded"
    assert "Provider mode: credential_free" in captured.err
    records = list((tmp_path / ".operator-records").rglob("preflight-result.json"))
    assert len(records) == 1
    assert records[0].stat().st_mode & 0o777 == 0o600
    assert json.loads(records[0].read_text(encoding="utf-8"))["provider_mode"] == (
        "credential_free"
    )


def test_main_writes_history_without_a_stage_3_1_transport(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Preserve approved history while omitting the enclosing wizard's transport artifact."""

    monkeypatch.delenv("FA_DEBUG", raising=False)
    monkeypatch.setattr(
        candidate_preflight,
        "load_project_environment",
        lambda *args, **kwargs: _project_environment(),
    )
    monkeypatch.setattr(
        candidate_preflight,
        "run_candidate_preflight",
        lambda **kwargs: CandidatePreflightResult(
            qualification_kind="dirty",
            repository=RepositoryState(
                revision=REVISION,
                branch="main",
                clean=True,
                pushed=False,
                source_snapshot_digest="sha256:" + "a" * 64,
            ),
            project_id=PROJECT_ID,
            project_number=PROJECT_NUMBER,
            profile=_credential_free_profile_result(),
        ),
    )

    arguments = _main_arguments(tmp_path)
    assert candidate_preflight.main(arguments) == 0

    captured = capsys.readouterr()
    document = json.loads(captured.out)
    assert document["status"] == "profile-source-and-provider-checks-passed"
    assert document["preflight_record_status"] == "recorded"
    assert document["preflight_record"].endswith("/records/preflight-result.json")
    assert not (tmp_path / "preflight-result.json").exists()
    records = list((tmp_path / ".operator-records").rglob("preflight-result.json"))
    assert len(records) == 1
    assert records[0].stat().st_mode & 0o777 == 0o600
    assert json.loads(records[0].read_text(encoding="utf-8"))["provider_mode"] == (
        "credential_free"
    )


@pytest.mark.parametrize(
    ("answer", "expected_status", "expected_records"),
    (("yes", "recorded", 1), ("n", "declined", 0)),
)
def test_explicit_main_prompts_before_writing_historical_preflight(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    answer: str,
    expected_status: str,
    expected_records: int,
) -> None:
    """Require explicit approval outside the enclosing Candidate wizard."""

    prompts: list[str] = []
    visible_before_prompt: list[str] = []

    def answer_prompt(message: str) -> str:
        prompts.append(message)
        visible_before_prompt.append(capsys.readouterr().err)
        return answer

    monkeypatch.delenv("FA_DEBUG", raising=False)
    monkeypatch.setattr("builtins.input", answer_prompt)
    monkeypatch.setattr(
        candidate_preflight,
        "load_project_environment",
        lambda *args, **kwargs: _project_environment(),
    )
    monkeypatch.setattr(
        candidate_preflight,
        "run_candidate_preflight",
        lambda **kwargs: _successful_main_result(),
    )
    arguments = _main_arguments(tmp_path)
    arguments.remove("--result-write-approved")

    assert candidate_preflight.main(arguments) == 0

    document = json.loads(capsys.readouterr().out)
    assert document["preflight_record_status"] == expected_status
    assert prompts == ["Create this preflight operator record? [y/N] "]
    assert '"document_kind": "finance-deployment-profile-preflight"' in (visible_before_prompt[0])
    assert '"provider_mode": "credential_free"' in visible_before_prompt[0]
    assert "Historical preflight record:" in visible_before_prompt[0]
    records = list((tmp_path / ".operator-records").rglob("preflight-result.json"))
    assert len(records) == expected_records


def test_main_never_overwrites_an_existing_durable_preflight_result(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Refuse an existing canonical history record without changing its private bytes."""

    profile = _credential_free_profile_result()
    existing = candidate_preflight._preflight_record_path(
        (tmp_path / ".operator-records").resolve(),
        profile,
    )
    existing.parent.mkdir(parents=True, mode=0o700)
    records_root = tmp_path / ".operator-records"
    current = records_root
    current.chmod(0o700)
    for part in existing.parent.relative_to(records_root).parts:
        current /= part
        current.chmod(0o700)
    existing.write_text("existing private result\n", encoding="utf-8")
    existing.chmod(0o600)

    monkeypatch.setattr(
        candidate_preflight,
        "load_project_environment",
        lambda *args, **kwargs: _project_environment(),
    )
    monkeypatch.setattr(
        candidate_preflight,
        "run_candidate_preflight",
        lambda **kwargs: CandidatePreflightResult(
            qualification_kind="dirty",
            repository=RepositoryState(
                revision=REVISION,
                branch="main",
                clean=True,
                pushed=False,
                source_snapshot_digest="sha256:" + "a" * 64,
            ),
            project_id=PROJECT_ID,
            project_number=PROJECT_NUMBER,
            profile=profile,
        ),
    )

    assert candidate_preflight.main(_main_arguments(tmp_path)) == 2

    captured = capsys.readouterr()
    assert "preflight result file already exists" in captured.err
    assert "event=unexpected-error" not in captured.err
    assert existing.read_text(encoding="utf-8") == "existing private result\n"


def test_main_presents_recorded_unexpected_error_without_duplicate_log(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Do not record a canonical boundary error again at the entry point."""

    monkeypatch.delenv("FA_DEBUG", raising=False)
    failure = UnexpectedInfrastructureError(
        diagnostic_id=DIAGNOSTIC_ID,
        component="github-cli",
        operation="authentication-status",
    )
    _replace_main_dependencies(monkeypatch, failure)

    assert candidate_preflight.main(_main_arguments(tmp_path)) == 1

    captured = capsys.readouterr()
    assert captured.err.count(DIAGNOSTIC_ID) == 1
    assert "Finance App Platform preflight failed:" in captured.err
    assert "event=unexpected-error" not in captured.err


@pytest.mark.parametrize("debug", (False, True))
def test_main_safety_net_records_unclassified_failure_once_and_redacts_detail(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    debug: bool,
) -> None:
    """Make the entry point the first and only logger for an internal software defect."""

    monkeypatch.setenv("FA_DEBUG", "1" if debug else "0")
    _replace_main_dependencies(monkeypatch, RuntimeError("credential=do-not-log"))

    assert candidate_preflight.main(_main_arguments(tmp_path)) == 1

    captured = capsys.readouterr()
    assert captured.err.count("event=unexpected-error") == 1
    assert "Finance App Platform preflight failed:" in captured.err
    assert "diagnostic_id=" in captured.err
    assert f"debug={str(debug).lower()}" in captured.err
    assert ("Traceback (most recent call last):" in captured.err) is debug
    assert ("RuntimeError: credential=do-not-log" in captured.err) is debug
    if not debug:
        assert "credential" not in captured.err
        assert "do-not-log" not in captured.err


def test_main_preserves_native_interrupt_control_flow(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Never turn an operator interrupt into an infrastructure diagnostic."""

    monkeypatch.delenv("FA_DEBUG", raising=False)
    _replace_main_dependencies(monkeypatch, KeyboardInterrupt())

    with pytest.raises(KeyboardInterrupt):
        candidate_preflight.main(_main_arguments(tmp_path))

    assert "event=unexpected-error" not in capsys.readouterr().err
