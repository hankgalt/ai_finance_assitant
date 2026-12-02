"""Digest-preserving Candidate image publication tests."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from finance_assistant_infrastructure.image_publication import (
    CommandResult,
    publish_transaction_images,
)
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

    def __init__(self) -> None:
        self.calls: list[tuple[str, ...]] = []

    def run(self, arguments: Sequence[str], *, timeout_seconds: int) -> CommandResult:
        del timeout_seconds
        command = tuple(arguments)
        self.calls.append(command)
        joined = " ".join(command)
        if command[:4] == ("docker", "buildx", "imagetools", "inspect"):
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
            return CommandResult(0, "configured", "")
        if command[:5] == ("gcloud", "artifacts", "docker", "images", "describe"):
            reference = command[5]
            if "@sha256:" in reference:
                return CommandResult(0, reference.rsplit("@", 1)[1] + "\n", "")
            return CommandResult(1, "", "not found")
        if command[:4] == ("gcloud", "artifacts", "repositories", "describe"):
            return CommandResult(
                0,
                "projects/finance-app-staging/locations/us-west1/repositories/finance-containers\n",
                "",
            )
        if command[:4] == ("docker", "buildx", "imagetools", "create"):
            return CommandResult(0, "copied", "")
        raise AssertionError(f"unexpected command: {command}")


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
    runner = FakeRegistryRunner()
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

    record = publish_transaction_images(
        store=store,
        deployment_directory=directory,
        region="us-west1",
        runner=runner,
        policy=policy,
        published_at=datetime(2026, 12, 1, 21, 2, tzinfo=UTC),
    )

    assert record.backend_source_image.endswith(DIGESTS["backend"])
    assert record.backend_image.endswith(DIGESTS["backend"])
    assert record.frontend_image.endswith(DIGESTS["frontend"])
    assert record.cloud_sql_proxy_image.endswith(DIGESTS["proxy"])
    assert sum(command[:3] == ("gh", "attestation", "verify") for command in runner.calls) == 2
    assert (
        sum(command[:4] == ("docker", "buildx", "imagetools", "create") for command in runner.calls)
        == 3
    )
