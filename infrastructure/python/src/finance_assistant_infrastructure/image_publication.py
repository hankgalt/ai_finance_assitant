"""Digest-preserving Finance image publication behind an injectable provider seam."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol, cast

from finance_assistant_infrastructure.integration_input import (
    consume_infrastructure_integration_input,
)
from finance_assistant_infrastructure.operator_records import (
    DEFAULT_OPERATOR_RECORDS_ROOT,
    IMAGE_PUBLICATION_RELATIVE_PATH,
    INTEGRATION_INPUT_RELATIVE_PATH,
    ImagePublicationRecord,
    OperatorRecordError,
    OperatorRecordStore,
    PlatformIntegrationRecord,
    read_private_json,
)

REPO_ROOT = Path(__file__).resolve().parents[4]
IMAGE_POLICY_PATH = REPO_ROOT / "contracts/deployment/app-platform-images.v1.json"


class ImagePublicationError(RuntimeError):
    """Raised when image provenance, copy, or readback cannot pass without leaking output."""


@dataclass(frozen=True, slots=True)
class CommandResult:
    """Captured bounded command result kept inside the image adapter."""

    returncode: int
    stdout: str
    stderr: str


@dataclass(frozen=True, slots=True)
class ImagePublicationResult:
    """Created or provider-revalidated unchanged publication outcome."""

    record: ImagePublicationRecord
    status: Literal["created", "unchanged"]


class CommandRunner(Protocol):
    """Run one argument vector without shell expansion."""

    def run(
        self,
        arguments: Sequence[str],
        *,
        timeout_seconds: int,
        input_text: str | None = None,
    ) -> CommandResult:
        """Return captured output for one image/provider command."""


class SubprocessCommandRunner:
    """Capture bounded external image commands without reflecting their output."""

    def run(
        self,
        arguments: Sequence[str],
        *,
        timeout_seconds: int,
        input_text: str | None = None,
    ) -> CommandResult:
        try:
            completed = subprocess.run(
                list(arguments),
                check=False,
                capture_output=True,
                text=True,
                input=input_text,
                timeout=timeout_seconds,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise ImagePublicationError("image publication command did not complete") from error
        return CommandResult(completed.returncode, completed.stdout, completed.stderr)


def load_image_policy(path: Path = IMAGE_POLICY_PATH) -> dict[str, Any]:
    """Read the committed non-secret image policy as one JSON object."""

    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ImagePublicationError("image policy is unavailable or invalid") from error
    if not isinstance(value, dict):
        raise ImagePublicationError("image policy is unavailable or invalid")
    return cast(dict[str, Any], value)


def _manifest_digest(runner: CommandRunner, reference: str) -> str:
    result = runner.run(
        ["docker", "buildx", "imagetools", "inspect", reference, "--format", "{{json .Manifest}}"],
        timeout_seconds=120,
    )
    if result.returncode != 0:
        raise ImagePublicationError("source image digest could not be resolved")
    try:
        document = json.loads(result.stdout)
        digest = document["digest"]
    except (json.JSONDecodeError, KeyError, TypeError) as error:
        raise ImagePublicationError("source image digest readback is invalid") from error
    if not isinstance(digest, str) or len(digest) != 71 or not digest.startswith("sha256:"):
        raise ImagePublicationError("source image digest readback is invalid")
    return digest


def _verify_attestation(
    runner: CommandRunner,
    *,
    reference: str,
    repository: str,
    source_revision: str,
    source_branch: str,
) -> None:
    result = runner.run(
        [
            "gh",
            "attestation",
            "verify",
            f"oci://{reference}",
            "--repo",
            repository,
            "--signer-workflow",
            f"{repository}/.github/workflows/images.yml",
            "--source-digest",
            source_revision,
            "--source-ref",
            f"refs/heads/{source_branch}",
            "--deny-self-hosted-runners",
        ],
        timeout_seconds=120,
    )
    if result.returncode != 0:
        raise ImagePublicationError("image provenance attestation did not verify")


def _authenticate_source_registry(runner: CommandRunner) -> None:
    """Authenticate Docker to GHCR from the active GitHub CLI session without logging tokens."""

    status = runner.run(["gh", "auth", "status"], timeout_seconds=30)
    if status.returncode != 0:
        raise ImagePublicationError("GitHub CLI authentication is unavailable")
    identity = runner.run(["gh", "api", "user", "--jq", ".login"], timeout_seconds=30)
    login = identity.stdout.strip()
    if (
        identity.returncode != 0
        or re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})", login) is None
    ):
        raise ImagePublicationError("GitHub registry identity could not be resolved")
    credential = runner.run(["gh", "auth", "token"], timeout_seconds=30)
    token = credential.stdout.strip()
    if credential.returncode != 0 or not token:
        raise ImagePublicationError("GitHub registry credential is unavailable")
    authenticated = runner.run(
        ["docker", "login", "ghcr.io", "--username", login, "--password-stdin"],
        timeout_seconds=60,
        input_text=f"{token}\n",
    )
    if authenticated.returncode != 0:
        raise ImagePublicationError("GitHub registry authentication failed")


def _gcloud_digest(
    runner: CommandRunner,
    *,
    reference: str,
    project_id: str,
) -> str | None:
    result = runner.run(
        [
            "gcloud",
            "artifacts",
            "docker",
            "images",
            "describe",
            reference,
            f"--project={project_id}",
            "--format=value(image_summary.digest)",
            "--quiet",
        ],
        timeout_seconds=120,
    )
    if result.returncode != 0:
        return None
    digest = result.stdout.strip()
    if len(digest) != 71 or not digest.startswith("sha256:"):
        raise ImagePublicationError("Artifact Registry digest readback is invalid")
    return digest


def _require_repository(runner: CommandRunner, *, project_id: str, region: str) -> None:
    result = runner.run(
        [
            "gcloud",
            "artifacts",
            "repositories",
            "describe",
            "finance-containers",
            f"--project={project_id}",
            f"--location={region}",
            "--format=value(name)",
            "--quiet",
        ],
        timeout_seconds=120,
    )
    if result.returncode != 0 or not result.stdout.strip().endswith(
        "/repositories/finance-containers"
    ):
        raise ImagePublicationError("Finance Artifact Registry repository is unavailable")


def _copy_if_needed(
    runner: CommandRunner,
    *,
    source: str,
    source_digest: str,
    target_repository: str,
    target_tag: str,
    project_id: str,
    region: str,
    copy_missing: bool,
) -> str:
    tagged_target = f"{target_repository}:{target_tag}"
    existing = _gcloud_digest(runner, reference=tagged_target, project_id=project_id)
    if existing is not None:
        if existing != source_digest:
            raise ImagePublicationError("immutable target tag already has a different digest")
        return f"{target_repository}@{existing}"
    if not copy_missing:
        raise ImagePublicationError("recorded Artifact Registry target is unavailable")
    _require_repository(runner, project_id=project_id, region=region)
    result = runner.run(
        [
            "docker",
            "buildx",
            "imagetools",
            "create",
            "--tag",
            tagged_target,
            f"{source}@{source_digest}",
        ],
        timeout_seconds=900,
    )
    if result.returncode != 0:
        raise ImagePublicationError("digest-preserving image copy failed")
    observed = _gcloud_digest(
        runner,
        reference=f"{target_repository}@{source_digest}",
        project_id=project_id,
    )
    if observed != source_digest:
        raise ImagePublicationError("Artifact Registry did not preserve the source digest")
    return f"{target_repository}@{observed}"


def publish_transaction_images(
    *,
    store: OperatorRecordStore,
    deployment_directory: Path,
    region: str,
    runner: CommandRunner,
    policy: Mapping[str, Any] | None = None,
    published_at: datetime | None = None,
) -> ImagePublicationResult:
    """Verify, copy, read back, and bind all three images for one exact transaction."""

    intent = store.load_intent(deployment_directory)
    record_path = deployment_directory / IMAGE_PUBLICATION_RELATIVE_PATH
    existing_record = (
        store.load_image_publication(deployment_directory)
        if record_path.exists() or record_path.is_symlink()
        else None
    )
    selected = dict(policy or load_image_policy())
    repository = selected.get("source_repository")
    sources = selected.get("source_repositories")
    destination = selected.get("destination")
    if (
        not isinstance(repository, str)
        or not isinstance(sources, Mapping)
        or not isinstance(destination, Mapping)
    ):
        raise ImagePublicationError("image policy is invalid")
    backend_repository = sources.get("backend")
    frontend_repository = sources.get("frontend")
    proxy_reference = sources.get("cloud_sql_proxy")
    target_repository_id = destination.get("repository_id")
    target_names = {
        "backend": destination.get("backend_image"),
        "frontend": destination.get("frontend_image"),
        "proxy": destination.get("cloud_sql_proxy_image"),
    }
    if (
        not all(
            isinstance(value, str) and value
            for value in (
                backend_repository,
                frontend_repository,
                proxy_reference,
                target_repository_id,
            )
        )
        or target_repository_id != "finance-containers"
        or not all(isinstance(value, str) and value for value in target_names.values())
    ):
        raise ImagePublicationError("image policy is invalid")
    source_tags = {
        "backend": f"{backend_repository}:{intent.application_source_revision}",
        "frontend": f"{frontend_repository}:{intent.application_source_revision}",
        "proxy": cast(str, proxy_reference),
    }
    source_digests = {
        name: _manifest_digest(runner, reference) for name, reference in source_tags.items()
    }
    if not cast(str, proxy_reference).endswith(f"@{source_digests['proxy']}"):
        raise ImagePublicationError("Cloud SQL proxy policy digest does not match its manifest")
    source_images = {
        name: f"{reference.split('@', 1)[0].split(':', 1)[0]}@{source_digests[name]}"
        for name, reference in source_tags.items()
    }
    for name in ("backend", "frontend"):
        _verify_attestation(
            runner,
            reference=source_images[name],
            repository=repository,
            source_revision=intent.application_source_revision,
            source_branch=intent.source_branch,
        )
    registry_host = f"{region}-docker.pkg.dev"
    auth = runner.run(
        ["gcloud", "auth", "configure-docker", registry_host, "--quiet"],
        timeout_seconds=120,
    )
    if auth.returncode != 0:
        raise ImagePublicationError("Artifact Registry Docker authentication failed")
    target_root = f"{registry_host}/{intent.project_id}/finance-containers"
    target_images = {
        name: _copy_if_needed(
            runner,
            source=source_images[name].split("@", 1)[0],
            source_digest=source_digests[name],
            target_repository=f"{target_root}/{target_names[name]}",
            target_tag=(
                intent.application_source_revision
                if name != "proxy"
                else f"proxy-{source_digests[name].removeprefix('sha256:')}"
            ),
            project_id=intent.project_id,
            region=region,
            copy_missing=existing_record is None,
        )
        for name in ("backend", "frontend", "proxy")
    }
    record = ImagePublicationRecord(
        deployment_id=intent.deployment_id,
        application_source_revision=intent.application_source_revision,
        project_id=intent.project_id,
        region=region,
        backend_source_image=source_images["backend"],
        frontend_source_image=source_images["frontend"],
        cloud_sql_proxy_source_image=source_images["proxy"],
        backend_image=target_images["backend"],
        frontend_image=target_images["frontend"],
        cloud_sql_proxy_image=target_images["proxy"],
        published_at=(
            existing_record.published_at
            if existing_record is not None
            else published_at or datetime.now(UTC)
        ),
    )
    if existing_record is not None:
        if record != existing_record:
            raise ImagePublicationError(
                "existing image publication disagrees with current provider readback"
            )
        return ImagePublicationResult(record=existing_record, status="unchanged")
    try:
        store.write_image_publication(deployment_directory, record)
    except OperatorRecordError as error:
        raise ImagePublicationError("image publication record could not be created") from error
    return ImagePublicationResult(record=record, status="created")


def main(arguments: Sequence[str] | None = None) -> int:
    """Publish one exact transaction's attested images after explicit operator approval."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deployment-id", required=True)
    parser.add_argument("--records-root", type=Path, default=DEFAULT_OPERATOR_RECORDS_ROOT)
    selected = parser.parse_args(arguments)
    try:
        store = OperatorRecordStore(selected.records_root)
        directory = store.find_deployment(selected.deployment_id)
        intent = store.load_intent(directory)
        platform_record = PlatformIntegrationRecord.model_validate(
            read_private_json(
                directory / "records/platform-integration.v1.json",
                "Platform integration record",
            )
        )
        integration = consume_infrastructure_integration_input(
            read_private_json(
                directory / INTEGRATION_INPUT_RELATIVE_PATH,
                "Finance infrastructure integration input",
            ),
            expected_digest=platform_record.infrastructure_input_digest,
        )
        if (
            platform_record.deployment_id != intent.deployment_id
            or platform_record.project_id != intent.project_id
            or platform_record.project_number != intent.project_number
            or integration.application_project.project_id != platform_record.project_id
            or integration.application_project.project_number != platform_record.project_number
            or integration.platform_source_revision != platform_record.platform_source_revision
            or integration.generation != platform_record.generation
            or integration.integration_bundle_digest != platform_record.integration_bundle_digest
        ):
            raise ImagePublicationError("Platform integration does not match the transaction")
        region = integration.network.region
        print("FINANCE IMAGE PUBLICATION", file=sys.stderr)
        print(f"Project: {intent.project_id} ({intent.project_number})", file=sys.stderr)
        print(f"Region: {region}", file=sys.stderr)
        print(f"Source revision: {intent.application_source_revision}", file=sys.stderr)
        print(f"Deployment ID: {intent.deployment_id}", file=sys.stderr)
        record_path = directory / IMAGE_PUBLICATION_RELATIVE_PATH
        publication_exists = record_path.exists() or record_path.is_symlink()
        if publication_exists:
            print(
                "This revalidates GitHub provenance, immutable publication bindings, and all "
                "three current Finance registry digests. It returns unchanged only when every "
                "source, target, and provider readback still agrees.",
                file=sys.stderr,
            )
            prompt = "Revalidate this exact image publication? [y/N] "
        else:
            print(
                "This verifies GitHub provenance and copies backend, frontend, and the pinned "
                "Cloud SQL proxy into the Finance registry without changing their digests.",
                file=sys.stderr,
            )
            prompt = "Publish this exact image set? [y/N] "
        try:
            approved = input(prompt).strip().lower()
        except (EOFError, KeyboardInterrupt):
            approved = ""
        if approved not in {"y", "yes"}:
            raise ImagePublicationError("image publication was not approved")
        runner = SubprocessCommandRunner()
        _authenticate_source_registry(runner)
        result = publish_transaction_images(
            store=store,
            deployment_directory=directory,
            region=region,
            runner=runner,
        )
        record = result.record
    except (
        ImagePublicationError,
        OperatorRecordError,
        OSError,
        json.JSONDecodeError,
        ValueError,
    ) as error:
        print(f"Finance image publication refused: {error}", file=sys.stderr)
        return 2
    print(
        json.dumps(
            {
                "deployment_id": record.deployment_id,
                "operation": "image-publication",
                "region": record.region,
                "source_revision": record.application_source_revision,
                "status": result.status,
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
