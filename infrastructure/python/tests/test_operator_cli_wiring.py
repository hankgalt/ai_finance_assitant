"""Command-line wiring of the change-making Finance operator tools.

These tests drive each ``main()`` against a real local deployment transaction while every gcloud,
Terraform, Docker and GitHub collaborator is a fake. They pin what the wiring itself decides:
which prompts appear and in what order, that a declined prompt stops before any provider or
mutation call, which arguments reach the domain functions, and the exit code and JSON printed.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, NoReturn, cast

import pytest

from finance_assistant_infrastructure import (
    detachment_cli,
    image_publication,
    layer_deployment,
    layer_inputs_cli,
    source_check,
    source_images,
    terraform_operator,
)
from finance_assistant_infrastructure.detachment import DestructionExpectation
from finance_assistant_infrastructure.gcp_project import (
    CommandResult,
    GcloudCommandRunner,
    ProjectOperationError,
)
from finance_assistant_infrastructure.layer_deployment import (
    LayerDeploymentResult,
    LayerProgress,
)
from finance_assistant_infrastructure.operator_records import (
    IMAGE_PUBLICATION_RELATIVE_PATH,
    OperatorRecordStore,
    RepositoryState,
    build_deployment_intent,
    build_runtime_profile,
)
from finance_assistant_infrastructure.platform_inputs import persist_platform_projection
from finance_assistant_infrastructure.source_images import (
    SourceImageContext,
    SourceImageDispatchApprovalRequired,
    SourceImageResult,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE = (
    REPO_ROOT / "backend/data/qualification/deployment/app-platform/"
    "finance-infrastructure-integration-input.staging.synthetic.v1.json"
)
PROJECT_ID = "finance-app-staging"
PROJECT_NUMBER = "123456789012"
ACCOUNT = "finance-operator@example.com"
PLAN_DIGEST = "sha256:" + "a" * 64


# --------------------------------------------------------------------------------------------
# Shared fixtures and fakes
# --------------------------------------------------------------------------------------------


class Prompts:
    """Scripted replacement for ``input`` that records every prompt it is shown."""

    def __init__(self, *answers: str | BaseException) -> None:
        self.answers = list(answers)
        self.asked: list[str] = []

    def __call__(self, prompt: str = "") -> str:
        self.asked.append(prompt)
        if not self.answers:
            pytest.fail(f"unexpected prompt: {prompt}")
        answer = self.answers.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return answer


def _forbidden(name: str) -> Callable[..., NoReturn]:
    def call(*_args: object, **_kwargs: object) -> NoReturn:
        pytest.fail(f"{name} must not be called")

    return call


@pytest.fixture(autouse=True)
def _normal_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FA_DEBUG", raising=False)


@pytest.fixture
def transaction(tmp_path: Path) -> tuple[Path, str]:
    """Create one local immutable transaction and return its records root and ID."""

    profile = build_runtime_profile(qualification_kind="candidate", runtime_overrides={})
    intent = build_deployment_intent(
        qualification_kind="candidate",
        repository_state=RepositoryState(
            revision="5" * 40,
            branch="feat/platform-application-attachments",
            clean=True,
            pushed=True,
        ),
        project_id=PROJECT_ID,
        project_number=PROJECT_NUMBER,
        authenticated_gcloud_account=ACCOUNT,
        previous_attachment_revision=None,
        runtime_profile=profile,
        approved_at=datetime(2026, 12, 1, 21, 0, tzinfo=UTC),
    )
    records_root = tmp_path / ".operator-records"
    store = OperatorRecordStore(records_root)
    directory = store.write_intent(intent, profile)
    integration = cast(dict[str, Any], json.loads(FIXTURE.read_text(encoding="utf-8")))
    persist_platform_projection(
        store=store,
        deployment_directory=directory,
        bundle_bytes=b'{"application_validated":true}',
        integration_document=integration,
        integration_bundle_digest=cast(str, integration["integration_bundle_digest"]),
        imported_at=datetime(2026, 12, 1, 21, 1, tzinfo=UTC),
    )
    return records_root, intent.deployment_id


def _project_environment(project_number: str = PROJECT_NUMBER) -> dict[str, str]:
    return {
        "FA_GCP_PROJECT_ID": PROJECT_ID,
        "FA_GCP_PROJECT_NUMBER": project_number,
        "FA_GCP_BILLING_ACCOUNT_ID": "ABCDEF-123456-ABCDEF",
        "FA_GCP_MONTHLY_BUDGET_USD": "100",
        "FA_GCP_FOLDER_ID": "123456789",
    }


class FakeLifecycle:
    """Record the project readback the CLI performs after inspection approval."""

    checked: list[str]

    def __init__(self, _gcloud: object) -> None:
        pass

    def check(self, project: Any) -> None:
        FakeLifecycle.checked.append(project.project_id)


def _install_provider_fakes(
    module: Any, monkeypatch: pytest.MonkeyPatch, *, project_number: str = PROJECT_NUMBER
) -> SimpleNamespace:
    """Replace gcloud, Terraform and ADC collaborators of a Terraform-driving CLI."""

    calls = SimpleNamespace(gcloud=[], lifecycle=[])
    FakeLifecycle.checked = calls.lifecycle
    monkeypatch.setattr(
        module,
        "load_project_environment",
        lambda _env, _path, diagnostics=None: _project_environment(project_number),
    )

    def gcloud_runner(diagnostics: object = None) -> object:
        runner = SimpleNamespace(diagnostics=diagnostics)
        calls.gcloud.append(runner)
        return runner

    monkeypatch.setattr(module, "GcloudCommandRunner", gcloud_runner)
    monkeypatch.setattr(module, "active_account_and_adc", lambda _gcloud: ACCOUNT)
    monkeypatch.setattr(module, "GcpProjectLifecycle", FakeLifecycle)
    monkeypatch.setattr(module, "SubprocessCommandRunner", lambda debug=False: "terraform-runner")
    monkeypatch.setattr(module, "GcloudBootstrapStateInspector", lambda _g: "bootstrap-inspector")
    return calls


def _plan(delete: int = 0) -> SimpleNamespace:
    counts = {"create": 3}
    if delete:
        counts["delete"] = delete
    return SimpleNamespace(saved_plan_digest=PLAN_DIGEST, resource_action_counts=counts)


# --------------------------------------------------------------------------------------------
# layer_deployment.main
# --------------------------------------------------------------------------------------------


def _layer_args(records_root: Path, deployment_id: str, layer: str = "foundation") -> list[str]:
    return ["--layer", layer, "--deployment-id", deployment_id, "--records-root", str(records_root)]


def _progress(complete: bool) -> LayerProgress:
    return LayerProgress(input=True, plan=complete, apply=complete, output=complete)


def test_layer_deployment_refuses_a_project_that_differs_from_the_intent(
    transaction: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Stop before progress inspection or any prompt when .gcp.env names another project."""

    records_root, deployment_id = transaction
    _install_provider_fakes(layer_deployment, monkeypatch, project_number="999999999999")
    monkeypatch.setattr(layer_deployment, "inspect_layer_progress", _forbidden("inspection"))
    monkeypatch.setattr("builtins.input", Prompts())

    status = layer_deployment.main(_layer_args(records_root, deployment_id))

    assert status == 2
    assert "project environment does not match deployment intent" in capsys.readouterr().err


def test_layer_deployment_reports_a_complete_layer_without_prompts(
    transaction: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Return every stage unchanged with no approval prompt, gcloud call, or deploy call."""

    records_root, deployment_id = transaction
    calls = _install_provider_fakes(layer_deployment, monkeypatch)
    monkeypatch.setattr(layer_deployment, "inspect_layer_progress", lambda **_: _progress(True))
    monkeypatch.setattr(layer_deployment, "deploy_layer", _forbidden("deploy_layer"))
    monkeypatch.setattr("builtins.input", Prompts())

    status = layer_deployment.main(_layer_args(records_root, deployment_id))

    captured = capsys.readouterr()
    assert status == 0
    assert calls.gcloud == []
    assert json.loads(captured.out) == {
        "deployment_id": deployment_id,
        "layer": "foundation",
        "operation": "terraform-layer-deploy",
        "stages": {stage: "unchanged" for stage in ("input", "plan", "apply", "output")},
        "status": "unchanged",
    }
    assert "image publication record is required" in captured.err


@pytest.mark.parametrize("answer", ["", "n", EOFError()])
def test_layer_deployment_stops_before_provider_access_when_inspection_is_declined(
    answer: str | BaseException,
    transaction: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Treat anything but an explicit yes as a refusal before any gcloud runner exists."""

    records_root, deployment_id = transaction
    calls = _install_provider_fakes(layer_deployment, monkeypatch)
    monkeypatch.setattr(layer_deployment, "inspect_layer_progress", lambda **_: _progress(False))
    monkeypatch.setattr(layer_deployment, "deploy_layer", _forbidden("deploy_layer"))
    prompts = Prompts(answer)
    monkeypatch.setattr("builtins.input", prompts)

    status = layer_deployment.main(_layer_args(records_root, deployment_id, "attachments"))

    err = capsys.readouterr().err
    assert status == 2
    assert calls.gcloud == []
    assert prompts.asked == [
        "Inspect the active gcloud identity, ADC, project, and Terraform state? [y/N] "
    ]
    assert "Terraform provider inspection was not approved" in err
    assert "complete attachment resolution" in err


@pytest.mark.parametrize(
    ("delete", "apply_prompt"),
    [
        (0, "Apply this exact reviewed saved plan without replanning? [y/N] "),
        (2, "Prepare the database role and apply this legacy retirement? [y/N] "),
    ],
)
def test_layer_deployment_wires_approvals_and_collaborators_into_deploy_layer(
    delete: int,
    apply_prompt: str,
    transaction: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Forward approval callbacks, runners and legacy-retirement hooks, then print the result."""

    records_root, deployment_id = transaction
    calls = _install_provider_fakes(layer_deployment, monkeypatch)
    monkeypatch.setattr(layer_deployment, "inspect_layer_progress", lambda **_: _progress(False))
    prepared: list[dict[str, Any]] = []
    monkeypatch.setattr(
        layer_deployment,
        "prepare_legacy_owner_bootstrap_database_retirement",
        lambda **kwargs: prepared.append(kwargs),
    )
    received: dict[str, Any] = {}

    def deploy_layer(**kwargs: Any) -> LayerDeploymentResult:
        received.update(kwargs)
        assert kwargs["approve_plan"]() is True
        assert kwargs["approve_apply"](_plan(delete)) is True
        kwargs["prepare_legacy_retirement"](None)
        return LayerDeploymentResult(
            stages={
                "input": "unchanged",
                "plan": "created",
                "apply": "created",
                "output": "created",
            },
            status="resumed",
        )

    monkeypatch.setattr(layer_deployment, "deploy_layer", deploy_layer)
    prompts = Prompts("y", "yes", "Y")
    monkeypatch.setattr("builtins.input", prompts)

    status = layer_deployment.main(_layer_args(records_root, deployment_id))

    captured = capsys.readouterr()
    assert status == 0
    assert prompts.asked == [
        "Inspect the active gcloud identity, ADC, project, and Terraform state? [y/N] ",
        "Create and policy-review the exact saved Terraform plan? [y/N] ",
        apply_prompt,
    ]
    assert calls.lifecycle == [PROJECT_ID]
    assert received["layer"] == "foundation"
    assert received["runner"] == "terraform-runner"
    assert received["bootstrap_inspector"] == "bootstrap-inspector"
    assert received["project_environment"]["FA_GCP_PROJECT_ID"] == PROJECT_ID
    assert (
        received["approve_legacy_retirement"]
        is terraform_operator.approve_legacy_owner_bootstrap_retirement
    )
    assert prepared == [
        {
            "project_id": PROJECT_ID,
            "project_number": PROJECT_NUMBER,
            "operator_account": ACCOUNT,
            "runner": calls.gcloud[0],
            "diagnostics": calls.gcloud[0].diagnostics,
        }
    ]
    assert f"Authenticated account: {ACCOUNT}" in captured.err
    assert f"Saved plan digest: {PLAN_DIGEST}" in captured.err
    assert json.loads(captured.out)["status"] == "resumed"


# --------------------------------------------------------------------------------------------
# terraform_operator.main
# --------------------------------------------------------------------------------------------


def _terraform_args(
    operation: str, records_root: Path, deployment_id: str, layer: str = "foundation"
) -> list[str]:
    return [
        operation,
        "--layer",
        layer,
        "--deployment-id",
        deployment_id,
        "--records-root",
        str(records_root),
    ]


def _terraform_fakes(
    monkeypatch: pytest.MonkeyPatch,
    *,
    existing: Mapping[str, object | None] | None = None,
    variables_match: bool = True,
    project_number: str = PROJECT_NUMBER,
) -> SimpleNamespace:
    """Install provider fakes plus record loaders for the Terraform operator CLI."""

    calls = _install_provider_fakes(terraform_operator, monkeypatch, project_number=project_number)
    existing = existing or {}
    monkeypatch.setattr(terraform_operator, "build_layer_variables", lambda **_: {"a": 1})
    monkeypatch.setattr(
        terraform_operator,
        "read_private_json",
        lambda _path, _label: {"a": 1} if variables_match else {"a": 2},
    )
    for loader, key in (
        ("load_validated_plan_if_present", "plan"),
        ("load_apply_result_if_present", "apply"),
        ("load_output_record_if_present", "output"),
    ):
        monkeypatch.setattr(terraform_operator, loader, lambda key=key, **_: existing.get(key))
    for mutation in ("create_layer_plan", "apply_layer_plan", "record_layer_output"):
        monkeypatch.setattr(terraform_operator, mutation, _forbidden(mutation))
    return calls


def test_terraform_refuses_a_project_that_differs_from_the_intent(
    transaction: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Refuse before reading variables or prompting when the project does not match."""

    records_root, deployment_id = transaction
    _terraform_fakes(monkeypatch, project_number="999999999999")
    monkeypatch.setattr(terraform_operator, "build_layer_variables", _forbidden("variables"))
    monkeypatch.setattr("builtins.input", Prompts())

    status = terraform_operator.main(_terraform_args("plan", records_root, deployment_id))

    assert status == 2
    assert "project environment does not match deployment intent" in capsys.readouterr().err


def test_terraform_refuses_variables_that_disagree_with_current_inputs(
    transaction: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Refuse a changed variables file before any prompt."""

    records_root, deployment_id = transaction
    _terraform_fakes(monkeypatch, variables_match=False)
    monkeypatch.setattr("builtins.input", Prompts())

    status = terraform_operator.main(_terraform_args("apply", records_root, deployment_id))

    assert status == 2
    assert "Terraform variables disagree" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("operation", "record", "expected"),
    [
        ("plan", _plan(), {"plan_digest": PLAN_DIGEST, "resource_action_counts": {"create": 3}}),
        (
            "apply",
            SimpleNamespace(status="succeeded", saved_plan_digest=PLAN_DIGEST),
            {"applied": True, "plan_digest": PLAN_DIGEST},
        ),
        ("output", SimpleNamespace(output_digest="sha256:" + "b" * 64), None),
    ],
)
def test_terraform_reports_existing_stage_evidence_without_prompts(
    operation: str,
    record: object,
    expected: dict[str, object] | None,
    transaction: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Skip provider inspection and Terraform when exact evidence already exists."""

    records_root, deployment_id = transaction
    calls = _terraform_fakes(monkeypatch, existing={operation: record})
    monkeypatch.setattr("builtins.input", Prompts())

    status = terraform_operator.main(_terraform_args(operation, records_root, deployment_id))

    document = json.loads(capsys.readouterr().out)
    assert status == 0
    assert calls.gcloud == []
    assert document["outcome"] == "unchanged"
    assert document["operation"] == operation
    for key, value in (expected or {"output_digest": "sha256:" + "b" * 64}).items():
        assert document[key] == value


def test_terraform_stops_before_provider_access_when_inspection_is_declined(
    transaction: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Refuse without constructing a gcloud runner when inspection is not approved."""

    records_root, deployment_id = transaction
    calls = _terraform_fakes(monkeypatch)
    monkeypatch.setattr("builtins.input", Prompts(EOFError()))

    status = terraform_operator.main(_terraform_args("plan", records_root, deployment_id))

    assert status == 2
    assert calls.gcloud == []
    assert "Terraform provider inspection was not approved" in capsys.readouterr().err


def test_terraform_stops_before_terraform_when_the_operation_is_declined(
    transaction: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Read the project after inspection approval but never plan without the second yes."""

    records_root, deployment_id = transaction
    calls = _terraform_fakes(monkeypatch)
    prompts = Prompts("y", "no")
    monkeypatch.setattr("builtins.input", prompts)

    status = terraform_operator.main(_terraform_args("plan", records_root, deployment_id))

    assert status == 2
    assert calls.lifecycle == [PROJECT_ID]
    assert prompts.asked[1] == "Proceed with exact Terraform plan? [y/N] "
    assert "Terraform operation was not approved" in capsys.readouterr().err


@pytest.mark.parametrize("delete", [0, 1])
def test_terraform_plan_forwards_collaborators_and_reports_the_plan(
    delete: int,
    transaction: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Create a plan with the approved runners and flag an approved legacy retirement."""

    records_root, deployment_id = transaction
    _terraform_fakes(monkeypatch)
    received: dict[str, Any] = {}

    def create_layer_plan(**kwargs: Any) -> SimpleNamespace:
        received.update(kwargs)
        return _plan(delete)

    monkeypatch.setattr(terraform_operator, "create_layer_plan", create_layer_plan)
    monkeypatch.setattr("builtins.input", Prompts("y", "y"))

    status = terraform_operator.main(_terraform_args("plan", records_root, deployment_id))

    document = json.loads(capsys.readouterr().out)
    assert status == 0
    assert received["layer"] == "foundation"
    assert received["runner"] == "terraform-runner"
    assert received["bootstrap_inspector"] == "bootstrap-inspector"
    assert (
        received["approve_legacy_retirement"]
        is terraform_operator.approve_legacy_owner_bootstrap_retirement
    )
    assert document["outcome"] == "created"
    assert document["plan_digest"] == PLAN_DIGEST
    assert ("legacy_owner_bootstrap_retirement" in document) is bool(delete)


def test_terraform_apply_requires_a_validated_plan(
    transaction: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Refuse apply after inspection when no reviewed plan exists, before the apply prompt."""

    records_root, deployment_id = transaction
    _terraform_fakes(monkeypatch)
    prompts = Prompts("y")
    monkeypatch.setattr("builtins.input", prompts)

    status = terraform_operator.main(_terraform_args("apply", records_root, deployment_id))

    assert status == 2
    assert len(prompts.asked) == 1
    assert "requires an exact validated plan" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("delete", "prompt"),
    [
        (0, "Proceed with exact Terraform apply? [y/N] "),
        (1, "Apply the exact approved legacy retirement plan? [y/N] "),
    ],
)
def test_terraform_apply_uses_the_saved_plan_and_reports_the_result(
    delete: int,
    prompt: str,
    transaction: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Apply only the reviewed plan, wiring the legacy-retirement preparation hook."""

    records_root, deployment_id = transaction
    calls = _terraform_fakes(monkeypatch)
    plan = _plan(delete)
    monkeypatch.setattr(terraform_operator, "load_validated_plan_if_present", lambda **_: plan)
    monkeypatch.setattr(terraform_operator, "load_apply_result_if_present", lambda **_: None)
    prepared: list[dict[str, Any]] = []
    monkeypatch.setattr(
        terraform_operator,
        "prepare_legacy_owner_bootstrap_database_retirement",
        lambda **kwargs: prepared.append(kwargs),
    )

    def apply_layer_plan(**kwargs: Any) -> SimpleNamespace:
        kwargs["prepare_legacy_retirement"](plan)
        return SimpleNamespace(status="succeeded", saved_plan_digest=PLAN_DIGEST)

    monkeypatch.setattr(terraform_operator, "apply_layer_plan", apply_layer_plan)
    prompts = Prompts("y", "y")
    monkeypatch.setattr("builtins.input", prompts)

    status = terraform_operator.main(_terraform_args("apply", records_root, deployment_id))

    captured = capsys.readouterr()
    document = json.loads(captured.out)
    assert status == 0
    assert prompts.asked[1] == prompt
    assert "without replanning" in captured.err
    assert prepared[0]["operator_account"] == ACCOUNT
    assert prepared[0]["runner"] is calls.gcloud[0]
    assert document["applied"] is True
    assert (document.get("legacy_owner_bootstrap_retirement") == "completed") is bool(delete)


def test_terraform_output_records_bootstrap_backend_selection(
    transaction: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Record output and add the bootstrap backend selection for the bootstrap layer."""

    records_root, deployment_id = transaction
    _terraform_fakes(monkeypatch)
    monkeypatch.setattr(
        terraform_operator,
        "record_layer_output",
        lambda **_: SimpleNamespace(output_digest="sha256:" + "c" * 64),
    )
    monkeypatch.setattr(
        OperatorRecordStore,
        "load_bootstrap_backend_selection",
        lambda _self, _directory: SimpleNamespace(
            backend_mode="remote_reuse", state_prefix="finance/bootstrap"
        ),
    )
    monkeypatch.setattr("builtins.input", Prompts("y", "y"))

    status = terraform_operator.main(
        _terraform_args("output", records_root, deployment_id, layer="bootstrap")
    )

    document = json.loads(capsys.readouterr().out)
    assert status == 0
    assert document["output_digest"] == "sha256:" + "c" * 64
    assert document["bootstrap_backend_mode"] == "remote_reuse"
    assert document["bootstrap_state_prefix"] == "finance/bootstrap"


# --------------------------------------------------------------------------------------------
# image_publication.main
# --------------------------------------------------------------------------------------------


def _image_fakes(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Replace the Docker, registry and publication collaborators of image publication."""

    calls = SimpleNamespace(runners=[], source_logins=[], authenticators=[], published=[])

    def runner() -> object:
        created = object()
        calls.runners.append(created)
        return created

    def authenticator(**kwargs: Any) -> object:
        calls.authenticators.append(kwargs)
        return "artifact-registry-authenticator"

    def publish(**kwargs: Any) -> SimpleNamespace:
        calls.published.append(kwargs)
        record = SimpleNamespace(
            deployment_id=kwargs["deployment_directory"].name,
            region=kwargs["region"],
            application_source_revision="5" * 40,
        )
        return SimpleNamespace(record=record, status="created")

    monkeypatch.setattr(image_publication, "SubprocessCommandRunner", runner)
    monkeypatch.setattr(
        image_publication, "_authenticate_source_registry", calls.source_logins.append
    )
    monkeypatch.setattr(image_publication, "ArtifactRegistryDockerAuthenticator", authenticator)
    monkeypatch.setattr(image_publication, "publish_transaction_images", publish)
    return calls


def _image_args(records_root: Path, deployment_id: str) -> list[str]:
    return ["--deployment-id", deployment_id, "--records-root", str(records_root)]


def test_image_publication_stops_before_docker_when_not_approved(
    transaction: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Refuse without creating a runner or logging in to any registry."""

    records_root, deployment_id = transaction
    calls = _image_fakes(monkeypatch)
    prompts = Prompts(EOFError())
    monkeypatch.setattr("builtins.input", prompts)

    status = image_publication.main(_image_args(records_root, deployment_id))

    err = capsys.readouterr().err
    assert status == 2
    assert prompts.asked == ["Publish this exact image set? [y/N] "]
    assert calls.runners == []
    assert calls.source_logins == []
    assert "image publication was not approved" in err
    assert "copies backend, frontend" in err


def test_image_publication_publishes_with_the_resolved_docker_configuration(
    transaction: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Log in to the source registry once and pass DOCKER_CONFIG and the region through."""

    records_root, deployment_id = transaction
    calls = _image_fakes(monkeypatch)
    monkeypatch.setenv("DOCKER_CONFIG", str(tmp_path / "docker"))
    monkeypatch.setattr("builtins.input", Prompts("y"))

    status = image_publication.main(_image_args(records_root, deployment_id))

    document = json.loads(capsys.readouterr().out)
    assert status == 0
    assert calls.source_logins == calls.runners
    assert calls.authenticators[0]["configuration_path"] == tmp_path / "docker" / "config.json"
    assert calls.authenticators[0]["runner"] is calls.runners[0]
    assert calls.published[0]["artifact_registry_authenticator"] == (
        "artifact-registry-authenticator"
    )
    assert document == {
        "deployment_id": deployment_id,
        "operation": "image-publication",
        "region": calls.published[0]["region"],
        "source_revision": "5" * 40,
        "status": "created",
    }


def test_image_publication_asks_to_revalidate_an_existing_record(
    transaction: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Show the revalidation prompt, not the publish prompt, when a record already exists."""

    records_root, deployment_id = transaction
    _image_fakes(monkeypatch)
    directory = OperatorRecordStore(records_root).find_deployment(deployment_id)
    (directory / IMAGE_PUBLICATION_RELATIVE_PATH).write_text("{}", encoding="utf-8")
    prompts = Prompts("n")
    monkeypatch.setattr("builtins.input", prompts)

    status = image_publication.main(_image_args(records_root, deployment_id))

    assert status == 2
    assert prompts.asked == ["Revalidate this exact image publication? [y/N] "]
    assert "revalidates GitHub provenance" in capsys.readouterr().err


def test_image_publication_refuses_when_docker_configuration_is_unlocatable(
    transaction: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Refuse after source login when neither DOCKER_CONFIG nor HOME is set."""

    records_root, deployment_id = transaction
    calls = _image_fakes(monkeypatch)
    monkeypatch.delenv("DOCKER_CONFIG", raising=False)
    monkeypatch.delenv("HOME", raising=False)
    monkeypatch.setattr("builtins.input", Prompts("y"))

    status = image_publication.main(_image_args(records_root, deployment_id))

    assert status == 2
    assert calls.published == []
    assert "Docker configuration location is unavailable" in capsys.readouterr().err


def test_image_publication_refuses_an_invalid_debug_setting(
    transaction: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Refuse an ambiguous FA_DEBUG value before reading any record."""

    records_root, deployment_id = transaction
    monkeypatch.setenv("FA_DEBUG", "sometimes")

    status = image_publication.main(_image_args(records_root, deployment_id))

    assert status == 2
    assert "FA_DEBUG must be one of" in capsys.readouterr().err


# --------------------------------------------------------------------------------------------
# source_images.main
# --------------------------------------------------------------------------------------------


CONTEXT = SourceImageContext(
    repository="example/finance",
    workflow="images.yml",
    branch="feat/example",
    revision="6" * 40,
    deployment_id=None,
    qualification_kind=None,
)


def _source_image_fakes(
    monkeypatch: pytest.MonkeyPatch,
    *,
    needs_dispatch: bool,
    contexts: list[SourceImageContext] | None = None,
) -> list[bool]:
    """Fake context resolution and the workflow operation; return dispatch approvals seen."""

    resolved = list(contexts or [CONTEXT, CONTEXT])
    monkeypatch.setattr(source_images, "resolve_source_image_context", lambda **_: resolved.pop(0))
    monkeypatch.setattr(source_images, "SubprocessCommandRunner", lambda: "gh-runner")
    approvals: list[bool] = []

    def ensure(context: SourceImageContext, runner: object, *, dispatch_approved: bool) -> Any:
        assert runner == "gh-runner"
        approvals.append(dispatch_approved)
        if needs_dispatch and not dispatch_approved:
            raise SourceImageDispatchApprovalRequired()
        return SourceImageResult(
            context=context, run_id=42, status="created" if dispatch_approved else "unchanged"
        )

    monkeypatch.setattr(source_images, "ensure_source_images", ensure)
    return approvals


def test_source_images_reuses_an_existing_run_without_prompting(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Return the existing run when no dispatch is needed."""

    approvals = _source_image_fakes(monkeypatch, needs_dispatch=False)
    monkeypatch.setattr("builtins.input", Prompts())

    status = source_images.main([])

    document = json.loads(capsys.readouterr().out)
    assert status == 0
    assert approvals == [False]
    assert document["status"] == "unchanged"
    assert document["run_id"] == 42


def test_source_images_dispatches_only_after_approval_of_an_unchanged_source(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Preview, ask once, re-resolve the source, then dispatch with approval."""

    approvals = _source_image_fakes(monkeypatch, needs_dispatch=True)
    prompts = Prompts("yes")
    monkeypatch.setattr("builtins.input", prompts)

    status = source_images.main([])

    captured = capsys.readouterr()
    assert status == 0
    assert approvals == [False, True]
    assert prompts.asked == ["Create these exact source images? [y/N] "]
    assert f"Source revision: {CONTEXT.revision}" in captured.err
    assert json.loads(captured.out)["status"] == "created"


@pytest.mark.parametrize("answer", ["", "nope", EOFError()])
def test_source_images_does_not_dispatch_when_declined(
    answer: str | BaseException,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Refuse without a second workflow call when the operator does not say yes."""

    approvals = _source_image_fakes(monkeypatch, needs_dispatch=True)
    monkeypatch.setattr("builtins.input", Prompts(answer))

    status = source_images.main([])

    assert status == 2
    assert approvals == [False]
    assert "source image creation was not approved" in capsys.readouterr().err


def test_source_images_refuses_when_the_source_changes_after_approval(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Refuse to dispatch for a revision other than the one the operator approved."""

    moved = SourceImageContext(
        repository=CONTEXT.repository,
        workflow=CONTEXT.workflow,
        branch=CONTEXT.branch,
        revision="7" * 40,
        deployment_id=None,
        qualification_kind=None,
    )
    approvals = _source_image_fakes(monkeypatch, needs_dispatch=True, contexts=[CONTEXT, moved])
    monkeypatch.setattr("builtins.input", Prompts("y"))

    status = source_images.main([])

    assert status == 2
    assert approvals == [False]
    assert "changed after approval" in capsys.readouterr().err


# --------------------------------------------------------------------------------------------
# Terraform CLI approval and identity helpers
# --------------------------------------------------------------------------------------------


class ScriptedGcloud:
    """Return one scripted result per gcloud call and remember the arguments."""

    def __init__(self, *results: tuple[int, str]) -> None:
        self.results = list(results)
        self.calls: list[list[str]] = []

    def run(self, arguments: list[str]) -> CommandResult:
        self.calls.append(arguments)
        returncode, stdout = self.results.pop(0)
        return CommandResult(returncode=returncode, stdout=stdout, stderr="")


ACTIVE = json.dumps([{"account": ACCOUNT, "status": "ACTIVE"}])


def test_active_account_and_adc_returns_the_single_active_account() -> None:
    """Read the active account and require an application-default token."""

    gcloud = ScriptedGcloud((0, ACTIVE), (0, "adc-token\n"))

    account = terraform_operator.active_account_and_adc(cast(GcloudCommandRunner, gcloud))

    assert account == ACCOUNT
    assert gcloud.calls[1] == ["auth", "application-default", "print-access-token"]


@pytest.mark.parametrize(
    ("account_result", "adc_result", "message"),
    [
        ((1, ""), (0, "adc-token"), "application-default login are required"),
        ((0, ACTIVE), (1, ""), "application-default login are required"),
        ((0, "not json"), (0, "adc-token"), "active gcloud account readback failed"),
        ((0, "[]"), (0, "adc-token"), "exactly one active gcloud account"),
        ((0, ACTIVE), (0, "  "), "exactly one active gcloud account"),
    ],
)
def test_active_account_and_adc_refuses_missing_or_ambiguous_identity(
    account_result: tuple[int, str], adc_result: tuple[int, str], message: str
) -> None:
    """Refuse a missing login, unreadable account list, or empty ADC token."""

    gcloud = ScriptedGcloud(account_result, adc_result)

    with pytest.raises(ProjectOperationError, match=message):
        terraform_operator.active_account_and_adc(cast(GcloudCommandRunner, gcloud))


@pytest.mark.parametrize("resources", [(), ("module.foundation.unrelated",)])
def test_legacy_retirement_approval_refuses_an_unexpected_resource_set(
    resources: tuple[str, ...], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Never prompt for an empty or non-legacy retirement set."""

    monkeypatch.setattr("builtins.input", Prompts())

    with pytest.raises(terraform_operator.TerraformOperatorError, match="set is invalid"):
        terraform_operator.approve_legacy_owner_bootstrap_retirement(resources)


@pytest.mark.parametrize(("answer", "approved"), [("yes", True), ("", False)])
def test_legacy_retirement_approval_lists_each_resource_then_asks(
    answer: str,
    approved: bool,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Show every exact resource before the one-time retirement prompt."""

    resources = tuple(terraform_operator.LEGACY_OWNER_BOOTSTRAP_RETIREMENT_RESOURCES)
    prompts = Prompts(answer)
    monkeypatch.setattr("builtins.input", prompts)

    assert terraform_operator.approve_legacy_owner_bootstrap_retirement(resources) is approved

    err = capsys.readouterr().err
    assert prompts.asked == ["Approve this exact one-time legacy retirement? [y/N] "]
    assert all(f"  - {resource}" in err for resource in resources)


def test_image_publication_records_an_unclassified_failure(
    transaction: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Record an unforeseen publication exception once and exit with its documented 1."""

    records_root, deployment_id = transaction
    _image_fakes(monkeypatch)

    def publish(**_kwargs: Any) -> NoReturn:
        raise KeyError("raw-publication-detail")

    monkeypatch.setattr(image_publication, "publish_transaction_images", publish)
    monkeypatch.setattr("builtins.input", Prompts("y"))
    monkeypatch.setenv("HOME", str(records_root))

    status = image_publication.main(_image_args(records_root, deployment_id))

    err = capsys.readouterr().err
    assert status == 1
    assert err.count("event=unexpected-error") == 1
    assert "raw-publication-detail" not in err


# --------------------------------------------------------------------------------------------
# Local record and guard CLIs: source_check, layer_inputs_cli, detachment_cli
# --------------------------------------------------------------------------------------------


def test_source_check_reports_the_matched_source(
    transaction: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Print the bounded match document for the transaction's own source."""

    records_root, deployment_id = transaction
    monkeypatch.setattr(
        source_check,
        "verify_repository_source",
        lambda intent, repository_root: RepositoryState(
            revision=intent.application_source_revision,
            branch="feat/platform-application-attachments",
            clean=True,
            pushed=True,
        ),
    )

    status = source_check.main(
        ["--deployment-id", deployment_id, "--records-root", str(records_root)]
    )

    document = json.loads(capsys.readouterr().out)
    assert status == 0
    assert document["status"] == "matched"
    assert document["source_clean"] is True
    assert document["deployment_id"] == deployment_id


def test_source_check_refuses_an_unknown_deployment(
    transaction: tuple[Path, str], capsys: pytest.CaptureFixture[str]
) -> None:
    """Refuse a deployment ID that has no transaction."""

    records_root, _deployment_id = transaction

    status = source_check.main(["--deployment-id", "missing", "--records-root", str(records_root)])

    assert status == 2
    assert "source check refused" in capsys.readouterr().err


def test_layer_inputs_cli_writes_the_layer_input(
    transaction: tuple[Path, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Pass the selected layer and project environment through and report the record."""

    records_root, deployment_id = transaction
    received: dict[str, Any] = {}
    monkeypatch.setattr(
        layer_inputs_cli, "load_layer_project_environment", lambda _path: _project_environment()
    )

    def ensure(**kwargs: Any) -> SimpleNamespace:
        received.update(kwargs)
        return SimpleNamespace(path=Path("variables.tfvars.json"), status="created")

    monkeypatch.setattr(layer_inputs_cli, "ensure_layer_variables", ensure)

    status = layer_inputs_cli.main(
        [
            "--layer",
            "delivery",
            "--deployment-id",
            deployment_id,
            "--records-root",
            str(records_root),
        ]
    )

    assert status == 0
    assert received["layer"] == "delivery"
    assert received["project_environment"] == _project_environment()
    assert json.loads(capsys.readouterr().out) == {
        "deployment_id": deployment_id,
        "layer": "delivery",
        "operation": "terraform-layer-input-create",
        "record": "variables.tfvars.json",
        "status": "created",
    }


def test_layer_inputs_cli_refuses_an_unknown_deployment(
    transaction: tuple[Path, str], capsys: pytest.CaptureFixture[str]
) -> None:
    """Refuse before loading the project environment when the deployment is unknown."""

    records_root, _deployment_id = transaction

    status = layer_inputs_cli.main(
        ["--layer", "delivery", "--deployment-id", "missing", "--records-root", str(records_root)]
    )

    assert status == 2
    assert "layer input operation refused" in capsys.readouterr().err


def _write(path: Path, content: str) -> str:
    path.write_text(content, encoding="utf-8")
    return str(path)


@pytest.mark.parametrize(
    ("evidence", "message"),
    [
        ("[]", "must be an object"),
        ("{not json", "refused before mutation"),
        (" " * (detachment_cli.MAX_DOCUMENT_BYTES + 1), "exceeds the detachment guard size limit"),
    ],
)
def test_detachment_cli_refuses_unusable_evidence(
    evidence: str, message: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Refuse non-object, malformed, or oversized evidence before any mutation."""

    status = detachment_cli.main(
        [
            "--evidence",
            _write(tmp_path / "evidence.json", evidence),
            "--expectation",
            _write(tmp_path / "expectation.json", "{}"),
        ]
    )

    assert status == 2
    assert message in capsys.readouterr().err


def test_detachment_cli_accepts_evidence_the_guard_accepts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Pass both documents to the guard and report acceptance only when it passes."""

    received: list[Any] = []
    monkeypatch.setattr(DestructionExpectation, "model_validate", classmethod(lambda _cls, v: v))
    monkeypatch.setattr(
        detachment_cli,
        "require_current_detachment",
        lambda evidence, expectation, now: received.append((evidence, expectation)),
    )

    status = detachment_cli.main(
        [
            "--evidence",
            _write(tmp_path / "evidence.json", '{"evidence": 1}'),
            "--expectation",
            _write(tmp_path / "expectation.json", '{"expectation": 2}'),
        ]
    )

    assert status == 0
    assert received == [({"evidence": 1}, {"expectation": 2})]
    assert "accepted for the exact Finance target set" in capsys.readouterr().out
