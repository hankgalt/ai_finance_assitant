"""Exercise staging retention with private local records and provider fakes."""

from __future__ import annotations

import io
import json
import os
import shlex
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal, cast

import pytest

from finance_assistant_infrastructure import environment as operator_environment
from finance_assistant_infrastructure import image_retention_cleanup as cleanup
from finance_assistant_infrastructure import image_retention_operator as operator
from finance_assistant_infrastructure.application_activation import (
    APPLICATION_ACTIVATION_RELATIVE_PATH,
)
from finance_assistant_infrastructure.deployment_status import (
    DeploymentStatus,
    DeploymentStatusError,
)
from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.image_publication import (
    CommandResult,
    SubprocessCommandRunner,
)
from finance_assistant_infrastructure.image_retention import (
    PACKAGE_NAMES,
    ImageDecision,
    PackagePreview,
    Protection,
    RegistryImage,
    RegistryScope,
    RetentionReadbackError,
    cap_removal_candidates,
    oldest_removal_candidates,
    plan_package,
)
from finance_assistant_infrastructure.image_retention_cleanup_provider import (
    CleanupError,
    CleanupPolicy,
    CleanupProtectionRefresh,
    CleanupReservation,
    HeldReservation,
    ImageVersion,
    StagingCleanupProvider,
    VersionedProtection,
)
from finance_assistant_infrastructure.image_retention_readback import (
    GcloudJsonReader,
    Provider,
    StagingReadback,
)
from finance_assistant_infrastructure.integration_input import document_digest
from finance_assistant_infrastructure.operator_diagnostics import OperatorDiagnostics
from finance_assistant_infrastructure.operator_records import (
    ATTACHMENT_READBACK_RELATIVE_PATH,
    IMAGE_PUBLICATION_RELATIVE_PATH,
    INTEGRATION_INPUT_RELATIVE_PATH,
    PLATFORM_BUNDLE_RELATIVE_PATH,
    ImagePublicationRecord,
    OperatorRecordError,
    OperatorRecordStore,
    PlatformIntegrationRecord,
    RepositoryState,
    build_deployment_intent,
    build_runtime_profile,
    file_digest,
)

ROOT = Path(__file__).resolve().parents[3]
NOW = datetime(2026, 12, 25, 20, tzinfo=UTC)
SOURCE = "9" * 40
SCOPE = RegistryScope("finance-app-staging", "123456789012", "us-west1")
BACKEND, FRONTEND = PACKAGE_NAMES
RUN_PARENT = f"/v2/projects/{SCOPE.project}/locations/{SCOPE.region}"
REGISTRY = f"/v1/{SCOPE.repository}"
SERVING = f"{RUN_PARENT}/services/finance-api"
REVISION = f"{SERVING}/revisions/finance-api-00001"
JOB = f"{RUN_PARENT}/jobs/finance-migrate"


@pytest.fixture(autouse=True)
def isolate_operator_preferences(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep deterministic retention tests independent of private operator preferences."""

    monkeypatch.setenv("FA_DEBUG", "0")
    monkeypatch.delenv("MAX_REMOVALS", raising=False)
    monkeypatch.setattr(
        operator_environment, "DEFAULT_OPERATOR_ENVIRONMENT_FILE", tmp_path / ".operator.env"
    )


def _digest(number: int) -> str:
    """Create one distinct synthetic digest without reading an artifact."""

    return f"sha256:{number:064x}"


def _write(path: Path, value: object) -> None:
    """Write a synthetic private fixture without accessing the real operator record store."""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")
    path.chmod(0o600)


def _transaction(
    store: OperatorRecordStore,
    *,
    kind: Literal["candidate", "release", "dirty"],
    revision: int = 7,
    approved_at: datetime = NOW - timedelta(minutes=1),
) -> operator.ReviewContext:
    """Create an exact synthetic publication and integration record for staging."""

    source = SOURCE if revision == 7 else "1" * 40
    runtime = build_runtime_profile(qualification_kind=kind, runtime_overrides={})
    intent = build_deployment_intent(
        qualification_kind=kind,
        repository_state=RepositoryState(
            revision=source,
            branch="main" if kind == "release" else "feat/staging-candidate",
            clean=True,
            pushed=True,
            source_snapshot_digest=_digest(32) if kind == "dirty" else None,
        ),
        project_id=SCOPE.project,
        project_number=SCOPE.project_number,
        authenticated_gcloud_account="finance-operator@example.test",
        previous_attachment_revision=revision - 1 if revision > 1 else None,
        runtime_profile=runtime,
        approved_at=approved_at,
    )
    directory = store.write_intent(intent, runtime)
    projection: dict[str, Any] = json.loads(
        (
            ROOT / "backend/data/qualification/deployment/app-platform/"
            "finance-infrastructure-integration-input.staging.synthetic.v1.json"
        ).read_text(encoding="utf-8")
    )
    bundle = directory / PLATFORM_BUNDLE_RELATIVE_PATH
    _write(bundle, {"synthetic": True})
    _write(directory / INTEGRATION_INPUT_RELATIVE_PATH, projection)
    store.write_platform_integration(
        directory,
        PlatformIntegrationRecord(
            deployment_id=intent.deployment_id,
            project_id=SCOPE.project,
            project_number=SCOPE.project_number,
            platform_source_authority=projection["platform_source_authority"],
            platform_source_revision=projection["platform_source_revision"],
            qualification_status=projection["qualification_status"],
            generation=projection["generation"],
            integration_bundle_digest=projection["integration_bundle_digest"],
            integration_bundle_file_digest=file_digest(bundle, "test bundle"),
            infrastructure_input_digest=document_digest(projection),
            imported_at=NOW,
        ),
    )
    publication = ImagePublicationRecord(
        deployment_id=intent.deployment_id,
        application_source_revision=source,
        project_id=SCOPE.project,
        region=SCOPE.region,
        backend_source_image=f"ghcr.io/hankgalt/ai-finance-assitant-backend@{_digest(revision)}",
        frontend_source_image=(
            f"ghcr.io/hankgalt/ai-finance-assitant-frontend@{_digest(revision + 10)}"
        ),
        cloud_sql_proxy_source_image=f"gcr.io/cloud-sql-connectors/cloud-sql-proxy@{_digest(30)}",
        backend_image=f"{SCOPE.root}/{BACKEND}@{_digest(revision)}",
        frontend_image=f"{SCOPE.root}/{FRONTEND}@{_digest(revision + 10)}",
        cloud_sql_proxy_image=f"{SCOPE.root}/cloud-sql-proxy@{_digest(30)}",
        published_at=NOW,
    )
    store.write_image_publication(directory, publication)
    return operator._context(store, directory, intent)


def _review(store: OperatorRecordStore, candidate: operator.ReviewContext) -> Path:
    """Provide synthetic registry-wide coverage that retains a Candidate from another run."""

    path = (
        store.root
        / "staging"
        / "image-retention"
        / SCOPE.project
        / SCOPE.region
        / "protection.v1.json"
    )
    _write(
        path,
        {
            "contract_version": 1,
            "environment": "staging",
            "project_id": SCOPE.project,
            "project_number": SCOPE.project_number,
            "region": SCOPE.region,
            "repository": "finance-containers",
            "reviewed_at": NOW.isoformat(),
            "complete_registry_scope_reviewed": True,
            "deployments": [
                {
                    "deployment_id": candidate.intent.deployment_id,
                    "image_publication_digest": document_digest(candidate.publication),
                    "purpose": "candidate",
                }
            ],
        },
    )
    return path


def _shared_review(
    path: Path, readback: StagingReadback, *, record_versions: bool = False
) -> VersionedProtection:
    """Simulate a shared snapshot published against a stable set of protection facts."""

    inventory = readback.inventory()
    record = operator.SharedProtectionRecord(
        repository=SCOPE.repository,
        snapshot=operator.ProtectionSnapshot(
            review=operator.ProtectionReview.model_validate_json(path.read_text(encoding="utf-8")),
            registry_bindings_digest=operator._registry_bindings_digest(inventory),
            runtime_bindings_digest=operator._runtime_bindings_digest(readback.runtime()),
            registry_versions=operator._registry_versions(inventory) if record_versions else None,
        ),
    )
    return VersionedProtection("42", record.model_dump(mode="json"))


@dataclass
class FakeReader:
    """Provide paginated registry rows and optional Cloud Run consumers without credentials."""

    immutable: bool = True
    live: bool = False
    changed: bool = False
    repeat_page: bool = False
    broken_publication: bool = False
    retagged: bool = False
    token: str = "synthetic-token"
    repository_calls: int = 0
    retained_revisions: dict[str, str] = field(default_factory=dict)

    def get(self, provider: Provider, path: str, query: Mapping[str, str]) -> dict[str, Any]:
        """Return a fixture for each reviewed GET and refuse every unexpected operation."""

        if provider == "artifactregistry" and path == REGISTRY:
            self.repository_calls += 1
            return {
                "name": SCOPE.repository,
                "format": "DOCKER",
                "labels": {
                    "application": "finance-assistant",
                    "capability": "delivery",
                    "state-owner": "application",
                },
                "dockerConfig": {"immutableTags": self.immutable},
                "updateTime": (
                    NOW
                    if not self.changed or self.repository_calls == 1
                    else NOW + timedelta(seconds=1)
                ).isoformat(),
            }
        if provider == "artifactregistry" and path == f"{REGISTRY}/dockerImages":
            if self.repeat_page:
                return {"nextPageToken": "repeat"}
            page = "pageToken" in query
            package = FRONTEND if page else BACKEND
            offset = 10 if page else 0
            rows = [
                {
                    "uri": f"{SCOPE.root}/{package}@{_digest(offset + number)}",
                    "mediaType": "application/vnd.oci.image.manifest.v1+json",
                    "uploadTime": (NOW - timedelta(days=7 - number)).isoformat(),
                }
                for number in range(1, 8)
            ]
            if not page:
                rows.append({"uri": f"{SCOPE.root}/cloud-sql-proxy@{_digest(30)}"})
            return {"dockerImages": rows, **({} if page else {"nextPageToken": "next"})}
        if provider == "artifactregistry" and path.endswith("/tags"):
            collection = path.removeprefix("/v1/").removesuffix("/tags")
            offset = 10 if f"/{FRONTEND}" in path else 0
            tags = [("legacy-tag", 3), ("other-legacy-tag", 3), ("1" * 40, 1)]
            if self.retagged:
                tags.append(("new-tag", 3))
            if not self.broken_publication:
                tags.append((SOURCE, 7))
            return {
                "tags": [
                    {
                        "name": f"{collection}/tags/{tag}",
                        "version": f"{collection}/versions/{_digest(offset + number)}",
                    }
                    for tag, number in tags
                ]
            }
        if provider == "run" and path == f"{RUN_PARENT}/services":
            return (
                {
                    "services": [
                        {
                            "name": SERVING.removeprefix("/v2/"),
                            "template": {
                                "containers": [{"image": f"{SCOPE.root}/{BACKEND}@{_digest(7)}"}]
                            },
                            "trafficStatuses": [
                                {"revision": "finance-api-00001", "percent": 0, "tag": "review"}
                            ],
                        }
                    ]
                }
                if self.live
                else {}
            )
        if provider == "run" and path == REVISION:
            return {
                "name": REVISION.removeprefix("/v2/"),
                "containers": [{"image": f"{SCOPE.root}/{BACKEND}@{_digest(2)}"}],
            }
        if provider == "run" and path in self.retained_revisions:
            return {
                "name": path.removeprefix("/v2/"),
                "containers": [{"image": self.retained_revisions[path]}],
            }
        if provider == "run" and path == f"{RUN_PARENT}/jobs":
            return (
                {
                    "jobs": [
                        {
                            "name": JOB.removeprefix("/v2/"),
                            "template": {
                                "template": {
                                    "containers": [
                                        {"image": f"{SCOPE.root}/{BACKEND}@{_digest(4)}"}
                                    ]
                                }
                            },
                        }
                    ]
                }
                if self.live
                else {}
            )
        if provider == "run" and path == f"{JOB}/executions":
            return {
                "executions": [
                    {
                        "name": f"{JOB.removeprefix('/v2/')}/executions/finance-migrate-one",
                        "template": {
                            "containers": [{"image": f"{SCOPE.root}/{BACKEND}@{_digest(5)}"}]
                        },
                    }
                ]
            }
        raise AssertionError(f"unexpected synthetic read: {provider} {path}")


@pytest.mark.parametrize("kind", ["candidate", "release"])
def test_staging_journeys_preview_all_pages_and_protect_candidates(
    tmp_path: Path, kind: Literal["candidate", "release"]
) -> None:
    """Count per package, retain the exact old Candidate, and distinguish immutable tag blockers."""

    store = OperatorRecordStore(tmp_path)
    context = _transaction(store, kind=kind)
    path = _review(store, _transaction(store, kind="candidate", revision=1))
    readback = StagingReadback(SCOPE, FakeReader())
    protection = _shared_review(path, readback)
    result = operator.preview(
        context,
        store,
        readback,
        OperatorDiagnostics("test"),
        clock=lambda: NOW + timedelta(days=30),
        read_protection=lambda: protection,
    )
    assert result.protection_review_digest is not None
    assert result.protection_review_generation == "42"
    for preview, offset in zip(result.packages, (0, 10), strict=True):
        assert preview.versions == 7
        assert preview.overflow == 0
        assert not preview.blockers
        by_digest = {row.image.digest: row for row in preview.rows}
        assert by_digest[_digest(offset + 1)].reasons == ("reviewed candidate",)
        assert by_digest[_digest(offset + 2)].disposition == "proposed"
        assert by_digest[_digest(offset + 3)].disposition == "immutable-tags"
        assert by_digest[_digest(offset + 3)].image.tags == ("legacy-tag", "other-legacy-tag")
        assert by_digest[_digest(offset + 7)].disposition == "protected"


@pytest.mark.parametrize(
    "condition",
    [
        "missing",
        "invalidated",
        "registry-drift",
        "runtime-drift",
        "drift",
        "pagination",
        "identity-unverified",
    ],
)
def test_uncertain_scope_never_proposes_removal(tmp_path: Path, condition: str) -> None:
    """Keep removal proposals empty when lifecycle coverage or provider freshness is unverified."""

    store = OperatorRecordStore(tmp_path)
    context = _transaction(store, kind="candidate")
    path = _review(store, _transaction(store, kind="candidate", revision=1))
    protection = _shared_review(
        path, StagingReadback(SCOPE, FakeReader(live=condition == "identity-unverified"))
    )
    if condition == "invalidated":
        protection = VersionedProtection(
            "43",
            operator.SharedProtectionRecord(repository=SCOPE.repository, snapshot=None).model_dump(
                mode="json"
            ),
        )
    reader = FakeReader(
        changed=condition == "drift",
        repeat_page=condition == "pagination",
        live=condition in {"identity-unverified", "runtime-drift"},
        retagged=condition == "registry-drift",
    )
    result = operator.preview(
        context,
        store,
        StagingReadback(SCOPE, reader),
        OperatorDiagnostics("test"),
        clock=lambda: NOW,
        read_protection=lambda: None if condition == "missing" else protection,
    )
    assert all(package.blockers for package in result.packages)
    assert all(row.disposition != "proposed" for package in result.packages for row in package.rows)


@pytest.mark.parametrize("coverage", ["missing", "unbound", "bound", "pin-file-missing"])
def test_owner_pins_protect_diagnostic_images_and_bind_lifecycle_review(
    tmp_path: Path, coverage: str
) -> None:
    """Protect owner-selected diagnostic digests and keep proposal authority fail-closed."""

    store = OperatorRecordStore(tmp_path)
    context = _transaction(store, kind="candidate")
    pinned = _transaction(store, kind="dirty", revision=1)
    path = (
        store.root / "staging" / "image-retention" / SCOPE.project / SCOPE.region / "pins.v1.json"
    )
    pins = operator.RetentionPins(
        contract_version=1,
        environment="staging",
        project_id=SCOPE.project,
        project_number=SCOPE.project_number,
        region=SCOPE.region,
        repository="finance-containers",
        deployments=(
            operator.PublicationBinding(
                deployment_id=pinned.intent.deployment_id,
                image_publication_digest=document_digest(pinned.publication),
            ),
        ),
    )
    _write(path, pins.model_dump(mode="json"))
    readback = StagingReadback(SCOPE, FakeReader())
    protection = None
    if coverage != "missing":
        review_path = _review(store, context)
        if coverage != "unbound":
            review = json.loads(review_path.read_text(encoding="utf-8"))
            review["pins_digest"] = document_digest(pins)
            _write(review_path, review)
        protection = _shared_review(review_path, readback)
    if coverage == "pin-file-missing":
        path.unlink()

    result = operator.preview(
        context,
        store,
        readback,
        OperatorDiagnostics("test"),
        clock=lambda: NOW,
        read_protection=lambda: protection,
    )
    assert result.pins_digest == (None if coverage == "pin-file-missing" else document_digest(pins))
    for package, number in zip(result.packages, (1, 11), strict=True):
        if coverage != "pin-file-missing":
            row = next(row for row in package.rows if row.image.digest == _digest(number))
            assert row.disposition == "protected"
            assert row.reasons == ("operator pin",)
        if coverage == "bound":
            assert not package.blockers
            assert any(row.disposition == "proposed" for row in package.rows)
        else:
            assert package.blockers
            assert all(row.disposition != "proposed" for row in package.rows)


def test_publication_drift_stops_the_deployment_preview(tmp_path: Path) -> None:
    """An actually missing source tag is a publication failure, independent of optional review."""

    store = OperatorRecordStore(tmp_path)
    context = _transaction(store, kind="candidate")
    with pytest.raises(operator.PublicationBindingError, match="revision tag disagrees"):
        operator.preview(
            context,
            store,
            StagingReadback(SCOPE, FakeReader(broken_publication=True)),
            OperatorDiagnostics("test"),
            clock=lambda: NOW,
        )


def test_runtime_readback_protects_tagged_zero_traffic_job_and_execution() -> None:
    """Include callable revisions and running Jobs alongside configured runtime images."""

    snapshot = StagingReadback(SCOPE, FakeReader(live=True)).runtime()
    assert set(snapshot.bindings) == {
        Protection(BACKEND, _digest(2), "observed Cloud Run revision"),
        Protection(BACKEND, _digest(4), "configured Cloud Run Job"),
        Protection(BACKEND, _digest(5), "nonterminal Cloud Run Execution"),
        Protection(BACKEND, _digest(7), "configured Cloud Run service"),
    }


@pytest.mark.parametrize("provider_matches", [True, False])
def test_rollback_generation_must_match_exact_provider_revision(
    tmp_path: Path, provider_matches: bool
) -> None:
    """Rebind the selected generation and fail closed when either retained revision disagrees."""

    store = OperatorRecordStore(tmp_path)
    current = _transaction(store, kind="candidate")
    rollback = _transaction(store, kind="release", revision=1)
    review = _review(store, rollback)
    review_document = json.loads(review.read_text(encoding="utf-8"))
    generation = _digest(48)
    review_document["deployments"][0].update(
        purpose="rollback", registration_generation_digest=generation
    )
    _write(review, review_document)
    readback = json.loads(
        (
            ROOT / "backend/data/qualification/deployment/app-platform/"
            "attachment-readback.staging.expected.v1.json"
        ).read_text(encoding="utf-8")
    )
    readback["application_source_revision"] = rollback.intent.application_source_revision
    reader = FakeReader()
    for target, image in zip(
        readback["targets"],
        (rollback.publication.backend_image, rollback.publication.frontend_image),
        strict=True,
    ):
        target["image"] = image
        name = target["resource_reference"].rsplit(":", 1)[1]
        revision = target["latest_ready_revision"]
        path = f"{RUN_PARENT}/services/{name}/revisions/{revision}"
        if name == "finance-frontend":
            target["latest_ready_revision"] = path.removeprefix("/v2/")
        reader.retained_revisions[path] = image
    if not provider_matches:
        reader.retained_revisions[next(iter(reader.retained_revisions))] = (
            f"{SCOPE.root}/{BACKEND}@{_digest(2)}"
        )
    readback_path = rollback.directory / ATTACHMENT_READBACK_RELATIVE_PATH
    _write(readback_path, readback)
    _write(
        rollback.directory / APPLICATION_ACTIVATION_RELATIVE_PATH,
        {
            "deployment_id": rollback.intent.deployment_id,
            "application_source_revision": rollback.intent.application_source_revision,
            "qualification_kind": "release",
            "project_id": SCOPE.project,
            "project_number": SCOPE.project_number,
            "intent_digest": document_digest(rollback.intent),
            "runtime_profile_digest": rollback.intent.runtime_profile_digest,
            "attachment_readback_digest": file_digest(readback_path, "test readback"),
            "handoff_digest": _digest(49),
            "registration_generation": 1,
            "registration_generation_digest": generation,
            "activated_at": NOW.isoformat(),
        },
    )
    provider = StagingReadback(SCOPE, reader)
    protection = _shared_review(review, provider)
    result = operator.preview(
        current,
        store,
        provider,
        OperatorDiagnostics("test"),
        clock=lambda: NOW,
        read_protection=lambda: protection,
    )
    for package, number in zip(result.packages, (1, 11), strict=True):
        if provider_matches:
            assert not package.blockers
            protected = next(row for row in package.rows if row.image.digest == _digest(number))
            assert protected.reasons == ("reviewed rollback",)
        else:
            assert "retained image disagrees with provider readback" in package.blockers
            assert all(row.disposition != "proposed" for row in package.rows)


def test_plan_counts_shared_manifests_once_and_retains_overflow() -> None:
    """Protect both index roots of a shared child and retain all older pins above five."""

    child = RegistryImage(BACKEND, _digest(1), NOW)
    parents = [
        RegistryImage(BACKEND, _digest(number), NOW, (f"tag-{number}",), (child.digest,))
        for number in (2, 3)
    ]
    other = [RegistryImage(BACKEND, _digest(number), NOW) for number in range(4, 10)]
    protections = [Protection(BACKEND, image.digest, "candidate") for image in (child, *other[:4])]
    result = plan_package(BACKEND, (child, *parents, *other), protections, immutable_tags=True)
    assert result.versions == 8
    assert result.overflow == 1
    assert [row.image.digest for row in result.rows if row.disposition == "proposed"] == [
        _digest(8),
        _digest(9),
    ]
    assert all(row.disposition == "protected" for row in result.rows[:3])


def test_incomplete_manifest_graph_withholds_every_row() -> None:
    """An unresolved index child prevents any removal proposal for that package."""

    image = RegistryImage(BACKEND, _digest(1), NOW, children=(_digest(2),))
    result = plan_package(BACKEND, [image], [], immutable_tags=False)
    assert result.blockers == ("manifest relationships are missing or cyclic",)
    assert result.rows[0].disposition == "withheld"


def test_removal_cap_selects_oldest_eligible_digests_in_each_package() -> None:
    """Apply the same budget to each package, using digest order to break upload ties."""

    older = NOW - timedelta(days=10)
    oldest = RegistryImage(FRONTEND, _digest(7), older, ("tagged",))
    frontend_next = RegistryImage(FRONTEND, _digest(8), older, ("tagged",))
    frontend_tie = RegistryImage(FRONTEND, _digest(9), older, ("tagged",))
    backend_oldest = RegistryImage(BACKEND, _digest(3), NOW - timedelta(days=1))
    backend_next = RegistryImage(BACKEND, _digest(4), NOW)
    backend_tie = RegistryImage(BACKEND, _digest(5), NOW)
    protected = RegistryImage(BACKEND, _digest(1), older - timedelta(days=1))
    withheld = RegistryImage(BACKEND, _digest(2), older - timedelta(days=1))
    backend = PackagePreview(
        BACKEND,
        5,
        0,
        (
            ImageDecision(protected, "protected"),
            ImageDecision(withheld, "withheld"),
            ImageDecision(backend_tie, "proposed"),
            ImageDecision(backend_next, "proposed"),
            ImageDecision(backend_oldest, "proposed"),
        ),
        (),
    )
    frontend = PackagePreview(
        FRONTEND,
        3,
        0,
        (
            ImageDecision(frontend_tie, "immutable-tags"),
            ImageDecision(frontend_next, "immutable-tags"),
            ImageDecision(oldest, "immutable-tags"),
        ),
        (),
    )
    capped = cap_removal_candidates((backend, frontend), 2)
    assert oldest_removal_candidates(capped) == [
        oldest,
        frontend_next,
        backend_oldest,
        backend_next,
    ]
    assert capped[0].rows[:2] == backend.rows[:2]
    assert capped[0].rows[2] == ImageDecision(backend_tie, "deferred")
    assert capped[1].rows[0] == ImageDecision(frontend_tie, "deferred")
    assert not oldest_removal_candidates(cap_removal_candidates((backend, frontend), 0))


def test_operator_max_removals_uses_override_then_environment_then_file(tmp_path: Path) -> None:
    """Resolve the configured preference and keep a missing or empty file at the default."""

    path = tmp_path / ".operator.env"
    diagnostics = OperatorDiagnostics("retention-limit-test")
    load = operator_environment.load_retention_max_removals
    assert load(None, {}, diagnostics, environment_file=path) == 5
    path.write_text('# Cleanup preference\nMAX_REMOVALS="4"\n', encoding="utf-8")
    assert load(None, {}, diagnostics, environment_file=path) == 4
    assert load(None, {"MAX_REMOVALS": "3"}, diagnostics, environment_file=path) == 3
    assert load("0", {"MAX_REMOVALS": "3"}, diagnostics, environment_file=path) == 0


@pytest.mark.parametrize(
    "content", ["MAX_REMOVALS=-1", "MAX_REMOVALS=1.5", "MAX_REMOVALS=2\nMAX_REMOVALS=3"]
)
def test_operator_max_removals_refuses_invalid_file_values(tmp_path: Path, content: str) -> None:
    """Refuse settings that could otherwise silently select an unintended batch."""

    path = tmp_path / ".operator.env"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(operator_environment.RetentionLimitError, match="MAX_REMOVALS"):
        operator_environment.load_retention_max_removals(
            None, {}, OperatorDiagnostics("retention-limit-test"), environment_file=path
        )


@pytest.mark.parametrize(
    "interactive, answer, acknowledge",
    [(True, "\n", False), (True, "y\n", True), (False, "y\n", False)],
)
def test_cli_only_persists_an_acknowledged_private_preview(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    interactive: bool,
    answer: str,
    acknowledge: bool,
) -> None:
    """Save a private preview only when the operator explicitly opts in at the terminal."""

    store = OperatorRecordStore(tmp_path)
    context = _transaction(store, kind="candidate")
    monkeypatch.setattr(operator, "OperatorRecordStore", lambda: store)
    monkeypatch.setattr(GcloudJsonReader, "from_gcloud", lambda *_args: FakeReader())
    terminal = io.StringIO(answer)
    monkeypatch.setattr(terminal, "isatty", lambda: interactive)
    monkeypatch.setattr(sys, "stdin", terminal)
    assert operator.main(["--deployment-id", context.intent.deployment_id]) == 0
    captured = capsys.readouterr()
    assert f"Reference deployment: {context.intent.deployment_id}\n" in captured.out
    assert "  Reference image\n" in captured.out
    assert "Save the image retention report?" not in captured.out
    assert ("Save the image retention report? [y/N]" in captured.err) is interactive
    reports = list((context.directory / "records").glob("image-retention-preview.*.v1.json"))
    assert len(reports) == int(acknowledge)
    if acknowledge:
        assert reports[0].stat().st_mode & 0o777 == 0o600
        text = reports[0].read_text(encoding="utf-8")
        assert "finance-operator@example.test" not in text
        assert json.loads(text)["operator_decision"] == "acknowledged"


@pytest.mark.parametrize("complete_coverage, limit", [(False, None), (True, None), (True, 1)])
def test_standalone_review_lists_live_proposals_without_saving(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    complete_coverage: bool,
    limit: int | None,
) -> None:
    """Display the serving images first and show each package's independently limited proposals."""

    class ReaderWithIndex(FakeReader):
        """Add one child manifest for an older tagged image in each package."""

        def get(self, provider: Provider, path: str, query: Mapping[str, str]) -> dict[str, Any]:
            """Keep the fake registry stable across review readbacks and expose each child."""

            document = super().get(provider, path, query)
            if path != f"{REGISTRY}/dockerImages":
                return document
            package = FRONTEND if "pageToken" in query else BACKEND
            parent_digest = _digest(13 if package == FRONTEND else 3)
            child_digest = _digest(23 if package == FRONTEND else 22)
            images = document["dockerImages"]
            parent = next(image for image in images if image["uri"].endswith(parent_digest))
            parent["mediaType"] = "application/vnd.oci.image.index.v1+json"
            parent["imageManifests"] = [{"digest": child_digest}]
            images.append(
                {
                    "uri": f"{SCOPE.root}/{package}@{child_digest}",
                    "mediaType": "application/vnd.oci.image.manifest.v1+json",
                    "uploadTime": parent["uploadTime"],
                }
            )
            return document

    store = OperatorRecordStore(tmp_path)
    context = _transaction(store, kind="release")
    newer = _transaction(store, kind="candidate", revision=8, approved_at=NOW)
    reader = ReaderWithIndex()
    if complete_coverage:
        draft = _review(store, _transaction(store, kind="candidate", revision=1))
        _write(draft.with_name("cleanup.v1.json"), _cleanup_policy().model_dump(mode="json"))
        protection = _shared_review(draft, StagingReadback(SCOPE, reader))
        monkeypatch.setattr(StagingCleanupProvider, "read_protection", lambda *_args: protection)
    monkeypatch.setattr(operator, "OperatorRecordStore", lambda: store)
    monkeypatch.setattr(
        operator,
        "read_configured_deployment_status",
        lambda *_args: DeploymentStatus(
            context.intent.deployment_id, SOURCE, "release", "accepted", "qualified", 1
        ),
    )
    monkeypatch.setattr(GcloudJsonReader, "from_gcloud", lambda *_args: reader)
    monkeypatch.setattr(operator, "_utc_now", lambda: NOW)
    monkeypatch.setattr(operator, "_acknowledge", lambda: False)
    if limit is not None:
        (tmp_path / ".operator.env").write_text(f"MAX_REMOVALS={limit}\n", encoding="utf-8")

    assert operator.main([]) == 0
    captured = capsys.readouterr()
    assert "Private image retention evidence skipped." in captured.err
    output = captured.out
    assert f"Reference deployment: {context.intent.deployment_id} (serving staging)" in output
    assert newer.intent.deployment_id not in output
    assert "Immutable tags: enabled" in output
    expected_limit = 5 if limit is None else limit
    assert f"Removal limit: {expected_limit} per package (oldest eligible first)" in output
    assert f"{BACKEND}: 7 deployable versions" in output
    assert f"{FRONTEND}: 7 deployable versions" in output
    assert output.count(SCOPE.root) == 1
    assert "|" not in output
    backend, frontend = output.split(f"{FRONTEND}: 7 deployable versions", 1)
    for package, offset, text in ((BACKEND, 0, backend), (FRONTEND, 10, frontend)):
        label = f"{package}@{_digest(offset + 7)}"
        reference = text.split("  Reference image\n", 1)[1].split("\n\n", 1)[0]
        assert [line.split() for line in reference.splitlines()] == [
            ["Tags", "Image", "Uploaded"],
            [SOURCE, label, NOW.isoformat()],
        ]
        assert text.count(label) == 1
        if complete_coverage:
            order = [
                "  Reference image",
                "  Protected (",
                "  Dependencies (",
                "  Proposed removals (",
            ]
            positions = [text.index(heading) for heading in order]
            assert positions == sorted(positions)
            proposed = text.split("  Proposed removals (1)\n", 1)[1].split("\n\n", 1)[0]
            assert proposed.splitlines()[1].split()[:2] == [
                "untagged",
                f"{package}@{_digest(offset + 2)}",
            ]
            tagged_heading = "  Eligible for removal (Blocked by immutable tags) (1)\n"
            if limit is not None:
                assert tagged_heading not in text
                tagged_heading = "  Deferred by removal limit (1)\n"
            tagged = text.split(tagged_heading, 1)[1].split("\n\n", 1)[0]
            assert tagged.splitlines()[1].split()[:2] == [
                "legacy-tag",
                f"{package}@{_digest(offset + 3)}",
            ]
            assert tagged.splitlines()[2].strip() == "other-legacy-tag"
        else:
            withheld = text.split("  Withheld (2)\n", 1)[1].split("\n\n", 1)[0]
            assert f"{package}@{_digest(offset + 2)}" in withheld
    assert "finance-operator@example.test" not in output
    assert not list((context.directory / "records").glob("image-retention-preview.*.v1.json"))
    if complete_coverage:
        expected_blocked = int(limit is None)
        assert (
            output.count(f"1 proposed removals, {expected_blocked} blocked by immutable tags") == 2
        )
    else:
        assert output.count("0 proposed removals") == 2
        assert "Proposals withheld:" in output
        assert "  Proposed removals (" not in output


def test_review_refuses_an_unresolved_serving_deployment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Require an explicit reference when traffic cannot be tied to one local deployment."""

    def unresolved(*_args: object) -> DeploymentStatus:
        """Return the expected deployment status refusal without authenticating to GCP."""

        raise DeploymentStatusError("serving targets do not match exactly one local deployment")

    def forbidden(*_args: object) -> GcloudJsonReader:
        """Fail on an attempt to use the newest publication after a traffic mismatch."""

        pytest.fail("retention preview reached authentication without a serving match")

    store = OperatorRecordStore(tmp_path)
    _transaction(store, kind="candidate")
    monkeypatch.setattr(operator, "OperatorRecordStore", lambda: store)
    monkeypatch.setattr(operator, "read_configured_deployment_status", unresolved)
    monkeypatch.setattr(GcloudJsonReader, "from_gcloud", forbidden)
    assert operator.main([]) == 2
    captured = capsys.readouterr()
    assert not captured.out
    assert "Supply DEPLOYMENT_ID to review a published deployment." in captured.err


def test_review_table_orders_images_by_newest_upload() -> None:
    """Sort the displayed images within a group without changing the underlying plan."""

    older = RegistryImage(BACKEND, _digest(1), NOW - timedelta(days=1), ("older",))
    newer = RegistryImage(BACKEND, _digest(2), NOW, ("newer",))
    output = io.StringIO()

    operator._display_image_table(BACKEND, (older, newer), output, bordered=False)

    assert [line.split() for line in output.getvalue().splitlines()] == [
        ["Tags", "Image", "Uploaded"],
        ["newer", f"{BACKEND}@{newer.digest}", newer.uploaded_at.isoformat()],
        ["older", f"{BACKEND}@{older.digest}", older.uploaded_at.isoformat()],
    ]


def test_review_withholds_when_provider_authentication_is_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Refuse before rendering if the exact deployment identity cannot authenticate."""

    def unavailable(*_args: object) -> GcloudJsonReader:
        """Raise the bounded expected readback failure from a synthetic auth adapter."""

        raise RetentionReadbackError("gcloud readback authentication is unavailable")

    store = OperatorRecordStore(tmp_path)
    context = _transaction(store, kind="candidate")
    monkeypatch.setattr(operator, "OperatorRecordStore", lambda: store)
    monkeypatch.setattr(GcloudJsonReader, "from_gcloud", unavailable)
    assert operator.main(["--deployment-id", context.intent.deployment_id]) == 0
    captured = capsys.readouterr()
    assert not captured.out
    assert (
        "Image retention proposals withheld: gcloud readback authentication is unavailable"
        in captured.err
    )
    assert "Save the image retention report?" not in captured.err
    assert "diagnostic_id=" not in captured.err


def test_http_adapter_logs_unexpected_failure_once_without_secrets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A low-level unexpected error produces one bounded diagnostic and preserves its cause."""

    class FailingConnection:
        """Fail when constructed, before any outgoing request can run."""

        def __init__(self, *_args: object, **_kwargs: object) -> None:
            raise RuntimeError("private-provider-output")

    monkeypatch.setattr("http.client.HTTPSConnection", FailingConnection)
    output = io.StringIO()
    reader = GcloudJsonReader(
        OperatorDiagnostics("test-retention", output=output), "synthetic-token"
    )
    with pytest.raises(UnexpectedInfrastructureError) as raised:
        reader.get("run", "/v2/synthetic", {})
    assert isinstance(raised.value.__cause__, RuntimeError)
    assert output.getvalue().count("diagnostic_id=") == 1
    assert "private-provider-output" not in output.getvalue()
    assert "synthetic-token" not in output.getvalue()


def test_deploy_prepare_finance_reviews_after_publication_before_foundation() -> None:
    """Exercise Make's expanded deployment order without launching any provider steps."""

    rendered = subprocess.check_output(
        ["make", "-n", "deploy-prepare-finance", "MAKE=echo", "DEPLOYMENT_ID=synthetic"],
        cwd=ROOT,
        text=True,
    )
    assert rendered.index("app-platform-image-retention-guard") < rendered.index(
        'TERRAFORM_LAYER="bootstrap"'
    )
    assert "app-platform-image-retention-protection-refresh" not in rendered
    assert rendered.index("app-platform-images-publish") < rendered.index(
        "app-platform-image-retention-cleanup"
    )
    assert rendered.index("app-platform-image-retention-cleanup") < rendered.index(
        'TERRAFORM_LAYER="foundation"'
    )


@pytest.mark.parametrize("stopped_by", [None, "guard", "cleanup"])
def test_make_deployment_respects_retention_result(
    stopped_by: str | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Run the deployment recipe with a fake delegate that returns skip or refusal."""

    delegate = tmp_path / "make-delegate"
    delegate.write_text(
        '#!/bin/sh\nprintf "%s\\n" "$*"\n'
        'if [ "$1" = "$RETENTION_REFUSAL_TARGET" ]; then exit 2; fi\n'
    )
    delegate.chmod(0o700)
    monkeypatch.setenv(
        "RETENTION_REFUSAL_TARGET", f"app-platform-image-retention-{stopped_by or 'none'}"
    )
    result = subprocess.run(
        ["make", "deploy-prepare-finance", f"MAKE={delegate}", "DEPLOYMENT_ID=synthetic"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert (result.returncode == 0) is (stopped_by is None)
    assert ('TERRAFORM_LAYER="foundation"' in result.stdout) is (stopped_by is None)
    assert ("app-platform-images-publish" in result.stdout) is (stopped_by != "guard")


@pytest.mark.parametrize("task", ["review", "cleanup"])
def test_retention_make_tasks_pass_the_operator_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, task: str
) -> None:
    """Confirm Make forwards MAX_REMOVALS to the operator without interpolating shell code."""

    uv = tmp_path / "uv"
    uv.write_text('#!/bin/sh\nprintf "%s\\n" "$MAX_REMOVALS"\n', encoding="utf-8")
    uv.chmod(0o700)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    output = subprocess.check_output(
        ["make", "--no-print-directory", f"app-platform-image-retention-{task}", "MAX_REMOVALS=3"],
        cwd=ROOT,
        text=True,
    )
    assert output.strip() == "3"


@pytest.mark.parametrize(
    "task, operation",
    [
        ("review", None),
        ("cleanup", "cleanup"),
        ("guard", "guard"),
        ("recover", "recover"),
        ("protection-publish", "protect"),
        ("protection-invalidate", "invalidate"),
        ("protection-refresh", "refresh"),
    ],
)
@pytest.mark.parametrize("deployment_id", [None, "synthetic"])
def test_retention_make_tasks_forward_only_an_explicit_id(
    task: str, operation: str | None, deployment_id: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Expand each recipe to one CLI invocation, without executing Git or cloud operations."""

    monkeypatch.delenv("DEPLOYMENT_ID", raising=False)
    args = ["make", "--no-print-directory", "-n", f"app-platform-image-retention-{task}"]
    expected = ["finance_assistant_infrastructure.image_retention_operator"]
    if operation is not None:
        expected = ["finance_assistant_infrastructure.image_retention_cleanup", operation]
    if deployment_id is not None:
        args.append(f"DEPLOYMENT_ID={deployment_id}")
        expected.extend(["--deployment-id", deployment_id])
    rendered = subprocess.check_output(args, cwd=ROOT, text=True)
    assert len(rendered.splitlines()) == 1
    assert shlex.split(rendered.split("python -m ", 1)[1]) == expected


def test_default_selection_uses_latest_approved_publication_and_keeps_explicit_override(
    tmp_path: Path,
) -> None:
    """Select across both qualifying kinds with numeric tie-breaking and no Git inspection."""

    store = OperatorRecordStore(tmp_path)
    older = _transaction(store, kind="release", revision=10, approved_at=NOW - timedelta(hours=1))
    _transaction(store, kind="release", revision=5)
    selected = _transaction(store, kind="candidate")
    _transaction(store, kind="dirty", revision=12, approved_at=NOW)
    unpublished = _transaction(store, kind="candidate", revision=13, approved_at=NOW)
    (unpublished.directory / IMAGE_PUBLICATION_RELATIVE_PATH).unlink()
    diagnostics = OperatorDiagnostics("test-retention")
    assert operator._select_deployment(store, None, diagnostics) == (
        selected.directory,
        selected.intent,
    )
    assert operator._select_deployment(store, older.intent.deployment_id, diagnostics) == (
        older.directory,
        older.intent,
    )


@pytest.mark.parametrize("invalid_latest", [False, True])
def test_default_selection_refuses_before_cloud_when_publication_is_unavailable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    invalid_latest: bool,
) -> None:
    """Refuse a missing or invalid newest publication without silently choosing an older one."""

    store = OperatorRecordStore(tmp_path)
    if invalid_latest:
        _transaction(store, kind="candidate", revision=1)
        newest = _transaction(store, kind="release")
        _write(newest.directory / IMAGE_PUBLICATION_RELATIVE_PATH, {"invalid": True})

    def forbidden(*_args: object) -> None:
        """Fail if an unverified local selection reaches cloud authentication."""

        pytest.fail("invalid default selection reached GCP")

    monkeypatch.setattr(cleanup, "OperatorRecordStore", lambda: store)
    monkeypatch.setattr(GcloudJsonReader, "from_gcloud", forbidden)
    assert cleanup.main(["cleanup"]) == 2
    expected = "publication record is invalid" if invalid_latest else "no published staging"
    assert expected in capsys.readouterr().err


@dataclass
class CleanupReader(FakeReader):
    """Reflect verified deletes without changing unrelated images or tags."""

    deleted: set[str] = field(default_factory=set)
    policy_edits: int = 0
    untagged_batch: bool = False
    automatic_cleanup: bool = False
    unrelated_setting_changed: bool = False

    def get(self, provider: Provider, path: str, query: Mapping[str, str]) -> dict[str, Any]:
        """Return live fake state across policy updates and partial batches."""

        result = super().get(provider, path, query)
        if provider == "artifactregistry" and path == REGISTRY:
            result["updateTime"] = (NOW + timedelta(seconds=self.policy_edits)).isoformat()
            if self.automatic_cleanup:
                result["cleanupPolicies"] = {"auto": {"action": "DELETE"}}
            if self.unrelated_setting_changed:
                result["description"] = "synthetic out-of-band change"
        if "dockerImages" in result:
            result["dockerImages"] = [
                image
                for image in result["dockerImages"]
                if image["uri"].rsplit("@", 1)[-1] not in self.deleted
            ]
        if "tags" in result:
            result["tags"] = [
                tag
                for tag in result["tags"]
                if tag["version"].rsplit("/", 1)[-1] not in self.deleted
                and (not self.untagged_batch or "legacy-tag" not in tag["name"])
            ]
        return result


@dataclass
class CleanupMutations:
    """Simulate the sole held lock, successful writes, and uncertain provider failures."""

    reader: CleanupReader
    policy: CleanupPolicy
    protection: VersionedProtection | None = None
    failure: str = ""
    active: HeldReservation | None = None
    calls: list[str] = field(default_factory=list)

    def acquire(self, record: CleanupReservation) -> HeldReservation:
        """Reserve before any mutation and optionally simulate stale approval."""

        self.calls.append("acquire")
        if self.failure == "busy":
            raise CleanupError("another cleanup reservation is active")
        if self.failure == "drift":
            self.reader.policy_edits += 1
        if self.failure == "protection-replaced":
            assert self.protection is not None
            self.protection = VersionedProtection("43", self.protection.document)
        self.active = HeldReservation("1", record)
        return self.active

    def current(self) -> HeldReservation | None:
        """Return the fake live lock for recovery."""

        return self.active

    def read_protection(self) -> VersionedProtection | None:
        """Return the shared generation visible to all synthetic operators."""

        return self.protection

    def write_protection(
        self, held: HeldReservation, document: dict[str, Any], *, expected_generation: str
    ) -> VersionedProtection:
        """Replace the current generation under a protection-only reservation."""

        assert held == self.active and held.record.operation == "protection"
        assert expected_generation == (self.protection.generation if self.protection else "0")
        self.protection = VersionedProtection(str(int(expected_generation) + 1), document)
        self.calls.append("write-protection")
        return self.protection

    def set_immutable(self, held: HeldReservation, enabled: bool) -> None:
        """Change the fake setting or simulate lost restoration permission."""

        assert held == self.active
        self.calls.append("restore" if enabled else "disable")
        if enabled and self.failure == "restore":
            raise CleanupError("policy restoration failed")
        if not enabled and self.failure == "disable-unverified":
            return
        if not enabled and self.failure == "unrelated-settings":
            self.reader.unrelated_setting_changed = True
        self.reader.policy_edits += 1
        self.reader.immutable = enabled

    def delete(self, held: HeldReservation, image: ImageVersion) -> None:
        """Delete only plan members, with failure injection after the first success."""

        assert self.active == held and image in held.record.removals
        if image.tags:
            assert not self.reader.immutable
        self.calls.append(f"delete:{image.digest}")
        if self.reader.deleted and self.failure == "partial":
            raise CleanupError("second deletion failed")
        if self.reader.deleted and self.failure == "interrupt":
            raise KeyboardInterrupt
        if self.failure == "delete-unverified":
            return
        self.reader.deleted.add(image.digest)
        self.reader.policy_edits += 1

    def release(self, held: HeldReservation) -> None:
        """Clear only this reservation after tag immutability is verified."""

        assert self.active == held and self.reader.immutable
        self.calls.append("release")
        self.active = None


def _cleanup_policy() -> CleanupPolicy:
    """Return a synthetic staging bucket and impersonation identity."""

    return CleanupPolicy(
        contract_version=1,
        environment="staging",
        project_id=SCOPE.project,
        project_number=SCOPE.project_number,
        region=SCOPE.region,
        repository="finance-containers",
        coordination_bucket="finance-app-staging-retention",
        cleanup_service_account=f"finance-image-cleanup@{SCOPE.project}.iam.gserviceaccount.com",
    )


@pytest.mark.parametrize(
    "failure, expected_removed, expected_calls",
    [
        (
            "",
            4,
            ("acquire", "disable", "delete", "delete", "delete", "delete", "restore", "release"),
        ),
        ("untagged", 4, ("acquire", "delete", "delete", "delete", "delete", "release")),
        ("capped", 2, ("acquire", "delete", "delete", "release")),
        ("wrong-approval", 0, ()),
        ("busy", 0, ("acquire",)),
        ("drift", 0, ("acquire", "release")),
        ("protection-replaced", 0, ("acquire", "release")),
        ("disable-unverified", 0, ("acquire", "disable", "restore")),
        ("unrelated-settings", 0, ("acquire", "disable", "restore")),
        ("delete-unverified", 0, ("acquire", "disable", "delete", "restore")),
        ("partial", 1, ("acquire", "disable", "delete", "delete", "restore")),
        ("interrupt", 1, ("acquire", "disable", "delete", "delete", "restore")),
        ("restore", 4, ("acquire", "disable", "delete", "delete", "delete", "delete", "restore")),
        (
            "restore-output-unavailable",
            4,
            ("acquire", "disable", "delete", "delete", "delete", "delete", "restore", "release"),
        ),
    ],
)
def test_cleanup_requires_exact_approval_and_verifies_mutation_and_recovery(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
    expected_removed: int,
    expected_calls: tuple[str, ...],
) -> None:
    """Verify cleanup results and the progress shown for actual tag policy changes."""

    store = OperatorRecordStore(tmp_path)
    context = _transaction(store, kind="candidate")
    draft = _review(store, _transaction(store, kind="candidate", revision=1))
    reader = CleanupReader(untagged_batch=failure == "untagged")
    readback = StagingReadback(SCOPE, reader)
    progress = io.StringIO()
    diagnostics = OperatorDiagnostics("cleanup-test", output=progress)
    if failure == "restore-output-unavailable":
        write_progress = progress.write

        def fail_restoration_notice(message: str) -> int:
            """Simulate losing the diagnostic output stream at the start of restoration."""

            if "phase=restore-immutable-tags" in message:
                raise BrokenPipeError("diagnostic output unavailable")
            return write_progress(message)

        monkeypatch.setattr(progress, "write", fail_restoration_notice)
    policy = _cleanup_policy()
    mutation = CleanupMutations(reader, policy, _shared_review(draft, readback), failure=failure)
    provider = cast(StagingCleanupProvider, mutation)
    current = operator.preview(
        context,
        store,
        readback,
        diagnostics,
        clock=lambda: NOW,
        read_protection=mutation.read_protection,
        max_removals=1 if failure == "capped" else 5,
    )
    plan = cleanup.plan_removal(context, current, document_digest(policy))
    supplied_digest = _digest(100) if failure == "wrong-approval" else plan.digest
    should_succeed = failure in {"", "untagged", "capped", "restore-output-unavailable"}
    if should_succeed:
        assert (
            len(
                cleanup.execute_removal(
                    context,
                    store,
                    readback,
                    provider,
                    diagnostics,
                    plan,
                    approved_plan_digest=supplied_digest,
                    clock=lambda: NOW,
                )
            )
            == expected_removed
        )
    else:
        error = KeyboardInterrupt if failure == "interrupt" else CleanupError
        with pytest.raises(error):
            cleanup.execute_removal(
                context,
                store,
                readback,
                provider,
                diagnostics,
                plan,
                approved_plan_digest=supplied_digest,
                clock=lambda: NOW,
            )
    assert len(reader.deleted) == expected_removed
    assert tuple(call.split(":", 1)[0] for call in mutation.calls) == expected_calls
    expected_progress = []
    if "disable" in expected_calls:
        expected_progress.append(
            "[cleanup-test] phase=disable-immutable-tags Disabling immutable tags for cleanup."
        )
    if "restore" in expected_calls and failure != "restore-output-unavailable":
        expected_progress.append(
            "[cleanup-test] phase=restore-immutable-tags Restoring immutable tags."
        )
    assert progress.getvalue().splitlines() == expected_progress
    if failure == "capped":
        assert mutation.calls[1:3] == [f"delete:{_digest(2)}", f"delete:{_digest(12)}"]
    assert reader.immutable is (failure != "restore")
    if failure in {
        "partial",
        "interrupt",
        "restore",
        "disable-unverified",
        "unrelated-settings",
        "delete-unverified",
    }:
        assert mutation.active is not None
        mutation.failure = ""
        monkeypatch.setattr(cleanup, "_confirm", lambda *_args: True)
        cleanup._recover(context, store, readback, provider)
        assert reader.immutable and mutation.active is None
        assert len(reader.deleted) == expected_removed
    else:
        assert mutation.active is None
    if should_succeed:
        next_preview = operator.preview(
            context,
            store,
            readback,
            diagnostics,
            clock=lambda: NOW,
            read_protection=mutation.read_protection,
        )
        assert all(
            "registry digest or tag bindings changed since protection review" in package.blockers
            for package in next_preview.packages
        )


@pytest.mark.parametrize("operation", ["protect", "invalidate"])
def test_shared_protection_updates_use_a_new_generation_under_the_cleanup_lock(
    operation: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Publish or invalidate the shared snapshot without changing the registry."""

    store = OperatorRecordStore(tmp_path)
    context = _transaction(store, kind="candidate")
    draft = _review(store, _transaction(store, kind="candidate", revision=1))
    policy = _cleanup_policy()
    _write(draft.with_name("cleanup.v1.json"), policy.model_dump(mode="json"))
    reader = CleanupReader()
    readback = StagingReadback(SCOPE, reader)
    mutation = CleanupMutations(reader, policy, _shared_review(draft, readback))
    monkeypatch.setattr(cleanup, "OperatorRecordStore", lambda: store)
    monkeypatch.setattr(GcloudJsonReader, "from_gcloud", lambda *_args: reader)
    monkeypatch.setattr(StagingCleanupProvider, "connect", lambda *_args: mutation)
    monkeypatch.setattr(cleanup, "_confirm", lambda *_args: True)

    assert cleanup.main([operation, "--deployment-id", context.intent.deployment_id]) == 0
    assert mutation.calls == ["acquire", "write-protection", "release"]
    assert mutation.protection is not None and mutation.protection.generation == "43"
    assert (mutation.protection.document["snapshot"] is None) is (operation == "invalidate")
    assert not reader.deleted and reader.immutable
    preview = operator.preview(
        context,
        store,
        readback,
        OperatorDiagnostics("test-protection"),
        clock=lambda: NOW + timedelta(days=10),
        read_protection=mutation.read_protection,
    )
    for package in preview.packages:
        assert package.blockers == (
            ("shared registry protection was invalidated",) if operation == "invalidate" else ()
        )


@pytest.mark.parametrize(
    "scenario", ["initial", "approve", "decline", "current", "noninteractive", "no-draft", "busy"]
)
def test_review_offers_protection_publication_before_showing_the_live_report(
    scenario: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Report current coverage after a publication decision without authorizing cleanup."""

    store = OperatorRecordStore(tmp_path)
    context = _transaction(store, kind="candidate")
    draft = _review(store, _transaction(store, kind="candidate", revision=1))
    policy = _cleanup_policy()
    _write(draft.with_name("cleanup.v1.json"), policy.model_dump(mode="json"))
    reader = CleanupReader(deleted={_digest(7), _digest(17)} if scenario != "current" else set())
    baseline = (
        None if scenario == "initial" else _shared_review(draft, StagingReadback(SCOPE, reader))
    )
    reader.deleted.clear()
    if scenario == "no-draft":
        draft.unlink()
    mutation = CleanupMutations(
        reader, policy, baseline, failure="busy" if scenario == "busy" else ""
    )
    prompts: list[str] = []

    def confirm(message: str, expected: str) -> bool:
        """Capture the existing protection prompt before either the report or a provider write."""

        assert expected == "y" and not mutation.calls
        assert "Reference deployment:" not in capsys.readouterr().out
        prompts.append(message)
        return scenario in {"initial", "approve", "busy"}

    def connect(*_args: object) -> CleanupMutations:
        """Only an approved publication may open the fake write session."""

        assert prompts and scenario in {"initial", "approve", "busy"}
        return mutation

    terminal = io.StringIO("\n")
    monkeypatch.setattr(terminal, "isatty", lambda: scenario != "noninteractive")
    monkeypatch.setattr(sys, "stdin", terminal)
    monkeypatch.setattr(operator, "OperatorRecordStore", lambda: store)
    monkeypatch.setattr(GcloudJsonReader, "from_gcloud", lambda *_args: reader)
    monkeypatch.setattr(
        StagingCleanupProvider, "read_protection", lambda *_args: mutation.protection
    )
    monkeypatch.setattr(StagingCleanupProvider, "connect", connect)
    monkeypatch.setattr(operator, "confirm_approval", confirm)

    assert operator.main(["--deployment-id", context.intent.deployment_id]) == 0
    output = capsys.readouterr()
    assert f"Reference deployment: {context.intent.deployment_id}" in output.out
    if scenario == "initial":
        assert prompts == ["Publish the shared staging protection review? [y/N] "]
    elif scenario in {"approve", "decline", "busy"}:
        assert prompts == ["Renew the shared staging protection review? [y/N] "]
    else:
        assert not prompts
    if scenario in {"initial", "approve"}:
        assert mutation.calls == ["acquire", "write-protection", "release"]
        generation = "1" if scenario == "initial" else "43"
        assert f"Shared protection generation: {generation}" in output.out
        assert "  Withheld (" not in output.out
    else:
        assert mutation.calls == (["acquire"] if scenario == "busy" else [])
        assert mutation.protection == baseline
        if scenario == "current":
            assert "Shared protection generation: 42" in output.out
            assert "  Withheld (" not in output.out
        else:
            assert output.out.count("  Withheld (2)") == 2
    assert not reader.deleted and reader.immutable


@pytest.mark.parametrize(
    "drift, expected",
    [
        (None, None),
        ("tag-only", None),
        ("tag", "registry tags changed outside the verified publication"),
        ("manifest", "registry manifests changed outside the verified publication"),
        ("removed", "a reviewed registry digest was removed"),
        ("runtime", "live runtime references changed since protection review"),
        ("legacy", "shared protection needs a reviewed registry baseline"),
        ("protection-replaced", "shared protection generation changed before the refresh"),
    ],
)
def test_publication_refresh_carries_protection_forward_only_for_verified_changes(
    drift: str | None,
    expected: str | None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Run the deployment's refresh command on synthetic publication and coordination evidence."""

    class ReaderWithPublicationChildren(CleanupReader):
        """Expose exact child manifests of each publication once its root appears."""

        hide_revision_tags = False

        def get(self, provider: Provider, path: str, query: Mapping[str, str]) -> dict[str, Any]:
            """Preserve the fake readback except for children linked by the publication root."""

            document = super().get(provider, path, query)
            if self.hide_revision_tags and path.endswith("/tags"):
                document["tags"] = [
                    tag for tag in document["tags"] if not tag["name"].endswith(f"/tags/{SOURCE}")
                ]
            if path != f"{REGISTRY}/dockerImages":
                return document
            package = FRONTEND if "pageToken" in query else BACKEND
            parent = _digest(17 if package == FRONTEND else 7)
            child = _digest(117 if package == FRONTEND else 107)
            for row in document["dockerImages"]:
                if row["uri"].endswith(parent):
                    row["mediaType"] = "application/vnd.oci.image.index.v1+json"
                    row["imageManifests"] = [{"digest": child}]
                    document["dockerImages"].append(
                        {
                            "uri": f"{SCOPE.root}/{package}@{child}",
                            "mediaType": "application/vnd.oci.image.manifest.v1+json",
                            "uploadTime": row["uploadTime"],
                        }
                    )
                    break
            return document

    store = OperatorRecordStore(tmp_path)
    context = _transaction(store, kind="candidate")
    draft = _review(store, _transaction(store, kind="candidate", revision=1))
    policy = _cleanup_policy()
    _write(draft.with_name("cleanup.v1.json"), policy.model_dump(mode="json"))
    reader = ReaderWithPublicationChildren(deleted={_digest(7), _digest(17)})
    if drift == "tag-only":
        reader.deleted.clear()
        reader.hide_revision_tags = True
    if drift == "manifest":
        reader.deleted.add(_digest(6))
    readback = StagingReadback(SCOPE, reader)
    prior = _shared_review(draft, readback, record_versions=drift != "legacy")
    mutation = CleanupMutations(reader, policy, prior, failure=drift or "")
    reader.deleted.clear()
    reader.hide_revision_tags = False
    if drift == "removed":
        reader.deleted.add(_digest(6))
    reader.retagged = drift == "tag"
    reader.live = drift == "runtime"
    monkeypatch.setattr(cleanup, "OperatorRecordStore", lambda: store)
    monkeypatch.setattr(GcloudJsonReader, "from_gcloud", lambda *_args: reader)
    monkeypatch.setattr(StagingCleanupProvider, "connect", lambda *_args: mutation)

    arguments = ["refresh", "--deployment-id", context.intent.deployment_id]
    result = cleanup.main(arguments)
    if drift == "protection-replaced":
        assert result == 2 and mutation.calls == ["acquire", "release"]
    elif expected is not None:
        assert result == 0 and not mutation.calls and mutation.protection == prior
    else:
        assert result == 0 and mutation.calls == ["acquire", "write-protection", "release"]
        fresh = operator._shared_snapshot(mutation.protection, SCOPE)
        baseline = operator._shared_snapshot(prior, SCOPE)
        assert fresh.review.reviewed_at == baseline.review.reviewed_at
        assert fresh.review.deployments[:-1] == baseline.review.deployments
        assert fresh.review.deployments[-1] == operator.ReviewedDeployment(
            purpose="pending",
            deployment_id=context.intent.deployment_id,
            image_publication_digest=document_digest(context.publication),
        )
        preview = operator.preview(
            context,
            store,
            readback,
            OperatorDiagnostics("publication-refresh"),
            clock=lambda: NOW,
            read_protection=mutation.read_protection,
        )
        assert preview.protection_review_generation == "43"
        assert all(not package.blockers for package in preview.packages)
        assert cleanup.main(arguments) == 0
        assert mutation.calls == ["acquire", "write-protection", "release"]
    if expected is not None:
        assert expected in capsys.readouterr().err
    assert reader.immutable and mutation.active is None


@pytest.mark.parametrize("record_available", [True, False])
def test_cleanup_decline_leaves_registry_and_coordination_untouched(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    record_available: bool,
) -> None:
    """A declined approval exits successfully even if private skip evidence cannot be saved."""

    store = OperatorRecordStore(tmp_path)
    context = _transaction(store, kind="release")
    review_file = _review(store, _transaction(store, kind="candidate", revision=1))
    _write(review_file.with_name("cleanup.v1.json"), _cleanup_policy().model_dump(mode="json"))
    protection = _shared_review(review_file, StagingReadback(SCOPE, CleanupReader()))
    monkeypatch.setattr(cleanup, "OperatorRecordStore", lambda: store)
    monkeypatch.setattr(cleanup, "_utc_now", lambda: NOW)
    monkeypatch.setattr(GcloudJsonReader, "from_gcloud", lambda *_args: CleanupReader())
    monkeypatch.setattr(cleanup, "_confirm", lambda *_args: False)

    def forbidden(*_args: object) -> None:
        """Trap coordination and mutation on a declined plan."""

        pytest.fail("decline opened a staging write session")

    def record_unavailable(*_args: object) -> Path:
        """Simulate an expected refusal to write local skip evidence."""

        raise OperatorRecordError("operator record could not be created")

    monkeypatch.setattr(StagingCleanupProvider, "connect", forbidden)
    monkeypatch.setattr(StagingCleanupProvider, "read_protection", lambda *_args: protection)
    if not record_available:
        monkeypatch.setattr(OperatorRecordStore, "write_image_cleanup_result", record_unavailable)
    assert cleanup.main(["cleanup"]) == 0
    output = capsys.readouterr().err
    assert f"Selected staging deployment {context.intent.deployment_id}" in output
    assert "Image cleanup skipped." in output
    assert "phase=disable-immutable-tags" not in output
    assert "phase=restore-immutable-tags" not in output
    proposed = output.split("  Proposed removals (2)\n", 1)[1].split("\n\n", 1)[0]
    header, divider, *rows = proposed.splitlines()
    assert [column.strip() for column in header.split("|")] == ["Tags", "Image", "Uploaded"]
    assert "+" in divider
    assert [[column.strip() for column in row.split("|")] for row in rows] == [
        ["legacy-tag", f"{BACKEND}@{_digest(3)}", (NOW - timedelta(days=4)).isoformat()],
        ["other-legacy-tag", "", ""],
        ["untagged", f"{BACKEND}@{_digest(2)}", (NOW - timedelta(days=5)).isoformat()],
    ]
    protected = output.split("  Protected (2)\n", 1)[1].split("\n\n", 1)[0]
    assert f"{BACKEND}@{_digest(7)} | {NOW.isoformat()}" in protected
    results = list((context.directory / "records").glob("image-retention-cleanup.*.v1.json"))
    if record_available:
        (result,) = results
        assert json.loads(result.read_text())["outcome"] == "skipped"
    else:
        assert not results and "private cleanup skip record could not be saved" in output


@pytest.mark.parametrize(
    "decision",
    [
        "renewal-declined",
        "removal-declined",
        "empty",
        "approved",
        "generation-changed",
        "registry-changed",
        "plan-generation-changed",
        "noninteractive",
        "unexpected",
    ],
)
def test_cleanup_renews_protection_before_reporting_and_separately_approves_removal(
    decision: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Exercise preview ordering, independent approval, and drift via the shared cleanup CLI."""

    store = OperatorRecordStore(tmp_path)
    context = _transaction(store, kind="candidate")
    draft = _review(store, _transaction(store, kind="candidate", revision=1))
    policy = _cleanup_policy()
    _write(draft.with_name("cleanup.v1.json"), policy.model_dump(mode="json"))
    reader = CleanupReader(deleted={_digest(7), _digest(17)})
    prior = _shared_review(draft, StagingReadback(SCOPE, reader), record_versions=True)
    reader.deleted.clear()
    draft.unlink()
    mutation = CleanupMutations(
        reader,
        policy,
        prior,
        failure="protection-replaced" if decision == "generation-changed" else "",
    )
    prompts: list[str] = []
    passages: list[str] = []
    renewal_calls = ["acquire", "write-protection", "release"]
    renew = "Renew the shared staging protection review? [y/N] "
    remove = "Approve the exact staging removal plan? [y/N] "

    def confirm(message: str, expected: str) -> bool:
        """Check whether the record and report already exist at each independent prompt."""

        assert expected == "y"
        output = capsys.readouterr().err
        passages.append(output)
        prompts.append(message)
        if message == renew:
            assert not mutation.calls and mutation.protection == prior
            assert "Finance staging image retention preview" not in output
            if decision == "registry-changed":
                reader.retagged = True
            return decision != "renewal-declined"
        assert message == remove and mutation.calls == renewal_calls
        assert "Finance staging image retention preview" in output
        assert "Shared protection generation: 43" in output
        assert "Proposed removals (2)" in output and not reader.deleted
        if decision == "plan-generation-changed":
            assert mutation.protection is not None
            mutation.protection = VersionedProtection("44", mutation.protection.document)
        return decision != "removal-declined"

    def connect(
        _scope: RegistryScope,
        _policy: CleanupPolicy,
        _account: str,
        _runner: object,
        diagnostics: OperatorDiagnostics,
    ) -> CleanupMutations:
        """Open the fake write session only after its relevant approval prompt."""

        assert prompts and decision not in {"renewal-declined", "noninteractive"}
        if decision == "unexpected":
            error = RuntimeError("private provider detail")
            raise diagnostics.unexpected("connect-cleanup", error) from error
        return mutation

    terminal = io.StringIO()
    monkeypatch.setattr(terminal, "isatty", lambda: decision != "noninteractive")
    monkeypatch.setattr(sys, "stdin", terminal)
    monkeypatch.setattr(cleanup, "OperatorRecordStore", lambda: store)
    monkeypatch.setattr(GcloudJsonReader, "from_gcloud", lambda *_args: reader)
    monkeypatch.setattr(
        StagingCleanupProvider, "read_protection", lambda *_args: mutation.protection
    )
    monkeypatch.setattr(StagingCleanupProvider, "connect", connect)
    monkeypatch.setattr(cleanup, "_confirm", confirm)
    if decision == "empty":
        monkeypatch.setenv("MAX_REMOVALS", "0")

    status = cleanup.main(["cleanup", "--deployment-id", context.intent.deployment_id])

    passages.append(capsys.readouterr().err)
    output = "".join(passages)
    if decision in {"renewal-declined", "noninteractive"}:
        assert status == 0 and not mutation.calls and mutation.protection == prior
    elif decision == "unexpected":
        assert status == 1 and not mutation.calls and mutation.protection == prior
        assert "Shared protection update failed" in output and "diagnostic_id=" in output
        assert "private provider detail" not in output
    elif decision == "generation-changed":
        assert status == 0 and mutation.calls == ["acquire", "release"], output
        assert mutation.protection == VersionedProtection("43", prior.document)
        assert "shared protection generation changed after approval" in output
    elif decision == "registry-changed":
        assert status == 0 and mutation.calls == ["acquire", "release"], output
        assert mutation.protection == prior
        assert "registry tags changed outside the verified publication" in output
    elif decision == "approved":
        assert status == 0, output
        assert mutation.calls[:5] == [*renewal_calls, "acquire", "disable"]
        assert mutation.calls[-2:] == ["restore", "release"]
        assert mutation.calls.count("acquire") == 2
        assert reader.deleted == {_digest(number) for number in (2, 3, 12, 13)}
        (outcome,) = (context.directory / "records").glob("image-retention-cleanup.*.v1.json")
        evidence = json.loads(outcome.read_text())
        assert evidence["protection_review_generation"] == "43"
    elif decision == "plan-generation-changed":
        assert status == 2 and mutation.calls == [*renewal_calls, "acquire", "release"]
        assert "staging cleanup plan changed since approval" in output
    elif decision in {"empty", "removal-declined"}:
        assert status == 0 and mutation.calls == renewal_calls, output
        assert mutation.protection is not None and mutation.protection.generation == "43"
        expected = (
            "No image digests selected for removal."
            if decision == "empty"
            else "Image cleanup skipped."
        )
        assert expected in output

    renewed = decision in {"approved", "empty", "removal-declined", "plan-generation-changed"}
    if renewed:
        assert output.index("Verified shared staging protection generation 43.") < output.index(
            "Finance staging image retention preview"
        )
    else:
        assert "Withheld (" in output and "Proposed removals (" not in output
    if decision != "approved":
        assert not reader.deleted
    if decision in {"approved", "removal-declined", "plan-generation-changed"}:
        assert prompts == [renew, remove]
    else:
        assert prompts == ([] if decision == "noninteractive" else [renew])
    assert mutation.active is None and reader.immutable


def test_cleanup_displays_withheld_groups_as_tables(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Show withheld images as a table when the live inventory lacks protection coverage."""

    store = OperatorRecordStore(tmp_path)
    context = _transaction(store, kind="candidate")
    monkeypatch.setattr(cleanup, "OperatorRecordStore", lambda: store)
    monkeypatch.setattr(cleanup, "_utc_now", lambda: NOW)
    monkeypatch.setattr(GcloudJsonReader, "from_gcloud", lambda *_args: FakeReader())

    def forbidden(*_args: object) -> None:
        """Fail if withheld removals reach the approval prompt."""

        pytest.fail("withheld cleanup asked for approval")

    monkeypatch.setattr(cleanup, "_confirm", forbidden)
    assert cleanup.main(["cleanup", "--deployment-id", context.intent.deployment_id]) == 0
    output = capsys.readouterr().err
    assert "  Withheld (" in output
    withheld = output.split("  Withheld (", 1)[1].split("\n\n", 1)[0]
    assert "Tags" in withheld and "Image" in withheld and "Uploaded" in withheld
    assert f"{BACKEND}@{_digest(2)}" in withheld
    assert "  Proposed removals (" not in output


def test_cleanup_withholds_automatic_registry_cleanup(tmp_path: Path) -> None:
    """An active provider cleanup policy leaves no safe temporary mutable window."""

    store = OperatorRecordStore(tmp_path)
    context = _transaction(store, kind="candidate")
    _review(store, _transaction(store, kind="candidate", revision=1))
    result = operator.preview(
        context,
        store,
        StagingReadback(SCOPE, CleanupReader(automatic_cleanup=True)),
        OperatorDiagnostics("cleanup-test"),
        clock=lambda: NOW,
        require_manual_cleanup=True,
    )
    assert all(
        package.blockers == ("an automatic registry cleanup policy is active",)
        for package in result.packages
    )


def test_staging_cleanup_adapter_uses_conditional_lock_and_exact_digest(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify create-only reservation, generation-bound release, and the exact gcloud argv."""

    commands: list[tuple[str, ...]] = []
    storage_calls: list[tuple[str, dict[str, str]]] = []
    lock: dict[str, Any] | None = None
    shared: VersionedProtection | None = None
    default_hold = False
    policy = _cleanup_policy()

    class Commands:
        """Capture provider commands without contacting Google Cloud."""

        def run(
            self,
            arguments: Sequence[str],
            *,
            timeout_seconds: int,
            input_text: str | None = None,
        ) -> CommandResult:
            """Capture exact non-shell arguments and supply a synthetic token on authentication."""

            commands.append(tuple(arguments))
            assert timeout_seconds > 0 and input_text is None
            return CommandResult(0, "token-for-test", "")

    def storage(
        provider: StagingCleanupProvider,
        method: str,
        path: str,
        query: Mapping[str, str],
        *,
        body: str | None = None,
    ) -> tuple[int, dict[str, Any]]:
        """Emulate the documented Storage JSON API conditional object operations."""

        nonlocal lock, shared
        storage_calls.append((method, dict(query)))
        if path == provider._bucket_path:
            assert method == "GET"
            return 200, {
                "name": policy.coordination_bucket,
                "projectNumber": SCOPE.project_number,
                "location": "US-WEST1",
                "labels": {
                    "application": "finance-assistant",
                    "capability": "image-retention",
                    "environment": "staging",
                },
                "iamConfiguration": {"uniformBucketLevelAccess": {"enabled": True}},
                "defaultEventBasedHold": default_hold,
            }
        if method == "POST" and query["name"] == provider._protection_name:
            assert body is not None and lock is not None
            expected = shared.generation if shared is not None else "0"
            if query["ifGenerationMatch"] != expected:
                return 412, {}
            shared = VersionedProtection(str(int(expected) + 1), json.loads(body))
            return 200, {"generation": shared.generation}
        if method == "POST":
            assert query["ifGenerationMatch"] == "0"
            assert query["name"] == provider._object_name and body is not None
            if lock is not None:
                return 412, {}
            lock = json.loads(body)
            return 200, {}
        if path.endswith("%2Fprotection.v2.json"):
            assert method == "GET"
            if shared is None:
                return 404, {}
            if query.get("alt") == "media":
                assert query["ifGenerationMatch"] == shared.generation
                return 200, shared.document
            return 200, {
                "bucket": policy.coordination_bucket,
                "name": provider._protection_name,
                "generation": shared.generation,
            }
        assert path == provider._object_path
        if method == "DELETE":
            assert query == {"ifGenerationMatch": "42"} and lock is not None
            lock = None
            return 204, {}
        if lock is None:
            return 404, {}
        if query.get("alt") == "media":
            assert query["ifGenerationMatch"] == "42"
            return 200, lock
        return 200, {
            "bucket": policy.coordination_bucket,
            "name": provider._object_name,
            "generation": "42",
        }

    monkeypatch.setattr(StagingCleanupProvider, "_storage", storage)
    adapter = StagingCleanupProvider.connect(
        SCOPE, policy, "owner@example.test", Commands(), OperatorDiagnostics("cleanup-test")
    )
    image = ImageVersion(package=BACKEND, digest=_digest(3), tags=("legacy-tag",))
    record = CleanupReservation(
        repository=SCOPE.repository,
        deployment_id="20261225T195900Z-999999999999-r7",
        attempt_id="0" * 32,
        plan_digest=_digest(5),
        removals=(image,),
        retained=(),
    )
    held = adapter.acquire(record)
    with pytest.raises(CleanupError, match="another staging cleanup reservation"):
        adapter.acquire(record)
    with pytest.raises(CleanupError, match="outside the reserved removal plan"):
        adapter.delete(held, image.model_copy(update={"digest": _digest(4)}))
    with pytest.raises(CleanupError, match="does not authorize a shared protection update"):
        adapter.write_protection(held, {"repository": SCOPE.repository}, expected_generation="0")
    adapter.set_immutable(held, False)
    adapter.delete(held, image)
    adapter.set_immutable(held, True)
    adapter.release(held)
    assert adapter.current() is None
    assert storage_calls[-2] == ("DELETE", {"ifGenerationMatch": "42"})
    assert "--no-immutable-tags" in commands[1]
    assert commands[2][:6] == (
        "gcloud",
        "artifacts",
        "docker",
        "images",
        "delete",
        f"{SCOPE.root}/{BACKEND}@{_digest(3)}",
    )
    assert "--delete-tags" in commands[2]
    assert f"--project={SCOPE.project}" in commands[2]
    assert f"--impersonate-service-account={policy.cleanup_service_account}" in commands[2]
    assert "--immutable-tags" in commands[3]

    assert adapter.read_protection() is None
    held = adapter.acquire(record.model_copy(update={"operation": "protection", "removals": ()}))
    invalidation = operator.SharedProtectionRecord(repository=SCOPE.repository, snapshot=None)
    payload = invalidation.model_dump(mode="json")
    assert adapter.write_protection(held, payload, expected_generation="0").generation == "1"
    with pytest.raises(CleanupError, match="protection generation changed"):
        adapter.write_protection(held, payload, expected_generation="0")
    assert adapter.write_protection(held, payload, expected_generation="1").generation == "2"
    with pytest.raises(CleanupError, match="does not authorize a tag policy change"):
        adapter.set_immutable(held, True)
    adapter.release(held)
    held = adapter.acquire(
        record.model_copy(
            update={
                "protection_refresh": CleanupProtectionRefresh(
                    previous_generation="2", replacement_digest=document_digest(payload)
                )
            }
        )
    )
    with pytest.raises(CleanupError, match="does not authorize a shared protection update"):
        adapter.write_protection(held, payload, expected_generation="1")
    with pytest.raises(CleanupError, match="does not authorize a shared protection update"):
        adapter.write_protection(held, {**payload, "snapshot": {}}, expected_generation="2")
    with pytest.raises(CleanupError, match="does not authorize a shared protection update"):
        adapter.write_protection(held, payload, expected_generation="2")
    assert adapter.read_protection() == VersionedProtection("2", payload)
    adapter.release(held)
    assert len(commands) == 4
    default_hold = True
    with pytest.raises(CleanupError, match="outside approved scope"):
        adapter.verify_bucket()


@pytest.mark.parametrize("debug", [False, True])
def test_cleanup_storage_records_unexpected_response_failure_once(
    debug: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify the storage boundary chains unexpected failures and keeps normal output bounded."""

    class InvalidConnection:
        """Simulate an unexpected transport error before accessing any provider."""

        def __init__(self, *_args: object, **_kwargs: object) -> None:
            raise RuntimeError("synthetic private response")

    monkeypatch.setattr("http.client.HTTPSConnection", InvalidConnection)
    output = io.StringIO()
    operator_diagnostics = OperatorDiagnostics("test-cleanup", debug=debug, output=output)
    adapter = StagingCleanupProvider(
        SCOPE,
        _cleanup_policy(),
        SubprocessCommandRunner(),
        operator_diagnostics,
        "synthetic-token",
        "owner@example.test",
    )
    with pytest.raises(UnexpectedInfrastructureError) as raised:
        adapter.verify_bucket()
    assert isinstance(raised.value.__cause__, RuntimeError)
    logged = output.getvalue()
    assert logged.count("diagnostic_id=") == 1
    assert "operation=cleanup-coordination" in logged
    assert ("Traceback" in logged) is debug
    assert ("synthetic private response" in logged) is debug
