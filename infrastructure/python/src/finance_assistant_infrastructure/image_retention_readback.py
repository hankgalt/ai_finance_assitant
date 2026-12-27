"""Read only the registry and Cloud Run metadata required for retention decisions."""

from __future__ import annotations

import http.client
import json
import re
from collections.abc import Iterator, Mapping
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, Protocol, cast
from urllib.parse import quote, urlencode

from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.image_publication import CommandRunner, ImagePublicationError
from finance_assistant_infrastructure.image_retention import (
    PACKAGE_NAMES,
    Protection,
    RegistryImage,
    RegistryScope,
    RetentionReadbackError,
)
from finance_assistant_infrastructure.integration_input import document_digest
from finance_assistant_infrastructure.operator_diagnostics import OperatorDiagnostics

Provider = Literal["artifactregistry", "run"]
_DIGEST = re.compile(r"sha256:[a-f0-9]{64}")
_TAG = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}")
_RESOURCE_NAME = re.compile(r"[a-z][a-z0-9-]{0,127}")
_INDEX_TYPES = {
    "application/vnd.docker.distribution.manifest.list.v2+json",
    "application/vnd.oci.image.index.v1+json",
}
_MANIFEST_TYPES = {
    "application/vnd.docker.distribution.manifest.v2+json",
    "application/vnd.oci.image.manifest.v1+json",
}


class JsonReader(Protocol):
    """Fetch one JSON object from an allow-listed provider using GET only."""

    def get(self, provider: Provider, path: str, query: Mapping[str, str]) -> dict[str, Any]:
        """Return decoded provider metadata, or raise a bounded readback error."""


@dataclass(frozen=True, slots=True)
class GcloudJsonReader:
    """Use the transaction's active gcloud identity and fixed HTTPS GET endpoints."""

    diagnostics: OperatorDiagnostics
    token: str = field(repr=False)

    @classmethod
    def from_gcloud(
        cls, runner: CommandRunner, account: str, diagnostics: OperatorDiagnostics
    ) -> GcloudJsonReader:
        """Require the exact active account and keep its short-lived token in memory."""

        try:
            active = runner.run(
                ["gcloud", "auth", "list", "--filter=status:ACTIVE", "--format=value(account)"],
                timeout_seconds=30,
            )
            if active.returncode or active.stdout.split() != [account]:
                raise RetentionReadbackError("active gcloud identity differs from the deployment")
            result = runner.run(
                ["gcloud", "auth", "print-access-token", "--quiet"], timeout_seconds=30
            )
            token = result.stdout.strip()
            if result.returncode or not re.fullmatch(r"[!-~]{1,16384}", token):
                raise RetentionReadbackError("gcloud readback authentication is unavailable")
        except ImagePublicationError as error:
            raise RetentionReadbackError("gcloud readback authentication is unavailable") from error
        except (RetentionReadbackError, UnexpectedInfrastructureError):
            raise
        except Exception as error:
            raise diagnostics.unexpected("authenticate-readback", error) from error
        return cls(diagnostics, token)

    def get(self, provider: Provider, path: str, query: Mapping[str, str]) -> dict[str, Any]:
        """Fetch one bounded JSON object without following redirects or displaying payloads."""

        if provider not in {"artifactregistry", "run"} or not path.startswith("/"):
            raise RetentionReadbackError("provider readback scope is invalid")
        route = path + (f"?{urlencode(query)}" if query else "")
        operation = f"read-{provider}"
        try:
            with closing(
                http.client.HTTPSConnection(f"{provider}.googleapis.com", timeout=30)
            ) as connection:
                connection.request("GET", route, headers={"Authorization": f"Bearer {self.token}"})
                response = connection.getresponse()
                if response.status != 200:
                    raise RetentionReadbackError(
                        f"{provider} readback failed (HTTP {response.status})"
                    )
                body = response.read(16 * 1024 * 1024 + 1)
            if len(body) > 16 * 1024 * 1024:
                raise RetentionReadbackError("provider readback exceeds the page size limit")
            return _object(json.loads(body))
        except (OSError, http.client.HTTPException, UnicodeError, json.JSONDecodeError) as error:
            raise RetentionReadbackError(
                f"{provider} readback was unavailable or invalid"
            ) from error
        except (RetentionReadbackError, UnexpectedInfrastructureError):
            raise
        except Exception as error:
            raise self.diagnostics.unexpected(operation, error) from error


def _object(value: object) -> dict[str, Any]:
    """Require an object without exposing any unrecognized provider content."""

    if not isinstance(value, dict):
        raise RetentionReadbackError("expected a provider object")
    return cast(dict[str, Any], value)


def _items(document: Mapping[str, Any], key: str) -> list[Any]:
    """Accept an omitted empty provider collection and refuse a malformed collection."""

    value = document.get(key, [])
    if not isinstance(value, list):
        raise RetentionReadbackError("provider collection is malformed")
    return value


def _digest(value: object) -> str:
    """Require an exact SHA-256 image digest without reflecting the supplied value."""

    if not isinstance(value, str) or not _DIGEST.fullmatch(value):
        raise RetentionReadbackError("image digest is missing or invalid")
    return value


def _timestamp(value: object) -> datetime:
    """Read the registry upload time as an aware datetime for deterministic ranking."""

    if not isinstance(value, str):
        raise RetentionReadbackError("registry upload time is missing")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise RetentionReadbackError("registry upload time is invalid") from error
    if result.utcoffset() is None:
        raise RetentionReadbackError("registry upload time lacks a timezone")
    return result


def _resource(value: object, parent: str, scope: RegistryScope) -> str:
    """Normalize a provider resource name after validating its exact canonical parent."""

    if not isinstance(value, str):
        raise RetentionReadbackError("Cloud Run resource name is missing")
    normalized = value.replace(f"projects/{scope.project_number}/", f"projects/{scope.project}/", 1)
    leaf = normalized.removeprefix(parent + "/")
    if leaf == normalized or not _RESOURCE_NAME.fullmatch(leaf):
        raise RetentionReadbackError("Cloud Run resource belongs to an unexpected target")
    return normalized


def _image_ref(scope: RegistryScope, value: object) -> tuple[str, str] | None:
    """Return a named Finance digest or decline an unrelated registry or package reference."""

    if not isinstance(value, str) or not value:
        raise RetentionReadbackError("provider image reference is missing")
    for package in PACKAGE_NAMES:
        prefix = f"{scope.root}/{package}"
        if value == prefix or value.startswith(prefix + ":"):
            raise RetentionReadbackError("an in-scope runtime image is not pinned by digest")
        if value.startswith(prefix + "@"):
            return package, _digest(value.removeprefix(prefix + "@"))
    return None


@dataclass(frozen=True, slots=True)
class RuntimeSnapshot:
    """Comparable runtime coverage and digest protection, without provider payloads."""

    bindings: tuple[Protection, ...]
    resources: tuple[tuple[str, str], ...]


@dataclass(frozen=True, slots=True)
class RegistrySettings:
    """Tag policy, provider change marker, and digest of the other repository settings."""

    immutable_tags: bool
    updated: str
    configuration_digest: str


@dataclass(frozen=True, slots=True)
class StagingReadback:
    """Read exact Finance staging consumers and complete repository version/tag pages."""

    scope: RegistryScope
    reader: JsonReader

    def _pages(self, provider: Provider, path: str, key: str) -> Iterator[dict[str, Any]]:
        """Follow every page token and refuse repeated or malformed pagination."""

        tokens: set[str] = set()
        query = {"pageSize": "100"}
        while True:
            page = self.reader.get(provider, path, query)
            for item in _items(page, key):
                yield _object(item)
            token = page.get("nextPageToken", "")
            if token == "":
                return
            if not isinstance(token, str) or token in tokens or len(tokens) >= 1000:
                raise RetentionReadbackError("provider pagination is incomplete")
            tokens.add(token)
            query["pageToken"] = token

    def repository(self, *, require_manual_cleanup: bool = False) -> RegistrySettings:
        """Verify ownership and bind settings without retaining the raw provider response."""

        document = self.reader.get("artifactregistry", f"/v1/{self.scope.repository}", {})
        labels = _object(document.get("labels"))
        name = document.get("name")
        allowed_names = {
            self.scope.repository,
            self.scope.repository.replace(
                f"projects/{self.scope.project}/", f"projects/{self.scope.project_number}/", 1
            ),
        }
        if (
            not isinstance(name, str)
            or name not in allowed_names
            or document.get("format") != "DOCKER"
            or document.get("mode", "STANDARD_REPOSITORY") != "STANDARD_REPOSITORY"
            or labels.get("application") != "finance-assistant"
            or labels.get("capability") != "delivery"
            or labels.get("state-owner") != "application"
        ):
            raise RetentionReadbackError("Finance registry ownership could not be verified")
        docker = _object(document.get("dockerConfig", {}))
        immutable = docker.get("immutableTags", False)
        updated = document.get("updateTime")
        if not isinstance(immutable, bool) or not isinstance(updated, str):
            raise RetentionReadbackError("registry settings are incomplete")
        if (
            require_manual_cleanup
            and document.get("cleanupPolicies")
            and (document.get("cleanupPolicyDryRun") is not True)
        ):
            raise RetentionReadbackError("an automatic registry cleanup policy is active")
        configuration = {
            key: value
            for key, value in document.items()
            if key not in {"name", "dockerConfig", "updateTime", "sizeBytes"}
        }
        configuration["dockerConfig"] = {
            key: value for key, value in docker.items() if key != "immutableTags"
        }
        return RegistrySettings(immutable, updated, document_digest(configuration))

    def _tag_bindings(self, package: str) -> dict[str, str]:
        """List all package tags and validate the version each one names."""

        parent = f"{self.scope.repository}/packages/{package}"
        numeric = parent.replace(
            f"projects/{self.scope.project}/", f"projects/{self.scope.project_number}/", 1
        )
        tags: dict[str, str] = {}
        for tag in self._pages("artifactregistry", f"/v1/{parent}/tags", "tags"):
            name = tag.get("name")
            version = tag.get("version")
            if not isinstance(name, str) or not isinstance(version, str):
                raise RetentionReadbackError("registry tag binding is incomplete")
            for package_root in (parent, numeric):
                if name.startswith(f"{package_root}/tags/") and version.startswith(
                    f"{package_root}/versions/"
                ):
                    label = name.removeprefix(f"{package_root}/tags/")
                    if not _TAG.fullmatch(label) or label in tags:
                        raise RetentionReadbackError("registry tag binding is ambiguous")
                    tags[label] = _digest(version.removeprefix(f"{package_root}/versions/"))
                    break
            else:
                raise RetentionReadbackError("registry tag binding selects another package")
        return tags

    def _image(self, raw: dict[str, Any], package: str, tags: dict[str, str]) -> RegistryImage:
        """Validate one scoped manifest row and join it with the independent tag listing."""

        parsed = _image_ref(self.scope, raw.get("uri"))
        if parsed is None or parsed[0] != package:
            raise RetentionReadbackError("registry image belongs to an unexpected package")
        _, digest = parsed
        media = raw.get("mediaType")
        artifact = raw.get("artifactType")
        subject = raw.get("subjectDigest")
        children = tuple(
            _digest(_object(child).get("digest")) for child in _items(raw, "imageManifests")
        )
        if not isinstance(media, str) or (media in _INDEX_TYPES and not children):
            raise RetentionReadbackError("registry manifest metadata is incomplete")
        if media not in _INDEX_TYPES | _MANIFEST_TYPES and not artifact and not subject:
            raise RetentionReadbackError("registry manifest media type is unsupported")
        exact_tags = tuple(sorted(tag for tag, version in tags.items() if version == digest))
        observed_tags = _items(raw, "tags")
        if any(not isinstance(tag, str) or tag not in exact_tags for tag in observed_tags):
            raise RetentionReadbackError("registry image and tag readbacks disagree")
        return RegistryImage(
            package=package,
            digest=digest,
            uploaded_at=_timestamp(raw.get("uploadTime")),
            tags=exact_tags,
            children=children,
            deployable=not bool(artifact or subject),
            subject=_digest(subject) if subject else None,
        )

    def inventory(self) -> dict[str, tuple[RegistryImage, ...]]:
        """Read two exact package inventories and expand missing child metadata by digest."""

        parent = f"/v1/{self.scope.repository}/dockerImages"
        documents: dict[str, list[dict[str, Any]]] = {package: [] for package in PACKAGE_NAMES}
        for row in self._pages("artifactregistry", parent, "dockerImages"):
            uri = row.get("uri")
            if not isinstance(uri, str) or not uri.startswith(f"{self.scope.root}/"):
                raise RetentionReadbackError(
                    "registry image inventory contains an unexpected scope"
                )
            reference = _image_ref(self.scope, uri)
            if reference is not None:
                documents[reference[0]].append(row)

        inventory: dict[str, tuple[RegistryImage, ...]] = {}
        for package, rows in documents.items():
            tags = self._tag_bindings(package)
            images = [self._image(row, package, tags) for row in rows]
            seen = {image.digest for image in images}
            if len(images) != len(seen) or not set(tags.values()) <= seen:
                raise RetentionReadbackError("registry image inventory is incomplete or ambiguous")
            for image in images:
                for child in image.children:
                    if child in seen:
                        continue
                    if len(images) >= 10000:
                        raise RetentionReadbackError("manifest expansion exceeded its limit")
                    name = quote(f"{package}@{child}", safe="@:")
                    part = self._image(
                        self.reader.get("artifactregistry", f"{parent}/{name}", {}), package, tags
                    )
                    if part.digest != child:
                        raise RetentionReadbackError("child manifest readback disagrees")
                    images.append(part)
                    seen.add(child)
            inventory[package] = tuple(sorted(images, key=lambda image: image.digest))
        return inventory

    def _containers(
        self, template: dict[str, Any], reason: str, protections: set[Protection]
    ) -> None:
        """Protect every in-scope pinned image in a Cloud Run container template."""

        containers = _items(template, "containers")
        if not containers:
            raise RetentionReadbackError("Cloud Run container readback is incomplete")
        for item in containers:
            ref = _image_ref(self.scope, _object(item).get("image"))
            if ref is not None:
                protections.add(Protection(*ref, reason))

    def _services(
        self, root: str, protections: set[Protection], resources: list[tuple[str, str]]
    ) -> None:
        """Protect named traffic revisions and compare route state on each later recheck."""

        for service in self._pages("run", f"/v2/{root}/services", "services"):
            name = _resource(service.get("name"), f"{root}/services", self.scope)
            if service.get("reconciling"):
                raise RetentionReadbackError("Cloud Run service readback is still reconciling")
            resources.append((name, str(service.get("etag", ""))))
            self._containers(
                _object(service.get("template")), "configured Cloud Run service", protections
            )
            revisions: set[str] = set()
            traffic = _items(service, "trafficStatuses")
            for item in traffic:
                target = _object(item)
                ref = target.get("revision")
                if not isinstance(ref, str) or not ref:
                    raise RetentionReadbackError("Cloud Run traffic has no resolved revision")
                revisions.add(ref)
                resources.append((name + "/traffic", json.dumps(target, sort_keys=True)))
            for key in ("latestReadyRevision", "latestCreatedRevision"):
                if service.get(key):
                    revisions.add(str(service[key]))
            for revision in sorted(revisions):
                collection = f"{name}/revisions"
                path = revision if "/" in revision else f"{collection}/{revision}"
                expected = _resource(path, collection, self.scope)
                actual = self.reader.get("run", f"/v2/{expected}", {})
                if _resource(actual.get("name"), collection, self.scope) != expected:
                    raise RetentionReadbackError("Cloud Run revision readback disagrees")
                resources.append((expected, str(actual.get("etag", ""))))
                self._containers(actual, "observed Cloud Run revision", protections)

    def _jobs(
        self, root: str, protections: set[Protection], resources: list[tuple[str, str]]
    ) -> None:
        """Protect configured Jobs and all nonterminal Execution container references."""

        for job in self._pages("run", f"/v2/{root}/jobs", "jobs"):
            name = _resource(job.get("name"), f"{root}/jobs", self.scope)
            if job.get("reconciling"):
                raise RetentionReadbackError("Cloud Run job readback is still reconciling")
            resources.append((name, str(job.get("etag", ""))))
            self._containers(
                _object(_object(job.get("template")).get("template")),
                "configured Cloud Run Job",
                protections,
            )
            collection = f"{name}/executions"
            for execution in self._pages("run", f"/v2/{collection}", "executions"):
                if execution.get("completionTime"):
                    continue
                execution_name = _resource(execution.get("name"), collection, self.scope)
                resources.append((execution_name, str(execution.get("etag", ""))))
                self._containers(
                    _object(execution.get("template")),
                    "nonterminal Cloud Run Execution",
                    protections,
                )

    def runtime(self) -> RuntimeSnapshot:
        """Return digest pins and change markers for all readable staging consumers."""

        root = f"projects/{self.scope.project}/locations/{self.scope.region}"
        protections: set[Protection] = set()
        resources: list[tuple[str, str]] = []
        self._services(root, protections, resources)
        self._jobs(root, protections, resources)
        return RuntimeSnapshot(tuple(sorted(protections)), tuple(sorted(resources)))

    def verify_retained_revision(self, reference: str, revision: str, image: str) -> None:
        """Corroborate a retained Finance attachment against its exact provider revision."""

        prefix = (
            "urn:comfforts:app-platform:gcp:cloud-run:"
            f"{self.scope.project_number}:{self.scope.region}:"
        )
        service = reference.removeprefix(prefix)
        if service == reference or not _RESOURCE_NAME.fullmatch(service):
            raise RetentionReadbackError("retained revision scope disagrees with the deployment")
        root = (
            f"projects/{self.scope.project}/locations/{self.scope.region}"
            f"/services/{service}/revisions"
        )
        path = revision if "/" in revision else f"{root}/{revision}"
        name = _resource(path, root, self.scope)
        payload = self.reader.get("run", f"/v2/{name}", {})
        if _resource(payload.get("name"), root, self.scope) != name:
            raise RetentionReadbackError("retained revision name disagrees with provider readback")
        observed: set[Protection] = set()
        self._containers(payload, "retained revision", observed)
        if _image_ref(self.scope, image) not in {(item.package, item.digest) for item in observed}:
            raise RetentionReadbackError("retained image disagrees with provider readback")
