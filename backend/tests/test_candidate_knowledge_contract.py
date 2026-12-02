"""M12 fresh Qdrant knowledge-contract compilation tests."""

from __future__ import annotations

import json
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
