"""Qualified knowledge-release reuse across application deployment transactions."""

from __future__ import annotations

import hashlib
import json
import stat
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import pytest

from ai_finance_assistant.knowledge.candidate_contract import (
    BASE_CONTRACT,
    compile_candidate_contract,
)
from ai_finance_assistant.knowledge.models import CollectionCompatibility, CollectionManifest
from ai_finance_assistant.knowledge.release_reuse import (
    compile_reused_release_documents,
    discover_reusable_release,
    main,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
SOURCE_DEPLOYMENT = "20261203T021631Z-20c439e18262-r8"
CURRENT_DEPLOYMENT = "20261204T021631Z-30c439e18262-r9"
SOURCE_REVISION = "2" * 40


def _write(path: Path, document: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _qualified_release(records_root: Path) -> dict[str, Any]:
    base = cast(dict[str, Any], json.loads(BASE_CONTRACT.read_text(encoding="utf-8")))
    contract = compile_candidate_contract(
        base,
        endpoint="https://fresh.us-west1-0.gcp.cloud.qdrant.io",
        cluster_id="fresh-cluster-123",
        qdrant_version="1.20.0",
    )
    directory = records_root / "staging/candidate" / SOURCE_DEPLOYMENT / "knowledge"
    contract_path = directory / "release-contract.v1.json"
    _write(contract_path, contract)
    contract_sha256 = hashlib.sha256(contract_path.read_bytes()).hexdigest()
    _write(
        directory / "release-operation.v1.json",
        {
            "contract_version": 1,
            "document_kind": "finance-knowledge-release-operation",
            "deployment_id": SOURCE_DEPLOYMENT,
            "qualification_kind": "candidate",
            "deployment_stage": "qualification",
            "application_source_revision": SOURCE_REVISION,
            "project_id": "finance-app-staging",
            "knowledge_contract_sha256": f"sha256:{contract_sha256}",
            "runtime_secret": {
                "id": "finance-staging-qdrant-runtime-api-key",
                "version": "3",
            },
            "release_secret": {
                "id": "finance-staging-qdrant-release-api-key",
                "version": "7",
            },
            "created_at": "2026-12-03T02:30:00Z",
            "secret_payloads_recorded": False,
        },
    )
    _write(
        directory / "release-evidence.v1.json",
        {
            "schema_version": "1",
            "status": "qualified",
            "recorded_at": "2026-12-03T02:40:00Z",
            "revision": SOURCE_REVISION,
            "contract_sha256": contract_sha256,
            "knowledge_artifact_digest": contract["knowledge_artifact_digest"],
            "target": {"endpoint": "https://fresh.us-west1-0.gcp.cloud.qdrant.io"},
            "rollback_proofs": [
                {"logical_kb": "finance_education", "passed": True},
                {"logical_kb": "tax_education", "passed": True},
            ],
            "runtime_permission": {"passed": True, "write_status": 403},
            "release_key": {"qdrant_revoked": True, "secret_version_destroyed": True},
            "provider_boundary": {
                "provider_mode": "credential_free",
                "model_mode": "credential_free",
            },
            "approved_provider_boundary": {"passed": True},
            "secret_payloads_recorded": False,
        },
    )
    return contract


def test_reuse_resolver_selects_only_a_fully_qualified_matching_release(tmp_path: Path) -> None:
    """Skip knowledge rebuild only behind complete digest-bound qualification evidence."""

    records_root = tmp_path / ".operator-records"
    contract = _qualified_release(records_root)

    reusable = discover_reusable_release(
        repo_root=REPO_ROOT,
        records_root=records_root,
        deployment_id=CURRENT_DEPLOYMENT,
        project_id="finance-app-staging",
        knowledge_artifact_digest=cast(str, contract["knowledge_artifact_digest"]),
    )
    absent = discover_reusable_release(
        repo_root=REPO_ROOT,
        records_root=records_root,
        deployment_id=CURRENT_DEPLOYMENT,
        project_id="finance-app-staging",
        knowledge_artifact_digest=f"sha256:{'0' * 64}",
    )

    assert reusable is not None
    assert reusable.source_deployment_id == SOURCE_DEPLOYMENT
    assert reusable.knowledge_artifact_digest == contract["knowledge_artifact_digest"]
    assert reusable.runtime_secret_version == "3"
    assert reusable.target_endpoint == "https://fresh.us-west1-0.gcp.cloud.qdrant.io"
    assert absent is None

    evidence_path = (
        records_root
        / "staging/candidate"
        / SOURCE_DEPLOYMENT
        / "knowledge/release-evidence.v1.json"
    )
    evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    evidence["release_key"]["secret_version_destroyed"] = False
    _write(evidence_path, evidence)

    assert (
        discover_reusable_release(
            repo_root=REPO_ROOT,
            records_root=records_root,
            deployment_id=CURRENT_DEPLOYMENT,
            project_id="finance-app-staging",
            knowledge_artifact_digest=cast(str, contract["knowledge_artifact_digest"]),
        )
        is None
    )

    evidence["release_key"]["secret_version_destroyed"] = True
    _write(evidence_path, evidence)
    operation_path = (
        records_root
        / "staging/candidate"
        / SOURCE_DEPLOYMENT
        / "knowledge/release-operation.v1.json"
    )
    operation = json.loads(operation_path.read_text(encoding="utf-8"))
    operation["release_mode"] = "reused"
    operation["knowledge_artifact_digest"] = contract["knowledge_artifact_digest"]
    operation["source_release"] = {
        "deployment_id": "20261201T010000Z-111111111111-r1",
        "application_source_revision": "1" * 40,
        "knowledge_contract_sha256": f"sha256:{'a' * 64}",
        "knowledge_evidence_sha256": f"sha256:{'b' * 64}",
        "qualified_at": "2026-12-01T01:30:00Z",
    }
    _write(operation_path, operation)

    assert (
        discover_reusable_release(
            repo_root=REPO_ROOT,
            records_root=records_root,
            deployment_id=CURRENT_DEPLOYMENT,
            project_id="finance-app-staging",
            knowledge_artifact_digest=cast(str, contract["knowledge_artifact_digest"]),
        )
        is None
    )


def test_reuse_compiler_binds_prior_qualification_to_current_application_revision(
    tmp_path: Path,
) -> None:
    """Record reused knowledge honestly without repeating generation or key elevation."""

    records_root = tmp_path / ".operator-records"
    contract = _qualified_release(records_root)
    reusable = discover_reusable_release(
        repo_root=REPO_ROOT,
        records_root=records_root,
        deployment_id=CURRENT_DEPLOYMENT,
        project_id="finance-app-staging",
        knowledge_artifact_digest=cast(str, contract["knowledge_artifact_digest"]),
    )
    assert reusable is not None
    source_contract = json.loads(reusable.source_contract_path.read_text(encoding="utf-8"))
    source_evidence = json.loads(reusable.source_evidence_path.read_text(encoding="utf-8"))
    current_revision = "3" * 40
    current_intent = {
        "deployment_id": CURRENT_DEPLOYMENT,
        "qualification_kind": "candidate",
        "deployment_stage": "qualification",
        "application_source_revision": current_revision,
        "project_id": "finance-app-staging",
    }
    live_readback = {
        "passed": True,
        "target_qdrant_version": "1.20.0",
        "collections": [{"collection": "finance_current", "passed": True}],
        "aliases": [
            {
                "alias": "finance_education_active",
                "collection": "finance_current",
                "passed": True,
            }
        ],
    }

    reused_contract, reused_evidence, reused_operation = compile_reused_release_documents(
        reusable=reusable,
        source_contract=source_contract,
        source_evidence=source_evidence,
        current_intent=current_intent,
        approved_provider_boundary={
            "source": "immutable_runtime_profile",
            "provider_mode": "credential_free",
            "model_mode": "credential_free",
            "passed": True,
        },
        live_readback=live_readback,
        bound_at=datetime(2026, 12, 4, 3, 0, tzinfo=UTC),
    )

    assert reused_contract == source_contract
    assert reused_evidence["release_mode"] == "reused"
    assert reused_evidence["application_source_revision"] == current_revision
    assert reused_evidence["source_release"]["deployment_id"] == SOURCE_DEPLOYMENT
    assert reused_evidence["source_release"]["application_source_revision"] == SOURCE_REVISION
    assert reused_evidence["reuse_validation"] == live_readback
    assert reused_operation["deployment_id"] == CURRENT_DEPLOYMENT
    assert reused_operation["release_mode"] == "reused"
    assert reused_operation["knowledge_artifact_digest"] == contract["knowledge_artifact_digest"]
    assert reused_operation["runtime_secret"]["version"] == "3"
    assert reused_operation["release_secret"]["version"] == "7"

    with pytest.raises(ValueError, match="live readback"):
        compile_reused_release_documents(
            reusable=reusable,
            source_contract=source_contract,
            source_evidence=source_evidence,
            current_intent=current_intent,
            approved_provider_boundary={"passed": True},
            live_readback={"passed": False},
            bound_at=datetime(2026, 12, 4, 3, 0, tzinfo=UTC),
        )


def test_reuse_discovery_cli_writes_one_private_operator_reference(tmp_path: Path) -> None:
    """Expose reuse discovery to the operator wizard without leaking key payloads."""

    records_root = tmp_path / ".operator-records"
    contract = _qualified_release(records_root)
    output = tmp_path / "reuse-reference.json"

    result = main(
        [
            "discover",
            "--repo-root",
            str(REPO_ROOT),
            "--records-root",
            str(records_root),
            "--deployment-id",
            CURRENT_DEPLOYMENT,
            "--project-id",
            "finance-app-staging",
            "--base-contract",
            str(BASE_CONTRACT),
            "--output",
            str(output),
        ]
    )

    reference = json.loads(output.read_text(encoding="utf-8"))
    assert result == 0
    assert reference["knowledge_artifact_digest"] == contract["knowledge_artifact_digest"]
    assert reference["source_deployment_id"] == SOURCE_DEPLOYMENT
    assert reference["secret_payloads_recorded"] is False
    assert stat.S_IMODE(output.stat().st_mode) == 0o600


def test_reuse_bind_cli_performs_read_only_target_validation_and_writes_current_records(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Bind a qualified release without rebuilding collections or accessing its release key."""

    records_root = tmp_path / ".operator-records"
    _qualified_release(records_root)
    reference_path = tmp_path / "reuse-reference.json"
    assert (
        main(
            [
                "discover",
                "--repo-root",
                str(REPO_ROOT),
                "--records-root",
                str(records_root),
                "--deployment-id",
                CURRENT_DEPLOYMENT,
                "--project-id",
                "finance-app-staging",
                "--base-contract",
                str(BASE_CONTRACT),
                "--output",
                str(reference_path),
            ]
        )
        == 0
    )
    current_directory = records_root / "staging/candidate" / CURRENT_DEPLOYMENT
    intent_path = current_directory / "records/deployment-intent.v1.json"
    profile_path = current_directory / "records/runtime-profile.v1.json"
    current_revision = "3" * 40
    _write(
        intent_path,
        {
            "deployment_id": CURRENT_DEPLOYMENT,
            "qualification_kind": "candidate",
            "deployment_stage": "qualification",
            "application_source_revision": current_revision,
            "project_id": "finance-app-staging",
        },
    )
    _write(
        profile_path,
        {
            "contract_version": 1,
            "document_kind": "finance-runtime-profile",
            "application_id": "finance-assistant",
            "target_environment": "staging",
            "provider_mode": "credential_free",
            "model_mode": "credential_free",
            "backend_overrides": {},
            "secret_payloads_recorded": False,
        },
    )
    runtime_key_path = tmp_path / "runtime-key"
    runtime_key_path.write_text("not-a-real-secret", encoding="utf-8")
    source_contract = json.loads(
        Path(
            json.loads(reference_path.read_text(encoding="utf-8"))["source_contract_path"]
        ).read_text(encoding="utf-8")
    )
    manifests: dict[str, CollectionManifest] = {}
    aliases: dict[str, str] = {}
    for spec in source_contract["collections"]:
        for field in ("current_manifest", "rollback_manifest"):
            artifact = json.loads((REPO_ROOT / spec[field]).read_text(encoding="utf-8"))
            manifest = CollectionManifest.model_validate(artifact["manifest"])
            manifests[manifest.collection_name] = manifest
        aliases[spec["alias"]] = spec["current_collection"]

    class RuntimeStore:
        def get_manifest(self, collection_name: str) -> CollectionManifest | None:
            return manifests.get(collection_name)

        def count_points(self, collection_name: str) -> int:
            return manifests[collection_name].point_count

        def validate_collection(
            self, collection_name: str, expected: CollectionCompatibility
        ) -> tuple[bool, str]:
            del expected
            return collection_name in manifests, "compatible"

        def resolve_alias(self, alias: str) -> str | None:
            return aliases.get(alias)

    class TargetReadback:
        def server_version(self) -> str:
            return "1.20.0"

    monkeypatch.setattr(
        "ai_finance_assistant.knowledge.qdrant_store.QdrantKnowledgeStore",
        lambda *args, **kwargs: RuntimeStore(),
    )
    monkeypatch.setattr(
        "ai_finance_assistant.knowledge.release.HttpSnapshotTransport",
        lambda *args, **kwargs: TargetReadback(),
    )
    contract_output = current_directory / "knowledge/release-contract.v1.json"
    evidence_output = current_directory / "knowledge/release-evidence.v1.json"
    operation_output = current_directory / "knowledge/release-operation.v1.json"

    result = main(
        [
            "bind",
            "--repo-root",
            str(REPO_ROOT),
            "--records-root",
            str(records_root),
            "--reference",
            str(reference_path),
            "--intent",
            str(intent_path),
            "--runtime-profile",
            str(profile_path),
            "--runtime-api-key-file",
            str(runtime_key_path),
            "--contract-output",
            str(contract_output),
            "--evidence-output",
            str(evidence_output),
            "--operation-output",
            str(operation_output),
        ]
    )

    operation = json.loads(operation_output.read_text(encoding="utf-8"))
    evidence = json.loads(evidence_output.read_text(encoding="utf-8"))
    assert result == 0
    assert operation["deployment_id"] == CURRENT_DEPLOYMENT
    assert operation["release_mode"] == "reused"
    assert evidence["application_source_revision"] == current_revision
    assert evidence["reuse_validation"]["passed"] is True
    assert "not-a-real-secret" not in evidence_output.read_text(encoding="utf-8")
    assert "not-a-real-secret" not in operation_output.read_text(encoding="utf-8")


@pytest.mark.parametrize("debug", [False, True])
def test_reuse_cli_records_unexpected_file_failure_once(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    debug: bool,
) -> None:
    """Keep raw boundary failures private unless explicit development debug is enabled."""

    original_read_text = Path.read_text

    def failed_read(
        path: Path,
        encoding: str | None = None,
        errors: str | None = None,
    ) -> str:
        if path == BASE_CONTRACT:
            raise RuntimeError("private knowledge boundary failure")
        return original_read_text(path, encoding=encoding, errors=errors)

    monkeypatch.setattr(Path, "read_text", failed_read)
    if debug:
        monkeypatch.setenv("FA_DEBUG", "1")
    else:
        monkeypatch.delenv("FA_DEBUG", raising=False)

    result = main(
        [
            "discover",
            "--repo-root",
            str(REPO_ROOT),
            "--records-root",
            str(tmp_path / ".operator-records"),
            "--deployment-id",
            CURRENT_DEPLOYMENT,
            "--project-id",
            "finance-app-staging",
            "--base-contract",
            str(BASE_CONTRACT),
            "--output",
            str(tmp_path / "reuse-reference.json"),
        ]
    )

    error_output = capsys.readouterr().err
    assert result == 1
    assert error_output.count('"event":"unexpected_error"') == 1
    assert "diagnostic_id=" in error_output
    assert ("private knowledge boundary failure" in error_output) is debug
    assert ("Traceback (most recent call last)" in error_output) is debug
