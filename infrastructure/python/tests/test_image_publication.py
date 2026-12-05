"""Digest-preserving Candidate image publication tests."""

from __future__ import annotations

import io
import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import pytest

from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.image_publication import (
    ArtifactRegistryDockerAuthenticator,
    CommandResult,
    ImagePublicationError,
    _authenticate_source_registry,
    publish_transaction_images,
)
from finance_assistant_infrastructure.operator_diagnostics import OperatorDiagnostics
from finance_assistant_infrastructure.operator_records import (
    OperatorRecordStore,
    RepositoryState,
    build_deployment_intent,
    build_runtime_profile,
)

REVISION = "5" * 40
DIGESTS = {
    "backend": f"sha256:{'a' * 64}",
    "frontend": f"sha256:{'b' * 64}",
    "proxy": f"sha256:{'c' * 64}",
}


class FakeRegistryRunner:
    """Return exact source manifests and emulate initially absent target tags."""

    def __init__(self, docker_configuration_path: Path) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.target_digests: dict[str, str] = {}
        self.target_descriptors: dict[str, dict[str, object]] = {}
        self.docker_configuration_path = docker_configuration_path

    def run(
        self,
        arguments: Sequence[str],
        *,
        timeout_seconds: int,
        input_text: str | None = None,
    ) -> CommandResult:
        del timeout_seconds
        assert input_text is None
        command = tuple(arguments)
        self.calls.append(command)
        joined = " ".join(command)
        if command[:4] == ("docker", "buildx", "imagetools", "inspect"):
            if "--raw" in command:
                reference = command[4]
                descriptor = self.target_descriptors.get(reference)
                if descriptor is None:
                    return CommandResult(1, "", "not found")
                return CommandResult(0, json.dumps(descriptor), "")
            name = (
                "backend"
                if "backend" in joined
                else "frontend"
                if "frontend" in joined
                else "proxy"
            )
            return CommandResult(0, json.dumps({"digest": DIGESTS[name]}), "")
        if command[:3] == ("gh", "attestation", "verify"):
            return CommandResult(0, "verified", "")
        if command[:4] == ("gcloud", "auth", "configure-docker", "us-west1-docker.pkg.dev"):
            self.docker_configuration_path.parent.mkdir(parents=True, exist_ok=True)
            self.docker_configuration_path.write_text(
                json.dumps({"credHelpers": {"us-west1-docker.pkg.dev": "gcloud"}}),
                encoding="utf-8",
            )
            return CommandResult(0, "configured", "")
        if command[:5] == ("gcloud", "artifacts", "docker", "images", "describe"):
            reference = command[5]
            if "@sha256:" in reference:
                return CommandResult(0, reference.rsplit("@", 1)[1] + "\n", "")
            if reference in self.target_digests:
                return CommandResult(0, self.target_digests[reference] + "\n", "")
            return CommandResult(1, "", "not found")
        if command[:4] == ("gcloud", "artifacts", "repositories", "describe"):
            return CommandResult(
                0,
                "projects/finance-app-staging/locations/us-west1/repositories/finance-containers\n",
                "",
            )
        if command[:4] == ("docker", "buildx", "imagetools", "create"):
            target = command[command.index("--tag") + 1]
            self.target_digests[target] = command[-1].rsplit("@", 1)[1]
            return CommandResult(0, "copied", "")
        raise AssertionError(f"unexpected command: {command}")


class FakeAuthenticationRunner:
    """Emulate GitHub-to-GHCR authentication while retaining only non-secret facts."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.credential_input_received = False

    def run(
        self,
        arguments: Sequence[str],
        *,
        timeout_seconds: int,
        input_text: str | None = None,
    ) -> CommandResult:
        del timeout_seconds
        command = tuple(arguments)
        self.calls.append(command)
        if command[:3] == ("gh", "auth", "status"):
            return CommandResult(0, "authenticated", "")
        if command[:3] == ("gh", "api", "user"):
            return CommandResult(0, "finance-operator\n", "")
        if command[:3] == ("gh", "auth", "token"):
            return CommandResult(0, "synthetic-registry-token\n", "")
        if command[:3] == ("docker", "login", "ghcr.io"):
            self.credential_input_received = input_text == "synthetic-registry-token\n"
            return CommandResult(0, "login succeeded", "")
        raise AssertionError(f"unexpected command: {command}")


class UnexpectedCommandRunner:
    """Fail when an already satisfied authentication posture invokes a command."""

    def run(
        self,
        arguments: Sequence[str],
        *,
        timeout_seconds: int,
        input_text: str | None = None,
    ) -> CommandResult:
        del arguments, timeout_seconds, input_text
        pytest.fail("configured Docker authentication must not invoke a provider command")


class ConfiguringDockerRunner:
    """Emulate gcloud persisting one Docker credential-helper entry."""

    def __init__(self, configuration_path: Path) -> None:
        self.configuration_path = configuration_path
        self.calls: list[tuple[str, ...]] = []

    def run(
        self,
        arguments: Sequence[str],
        *,
        timeout_seconds: int,
        input_text: str | None = None,
    ) -> CommandResult:
        del timeout_seconds
        assert input_text is None
        command = tuple(arguments)
        self.calls.append(command)
        assert command == (
            "gcloud",
            "auth",
            "configure-docker",
            "us-west1-docker.pkg.dev",
            "--quiet",
        )
        self.configuration_path.parent.mkdir(parents=True, exist_ok=True)
        self.configuration_path.write_text(
            json.dumps({"credHelpers": {"us-west1-docker.pkg.dev": "gcloud"}}),
            encoding="utf-8",
        )
        return CommandResult(0, "configured", "")


class NonPersistingDockerRunner:
    """Report gcloud success without creating the required helper entry."""

    def run(
        self,
        arguments: Sequence[str],
        *,
        timeout_seconds: int,
        input_text: str | None = None,
    ) -> CommandResult:
        del arguments, timeout_seconds, input_text
        return CommandResult(0, "configured", "")


def test_artifact_registry_authentication_reuses_configured_helper(tmp_path: Path) -> None:
    """Do not prompt or rewrite Docker configuration when gcloud already owns the host."""

    configuration_path = tmp_path / "docker" / "config.json"
    configuration_path.parent.mkdir()
    configuration_path.write_text(
        json.dumps({"credHelpers": {"us-west1-docker.pkg.dev": "gcloud"}}),
        encoding="utf-8",
    )
    prompts: list[str] = []
    output = io.StringIO()

    def reject_unexpected_prompt(prompt: str) -> bool:
        prompts.append(prompt)
        return False

    authenticator = ArtifactRegistryDockerAuthenticator(
        runner=UnexpectedCommandRunner(),
        configuration_path=configuration_path,
        confirm=reject_unexpected_prompt,
        output=output,
    )

    assert authenticator.ensure("us-west1-docker.pkg.dev") == "unchanged"
    assert prompts == []
    assert "already configured" in output.getvalue()


def test_artifact_registry_authentication_configures_missing_helper_after_approval(
    tmp_path: Path,
) -> None:
    """Approve, configure, and read back a missing Artifact Registry credential helper."""

    configuration_path = tmp_path / "docker" / "config.json"
    runner = ConfiguringDockerRunner(configuration_path)
    prompts: list[str] = []
    output = io.StringIO()

    def approve_configuration(prompt: str) -> bool:
        prompts.append(prompt)
        return True

    authenticator = ArtifactRegistryDockerAuthenticator(
        runner=runner,
        configuration_path=configuration_path,
        confirm=approve_configuration,
        output=output,
    )

    assert authenticator.ensure("us-west1-docker.pkg.dev") == "configured"
    assert prompts == [
        "Configure Docker authentication for us-west1-docker.pkg.dev using gcloud? [y/N] "
    ]
    assert len(runner.calls) == 1
    assert "will update local Docker configuration" in output.getvalue()
    assert "configured and verified" in output.getvalue()


def test_artifact_registry_authentication_requires_approval_and_persisted_readback(
    tmp_path: Path,
) -> None:
    """Refuse an unapproved or unverified local Docker configuration mutation."""

    configuration_path = tmp_path / "docker" / "config.json"
    denied = ArtifactRegistryDockerAuthenticator(
        runner=UnexpectedCommandRunner(),
        configuration_path=configuration_path,
        confirm=lambda _prompt: False,
        output=io.StringIO(),
    )
    with pytest.raises(ImagePublicationError, match="was not approved"):
        denied.ensure("us-west1-docker.pkg.dev")

    unverified = ArtifactRegistryDockerAuthenticator(
        runner=NonPersistingDockerRunner(),
        configuration_path=configuration_path,
        confirm=lambda _prompt: True,
        output=io.StringIO(),
    )
    with pytest.raises(ImagePublicationError, match="was not persisted"):
        unverified.ensure("us-west1-docker.pkg.dev")


def test_artifact_registry_authentication_records_unexpected_config_read_at_boundary(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Record an unforeseen Docker-config exception once without exposing its raw message."""

    def fail_read(*args: object, **kwargs: object) -> str:
        del args, kwargs
        raise RuntimeError("private Docker configuration failure")

    monkeypatch.setattr(Path, "read_text", fail_read)
    output = io.StringIO()
    authenticator = ArtifactRegistryDockerAuthenticator(
        runner=UnexpectedCommandRunner(),
        configuration_path=tmp_path / "docker" / "config.json",
        confirm=lambda _prompt: False,
        output=output,
        diagnostics=OperatorDiagnostics("docker-credential-config", output=output),
    )

    with pytest.raises(UnexpectedInfrastructureError):
        authenticator.ensure("us-west1-docker.pkg.dev")
    assert output.getvalue().count("event=unexpected-error") == 1
    assert "private Docker configuration failure" not in output.getvalue()


def test_source_registry_authentication_uses_stdin_without_token_arguments() -> None:
    """Keep the GitHub credential out of command arguments and operator output."""

    runner = FakeAuthenticationRunner()

    _authenticate_source_registry(runner)

    assert runner.credential_input_received is True
    assert all(
        "synthetic-registry-token" not in argument for call in runner.calls for argument in call
    )


def test_publication_verifies_provenance_and_preserves_all_three_digests(
    tmp_path: Path,
) -> None:
    """Bind exact Candidate artifacts only after attestation, copy, and provider readback."""

    profile = build_runtime_profile(qualification_kind="candidate", runtime_overrides={})
    intent = build_deployment_intent(
        qualification_kind="candidate",
        repository_state=RepositoryState(
            revision=REVISION,
            branch="feat/platform-application-attachments",
            clean=True,
            pushed=True,
        ),
        project_id="finance-app-staging",
        project_number="123456789012",
        authenticated_gcloud_account="finance-operator@example.com",
        previous_attachment_revision=None,
        runtime_profile=profile,
        approved_at=datetime(2026, 12, 1, 21, 0, tzinfo=UTC),
    )
    store = OperatorRecordStore(tmp_path / ".operator-records")
    directory = store.write_intent(intent, profile)
    docker_configuration_path = tmp_path / "docker" / "config.json"
    runner = FakeRegistryRunner(docker_configuration_path)
    authenticator = ArtifactRegistryDockerAuthenticator(
        runner=runner,
        configuration_path=docker_configuration_path,
        confirm=lambda _prompt: True,
        output=io.StringIO(),
    )
    policy = {
        "source_repository": "hankgalt/ai_finance_assitant",
        "source_repositories": {
            "backend": "ghcr.io/hankgalt/ai-finance-assitant-backend",
            "frontend": "ghcr.io/hankgalt/ai-finance-assitant-frontend",
            "cloud_sql_proxy": ("gcr.io/cloud-sql-connectors/cloud-sql-proxy@" + DIGESTS["proxy"]),
        },
        "destination": {
            "repository_id": "finance-containers",
            "backend_image": "finance-assistant-backend",
            "frontend_image": "finance-assistant-frontend",
            "cloud_sql_proxy_image": "cloud-sql-proxy",
        },
    }

    result = publish_transaction_images(
        store=store,
        deployment_directory=directory,
        region="us-west1",
        runner=runner,
        artifact_registry_authenticator=authenticator,
        policy=policy,
        published_at=datetime(2026, 12, 1, 21, 2, tzinfo=UTC),
    )
    record = result.record

    assert result.status == "created"
    assert record.backend_source_image.endswith(DIGESTS["backend"])
    assert record.backend_image.endswith(DIGESTS["backend"])
    assert record.frontend_image.endswith(DIGESTS["frontend"])
    assert record.cloud_sql_proxy_image.endswith(DIGESTS["proxy"])
    assert sum(command[:3] == ("gh", "attestation", "verify") for command in runner.calls) == 2
    assert all(
        command[command.index("--source-ref") + 1]
        == "refs/heads/feat/platform-application-attachments"
        for command in runner.calls
        if command[:3] == ("gh", "attestation", "verify")
    )
    assert (
        sum(command[:4] == ("docker", "buildx", "imagetools", "create") for command in runner.calls)
        == 3
    )
    assert all(
        "--prefer-index=false" in command
        for command in runner.calls
        if command[:4] == ("docker", "buildx", "imagetools", "create")
    )
    assert (
        sum(
            command[:4] == ("gcloud", "auth", "configure-docker", "us-west1-docker.pkg.dev")
            for command in runner.calls
        )
        == 1
    )
    original_bytes = (directory / "records/image-publication.v1.json").read_bytes()
    replay = publish_transaction_images(
        store=store,
        deployment_directory=directory,
        region="us-west1",
        runner=runner,
        artifact_registry_authenticator=authenticator,
        policy=policy,
        published_at=datetime(2026, 12, 1, 22, 2, tzinfo=UTC),
    )

    assert replay.status == "unchanged"
    assert replay.record == record
    assert (directory / "records/image-publication.v1.json").read_bytes() == original_bytes
    assert sum(command[:3] == ("gh", "attestation", "verify") for command in runner.calls) == 4
    assert (
        sum(command[:4] == ("docker", "buildx", "imagetools", "create") for command in runner.calls)
        == 3
    )
    assert (
        sum(
            command[:4] == ("gcloud", "auth", "configure-docker", "us-west1-docker.pkg.dev")
            for command in runner.calls
        )
        == 1
    )


def test_candidate_reuses_exact_single_manifest_wrappers_from_dirty_publication(
    tmp_path: Path,
) -> None:
    """Bind an exact prior source without retagging Buildx's legacy single-child wrappers."""

    profile = build_runtime_profile(qualification_kind="candidate", runtime_overrides={})
    intent = build_deployment_intent(
        qualification_kind="candidate",
        repository_state=RepositoryState(
            revision=REVISION,
            branch="feat/platform-application-attachments",
            clean=True,
            pushed=True,
        ),
        project_id="finance-app-staging",
        project_number="123456789012",
        authenticated_gcloud_account="finance-operator@example.com",
        previous_attachment_revision=None,
        runtime_profile=profile,
        approved_at=datetime(2026, 12, 4, 5, 0, tzinfo=UTC),
    )
    store = OperatorRecordStore(tmp_path / ".operator-records")
    directory = store.write_intent(intent, profile)
    docker_configuration_path = tmp_path / "docker" / "config.json"
    docker_configuration_path.parent.mkdir()
    docker_configuration_path.write_text(
        json.dumps({"credHelpers": {"us-west1-docker.pkg.dev": "gcloud"}}),
        encoding="utf-8",
    )
    runner = FakeRegistryRunner(docker_configuration_path)
    target_root = "us-west1-docker.pkg.dev/finance-app-staging/finance-containers"
    target_names = {
        "backend": "finance-assistant-backend",
        "frontend": "finance-assistant-frontend",
        "proxy": "cloud-sql-proxy",
    }
    wrapper_digests = {
        "backend": f"sha256:{'d' * 64}",
        "frontend": f"sha256:{'e' * 64}",
        "proxy": f"sha256:{'f' * 64}",
    }
    for name, image_name in target_names.items():
        tag = REVISION if name != "proxy" else f"proxy-{DIGESTS[name].removeprefix('sha256:')}"
        reference = f"{target_root}/{image_name}:{tag}"
        runner.target_digests[reference] = wrapper_digests[name]
        runner.target_descriptors[reference] = {
            "mediaType": "application/vnd.docker.distribution.manifest.list.v2+json",
            "manifests": [
                {
                    "digest": DIGESTS[name],
                    "mediaType": "application/vnd.docker.distribution.manifest.v2+json",
                    "platform": {"architecture": "amd64", "os": "linux"},
                }
            ],
        }
    authenticator = ArtifactRegistryDockerAuthenticator(
        runner=runner,
        configuration_path=docker_configuration_path,
        confirm=lambda _prompt: False,
        output=io.StringIO(),
    )
    policy = {
        "source_repository": "hankgalt/ai_finance_assitant",
        "source_repositories": {
            "backend": "ghcr.io/hankgalt/ai-finance-assitant-backend",
            "frontend": "ghcr.io/hankgalt/ai-finance-assitant-frontend",
            "cloud_sql_proxy": ("gcr.io/cloud-sql-connectors/cloud-sql-proxy@" + DIGESTS["proxy"]),
        },
        "destination": {
            "repository_id": "finance-containers",
            "backend_image": target_names["backend"],
            "frontend_image": target_names["frontend"],
            "cloud_sql_proxy_image": target_names["proxy"],
        },
    }

    result = publish_transaction_images(
        store=store,
        deployment_directory=directory,
        region="us-west1",
        runner=runner,
        artifact_registry_authenticator=authenticator,
        policy=policy,
        published_at=datetime(2026, 12, 4, 5, 1, tzinfo=UTC),
    )

    assert result.status == "created"
    assert result.record.backend_image.endswith(DIGESTS["backend"])
    assert result.record.frontend_image.endswith(DIGESTS["frontend"])
    assert result.record.cloud_sql_proxy_image.endswith(DIGESTS["proxy"])
    assert not any(
        command[:4] == ("docker", "buildx", "imagetools", "create") for command in runner.calls
    )

    backend_reference = f"{target_root}/{target_names['backend']}:{REVISION}"
    backend_descriptor = runner.target_descriptors[backend_reference]
    backend_manifests = backend_descriptor["manifests"]
    assert isinstance(backend_manifests, list)
    backend_manifests.append(
        {
            "digest": f"sha256:{'9' * 64}",
            "mediaType": "application/vnd.docker.distribution.manifest.v2+json",
            "platform": {"architecture": "arm64", "os": "linux"},
        }
    )
    with pytest.raises(ImagePublicationError, match="different digest"):
        publish_transaction_images(
            store=store,
            deployment_directory=directory,
            region="us-west1",
            runner=runner,
            artifact_registry_authenticator=authenticator,
            policy=policy,
        )


def test_publication_replay_fails_closed_when_registry_tag_digest_changes(
    tmp_path: Path,
) -> None:
    """Never accept an immutable local record when current provider readback conflicts."""

    profile = build_runtime_profile(qualification_kind="candidate", runtime_overrides={})
    intent = build_deployment_intent(
        qualification_kind="candidate",
        repository_state=RepositoryState(
            revision=REVISION,
            branch="feat/platform-application-attachments",
            clean=True,
            pushed=True,
        ),
        project_id="finance-app-staging",
        project_number="123456789012",
        authenticated_gcloud_account="finance-operator@example.com",
        previous_attachment_revision=None,
        runtime_profile=profile,
        approved_at=datetime(2026, 12, 1, 21, 0, tzinfo=UTC),
    )
    store = OperatorRecordStore(tmp_path / ".operator-records")
    directory = store.write_intent(intent, profile)
    docker_configuration_path = tmp_path / "docker" / "config.json"
    runner = FakeRegistryRunner(docker_configuration_path)
    authenticator = ArtifactRegistryDockerAuthenticator(
        runner=runner,
        configuration_path=docker_configuration_path,
        confirm=lambda _prompt: True,
        output=io.StringIO(),
    )
    policy = {
        "source_repository": "hankgalt/ai_finance_assitant",
        "source_repositories": {
            "backend": "ghcr.io/hankgalt/ai-finance-assitant-backend",
            "frontend": "ghcr.io/hankgalt/ai-finance-assitant-frontend",
            "cloud_sql_proxy": ("gcr.io/cloud-sql-connectors/cloud-sql-proxy@" + DIGESTS["proxy"]),
        },
        "destination": {
            "repository_id": "finance-containers",
            "backend_image": "finance-assistant-backend",
            "frontend_image": "finance-assistant-frontend",
            "cloud_sql_proxy_image": "cloud-sql-proxy",
        },
    }
    publish_transaction_images(
        store=store,
        deployment_directory=directory,
        region="us-west1",
        runner=runner,
        artifact_registry_authenticator=authenticator,
        policy=policy,
        published_at=datetime(2026, 12, 1, 21, 2, tzinfo=UTC),
    )
    backend_tag = next(reference for reference in runner.target_digests if "backend" in reference)
    runner.target_digests[backend_tag] = f"sha256:{'d' * 64}"

    with pytest.raises(ImagePublicationError, match="different digest"):
        publish_transaction_images(
            store=store,
            deployment_directory=directory,
            region="us-west1",
            runner=runner,
            artifact_registry_authenticator=authenticator,
            policy=policy,
        )

    runner.target_digests.pop(backend_tag)
    with pytest.raises(ImagePublicationError, match="target is unavailable"):
        publish_transaction_images(
            store=store,
            deployment_directory=directory,
            region="us-west1",
            runner=runner,
            artifact_registry_authenticator=authenticator,
            policy=policy,
        )
    assert (
        sum(command[:4] == ("docker", "buildx", "imagetools", "create") for command in runner.calls)
        == 3
    )
