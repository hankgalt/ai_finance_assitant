"""Exact Finance migration job readback tests."""

from __future__ import annotations

import pytest

from finance_assistant_infrastructure.migration_operator import (
    MigrationOperatorError,
    execution_name,
    validate_job_readback,
)

IMAGE = "us-west1-docker.pkg.dev/finance-app-staging/finance-containers/backend@sha256:" + (
    "a" * 64
)


def _job(image: str = IMAGE) -> dict[str, object]:
    return {
        "name": "projects/finance-app-staging/locations/us-west1/jobs/aifa-staging-migrate",
        "template": {
            "template": {
                "containers": [
                    {
                        "name": "operator",
                        "image": image,
                        "command": ["python"],
                        "args": [
                            "-m",
                            "ai_finance_assistant.persistence.cli",
                            "migrate",
                        ],
                    }
                ]
            }
        },
    }


def test_job_readback_requires_exact_transaction_image() -> None:
    validate_job_readback(
        _job(),
        expected_job="aifa-staging-migrate",
        expected_image=IMAGE,
    )
    with pytest.raises(MigrationOperatorError, match="image"):
        validate_job_readback(
            _job(IMAGE.replace("a" * 64, "b" * 64)),
            expected_job="aifa-staging-migrate",
            expected_image=IMAGE,
        )


def test_execution_readback_requires_completed_without_failures() -> None:
    document = {
        "metadata": {"name": "aifa-staging-migrate-abc12"},
        "status": {"conditions": [{"type": "Completed", "status": "True"}], "failedCount": 0},
    }
    assert execution_name(document) == "aifa-staging-migrate-abc12"
    document["status"]["failedCount"] = 1  # type: ignore[index]
    with pytest.raises(MigrationOperatorError, match="did not succeed"):
        execution_name(document)
