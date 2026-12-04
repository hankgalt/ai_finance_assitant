"""Compile a private M12 knowledge-release contract for a fresh Qdrant destination."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, cast
from urllib.parse import urlsplit

from ai_finance_assistant.core.diagnostics import (
    UnexpectedApplicationError,
    record_unexpected,
)
from ai_finance_assistant.knowledge.release_identity import (
    KnowledgeArtifactIdentityError,
    compile_knowledge_artifact_digest,
)

REPO_ROOT = Path(__file__).resolve().parents[4]
BASE_CONTRACT = REPO_ROOT / "contracts/deployment/knowledge-release.v1.json"
CLUSTER_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{2,127}$")
QDRANT_VERSION = re.compile(r"^[1-9][0-9]*\.[0-9]+\.[0-9]+$")


class CandidateKnowledgeContractError(ValueError):
    """Raised when a fresh destination cannot produce a closed private contract."""


def compile_candidate_contract(
    base: dict[str, Any],
    *,
    endpoint: str,
    cluster_id: str,
    qdrant_version: str,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    """Return the current qualified collection contract with a fresh M12 destination."""

    parsed = urlsplit(endpoint)
    if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
        raise CandidateKnowledgeContractError("Qdrant endpoint must be a credential-free HTTPS URL")
    if parsed.query or parsed.fragment:
        raise CandidateKnowledgeContractError("Qdrant endpoint must not contain query or fragment")
    if CLUSTER_ID.fullmatch(cluster_id) is None:
        raise CandidateKnowledgeContractError("Qdrant cluster ID is invalid")
    if QDRANT_VERSION.fullmatch(qdrant_version) is None:
        raise CandidateKnowledgeContractError("Qdrant server version is invalid")
    selected = json.loads(json.dumps(base))
    if selected.get("schema_version") != "1" or selected.get("status") != "defined_not_executed":
        raise CandidateKnowledgeContractError("base knowledge-release contract is invalid")
    target = selected.get("target")
    credentials = selected.get("credentials")
    if not isinstance(target, dict) or not isinstance(credentials, dict):
        raise CandidateKnowledgeContractError("base knowledge-release contract is invalid")
    target.update(
        {
            "cluster_name": "finance-assistant-staging",
            "cluster_id": cluster_id,
            "endpoint": endpoint.rstrip("/"),
            "qdrant_version": qdrant_version,
            "shared_knowledge_only": True,
            "application_principal_data_allowed": False,
        }
    )
    runtime = credentials.get("runtime")
    release = credentials.get("release")
    if not isinstance(runtime, dict) or not isinstance(release, dict):
        raise CandidateKnowledgeContractError("base knowledge-release contract is invalid")
    runtime["secret_id"] = "finance-staging-qdrant-runtime-api-key"
    release["secret_id"] = "finance-staging-qdrant-release-api-key"
    try:
        selected["knowledge_artifact_digest"] = compile_knowledge_artifact_digest(
            selected, repo_root
        )
    except KnowledgeArtifactIdentityError as error:
        raise CandidateKnowledgeContractError("knowledge artifact identity is invalid") from error
    return cast(dict[str, Any], selected)


def _read(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as error:
        raise CandidateKnowledgeContractError(
            "base knowledge-release contract is unavailable"
        ) from error
    except Exception as error:
        unexpected = record_unexpected(
            error,
            component="candidate-knowledge-contract",
            operation="read-base-contract",
        )
        raise unexpected from error
    if not isinstance(value, dict):
        raise CandidateKnowledgeContractError("base knowledge-release contract is invalid")
    return cast(dict[str, Any], value)


def _write(path: Path, document: dict[str, Any]) -> None:
    if not path.is_absolute():
        raise CandidateKnowledgeContractError("knowledge contract output path must be absolute")
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            json.dump(document, output, indent=2, sort_keys=True)
            output.write("\n")
    except OSError as error:
        raise CandidateKnowledgeContractError("knowledge contract could not be created") from error


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint", required=True)
    parser.add_argument("--cluster-id", required=True)
    parser.add_argument("--qdrant-version", required=True)
    parser.add_argument("--output", type=Path, required=True)
    selected = parser.parse_args(arguments)
    try:
        contract = compile_candidate_contract(
            _read(BASE_CONTRACT),
            endpoint=selected.endpoint,
            cluster_id=selected.cluster_id,
            qdrant_version=selected.qdrant_version,
        )
        _write(selected.output, contract)
    except CandidateKnowledgeContractError as error:
        print(f"Finance knowledge contract refused: {error}", file=sys.stderr)
        return 2
    except UnexpectedApplicationError as error:
        print(str(error), file=sys.stderr)
        return 1
    except Exception as error:
        unexpected = record_unexpected(
            error,
            component="candidate-knowledge-contract",
            operation="entrypoint",
        )
        print(str(unexpected), file=sys.stderr)
        return 1
    print(json.dumps({"operation": "knowledge-contract", "status": "created"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
