"""Deterministic identity for deployable Finance knowledge artifacts."""

from __future__ import annotations

import json
from collections.abc import Mapping
from hashlib import sha256
from pathlib import Path
from typing import Any

from ai_finance_assistant.core.diagnostics import record_unexpected


class KnowledgeArtifactIdentityError(ValueError):
    """Raised when deployable knowledge artifacts cannot form one identity."""


def _read_json(repo_root: Path, relative_path: object, label: str) -> Any:
    if not isinstance(relative_path, str) or not relative_path:
        raise KnowledgeArtifactIdentityError(f"{label} path is invalid")
    root = repo_root.resolve()
    path = (root / relative_path).resolve()
    if not path.is_relative_to(root):
        raise KnowledgeArtifactIdentityError(f"{label} path leaves the repository")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as error:
        raise KnowledgeArtifactIdentityError(f"{label} is unavailable or invalid") from error
    except Exception as error:
        unexpected = record_unexpected(
            error,
            component="knowledge-artifact-identity",
            operation="read-artifact",
        )
        raise unexpected from error


def _normalized_evaluation(document: Any) -> Any:
    if not isinstance(document, Mapping):
        raise KnowledgeArtifactIdentityError("baseline evaluation is invalid")
    return {key: value for key, value in document.items() if key != "evaluated_at"}


def compile_knowledge_artifact_digest(contract: Mapping[str, Any], repo_root: Path) -> str:
    """Return the stable identity of collection inputs, excluding rerun timestamps."""

    collections = contract.get("collections")
    qualification = contract.get("qualification")
    if not isinstance(collections, list) or not collections:
        raise KnowledgeArtifactIdentityError("knowledge collections are invalid")
    if not isinstance(qualification, Mapping):
        raise KnowledgeArtifactIdentityError("knowledge qualification policy is invalid")
    identity_collections: list[dict[str, Any]] = []
    for index, item in enumerate(collections):
        if not isinstance(item, Mapping):
            raise KnowledgeArtifactIdentityError("knowledge collection contract is invalid")
        prefix = f"knowledge collection {index + 1}"
        identity_collections.append(
            {
                "contract": dict(item),
                "current_manifest": _read_json(
                    repo_root, item.get("current_manifest"), f"{prefix} current manifest"
                ),
                "rollback_manifest": _read_json(
                    repo_root, item.get("rollback_manifest"), f"{prefix} rollback manifest"
                ),
                "qrels": _read_json(repo_root, item.get("qrels"), f"{prefix} qrels"),
                "baseline_evaluation": _normalized_evaluation(
                    _read_json(
                        repo_root,
                        item.get("baseline_evaluation"),
                        f"{prefix} baseline evaluation",
                    )
                ),
            }
        )
    canonical = json.dumps(
        {
            "identity_schema_version": 1,
            "collections": identity_collections,
            "qualification": dict(qualification),
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return f"sha256:{sha256(canonical).hexdigest()}"
