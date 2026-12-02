"""M12 repeatable App Platform Candidate operator workflow contract."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
WIZARD = REPO_ROOT / "infrastructure/terraform/scripts/app-platform-candidate.sh"
REFERENCE_WIZARD = REPO_ROOT / "infrastructure/terraform/scripts/release-shared-knowledge.sh"


def _library(document: str) -> str:
    return document.split("# STAGES:", maxsplit=1)[0]


def test_candidate_wizard_uses_the_unchanged_shared_library_and_ten_stages() -> None:
    wizard = WIZARD.read_text(encoding="utf-8")
    reference = REFERENCE_WIZARD.read_text(encoding="utf-8")

    assert _library(wizard) == _library(reference)
    assert "TOTAL_STAGES=10" in wizard
    assert wizard.count('\nstage "') == 10
    assert os.access(WIZARD, os.X_OK)
    syntax = subprocess.run(
        ["bash", "-n", str(WIZARD)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert syntax.returncode == 0, syntax.stderr


def test_candidate_wizard_orders_exact_finance_and_platform_transactions() -> None:
    wizard = WIZARD.read_text(encoding="utf-8")
    ordered = [
        'stage "Preflight the exact Candidate source"',
        'stage "Connect the project and receive the Platform bundle"',
        'stage "Create the immutable Candidate transaction"',
        'stage "Create the exact Candidate source images"',
        'stage "Apply bootstrap, delivery, and foundation"',
        'stage "Release fresh knowledge and migrate the empty database"',
        'stage "Plan and apply the complete attachment set"',
        'stage "Read back targets and compile the Finance handoff"',
        'stage "Compile and register the complete Platform generation"',
        'stage "Bootstrap, qualify, and enforce the rollback gate"',
    ]
    positions = [wizard.index(value) for value in ordered]
    assert positions == sorted(positions)
    for command in (
        "platform-connect-project",
        "application-integration-check",
        "platform-outputs",
        "app-platform-deployment-intent",
        "app-platform-source-images-create",
        "app-platform-layer-plan",
        "app-platform-layer-apply",
        "app-platform-images-publish",
        "app-platform-migrate",
        "app-platform-attachment-resolution",
        "app-platform-attachments-readback",
        "app-platform-handoff-create",
        "application-handoff-check",
        "application-handoff",
        "platform-register",
        "bootstrap-owner",
    ):
        assert command in wizard
    assert "gh workflow run" not in wizard
    assert "gh auth token" not in wizard
    assert "OBSERVED_BUNDLE_DIGEST" in wizard
    assert "PLATFORM_BUNDLE_DIGEST=$(jq -er" in wizard
    assert "--qualification-kind candidate" in wizard
    assert "INTEGRATION_INPUT=" not in wizard
    assert "PROJECTION=" not in wizard
    assert "operator_cli compile-handoff" not in wizard


def test_standalone_handoff_make_task_uses_the_candidate_common_flow() -> None:
    """Keep staged and end-to-end operation on one approval and idempotence interface."""

    wizard = WIZARD.read_text(encoding="utf-8")
    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    target = makefile.split("app-platform-handoff-create:", maxsplit=1)[1].split(
        "\n\n", maxsplit=1
    )[0]

    assert 'make -C "$REPO_ROOT" app-platform-handoff-create' in wizard
    assert "create-app-platform-handoff.sh" in target


def test_candidate_wizard_uses_the_shared_exact_source_preflight() -> None:
    """Keep branch, authentication, project, and Terraform checks behind one Make surface."""

    wizard = WIZARD.read_text(encoding="utf-8")
    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    target = makefile.split("app-platform-candidate-preflight:", maxsplit=1)[1].split(
        "\n\n", maxsplit=1
    )[0]

    assert "make app-platform-candidate-preflight QUALIFICATION_KIND=candidate" in wizard
    assert "finance_assistant_infrastructure.candidate_preflight" in target
    assert '--qualification-kind "$(QUALIFICATION_KIND)"' in target
    assert "$(MAKE) app-platform-infrastructure-check" in target


def test_candidate_wizard_uses_shared_intent_bound_image_tasks() -> None:
    """Keep source creation and Finance registry publication independently repeatable."""

    wizard = WIZARD.read_text(encoding="utf-8")
    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    source_target = makefile.split("app-platform-source-images-create:\n", maxsplit=1)[1].split(
        "\n\n", maxsplit=1
    )[0]
    publish_target = makefile.split("app-platform-images-publish:\n", maxsplit=1)[1].split(
        "\n\n", maxsplit=1
    )[0]

    assert 'app-platform-source-images-create DEPLOYMENT_ID="$DEPLOYMENT_ID"' in wizard
    assert 'app-platform-images-publish DEPLOYMENT_ID="$DEPLOYMENT_ID"' in wizard
    assert "finance_assistant_infrastructure.source_images" in source_target
    assert "finance_assistant_infrastructure.image_publication" in publish_target
    assert "$(MAKE) platform-connect-check" in publish_target


def test_candidate_wizard_never_persists_or_logs_qdrant_key_payloads() -> None:
    stages = WIZARD.read_text(encoding="utf-8").split("# STAGES:", maxsplit=1)[1]

    assert "ask_secret QDRANT_RUNTIME_KEY" in stages
    assert "ask_secret QDRANT_RELEASE_KEY" in stages
    assert "write_env QDRANT" not in stages
    assert "set_secret" not in stages
    assert "unset QDRANT_RUNTIME_KEY QDRANT_RELEASE_KEY" in stages
    assert (
        "App Platform main currently publishes register/detach but no operator Make/CLI" in stages
    )
    assert "Do not claim Slice 4 completion" in stages
    assert "PLATFORM_ROLLBACK_EVIDENCE" not in stages
    assert "unverified rollback evidence" in stages
