"""Exact staging repository writes and versioned Cloud Storage coordination."""

from __future__ import annotations

import http.client
import json
import re
from collections.abc import Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass, field
from typing import Any, Literal
from urllib.parse import quote, urlencode

from pydantic import BaseModel, ConfigDict, Field

from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.image_publication import CommandRunner, ImagePublicationError
from finance_assistant_infrastructure.image_retention import REPOSITORY, RegistryScope
from finance_assistant_infrastructure.operator_diagnostics import OperatorDiagnostics
from finance_assistant_infrastructure.operator_records import DeploymentId, Digest

Package = Literal["finance-assistant-backend", "finance-assistant-frontend"]
_MAX_LOCK_BYTES = 1024 * 1024


class CleanupError(RuntimeError):
    """Report an expected cleanup refusal or operational failure without provider payloads."""


class CleanupPolicy(BaseModel):
    """Owner-provisioned staging scope, dedicated coordination bucket, and mutation identity."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    contract_version: Literal[1]
    environment: Literal["staging"]
    project_id: str
    project_number: str
    region: str
    repository: Literal["finance-containers"]
    coordination_bucket: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$")
    cleanup_service_account: str = Field(
        pattern=r"^[a-z][a-z0-9-]{4,28}[a-z0-9]@[a-z][a-z0-9-]{4,28}[a-z0-9]\.iam\.gserviceaccount\.com$"
    )

    def matches(self, scope: RegistryScope) -> bool:
        """Require exact scope and an identity owned by the selected staging project."""

        return (self.project_id, self.project_number, self.region) == (
            scope.project,
            scope.project_number,
            scope.region,
        ) and self.cleanup_service_account.endswith(f"@{scope.project}.iam.gserviceaccount.com")


class ImageVersion(BaseModel):
    """One exact image digest and every tag that references it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    package: Package
    digest: Digest
    tags: tuple[str, ...]


class CleanupProtectionRefresh(BaseModel):
    """Decode a refresh attached to a legacy cleanup reservation during recovery."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    previous_generation: str = Field(pattern=r"^[1-9][0-9]*$")
    replacement_digest: Digest


class CleanupReservation(BaseModel):
    """Durable recovery evidence for one cleanup or shared protection update."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    contract_version: Literal[1] = 1
    repository: str
    deployment_id: DeploymentId
    attempt_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    plan_digest: Digest
    removals: tuple[ImageVersion, ...]
    retained: tuple[ImageVersion, ...]
    operation: Literal["cleanup", "protection"] = "cleanup"
    protection_refresh: CleanupProtectionRefresh | None = None


@dataclass(frozen=True, slots=True)
class HeldReservation:
    """One specific live object generation and its validated recovery record."""

    generation: str
    record: CleanupReservation


@dataclass(frozen=True, slots=True)
class VersionedProtection:
    """One Cloud Storage generation and its live or proposed replacement document."""

    generation: str
    document: dict[str, Any]


@dataclass(frozen=True, slots=True)
class StagingCleanupProvider:
    """Access exact staging registry writes, reservations, and shared protection generations."""

    scope: RegistryScope
    policy: CleanupPolicy
    runner: CommandRunner
    diagnostics: OperatorDiagnostics
    token: str = field(repr=False)
    operator_account: str = field(repr=False)

    @classmethod
    def connect(
        cls,
        scope: RegistryScope,
        policy: CleanupPolicy,
        operator_account: str,
        runner: CommandRunner,
        diagnostics: OperatorDiagnostics,
    ) -> StagingCleanupProvider:
        """Authenticate the configured identity and verify the dedicated staging bucket."""

        if not policy.matches(scope):
            raise CleanupError("cleanup policy disagrees with the staging registry")
        try:
            result = runner.run(
                [
                    "gcloud",
                    "auth",
                    "print-access-token",
                    f"--account={operator_account}",
                    f"--impersonate-service-account={policy.cleanup_service_account}",
                    "--quiet",
                ],
                timeout_seconds=30,
            )
        except ImagePublicationError as error:
            raise CleanupError("cleanup identity authentication is unavailable") from error
        except Exception as error:
            raise diagnostics.unexpected("authenticate-cleanup", error) from error
        token = result.stdout.strip()
        if result.returncode or not re.fullmatch(r"[!-~]{1,16384}", token):
            raise CleanupError("cleanup identity authentication is unavailable")
        provider = cls(scope, policy, runner, diagnostics, token, operator_account)
        provider.verify_bucket()
        return provider

    def connect_for_write(self) -> StagingCleanupProvider:
        """Authenticate the same verified staging scope after the caller obtains approval.

        Return a session using the configured impersonation identity with the bucket verified.
        Propagate authentication and scope refusals without changing registry or bucket state.
        """

        return type(self).connect(
            self.scope, self.policy, self.operator_account, self.runner, self.diagnostics
        )

    @property
    def _object_name(self) -> str:
        """Return the single staging repository mutex and recovery object name."""

        return f"staging/{self.scope.project}/{self.scope.region}/{REPOSITORY}/cleanup.v1.json"

    @property
    def _protection_name(self) -> str:
        """Return the exact live protection object for this staging repository."""

        return self._object_name.removesuffix("cleanup.v1.json") + "protection.v2.json"

    @property
    def _bucket_path(self) -> str:
        """Return a JSON API path for the exact configured bucket."""

        return f"/storage/v1/b/{self.policy.coordination_bucket}"

    @property
    def _object_path(self) -> str:
        """Return a JSON API path for the exact lock object."""

        return f"{self._bucket_path}/o/{quote(self._object_name, safe='')}"

    def _storage(
        self,
        method: str,
        path: str,
        query: Mapping[str, str],
        *,
        body: str | None = None,
    ) -> tuple[int, dict[str, Any]]:
        """Call the fixed Cloud Storage endpoint and report bounded, typed outcomes."""

        url = path + (f"?{urlencode(query)}" if query else "")
        headers = {"Authorization": f"Bearer {self.token}"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        try:
            with closing(
                http.client.HTTPSConnection("storage.googleapis.com", timeout=30)
            ) as client:
                client.request(method, url, body=body, headers=headers)
                response = client.getresponse()
                if response.status not in {200, 201}:
                    return response.status, {}
                data = response.read(_MAX_LOCK_BYTES + 1)
            if len(data) > _MAX_LOCK_BYTES:
                raise CleanupError("cleanup coordination response exceeded its limit")
            document = json.loads(data)
            if not isinstance(document, dict):
                raise CleanupError("cleanup coordination response is invalid")
            return response.status, document
        except (OSError, http.client.HTTPException, UnicodeError, json.JSONDecodeError) as error:
            raise CleanupError(
                "cleanup coordination read or write could not be verified"
            ) from error
        except (CleanupError, UnexpectedInfrastructureError):
            raise
        except Exception as error:
            raise self.diagnostics.unexpected("cleanup-coordination", error) from error

    def verify_bucket(self) -> None:
        """Require the dedicated bucket in this project with uniform access and durable locks."""

        status, fields = self._storage("GET", self._bucket_path, {})
        if status != 200:
            raise CleanupError("staging cleanup coordination bucket is unavailable")
        labels = fields.get("labels")
        iam = fields.get("iamConfiguration")
        uniform = iam.get("uniformBucketLevelAccess") if isinstance(iam, dict) else None
        if (
            fields.get("name") != self.policy.coordination_bucket
            or str(fields.get("projectNumber")) != self.scope.project_number
            or str(fields.get("location")).lower() != self.scope.region
            or not isinstance(labels, dict)
            or labels.get("application") != "finance-assistant"
            or labels.get("capability") != "image-retention"
            or labels.get("environment") != "staging"
            or not isinstance(uniform, dict)
            or uniform.get("enabled") is not True
            or fields.get("lifecycle")
            or fields.get("retentionPolicy")
            or fields.get("defaultEventBasedHold")
        ):
            raise CleanupError("staging cleanup coordination bucket is outside approved scope")

    def _read_versioned(self, name: str) -> tuple[str, dict[str, Any]] | None:
        """Read the live object's exact metadata and media under the same generation."""

        path = f"{self._bucket_path}/o/{quote(name, safe='')}"
        status, metadata = self._storage("GET", path, {})
        if status == 404:
            return None
        generation = str(metadata.get("generation", ""))
        if (
            status != 200
            or metadata.get("name") != name
            or metadata.get("bucket") != self.policy.coordination_bucket
            or re.fullmatch(r"[1-9][0-9]*", generation) is None
        ):
            raise CleanupError("staging coordination object metadata could not be verified")
        status, document = self._storage(
            "GET", path, {"alt": "media", "ifGenerationMatch": generation}
        )
        if status != 200:
            raise CleanupError("staging coordination object changed during readback")
        return generation, document

    def read_protection(self) -> VersionedProtection | None:
        """Read only the latest protection generation from the verified staging bucket."""

        self.verify_bucket()
        value = self._read_versioned(self._protection_name)
        return VersionedProtection(*value) if value is not None else None

    def write_protection(
        self, held: HeldReservation, document: dict[str, Any], *, expected_generation: str
    ) -> VersionedProtection:
        """Conditionally replace and verify one generation under a protection-only lock.

        Refuse cleanup reservations, mismatched scope or generation, and unverified writes.
        Return the stored record only after reading back the new generation and exact document.
        """

        if document.get("repository") != self.scope.repository or (
            held.record.operation != "protection"
        ):
            raise CleanupError("the reservation does not authorize a shared protection update")
        if re.fullmatch(r"0|[1-9][0-9]*", expected_generation) is None:
            raise CleanupError("the expected protection generation is invalid")
        payload = json.dumps(document, sort_keys=True, allow_nan=False)
        if len(payload) > _MAX_LOCK_BYTES:
            raise CleanupError("shared protection record exceeded its limit")
        self.assert_held(held)
        status, metadata = self._storage(
            "POST",
            f"/upload{self._bucket_path}/o",
            {
                "uploadType": "media",
                "name": self._protection_name,
                "ifGenerationMatch": expected_generation,
            },
            body=payload,
        )
        if status == 412:
            raise CleanupError("shared protection generation changed before the update")
        if status not in {200, 201}:
            raise CleanupError("shared protection record could not be written")
        updated = self.read_protection()
        if (
            updated is None
            or updated.generation != str(metadata.get("generation"))
            or updated.generation == expected_generation
            or updated.document != document
        ):
            raise CleanupError("shared protection update could not be verified")
        return updated

    def current(self) -> HeldReservation | None:
        """Read exactly one live lock, including its generation and recovery payload."""

        value = self._read_versioned(self._object_name)
        if value is None:
            return None
        generation, document = value
        try:
            record = CleanupReservation.model_validate(document)
        except ValueError as error:
            raise CleanupError("cleanup recovery record is invalid") from error
        if record.repository != self.scope.repository:
            raise CleanupError("cleanup recovery record is outside approved scope")
        return HeldReservation(generation, record)

    def acquire(self, reservation: CleanupReservation) -> HeldReservation:
        """Atomically create and read back the sole live lock before any registry write."""

        payload = reservation.model_dump_json(exclude_defaults=True)
        if reservation.repository != self.scope.repository or len(payload) > _MAX_LOCK_BYTES:
            raise CleanupError("cleanup recovery record cannot be stored in scope")
        status, _ = self._storage(
            "POST",
            f"/upload{self._bucket_path}/o",
            {"uploadType": "media", "name": self._object_name, "ifGenerationMatch": "0"},
            body=payload,
        )
        if status == 412:
            raise CleanupError("another staging cleanup reservation is active")
        if status not in {200, 201}:
            raise CleanupError("staging cleanup reservation could not be created")
        held = self.current()
        if held is None or held.record != reservation:
            raise CleanupError("staging cleanup reservation could not be verified")
        return held

    def assert_held(self, held: HeldReservation) -> None:
        """Refuse a registry write unless this exact reservation is still live."""

        if self.current() != held:
            raise CleanupError("staging cleanup reservation could not be verified")

    def release(self, held: HeldReservation) -> None:
        """Release only this generation after the caller verifies steady state."""

        self.assert_held(held)
        status, _ = self._storage(
            "DELETE", self._object_path, {"ifGenerationMatch": held.generation}
        )
        if status != 204:
            raise CleanupError("staging cleanup reservation could not be released")

    def _run(self, arguments: Sequence[str], operation: str) -> None:
        """Run a synchronous mutation with exact project and identity and bounded failures."""

        try:
            result = self.runner.run(
                [
                    "gcloud",
                    *arguments,
                    f"--project={self.scope.project}",
                    f"--account={self.operator_account}",
                    f"--impersonate-service-account={self.policy.cleanup_service_account}",
                    "--quiet",
                ],
                timeout_seconds=120,
            )
        except ImagePublicationError as error:
            raise CleanupError(f"{operation} completion could not be verified") from error
        except Exception as error:
            raise self.diagnostics.unexpected(operation, error) from error
        if result.returncode:
            raise CleanupError(f"{operation} failed")

    def set_immutable(self, held: HeldReservation, enabled: bool) -> None:
        """Update only tag immutability while the exact cleanup reservation is held."""

        if held.record.operation != "cleanup" or (
            not enabled and not any(image.tags for image in held.record.removals)
        ):
            raise CleanupError("cleanup reservation does not authorize a tag policy change")
        self.assert_held(held)
        self._run(
            [
                "artifacts",
                "repositories",
                "update",
                REPOSITORY,
                f"--location={self.scope.region}",
                "--immutable-tags" if enabled else "--no-immutable-tags",
            ],
            "update-tag-immutability",
        )

    def delete(self, held: HeldReservation, image: ImageVersion) -> None:
        """Delete one digest and its reviewed tag set under the exact reservation."""

        if held.record.operation != "cleanup" or image not in held.record.removals:
            raise CleanupError("image is outside the reserved removal plan")
        self.assert_held(held)
        arguments = [
            "artifacts",
            "docker",
            "images",
            "delete",
            f"{self.scope.root}/{image.package}@{image.digest}",
        ]
        if image.tags:
            arguments.append("--delete-tags")
        self._run(arguments, "delete-image-digest")
