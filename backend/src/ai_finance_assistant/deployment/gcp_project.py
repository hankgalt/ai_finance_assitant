"""Finance-owned GCP application-project bootstrap and readback.

This module owns only the project identity boundary needed before Terraform can
create Finance Application State. It never changes the active gcloud project,
creates application resources, or connects the project to App Platform.
"""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

PROJECT_ID_PATTERN = re.compile(r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
PROJECT_NUMBER_PATTERN = re.compile(r"^[1-9][0-9]{5,18}$")
PROJECT_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._'!-]{2,28}[A-Za-z0-9]$")
BILLING_ACCOUNT_PATTERN = re.compile(r"^[0-9A-F]{6}-[0-9A-F]{6}-[0-9A-F]{6}$")
PARENT_ID_PATTERN = re.compile(r"^[1-9][0-9]{5,18}$")

PROJECT_ENVIRONMENT_KEYS = frozenset(
    {
        "FA_GCP_PROJECT_ID",
        "FA_GCP_PROJECT_NUMBER",
        "FA_GCP_PROJECT_NAME",
        "FA_GCP_BILLING_ACCOUNT_ID",
        "FA_GCP_FOLDER_ID",
        "FA_GCP_ORGANIZATION_ID",
    }
)

BOOTSTRAP_SERVICES = frozenset(
    {
        "cloudresourcemanager.googleapis.com",
        "serviceusage.googleapis.com",
        "storage.googleapis.com",
    }
)


class ProjectConfigurationError(ValueError):
    """Raised before provider access when operator project inputs are incomplete."""


class ProjectOperationError(RuntimeError):
    """Raised when project readback or a bounded provider mutation fails."""


class ProjectExistenceUnconfirmedError(ProjectOperationError):
    """Raised when Google intentionally conflates inaccessible and absent projects."""


def load_project_environment(
    environment: Mapping[str, str],
    environment_file: Path,
) -> dict[str, str]:
    """Load allow-listed local values, with explicit process values taking precedence."""

    file_values: dict[str, str] = {}
    try:
        contents = environment_file.read_text(encoding="utf-8")
    except FileNotFoundError:
        contents = ""
    except OSError as error:
        raise ProjectConfigurationError(
            f"could not read project environment file {environment_file}"
        ) from error

    for line_number, source_line in enumerate(contents.splitlines(), start=1):
        line = source_line.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, raw_value = line.partition("=")
        key = key.strip()
        if not separator or not key:
            raise ProjectConfigurationError(
                f"{environment_file}:{line_number} must use KEY=VALUE syntax"
            )
        if key not in PROJECT_ENVIRONMENT_KEYS:
            raise ProjectConfigurationError(
                f"{environment_file}:{line_number} contains unsupported key {key}"
            )
        if key in file_values:
            raise ProjectConfigurationError(f"{environment_file}:{line_number} repeats {key}")
        value = raw_value.strip()
        begins_with_quote = value.startswith(("'", '"'))
        ends_with_quote = value.endswith(("'", '"'))
        if begins_with_quote or ends_with_quote:
            if len(value) < 2 or value[0] != value[-1] or value[0] not in {"'", '"'}:
                raise ProjectConfigurationError(
                    f"{environment_file}:{line_number} has unmatched quotes"
                )
            value = value[1:-1]
        file_values[key] = value

    for key in PROJECT_ENVIRONMENT_KEYS:
        if key in environment:
            file_values[key] = environment[key]
    return file_values


@dataclass(frozen=True, slots=True)
class ProjectParent:
    """Exact organization or folder selected by the Finance operator."""

    kind: str
    identifier: str

    @property
    def reference(self) -> str:
        """Return the canonical Resource Manager parent reference."""

        return f"{self.kind}/{self.identifier}"

    @property
    def create_flag(self) -> str:
        """Return the explicit gcloud project-create parent flag."""

        singular = "folder" if self.kind == "folders" else "organization"
        return f"--{singular}={self.identifier}"


@dataclass(frozen=True, slots=True)
class ProjectConfiguration:
    """Validated, non-secret operator input for one Finance application project."""

    project_id: str
    project_number: str | None
    project_name: str | None
    billing_account_id: str
    parent: ProjectParent

    @classmethod
    def from_environment(
        cls,
        environment: Mapping[str, str],
        *,
        require_number: bool,
        require_name: bool,
    ) -> ProjectConfiguration:
        """Build an exact configuration without accepting implicit gcloud defaults."""

        project_id = environment.get("FA_GCP_PROJECT_ID", "").strip()
        project_number = environment.get("FA_GCP_PROJECT_NUMBER", "").strip() or None
        project_name = environment.get("FA_GCP_PROJECT_NAME", "").strip() or None
        billing_account_id = environment.get("FA_GCP_BILLING_ACCOUNT_ID", "").strip()
        folder_id = environment.get("FA_GCP_FOLDER_ID", "").strip()
        organization_id = environment.get("FA_GCP_ORGANIZATION_ID", "").strip()

        if PROJECT_ID_PATTERN.fullmatch(project_id) is None:
            raise ProjectConfigurationError("FA_GCP_PROJECT_ID is required and must be exact")
        if require_number and project_number is None:
            raise ProjectConfigurationError("FA_GCP_PROJECT_NUMBER is required")
        if project_number is not None and PROJECT_NUMBER_PATTERN.fullmatch(project_number) is None:
            raise ProjectConfigurationError(
                "FA_GCP_PROJECT_NUMBER must contain only decimal digits"
            )
        if require_name and project_name is None:
            raise ProjectConfigurationError("FA_GCP_PROJECT_NAME is required for project bootstrap")
        if project_name is not None and PROJECT_NAME_PATTERN.fullmatch(project_name) is None:
            raise ProjectConfigurationError("FA_GCP_PROJECT_NAME is not a valid GCP project name")
        if BILLING_ACCOUNT_PATTERN.fullmatch(billing_account_id) is None:
            raise ProjectConfigurationError(
                "FA_GCP_BILLING_ACCOUNT_ID must be a bare XXXXXX-XXXXXX-XXXXXX ID"
            )
        if bool(folder_id) == bool(organization_id):
            raise ProjectConfigurationError(
                "set exactly one of FA_GCP_FOLDER_ID or FA_GCP_ORGANIZATION_ID"
            )
        parent_id = folder_id or organization_id
        if PARENT_ID_PATTERN.fullmatch(parent_id) is None:
            raise ProjectConfigurationError("the selected GCP parent ID must contain only digits")
        parent = ProjectParent("folders" if folder_id else "organizations", parent_id)
        return cls(project_id, project_number, project_name, billing_account_id, parent)


@dataclass(frozen=True, slots=True)
class CommandResult:
    """Bounded command result returned by a project provider adapter."""

    returncode: int
    stdout: str
    stderr: str


class CommandRunner(Protocol):
    """Minimal subprocess seam used by the project lifecycle."""

    def run(self, arguments: Sequence[str]) -> CommandResult:
        """Execute one allow-listed provider command and return captured output."""

        ...


class GcloudCommandRunner:
    """Run bounded gcloud commands without reading or changing its project default."""

    def __init__(self, executable: str = "gcloud") -> None:
        """Select the gcloud executable without invoking it or reading configuration."""

        self._executable = executable

    def run(self, arguments: Sequence[str]) -> CommandResult:
        """Execute one non-interactive command and capture its complete result."""

        try:
            completed = subprocess.run(
                [self._executable, *arguments, "--quiet"],
                check=False,
                capture_output=True,
                text=True,
                timeout=120,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise ProjectOperationError("gcloud is unavailable or did not complete") from error
        return CommandResult(completed.returncode, completed.stdout, completed.stderr)


@dataclass(frozen=True, slots=True)
class ProjectReadback:
    """Provider facts required before Finance Terraform may use the project."""

    project_id: str
    project_number: str
    lifecycle_state: str
    parent: str
    billing_account: str | None
    billing_enabled: bool
    enabled_services: frozenset[str]


@dataclass(frozen=True, slots=True)
class ProjectLifecycleResult:
    """Secret-free result returned by bootstrap or a read-only check."""

    outcome: str
    readback: ProjectReadback


@dataclass(frozen=True, slots=True)
class ProjectBootstrapPreview:
    """Exact provider-resolved scope shown before a project mutation."""

    action: str
    authenticated_account: str
    project_id: str
    project_name: str
    parent_reference: str
    parent_display_name: str
    parent_state: str
    billing_account_reference: str
    billing_account_display_name: str
    billing_account_open: bool
    project_existence_unconfirmed: bool = False


@dataclass(frozen=True, slots=True)
class ProjectBootstrapReadiness:
    """Read-only result shared by bootstrap preflight and the mutating operation."""

    outcome: str
    preview: ProjectBootstrapPreview
    readback: ProjectReadback | None
    complete: bool


def _json_object(result: CommandResult, operation: str) -> dict[str, object]:
    """Decode one successful provider result as a JSON object with bounded errors."""

    if result.returncode != 0:
        raise ProjectOperationError(f"{operation} failed")
    try:
        document = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise ProjectOperationError(f"{operation} returned invalid JSON") from error
    if not isinstance(document, dict):
        raise ProjectOperationError(f"{operation} returned an unexpected document")
    return document


def _json_array(result: CommandResult, operation: str) -> list[object]:
    """Decode one successful provider result as a JSON array with bounded errors."""

    if result.returncode != 0:
        raise ProjectOperationError(f"{operation} failed")
    try:
        document = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise ProjectOperationError(f"{operation} returned invalid JSON") from error
    if not isinstance(document, list):
        raise ProjectOperationError(f"{operation} returned an unexpected document")
    return document


def _provider_failure_message(operation: str, result: CommandResult) -> str:
    """Translate recognized provider failures without reflecting provider output.

    The operation label and captured command result are local adapter inputs. Only fixed corrective
    messages for explicitly recognized conditions may be returned; all other failures collapse to
    a generic operation label so billing identifiers, account data, paths, and provider internals
    cannot enter operator output or logs.
    """

    normalized = result.stderr.upper()
    if operation == "billing link" and (
        "GOOGLE.RPC.QUOTAFAILURE" in normalized and "CLOUD BILLING QUOTA EXCEEDED" in normalized
    ):
        return (
            "billing link failed: Cloud Billing project-link quota is exhausted for "
            "FA_GCP_BILLING_ACCOUNT_ID; request an increase at "
            "https://support.google.com/code/contact/billing_quota_increase or select another "
            "eligible billing account, then rerun project bootstrap to repair the existing project"
        )
    if operation == "project creation" and (
        "ALREADY IN USE BY ANOTHER PROJECT" in normalized
        or "REQUESTED ENTITY ALREADY EXISTS" in normalized
        or "ALREADY_EXISTS" in normalized
    ):
        return (
            "project creation failed: FA_GCP_PROJECT_ID is already in use; "
            "choose a globally unique project ID"
        )
    if operation == "project creation" and (
        "PERMISSION_DENIED" in normalized or "DOES NOT HAVE PERMISSION" in normalized
    ):
        return (
            "project creation failed: the effective gcloud identity is not authorized to create "
            "a project under the selected parent"
        )

    return f"{operation} failed"


def _parent_reference(value: object) -> str | None:
    """Normalize supported Resource Manager parent representations or return ``None``."""

    if isinstance(value, str) and re.fullmatch(r"(?:folders|organizations)/[1-9][0-9]*", value):
        return value
    if isinstance(value, dict):
        parent_type = value.get("type")
        parent_id = value.get("id")
        if parent_type in {"folder", "organization"} and isinstance(parent_id, str):
            return f"{parent_type}s/{parent_id}"
    return None


def _service_name(value: object) -> str | None:
    """Extract one enabled Google API service name from supported gcloud JSON shapes."""

    if not isinstance(value, dict):
        return None
    candidates: list[object] = [value.get("name")]
    config = value.get("config")
    if isinstance(config, dict):
        candidates.append(config.get("name"))
    for candidate in candidates:
        if not isinstance(candidate, str):
            continue
        if "/services/" in candidate:
            return candidate.rsplit("/services/", maxsplit=1)[-1]
        if candidate.endswith(".googleapis.com"):
            return candidate
    return None


class GcpProjectLifecycle:
    """Create or verify the Finance project while keeping Terraform ownership separate."""

    def __init__(self, runner: CommandRunner) -> None:
        """Inject the bounded provider adapter without performing provider access."""

        self._runner = runner

    def _run(self, arguments: Sequence[str], operation: str) -> CommandResult:
        """Execute one provider mutation and convert any failure to safe operator detail."""

        result = self._runner.run(arguments)
        if result.returncode != 0:
            raise ProjectOperationError(_provider_failure_message(operation, result))
        return result

    def _read_project_document(self, project_id: str) -> dict[str, object] | None:
        """Read an exact project or distinguish confirmed absence from ambiguous access denial."""

        result = self._runner.run(["projects", "describe", project_id, "--format=json"])
        if result.returncode == 0:
            return _json_object(result, "project readback")
        normalized = result.stderr.upper()
        if "NOT_FOUND" in normalized or "NOT FOUND" in normalized or "DOES NOT EXIST" in normalized:
            return None
        if (
            "DOES NOT HAVE PERMISSION TO ACCESS PROJECTS INSTANCE" in normalized
            and "OR IT MAY NOT EXIST" in normalized
            and "CALLER DOES NOT HAVE PERMISSION" in normalized
        ):
            raise ProjectExistenceUnconfirmedError(
                "project existence is unconfirmed by provider readback"
            )
        raise ProjectOperationError("project readback failed; absence was not established")

    def _read_authenticated_account(self) -> str:
        """Return the sole active gcloud account selected for the approved inspection."""

        accounts = _json_array(
            self._runner.run(["auth", "list", "--filter=status:ACTIVE", "--format=json"]),
            "active gcloud account readback",
        )
        active_accounts: list[str] = []
        for account_document in accounts:
            if not isinstance(account_document, dict):
                continue
            account = account_document.get("account")
            if (
                account_document.get("status") == "ACTIVE"
                and isinstance(account, str)
                and account.strip()
            ):
                active_accounts.append(account.strip())
        if len(active_accounts) != 1:
            raise ProjectOperationError("exactly one active gcloud account is required")
        return active_accounts[0]

    def _read_parent(self, parent: ProjectParent) -> tuple[str, str]:
        """Validate and return the selected parent's display name and active state."""

        if parent.kind == "folders":
            arguments = [
                "resource-manager",
                "folders",
                "describe",
                parent.identifier,
                "--format=json",
            ]
        else:
            arguments = ["organizations", "describe", parent.identifier, "--format=json"]
        document = _json_object(self._runner.run(arguments), "project parent readback")
        reference = document.get("name")
        display_name = document.get("displayName")
        state = document.get("state", document.get("lifecycleState"))
        if (
            reference != parent.reference
            or not isinstance(display_name, str)
            or not display_name.strip()
            or not isinstance(state, str)
        ):
            raise ProjectOperationError("project parent readback is incomplete")
        if state != "ACTIVE":
            raise ProjectOperationError("selected project parent is not active")
        return display_name.strip(), state

    def _read_billing_account(self, billing_account_id: str) -> tuple[str, bool]:
        """Validate the exact selected billing account and return non-secret display posture."""

        reference = f"billingAccounts/{billing_account_id}"
        document = _json_object(
            self._runner.run(
                ["billing", "accounts", "describe", billing_account_id, "--format=json"]
            ),
            "billing account readback",
        )
        actual_reference = document.get("name")
        display_name = document.get("displayName")
        is_open = document.get("open")
        if (
            actual_reference != reference
            or not isinstance(display_name, str)
            or not display_name.strip()
            or not isinstance(is_open, bool)
        ):
            raise ProjectOperationError("billing account readback is incomplete")
        if not is_open:
            raise ProjectOperationError("selected billing account is not open")
        return display_name.strip(), is_open

    def read(self, project_id: str) -> ProjectReadback | None:
        """Read the project, billing link, and minimum bootstrap APIs exactly."""

        project = self._read_project_document(project_id)
        if project is None:
            return None
        actual_project_id = project.get("projectId")
        project_number = project.get("projectNumber")
        lifecycle_state = project.get("lifecycleState")
        parent = _parent_reference(project.get("parent"))
        if (
            actual_project_id != project_id
            or not isinstance(project_number, str)
            or PROJECT_NUMBER_PATTERN.fullmatch(project_number) is None
            or not isinstance(lifecycle_state, str)
            or parent is None
        ):
            raise ProjectOperationError("project identity readback is incomplete")

        billing = _json_object(
            self._runner.run(["billing", "projects", "describe", project_id, "--format=json"]),
            "billing readback",
        )
        billing_account = billing.get("billingAccountName")
        billing_enabled = billing.get("billingEnabled")
        if billing_account is not None and not isinstance(billing_account, str):
            raise ProjectOperationError("billing readback is incomplete")
        if not isinstance(billing_enabled, bool):
            raise ProjectOperationError("billing readback is incomplete")

        services_result = self._runner.run(
            ["services", "list", "--enabled", f"--project={project_id}", "--format=json"]
        )
        if services_result.returncode != 0:
            raise ProjectOperationError("enabled-service readback failed")
        try:
            services_document = json.loads(services_result.stdout)
        except json.JSONDecodeError as error:
            raise ProjectOperationError("enabled-service readback returned invalid JSON") from error
        if not isinstance(services_document, list):
            raise ProjectOperationError("enabled-service readback returned an unexpected document")
        services = frozenset(
            service for item in services_document if (service := _service_name(item)) is not None
        )
        return ProjectReadback(
            project_id,
            project_number,
            lifecycle_state,
            parent,
            billing_account,
            billing_enabled,
            services,
        )

    @staticmethod
    def _validate_identity(
        configuration: ProjectConfiguration,
        readback: ProjectReadback,
        *,
        require_services: bool,
    ) -> None:
        """Require exact project, parent, billing, number, and optional service identity."""

        if readback.project_id != configuration.project_id:
            raise ProjectOperationError("project ID readback mismatch")
        if (
            configuration.project_number is not None
            and readback.project_number != configuration.project_number
        ):
            raise ProjectOperationError("project number readback mismatch")
        if readback.lifecycle_state != "ACTIVE":
            raise ProjectOperationError("project is not active")
        if readback.parent != configuration.parent.reference:
            raise ProjectOperationError("project parent readback mismatch")
        expected_billing = f"billingAccounts/{configuration.billing_account_id}"
        if not readback.billing_enabled or readback.billing_account != expected_billing:
            raise ProjectOperationError("project billing readback mismatch")
        if require_services and not BOOTSTRAP_SERVICES.issubset(readback.enabled_services):
            raise ProjectOperationError("project bootstrap services are incomplete")

    def check(self, configuration: ProjectConfiguration) -> ProjectLifecycleResult:
        """Require exact readback before a later infrastructure operation."""

        readback = self.read(configuration.project_id)
        if readback is None:
            raise ProjectOperationError("Finance GCP project does not exist")
        self._validate_identity(configuration, readback, require_services=True)
        return ProjectLifecycleResult("verified", readback)

    def bootstrap_check(self, configuration: ProjectConfiguration) -> ProjectBootstrapReadiness:
        """Validate every read-only bootstrap prerequisite without requesting mutation."""

        project_existence_unconfirmed = False
        try:
            before = self.read(configuration.project_id)
        except ProjectExistenceUnconfirmedError:
            before = None
            project_existence_unconfirmed = True
        expected_billing = f"billingAccounts/{configuration.billing_account_id}"
        complete = False
        if before is not None:
            if before.lifecycle_state != "ACTIVE":
                raise ProjectOperationError("existing project is not active")
            if before.parent != configuration.parent.reference:
                raise ProjectOperationError("existing project belongs to a different parent")
            if (
                configuration.project_number is not None
                and before.project_number != configuration.project_number
            ):
                raise ProjectOperationError("existing project number does not match operator input")
            complete = (
                before.billing_enabled
                and before.billing_account == expected_billing
                and BOOTSTRAP_SERVICES.issubset(before.enabled_services)
            )

        if configuration.project_name is None:
            raise ProjectOperationError("project name is required for project bootstrap")
        action = "No change" if complete else "Create" if before is None else "Repair"
        authenticated_account = self._read_authenticated_account()
        parent_display_name, parent_state = self._read_parent(configuration.parent)
        billing_display_name, billing_open = self._read_billing_account(
            configuration.billing_account_id
        )
        preview = ProjectBootstrapPreview(
            action=action,
            authenticated_account=authenticated_account,
            project_id=configuration.project_id,
            project_name=configuration.project_name,
            parent_reference=configuration.parent.reference,
            parent_display_name=parent_display_name,
            parent_state=parent_state,
            billing_account_reference=expected_billing,
            billing_account_display_name=billing_display_name,
            billing_account_open=billing_open,
            project_existence_unconfirmed=project_existence_unconfirmed,
        )
        return ProjectBootstrapReadiness("ready", preview, before, complete)

    def bootstrap(
        self,
        configuration: ProjectConfiguration,
        *,
        confirm: Callable[[ProjectBootstrapPreview], bool],
    ) -> ProjectLifecycleResult:
        """Create or repair only the project boundary, then verify provider readback."""

        readiness = self.bootstrap_check(configuration)
        before = readiness.readback
        expected_billing = f"billingAccounts/{configuration.billing_account_id}"
        if readiness.complete:
            assert before is not None
            return ProjectLifecycleResult("unchanged", before)
        if not confirm(readiness.preview):
            raise ProjectOperationError("project bootstrap was not approved")

        if before is None:
            assert configuration.project_name is not None
            self._run(
                [
                    "projects",
                    "create",
                    configuration.project_id,
                    configuration.parent.create_flag,
                    f"--name={configuration.project_name}",
                ],
                "project creation",
            )
        if before is None or not (
            before.billing_enabled and before.billing_account == expected_billing
        ):
            self._run(
                [
                    "billing",
                    "projects",
                    "link",
                    configuration.project_id,
                    f"--billing-account={configuration.billing_account_id}",
                ],
                "billing link",
            )

        missing_services = BOOTSTRAP_SERVICES - (
            before.enabled_services if before is not None else frozenset()
        )
        if missing_services:
            self._run(
                [
                    "services",
                    "enable",
                    *sorted(missing_services),
                    f"--project={configuration.project_id}",
                ],
                "bootstrap service enablement",
            )

        after = self.read(configuration.project_id)
        if after is None:
            raise ProjectOperationError("project disappeared after bootstrap")
        self._validate_identity(configuration, after, require_services=True)
        return ProjectLifecycleResult("bootstrapped", after)
