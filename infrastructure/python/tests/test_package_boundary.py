"""Independent Finance infrastructure package ownership tests."""

from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any, cast

import pytest

from finance_assistant_infrastructure.integration_input import (
    consume_infrastructure_integration_input,
)

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
INTEGRATION_INPUT = (
    REPO_ROOT / "backend/data/qualification/deployment/app-platform/"
    "finance-infrastructure-integration-input.staging.synthetic.v1.json"
)


def test_infrastructure_package_has_no_backend_runtime_dependency() -> None:
    """Keep source and package metadata independent of the application dependency graph."""

    imported_modules: set[str] = set()
    for path in sorted((PACKAGE_ROOT / "src").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported_modules.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module is not None:
                imported_modules.add(node.module)
    metadata = (PACKAGE_ROOT / "pyproject.toml").read_text(encoding="utf-8")

    assert not any(
        module == "ai_finance_assistant" or module.startswith("ai_finance_assistant.")
        for module in imported_modules
    )
    assert "fastapi" not in metadata.lower()
    assert "langgraph" not in metadata.lower()
    assert "ai-finance-assistant-backend" not in metadata.lower()


def test_infrastructure_package_excludes_former_deployment_ownership() -> None:
    """Prevent the active package from selecting the former project or M11 execution roots."""

    source = "\n".join(
        path.read_text(encoding="utf-8") for path in sorted((PACKAGE_ROOT / "src").rglob("*.py"))
    )

    assert "comfforts-369117" not in source
    assert "environments/staging-workloads" not in source
    assert "environments/staging-edge" not in source
    assert "terraform_remote_state" not in source


def test_operator_entry_points_select_the_infrastructure_package() -> None:
    """Route current project, plans, readback, and guards through the independent package."""

    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    guard = (
        REPO_ROOT / "infrastructure/terraform/scripts/require-app-platform-detachment.sh"
    ).read_text(encoding="utf-8")

    assert "finance_assistant_infrastructure.gcp_project_cli" in makefile
    assert "finance_assistant_infrastructure.foundation_plan" in makefile
    assert "finance_assistant_infrastructure.deployment_cli" in makefile
    assert "finance_assistant_infrastructure.attachment_plan" in makefile
    assert "finance_assistant_infrastructure.attachment_cli" in makefile
    assert "finance_assistant_infrastructure.detachment_cli" in guard
    assert "ai_finance_assistant.deployment" not in makefile
    assert "ai_finance_assistant.deployment" not in guard


def test_infrastructure_input_is_closed_strict_and_digest_bound() -> None:
    """Accept the exact application projection and reject extra, coerced, or changed content."""

    document = cast(
        dict[str, Any],
        json.loads(INTEGRATION_INPUT.read_text(encoding="utf-8")),
    )
    digest = "sha256:47cf93231931def33491de2cc2a5a731039fcf881e998d4239f2a8fd2442fa57"

    consumed = consume_infrastructure_integration_input(document, expected_digest=digest)
    assert consumed.application_project.project_id == "finance-app-staging"

    invalid_documents = []
    extra = dict(document)
    extra["platform_state"] = {}
    invalid_documents.append(extra)
    coerced = dict(document)
    coerced["generation"] = "1"
    invalid_documents.append(coerced)
    changed = dict(document)
    changed["environment"] = "production"
    invalid_documents.append(changed)
    for invalid in invalid_documents:
        with pytest.raises(ValueError):
            consume_infrastructure_integration_input(invalid, expected_digest=digest)
