"""Resolve qualified Qdrant knowledge releases reusable by a new deployment."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

from ai_finance_assistant.core.diagnostics import (
    UnexpectedApplicationError,
    record_unexpected,
)
from ai_finance_assistant.knowledge.release_identity import (
    KnowledgeArtifactIdentityError,
    compile_knowledge_artifact_digest,
)

RUNTIME_SECRET_ID = "finance-staging-qdrant-runtime-api-key"
RELEASE_SECRET_ID = "finance-staging-qdrant-release-api-key"


@dataclass(frozen=True)
class ReusableKnowledgeRelease:
    """One immutable qualified release that a deployment may bind without rebuilding."""

    source_deployment_id: str
    source_application_revision: str
    source_contract_path: Path
    source_evidence_path: Path
    source_operation_path: Path
    knowledge_artifact_digest: str
    knowledge_contract_sha256: str
    knowledge_evidence_sha256: str
    target_endpoint: str
    target_cluster_id: str
    target_qdrant_version: str
    runtime_secret_id: str
    runtime_secret_version: str
    release_secret_id: str
    release_secret_version: str
    qualified_at: str


def _read_mapping(path: Path) -> dict[str, Any] | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return None
    except Exception as error:
        unexpected = record_unexpected(
            error,
            component="knowledge-release-reuse",
            operation="read-private-document",
        )
        raise unexpected from error
    return value if isinstance(value, dict) else None


def _sha256(path: Path) -> str:
    try:
        return sha256(path.read_bytes()).hexdigest()
    except Exception as error:
        unexpected = record_unexpected(
            error,
            component="knowledge-release-reuse",
            operation="digest-private-document",
        )
        raise unexpected from error


def _document_bytes(document: Mapping[str, Any]) -> bytes:
    return (json.dumps(document, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _secret_version(document: object, expected_id: str) -> tuple[str, str] | None:
    if not isinstance(document, Mapping):
        return None
    secret_id = document.get("id")
    version = document.get("version")
    if secret_id != expected_id or not isinstance(version, str) or not version.isdigit():
        return None
    if int(version) < 1:
        return None
    return expected_id, version


def _candidate(
    *,
    repo_root: Path,
    operation_path: Path,
    project_id: str,
    knowledge_artifact_digest: str,
) -> ReusableKnowledgeRelease | None:
    knowledge_directory = operation_path.parent
    contract_path = knowledge_directory / "release-contract.v1.json"
    evidence_path = knowledge_directory / "release-evidence.v1.json"
    operation = _read_mapping(operation_path)
    contract = _read_mapping(contract_path)
    evidence = _read_mapping(evidence_path)
    if operation is None or contract is None or evidence is None:
        return None
    try:
        computed_identity = compile_knowledge_artifact_digest(contract, repo_root)
        contract_sha256 = _sha256(contract_path)
        evidence_sha256 = _sha256(evidence_path)
    except (KnowledgeArtifactIdentityError, OSError):
        return None
    contract_identity = contract.get("knowledge_artifact_digest")
    evidence_identity = evidence.get("knowledge_artifact_digest")
    if any(
        (
            computed_identity != knowledge_artifact_digest,
            contract_identity not in {None, computed_identity},
            evidence_identity not in {None, computed_identity},
            operation.get("document_kind") != "finance-knowledge-release-operation",
            operation.get("release_mode") not in {None, "published"},
            operation.get("project_id") != project_id,
            operation.get("knowledge_contract_sha256") != f"sha256:{contract_sha256}",
            evidence.get("status") != "qualified",
            evidence.get("release_mode") not in {None, "published"},
            evidence.get("contract_sha256") != contract_sha256,
            evidence.get("secret_payloads_recorded") is not False,
        )
    ):
        return None
    source_deployment_id = operation.get("deployment_id")
    source_revision = operation.get("application_source_revision")
    if (
        not isinstance(source_deployment_id, str)
        or not isinstance(source_revision, str)
        or evidence.get("revision") != source_revision
    ):
        return None
    runtime_secret = _secret_version(operation.get("runtime_secret"), RUNTIME_SECRET_ID)
    release_secret = _secret_version(operation.get("release_secret"), RELEASE_SECRET_ID)
    if runtime_secret is None or release_secret is None:
        return None
    target = contract.get("target")
    evidence_target = evidence.get("target")
    credentials = contract.get("credentials")
    if (
        not isinstance(target, Mapping)
        or not isinstance(evidence_target, Mapping)
        or not isinstance(credentials, Mapping)
    ):
        return None
    endpoint = target.get("endpoint")
    cluster_id = target.get("cluster_id")
    qdrant_version = target.get("qdrant_version")
    runtime_contract = credentials.get("runtime")
    release_contract = credentials.get("release")
    if (
        not isinstance(endpoint, str)
        or not endpoint.startswith("https://")
        or not isinstance(cluster_id, str)
        or not isinstance(qdrant_version, str)
        or not isinstance(runtime_contract, Mapping)
        or runtime_contract.get("secret_id") != RUNTIME_SECRET_ID
        or not isinstance(release_contract, Mapping)
        or release_contract.get("secret_id") != RELEASE_SECRET_ID
        or str(evidence_target.get("endpoint", "")).rstrip("/") != endpoint.rstrip("/")
    ):
        return None
    runtime_permission = evidence.get("runtime_permission")
    release_key = evidence.get("release_key")
    provider_boundary = evidence.get("provider_boundary")
    approved_boundary = evidence.get("approved_provider_boundary")
    rollback_proofs = evidence.get("rollback_proofs")
    if (
        not isinstance(runtime_permission, Mapping)
        or runtime_permission.get("passed") is not True
        or not isinstance(release_key, Mapping)
        or release_key.get("qdrant_revoked") is not True
        or release_key.get("secret_version_destroyed") is not True
        or not isinstance(provider_boundary, Mapping)
        or provider_boundary.get("provider_mode") != "credential_free"
        or provider_boundary.get("model_mode") != "credential_free"
        or not isinstance(approved_boundary, Mapping)
        or approved_boundary.get("passed") is not True
        or not isinstance(rollback_proofs, list)
        or not rollback_proofs
        or not all(
            isinstance(proof, Mapping) and proof.get("passed") is True for proof in rollback_proofs
        )
    ):
        return None
    qualified_at = evidence.get("recorded_at")
    if not isinstance(qualified_at, str):
        return None
    return ReusableKnowledgeRelease(
        source_deployment_id=source_deployment_id,
        source_application_revision=source_revision,
        source_contract_path=contract_path,
        source_evidence_path=evidence_path,
        source_operation_path=operation_path,
        knowledge_artifact_digest=computed_identity,
        knowledge_contract_sha256=f"sha256:{contract_sha256}",
        knowledge_evidence_sha256=f"sha256:{evidence_sha256}",
        target_endpoint=endpoint.rstrip("/"),
        target_cluster_id=cluster_id,
        target_qdrant_version=qdrant_version,
        runtime_secret_id=runtime_secret[0],
        runtime_secret_version=runtime_secret[1],
        release_secret_id=release_secret[0],
        release_secret_version=release_secret[1],
        qualified_at=qualified_at,
    )


def discover_reusable_release(
    *,
    repo_root: Path,
    records_root: Path,
    deployment_id: str,
    project_id: str,
    knowledge_artifact_digest: str,
) -> ReusableKnowledgeRelease | None:
    """Return the newest complete matching release outside the current transaction."""

    candidates = []
    pattern = "staging/*/*/knowledge/release-operation.v1.json"
    for operation_path in records_root.glob(pattern):
        if operation_path.parents[1].name == deployment_id:
            continue
        candidate = _candidate(
            repo_root=repo_root,
            operation_path=operation_path,
            project_id=project_id,
            knowledge_artifact_digest=knowledge_artifact_digest,
        )
        if candidate is not None:
            candidates.append(candidate)
    if not candidates:
        return None
    return max(candidates, key=lambda item: (item.qualified_at, item.source_deployment_id))


def compile_reused_release_documents(
    *,
    reusable: ReusableKnowledgeRelease,
    source_contract: Mapping[str, Any],
    source_evidence: Mapping[str, Any],
    current_intent: Mapping[str, Any],
    approved_provider_boundary: Mapping[str, Any],
    live_readback: Mapping[str, Any],
    bound_at: datetime,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Bind one verified prior release to the current deployment without republishing it."""

    if live_readback.get("passed") is not True:
        raise ValueError("qualified knowledge live readback did not pass")
    deployment_id = current_intent.get("deployment_id")
    qualification_kind = current_intent.get("qualification_kind")
    deployment_stage = current_intent.get("deployment_stage")
    revision = current_intent.get("application_source_revision")
    project_id = current_intent.get("project_id")
    if not all(
        isinstance(value, str) and value
        for value in (
            deployment_id,
            qualification_kind,
            deployment_stage,
            revision,
            project_id,
        )
    ):
        raise ValueError("current deployment intent is invalid")
    if source_contract.get("knowledge_artifact_digest") not in {
        None,
        reusable.knowledge_artifact_digest,
    }:
        raise ValueError("source knowledge contract identity differs")
    if (
        source_evidence.get("status") != "qualified"
        or source_evidence.get("revision") != reusable.source_application_revision
        or source_evidence.get("contract_sha256")
        != reusable.knowledge_contract_sha256.removeprefix("sha256:")
    ):
        raise ValueError("source knowledge evidence differs")
    release_key = source_evidence.get("release_key")
    runtime_permission = source_evidence.get("runtime_permission")
    if (
        not isinstance(release_key, Mapping)
        or release_key.get("qdrant_revoked") is not True
        or release_key.get("secret_version_destroyed") is not True
        or not isinstance(runtime_permission, Mapping)
        or runtime_permission.get("passed") is not True
        or approved_provider_boundary.get("passed") is not True
    ):
        raise ValueError("source knowledge qualification is incomplete")
    source_release = {
        "deployment_id": reusable.source_deployment_id,
        "application_source_revision": reusable.source_application_revision,
        "knowledge_contract_sha256": reusable.knowledge_contract_sha256,
        "knowledge_evidence_sha256": reusable.knowledge_evidence_sha256,
        "qualified_at": reusable.qualified_at,
    }
    contract = dict(source_contract)
    contract["knowledge_artifact_digest"] = reusable.knowledge_artifact_digest
    contract_sha256 = sha256(_document_bytes(contract)).hexdigest()
    evidence = dict(source_evidence)
    evidence.update(
        {
            "schema_version": "2",
            "status": "qualified",
            "recorded_at": bound_at.isoformat(),
            "revision": revision,
            "application_source_revision": revision,
            "knowledge_artifact_digest": reusable.knowledge_artifact_digest,
            "contract_sha256": contract_sha256,
            "release_mode": "reused",
            "source_release": source_release,
            "reuse_validation": dict(live_readback),
            "approved_provider_boundary": dict(approved_provider_boundary),
            "secret_payloads_recorded": False,
        }
    )
    operation = {
        "contract_version": 1,
        "document_kind": "finance-knowledge-release-operation",
        "deployment_id": deployment_id,
        "qualification_kind": qualification_kind,
        "deployment_stage": deployment_stage,
        "application_source_revision": revision,
        "project_id": project_id,
        "knowledge_contract_sha256": f"sha256:{contract_sha256}",
        "knowledge_artifact_digest": reusable.knowledge_artifact_digest,
        "release_mode": "reused",
        "source_release": source_release,
        "runtime_secret": {
            "id": reusable.runtime_secret_id,
            "version": reusable.runtime_secret_version,
        },
        "release_secret": {
            "id": reusable.release_secret_id,
            "version": reusable.release_secret_version,
        },
        "created_at": bound_at.isoformat(),
        "secret_payloads_recorded": False,
    }
    return contract, evidence, operation


def _reference_document(reusable: ReusableKnowledgeRelease) -> dict[str, Any]:
    return {
        "schema_version": "1",
        "status": "reusable",
        "source_deployment_id": reusable.source_deployment_id,
        "source_application_revision": reusable.source_application_revision,
        "source_contract_path": str(reusable.source_contract_path),
        "source_evidence_path": str(reusable.source_evidence_path),
        "source_operation_path": str(reusable.source_operation_path),
        "knowledge_artifact_digest": reusable.knowledge_artifact_digest,
        "knowledge_contract_sha256": reusable.knowledge_contract_sha256,
        "knowledge_evidence_sha256": reusable.knowledge_evidence_sha256,
        "target_endpoint": reusable.target_endpoint,
        "target_cluster_id": reusable.target_cluster_id,
        "target_qdrant_version": reusable.target_qdrant_version,
        "runtime_secret_id": reusable.runtime_secret_id,
        "runtime_secret_version": reusable.runtime_secret_version,
        "release_secret_id": reusable.release_secret_id,
        "release_secret_version": reusable.release_secret_version,
        "qualified_at": reusable.qualified_at,
        "secret_payloads_recorded": False,
    }


def _write_private(path: Path, document: Mapping[str, Any]) -> None:
    if not path.is_absolute():
        raise ValueError("knowledge reuse output path must be absolute")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            output.write(_document_bytes(document).decode("utf-8"))
    except FileExistsError as error:
        raise ValueError("knowledge reuse output already exists") from error
    except Exception as error:
        unexpected = record_unexpected(
            error,
            component="knowledge-release-reuse",
            operation="write-private-document",
        )
        raise unexpected from error


def _read_required_mapping(path: Path, label: str) -> dict[str, Any]:
    document = _read_mapping(path)
    if document is None:
        raise ValueError(f"{label} is unavailable or invalid")
    return document


def _discover_command(args: argparse.Namespace) -> int:
    base_contract = _read_required_mapping(args.base_contract, "base knowledge contract")
    knowledge_digest = compile_knowledge_artifact_digest(base_contract, args.repo_root)
    reusable = discover_reusable_release(
        repo_root=args.repo_root,
        records_root=args.records_root,
        deployment_id=args.deployment_id,
        project_id=args.project_id,
        knowledge_artifact_digest=knowledge_digest,
    )
    if reusable is None:
        print(json.dumps({"operation": "knowledge-release-reuse", "status": "absent"}))
        return 3
    _write_private(args.output, _reference_document(reusable))
    print(
        json.dumps(
            {
                "operation": "knowledge-release-reuse",
                "source_deployment_id": reusable.source_deployment_id,
                "status": "reusable",
            }
        )
    )
    return 0


def _reference_from_document(
    document: Mapping[str, Any], records_root: Path
) -> ReusableKnowledgeRelease:
    if (
        document.get("schema_version") != "1"
        or document.get("status") != "reusable"
        or document.get("secret_payloads_recorded") is not False
    ):
        raise ValueError("knowledge reuse reference is invalid")
    root = records_root.resolve()
    path_fields = {
        name: Path(str(document.get(name, ""))).resolve()
        for name in (
            "source_contract_path",
            "source_evidence_path",
            "source_operation_path",
        )
    }
    if any(not path.is_relative_to(root) for path in path_fields.values()):
        raise ValueError("knowledge reuse reference leaves the operator-record root")
    try:
        return ReusableKnowledgeRelease(
            source_deployment_id=str(document["source_deployment_id"]),
            source_application_revision=str(document["source_application_revision"]),
            source_contract_path=path_fields["source_contract_path"],
            source_evidence_path=path_fields["source_evidence_path"],
            source_operation_path=path_fields["source_operation_path"],
            knowledge_artifact_digest=str(document["knowledge_artifact_digest"]),
            knowledge_contract_sha256=str(document["knowledge_contract_sha256"]),
            knowledge_evidence_sha256=str(document["knowledge_evidence_sha256"]),
            target_endpoint=str(document["target_endpoint"]),
            target_cluster_id=str(document["target_cluster_id"]),
            target_qdrant_version=str(document["target_qdrant_version"]),
            runtime_secret_id=str(document["runtime_secret_id"]),
            runtime_secret_version=str(document["runtime_secret_version"]),
            release_secret_id=str(document["release_secret_id"]),
            release_secret_version=str(document["release_secret_version"]),
            qualified_at=str(document["qualified_at"]),
        )
    except KeyError as error:
        raise ValueError("knowledge reuse reference is incomplete") from error


def _read_api_key(path: Path) -> str:
    try:
        value = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError as error:
        raise ValueError("Qdrant runtime API key input is unavailable") from error
    except Exception as error:
        unexpected = record_unexpected(
            error,
            component="knowledge-release-reuse",
            operation="read-runtime-key",
        )
        raise unexpected from error
    if not value or any(character.isspace() for character in value):
        raise ValueError("Qdrant runtime API key input is invalid")
    return value


def _bind_command(args: argparse.Namespace) -> int:
    from ai_finance_assistant.knowledge.qdrant_store import QdrantKnowledgeStore
    from ai_finance_assistant.knowledge.release import (
        HttpSnapshotTransport,
        KnowledgeReleaseContract,
        QualifiedKnowledgeReleaseVerifier,
        _runtime_profile_boundary,
    )

    intent = _read_required_mapping(args.intent, "deployment intent")
    reference_document = _read_required_mapping(args.reference, "knowledge reuse reference")
    reusable = _reference_from_document(reference_document, args.records_root)
    deployment_id = intent.get("deployment_id")
    project_id = intent.get("project_id")
    if not isinstance(deployment_id, str) or not isinstance(project_id, str):
        raise ValueError("deployment intent is invalid")
    current = discover_reusable_release(
        repo_root=args.repo_root,
        records_root=args.records_root,
        deployment_id=deployment_id,
        project_id=project_id,
        knowledge_artifact_digest=reusable.knowledge_artifact_digest,
    )
    if current is None or _reference_document(current) != dict(reference_document):
        raise ValueError("knowledge reuse reference is stale or no longer qualified")
    source_contract = _read_required_mapping(
        reusable.source_contract_path, "source knowledge contract"
    )
    source_evidence = _read_required_mapping(
        reusable.source_evidence_path, "source knowledge evidence"
    )
    contract = KnowledgeReleaseContract.model_validate(source_contract)
    runtime_key = _read_api_key(args.runtime_api_key_file)
    live_readback = QualifiedKnowledgeReleaseVerifier(
        contract=contract,
        repo_root=args.repo_root,
        runtime_store=QdrantKnowledgeStore(
            reusable.target_endpoint,
            api_key=runtime_key,
            timeout_seconds=30,
        ),
        target_snapshots=HttpSnapshotTransport(
            reusable.target_endpoint,
            api_key=runtime_key,
            timeout=30,
        ),
    ).verify()
    approved_boundary = _runtime_profile_boundary(args.runtime_profile)
    compiled = compile_reused_release_documents(
        reusable=reusable,
        source_contract=source_contract,
        source_evidence=source_evidence,
        current_intent=intent,
        approved_provider_boundary=approved_boundary,
        live_readback=live_readback,
        bound_at=datetime.now(UTC),
    )
    outputs = (
        (args.contract_output, compiled[0]),
        (args.evidence_output, compiled[1]),
        (args.operation_output, compiled[2]),
    )
    if any(path.exists() for path, _ in outputs):
        raise ValueError("knowledge reuse output already exists")
    written: list[Path] = []
    try:
        for path, document in outputs:
            _write_private(path, document)
            written.append(path)
    except Exception:
        for path in written:
            path.unlink(missing_ok=True)
        raise
    print(
        json.dumps(
            {
                "deployment_id": deployment_id,
                "knowledge_artifact_digest": reusable.knowledge_artifact_digest,
                "operation": "knowledge-release-reuse",
                "source_deployment_id": reusable.source_deployment_id,
                "status": "reused",
            }
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    discover = subparsers.add_parser(
        "discover", help="find one fully qualified release with the current knowledge identity"
    )
    discover.add_argument("--repo-root", type=Path, required=True)
    discover.add_argument("--records-root", type=Path, required=True)
    discover.add_argument("--deployment-id", required=True)
    discover.add_argument("--project-id", required=True)
    discover.add_argument("--base-contract", type=Path, required=True)
    discover.add_argument("--output", type=Path, required=True)
    discover.set_defaults(handler=_discover_command)
    bind = subparsers.add_parser(
        "bind", help="read-verify and bind one qualified release to the current deployment"
    )
    bind.add_argument("--repo-root", type=Path, required=True)
    bind.add_argument("--records-root", type=Path, required=True)
    bind.add_argument("--reference", type=Path, required=True)
    bind.add_argument("--intent", type=Path, required=True)
    bind.add_argument("--runtime-profile", type=Path, required=True)
    bind.add_argument("--runtime-api-key-file", type=Path, required=True)
    bind.add_argument("--contract-output", type=Path, required=True)
    bind.add_argument("--evidence-output", type=Path, required=True)
    bind.add_argument("--operation-output", type=Path, required=True)
    bind.set_defaults(handler=_bind_command)
    return parser


def main(arguments: Sequence[str] | None = None) -> int:
    selected = build_parser().parse_args(arguments)
    try:
        return int(selected.handler(selected))
    except UnexpectedApplicationError as error:
        print(str(error), file=sys.stderr)
        return 1
    except (KnowledgeArtifactIdentityError, OSError, ValueError) as error:
        print(f"Finance knowledge reuse refused: {error}", file=sys.stderr)
        return 2
    except Exception as error:
        unexpected = record_unexpected(
            error,
            component="knowledge-release-reuse",
            operation="entrypoint",
            correlation_id=getattr(selected, "deployment_id", None),
        )
        print(str(unexpected), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
