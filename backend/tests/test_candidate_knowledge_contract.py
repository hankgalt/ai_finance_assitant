"""M12 fresh Qdrant knowledge-contract compilation tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

import pytest

from ai_finance_assistant.knowledge.candidate_contract import (
    BASE_CONTRACT,
    CandidateKnowledgeContractError,
    compile_candidate_contract,
)


def _base() -> dict[str, Any]:
    return cast(dict[str, Any], json.loads(BASE_CONTRACT.read_text(encoding="utf-8")))


def test_candidate_contract_keeps_collections_and_replaces_only_destination_boundary() -> None:
    """Reuse qualified artifacts while selecting fresh endpoint and Finance secret metadata."""

    base = _base()
    result = compile_candidate_contract(
        base,
        endpoint="https://fresh.us-west1-0.gcp.cloud.qdrant.io/",
        cluster_id="fresh-cluster-123",
        qdrant_version="1.20.0",
    )

    assert result["collections"] == base["collections"]
    assert result["target"]["endpoint"] == "https://fresh.us-west1-0.gcp.cloud.qdrant.io"
    assert result["target"]["cluster_id"] == "fresh-cluster-123"
    assert result["credentials"]["runtime"]["secret_id"] == (
        "finance-staging-qdrant-runtime-api-key"
    )
    assert result["credentials"]["release"]["secret_id"] == (
        "finance-staging-qdrant-release-api-key"
    )
    assert result["knowledge_artifact_digest"].startswith("sha256:")


def test_candidate_contract_uses_stable_knowledge_identity_not_evaluation_time(
    tmp_path: Path,
) -> None:
    """Reuse one knowledge release when only generated evaluation time changes."""

    artifact_directory = tmp_path / "knowledge"
    artifact_directory.mkdir()
    documents = {
        "current-manifest.json": {"manifest": {"collection_name": "finance_current"}},
        "rollback-manifest.json": {"manifest": {"collection_name": "finance_rollback"}},
        "qrels.json": [{"case_id": "finance-001", "expected_chunks": ["chunk-001"]}],
        "evaluation.json": {
            "collection_name": "finance_current",
            "evaluated_at": "2026-12-03T01:00:00Z",
            "passed": True,
            "metrics": [{"strategy": "hybrid", "recall_at_5": 1.0}],
        },
    }
    for name, document in documents.items():
        (artifact_directory / name).write_text(
            json.dumps(document, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    base = _base()
    base["collections"] = [
        {
            "logical_kb": "finance_education",
            "alias": "finance_education_active",
            "current_collection": "finance_current",
            "rollback_collection": "finance_rollback",
            "current_manifest": "knowledge/current-manifest.json",
            "rollback_manifest": "knowledge/rollback-manifest.json",
            "qrels": "knowledge/qrels.json",
            "baseline_evaluation": "knowledge/evaluation.json",
            "expected_current_points": 1,
        }
    ]

    first = compile_candidate_contract(
        base,
        endpoint="https://fresh.us-west1-0.gcp.cloud.qdrant.io",
        cluster_id="fresh-cluster-123",
        qdrant_version="1.20.0",
        repo_root=tmp_path,
    )
    evaluation_path = artifact_directory / "evaluation.json"
    evaluation = json.loads(evaluation_path.read_text(encoding="utf-8"))
    evaluation["evaluated_at"] = "2026-12-04T02:00:00Z"
    evaluation_path.write_text(json.dumps(evaluation, sort_keys=True) + "\n", encoding="utf-8")
    rerun = compile_candidate_contract(
        base,
        endpoint="https://fresh.us-west1-0.gcp.cloud.qdrant.io",
        cluster_id="fresh-cluster-123",
        qdrant_version="1.20.0",
        repo_root=tmp_path,
    )
    evaluation["metrics"][0]["recall_at_5"] = 0.75
    evaluation_path.write_text(json.dumps(evaluation, sort_keys=True) + "\n", encoding="utf-8")
    changed = compile_candidate_contract(
        base,
        endpoint="https://fresh.us-west1-0.gcp.cloud.qdrant.io",
        cluster_id="fresh-cluster-123",
        qdrant_version="1.20.0",
        repo_root=tmp_path,
    )

    assert first["knowledge_artifact_digest"] == rerun["knowledge_artifact_digest"]
    assert changed["knowledge_artifact_digest"] != first["knowledge_artifact_digest"]


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://qdrant.example",
        "https://operator:secret@qdrant.example",
        "https://qdrant.example?token=secret",
    ],
)
def test_candidate_contract_rejects_credential_bearing_or_non_https_endpoint(
    endpoint: str,
) -> None:
    with pytest.raises(CandidateKnowledgeContractError):
        compile_candidate_contract(
            _base(),
            endpoint=endpoint,
            cluster_id="fresh-cluster-123",
            qdrant_version="1.20.0",
        )
