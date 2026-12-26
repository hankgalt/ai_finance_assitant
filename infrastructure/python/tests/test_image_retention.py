"""Exercise staging retention with private local records and read-only provider fakes."""

from __future__ import annotations

import io
import json
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

import pytest

from finance_assistant_infrastructure import image_retention_operator as operator
from finance_assistant_infrastructure.application_activation import (
    APPLICATION_ACTIVATION_RELATIVE_PATH,
)
from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.image_retention import (
    PACKAGE_NAMES,
    Protection,
    RegistryImage,
    RegistryScope,
    RetentionReadbackError,
    plan_package,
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
    INTEGRATION_INPUT_RELATIVE_PATH,
    PLATFORM_BUNDLE_RELATIVE_PATH,
    ImagePublicationRecord,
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
        approved_at=NOW - timedelta(minutes=1),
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


@dataclass
class FakeReader:
    """Provide paginated registry rows and optional Cloud Run consumers without credentials."""

    immutable: bool = True
    live: bool = False
    changed: bool = False
    repeat_page: bool = False
    broken_publication: bool = False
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
    _review(store, _transaction(store, kind="candidate", revision=1))
    result = operator.preview(
        context,
        store,
        StagingReadback(SCOPE, FakeReader()),
        OperatorDiagnostics("test"),
        clock=lambda: NOW,
    )
    assert result.protection_review_digest is not None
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
    "condition", ["missing", "expired", "drift", "pagination", "identity-unverified"]
)
def test_uncertain_scope_never_proposes_removal(tmp_path: Path, condition: str) -> None:
    """Keep removal proposals empty when lifecycle coverage or provider freshness is unverified."""

    store = OperatorRecordStore(tmp_path)
    context = _transaction(store, kind="candidate")
    if condition != "missing":
        _review(store, _transaction(store, kind="candidate", revision=1))
    reader = FakeReader(
        changed=condition == "drift",
        repeat_page=condition == "pagination",
        live=condition == "identity-unverified",
    )
    result = operator.preview(
        context,
        store,
        StagingReadback(SCOPE, reader),
        OperatorDiagnostics("test"),
        clock=lambda: NOW + timedelta(hours=2) if condition == "expired" else NOW,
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
    if coverage != "missing":
        review_path = _review(store, context)
        if coverage != "unbound":
            review = json.loads(review_path.read_text(encoding="utf-8"))
            review["pins_digest"] = document_digest(pins)
            _write(review_path, review)
    if coverage == "pin-file-missing":
        path.unlink()

    result = operator.preview(
        context,
        store,
        StagingReadback(SCOPE, FakeReader()),
        OperatorDiagnostics("test"),
        clock=lambda: NOW,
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
    result = operator.preview(
        current,
        store,
        StagingReadback(SCOPE, reader),
        OperatorDiagnostics("test"),
        clock=lambda: NOW,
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


@pytest.mark.parametrize("acknowledge", [False, True])
def test_cli_only_persists_an_acknowledged_private_preview(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, acknowledge: bool
) -> None:
    """Exercise the CLI with an injected GET reader and prove skip and private persistence."""

    store = OperatorRecordStore(tmp_path)
    context = _transaction(store, kind="candidate")
    monkeypatch.setattr(operator, "OperatorRecordStore", lambda: store)
    monkeypatch.setattr(GcloudJsonReader, "from_gcloud", lambda *_args: FakeReader())
    monkeypatch.setattr(operator, "_acknowledge", lambda: acknowledge)
    assert operator.main(["--deployment-id", context.intent.deployment_id]) == 0
    reports = list((context.directory / "records").glob("image-retention-preview.*.v1.json"))
    assert len(reports) == int(acknowledge)
    if acknowledge:
        assert reports[0].stat().st_mode & 0o777 == 0o600
        text = reports[0].read_text(encoding="utf-8")
        assert "finance-operator@example.test" not in text
        assert json.loads(text)["operator_decision"] == "acknowledged"


@pytest.mark.parametrize("complete_coverage", [False, True])
def test_standalone_report_lists_live_proposals_without_saving(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    complete_coverage: bool,
) -> None:
    """Print exact removals or coverage blockers using the same GET-only preview."""

    def refuse_prompt() -> bool:
        """Fail if the standalone report reaches the in-cycle acknowledgement."""

        pytest.fail("standalone report prompted for acknowledgement")

    store = OperatorRecordStore(tmp_path)
    context = _transaction(store, kind="release")
    if complete_coverage:
        _review(store, _transaction(store, kind="candidate", revision=1))
    monkeypatch.setattr(operator, "OperatorRecordStore", lambda: store)
    monkeypatch.setattr(GcloudJsonReader, "from_gcloud", lambda *_args: FakeReader())
    monkeypatch.setattr(operator, "_utc_now", lambda: NOW)
    monkeypatch.setattr(operator, "_acknowledge", refuse_prompt)

    assert operator.main(["--deployment-id", context.intent.deployment_id, "--report-only"]) == 0
    report = capsys.readouterr()
    assert not report.err
    assert context.intent.deployment_id in report.out
    assert "Immutable tags: enabled" in report.out
    assert f"{BACKEND}: 7 deployable versions" in report.out
    assert f"{FRONTEND}: 7 deployable versions" in report.out
    assert report.out.count(SCOPE.root) == 1
    assert (
        f"    {BACKEND}@{_digest(7)}\n      Uploaded: {NOW.isoformat()}  Tags: {SOURCE}\n"
        in report.out
    )
    assert "selected publication" not in report.out
    assert "finance-operator@example.test" not in report.out
    assert not list((context.directory / "records").glob("image-retention-preview.*.v1.json"))
    if complete_coverage:
        assert report.out.count("1 proposed removals, 1 blocked by immutable tags") == 2
        assert f"  Proposed removals (1)\n    {BACKEND}@{_digest(2)}\n" in report.out
        assert f"  Proposed removals (1)\n    {FRONTEND}@{_digest(12)}\n" in report.out
        assert f"  Blocked by immutable tags (1)\n    {BACKEND}@{_digest(3)}\n" in report.out
        assert "Tags: legacy-tag, other-legacy-tag" in report.out
        assert "Tags: untagged" in report.out
    else:
        assert report.out.count("0 proposed removals") == 2
        assert "Proposals withheld:" in report.out
        assert "  Withheld (" in report.out
        assert "  Proposed removals (" not in report.out


def test_standalone_report_requires_provider_authentication(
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
    assert operator.main(["--deployment-id", context.intent.deployment_id, "--report-only"]) == 2
    report = capsys.readouterr()
    assert not report.out
    assert "gcloud readback authentication is unavailable" in report.err
    assert "diagnostic_id=" not in report.err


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
    assert rendered.index("app-platform-images-publish") < rendered.index(
        "app-platform-image-retention-review"
    )
    assert rendered.index("app-platform-image-retention-review") < rendered.index(
        'TERRAFORM_LAYER="foundation"'
    )


def test_standalone_make_target_only_invokes_the_report() -> None:
    """Expand the report recipe without invoking any other Make target or a provider."""

    rendered = subprocess.check_output(
        [
            "make",
            "--no-print-directory",
            "-n",
            "app-platform-image-retention-report",
            "DEPLOYMENT_ID=synthetic",
        ],
        cwd=ROOT,
        text=True,
    )
    assert len(rendered.splitlines()) == 2
    assert 'image_retention_operator --deployment-id "synthetic" --report-only' in rendered
