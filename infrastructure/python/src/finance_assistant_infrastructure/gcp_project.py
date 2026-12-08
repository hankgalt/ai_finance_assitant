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
from typing import Literal, Protocol, TypeAlias

from finance_assistant_infrastructure.operator_diagnostics import OperatorDiagnostics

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
        "FA_GCP_MONTHLY_BUDGET_USD",
        "FA_GCP_FOLDER_ID",
        "FA_GCP_ORGANIZATION_ID",
    }
)
PROJECT_ENVIRONMENT_FILE_KEYS = PROJECT_ENVIRONMENT_KEYS | {"FA_DEBUG"}

PLATFORM_CONNECT_SERVICES = frozenset(
    {
        "cloudresourcemanager.googleapis.com",
        "compute.googleapis.com",
        "iam.googleapis.com",
        "run.googleapis.com",
        "serviceusage.googleapis.com",
    }
)

BOOTSTRAP_SERVICES = frozenset(
    {
        *PLATFORM_CONNECT_SERVICES,
        "storage.googleapis.com",
    }
)

CLOUD_RUN_SERVICE = "run.googleapis.com"
CLOUD_RUN_SERVICE_AGENT_ROLE = "roles/run.serviceAgent"

ProjectParentKind: TypeAlias = Literal["folders", "organizations"]
ProjectBootstrapAction: TypeAlias = Literal["Create", "Repair", "No change"]
ProjectLifecycleOutcome: TypeAlias = Literal["verified", "unchanged", "bootstrapped", "prepared"]
ProjectReadinessOutcome: TypeAlias = Literal["ready"]


class ProjectConfigurationError(ValueError):
    """Raised before provider access when operator project inputs are incomplete."""


class ProjectOperationError(RuntimeError):
    """Raised when project readback or a bounded provider mutation fails."""


class ProjectExistenceUnconfirmedError(ProjectOperationError):
    """Raised when Google intentionally conflates inaccessible and absent projects."""


def secret_manager_resource_names(
    *,
    project_id: str,
    project_number: str,
    secret_id: str,
    version: str | None = None,
) -> frozenset[str]:
    """Return the two exact GCP names for one intent-bound Secret Manager resource.

    Google provider surfaces may identify the same project by its stable textual ID or canonical
    numeric project number. The already validated project pair, secret ID, and optional positive
    version selector are the complete inputs. The function returns only those two equivalent full
    names, performs no environment, filesystem, provider, payload, logging, or mutation operation,
    and grants no authority to any other project selector. Callers retain their existing field-shape
    validation and bounded domain error for an observed name outside the returned set.
    """

    suffix = f"secrets/{secret_id}"
    if version is not None:
        suffix = f"{suffix}/versions/{version}"
    return frozenset(
        f"projects/{project_selector}/{suffix}" for project_selector in (project_id, project_number)
    )


def load_project_environment(
    environment: Mapping[str, str],
    environment_file: Path,
    *,
    diagnostics: OperatorDiagnostics | None = None,
) -> dict[str, str]:
    """Load one optional allow-listed local environment and apply process overrides.

    ``environment_file`` is read as UTF-8 data without shell evaluation; a missing file is treated
    as empty. The file may also contain the global non-secret ``FA_DEBUG`` Make preference, but only
    ``PROJECT_ENVIRONMENT_KEYS`` are returned. A project key present in ``environment`` replaces
    the file value even when explicitly empty. Malformed, duplicate, unsupported, improperly
    quoted input raises ``ProjectConfigurationError`` with the line number when applicable but
    never the local path. A caller adopting the package diagnostic standard supplies
    ``diagnostics`` so an unexpected filesystem failure is recorded once and raised as the
    canonical unexpected error; invalid UTF-8 remains an expected configuration refusal and
    unmigrated callers retain the bounded configuration error.
    The function performs no provider access or mutation.
    """

    file_values: dict[str, str] = {}
    try:
        contents = environment_file.read_text(encoding="utf-8")
    except FileNotFoundError:
        contents = ""
    except UnicodeError as error:
        raise ProjectConfigurationError("project environment file must be valid UTF-8") from error
    except OSError as error:
        if diagnostics is None:
            raise ProjectConfigurationError("project environment file could not be read") from error
        raise diagnostics.unexpected("read-file", error) from error
    except Exception as error:
        if diagnostics is None:
            raise
        raise diagnostics.unexpected("read-file", error) from error

    for line_number, source_line in enumerate(contents.splitlines(), start=1):
        line = source_line.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, raw_value = line.partition("=")
        key = key.strip()
        if not separator or not key:
            raise ProjectConfigurationError(
                f"project environment file line {line_number} must use KEY=VALUE syntax"
            )
        if key not in PROJECT_ENVIRONMENT_FILE_KEYS:
            raise ProjectConfigurationError(
                f"project environment file line {line_number} contains unsupported key {key}"
            )
        if key in file_values:
            raise ProjectConfigurationError(
                f"project environment file line {line_number} repeats {key}"
            )
        value = raw_value.strip()
        begins_with_quote = value.startswith(("'", '"'))
        ends_with_quote = value.endswith(("'", '"'))
        if begins_with_quote or ends_with_quote:
            if len(value) < 2 or value[0] != value[-1] or value[0] not in {"'", '"'}:
                raise ProjectConfigurationError(
                    f"project environment file line {line_number} has unmatched quotes"
                )
            value = value[1:-1]
        file_values[key] = value

    for key in PROJECT_ENVIRONMENT_KEYS:
        if key in environment:
            file_values[key] = environment[key]
    return {key: value for key, value in file_values.items() if key in PROJECT_ENVIRONMENT_KEYS}


@dataclass(frozen=True, slots=True)
class ProjectParent:
    """Exact validated organization or folder selected by the Finance operator."""

    kind: ProjectParentKind
    identifier: str

    @property
    def reference(self) -> str:
        """Return the canonical Resource Manager reference without external access or failure."""

        return f"{self.kind}/{self.identifier}"

    @property
    def create_flag(self) -> str:
        """Return the exact gcloud create flag for this already validated parent.

        The property performs no provider access and cannot select a parent implicitly; callers may
        pass the returned value only to the bounded project-create operation.
        """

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
        """Validate operator values and return one exact Finance project configuration.

        ``environment`` supplies only named ``FA_GCP_*`` selections. ``require_number`` and
        ``require_name`` tighten the fields required by readback and bootstrap operations. The
        method returns an immutable configuration with exactly one validated organization/folder
        parent. Invalid or ambiguous values raise ``ProjectConfigurationError`` before provider
        access; no active gcloud project, account, parent, or billing default is inspected.
        """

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
        """Execute one caller-allow-listed gcloud argument vector and return captured output.

        Implementations must avoid shell expansion and active-project mutation. A nonzero provider
        status is returned inside ``CommandResult``. Callers remain responsible for classifying
        adapter exceptions and redacting captured output.
        """

        ...


class GcloudCommandRunner:
    """Run bounded gcloud commands without reading or changing its project default."""

    def __init__(
        self,
        executable: str = "gcloud",
        *,
        diagnostics: OperatorDiagnostics | None = None,
    ) -> None:
        """Store the gcloud executable name without invoking it or reading configuration.

        Construction has no external side effect. The executable is used only by later bounded
        calls through ``run`` and does not imply authority for a cloud mutation.
        """

        self._executable = executable
        self._diagnostics = diagnostics

    def run(self, arguments: Sequence[str]) -> CommandResult:
        """Execute one non-interactive gcloud command and capture its complete result.

        The supplied argument vector is invoked without a shell, with the gcloud-wide ``--quiet``
        flag before the command group and a 120-second deadline. This placement keeps the global
        flag outside any later ``--container``-scoped Cloud Run argument boundary. Stdout, stderr,
        and the return code are returned without printing in normal mode. When development debug
        diagnostics are supplied, a nonzero result also prints its original failing provider
        channel. Missing executables, timeouts, and other subprocess exceptions are recorded once
        and raised as the canonical unexpected infrastructure error. Callers not yet migrated
        retain the prior bounded ``ProjectOperationError`` until their entry point adopts the
        standard. The adapter does not set or change the active gcloud project; mutation authority
        is constrained by callers.
        """

        return self._run(arguments, input_text=None)

    def run_with_input(self, arguments: Sequence[str], input_text: str) -> CommandResult:
        """Execute a bounded command while sending a sensitive value only through stdin.

        The input is never added to the argument vector or reflected by this adapter. Provider
        stdout and stderr retain the same failure-only debug policy as ``run``.
        """

        return self._run(arguments, input_text=input_text)

    def _run(self, arguments: Sequence[str], *, input_text: str | None) -> CommandResult:
        """Own the single subprocess boundary shared by ordinary and stdin-bearing commands."""

        try:
            completed = subprocess.run(
                [self._executable, "--quiet", *arguments],
                check=False,
                capture_output=True,
                input=input_text,
                text=True,
                timeout=120,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            if self._diagnostics is None:
                raise ProjectOperationError("gcloud is unavailable or did not complete") from error
            raise self._diagnostics.unexpected("execute-command", error) from error
        except Exception as error:
            if self._diagnostics is None:
                raise
            raise self._diagnostics.unexpected("execute-command", error) from error
        result = CommandResult(completed.returncode, completed.stdout, completed.stderr)
        if self._diagnostics is not None and result.returncode != 0:
            self._diagnostics.provider_failure(
                "execute-command",
                returncode=result.returncode,
                stdout=result.stdout,
                stderr=result.stderr,
            )
        return result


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
    cloud_run_service_agent_email: str | None
    cloud_run_service_agent_role_granted: bool


@dataclass(frozen=True, slots=True)
class ProjectLifecycleResult:
    """Secret-free result returned by bootstrap or a read-only check."""

    outcome: ProjectLifecycleOutcome
    readback: ProjectReadback


@dataclass(frozen=True, slots=True)
class ProjectBootstrapPreview:
    """Exact provider-resolved scope shown before a project mutation."""

    action: ProjectBootstrapAction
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
    missing_platform_connect_assets: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class PlatformConnectPreview:
    """Exact Finance-owned prerequisites proposed for one approved repair."""

    authenticated_account: str
    project_id: str
    project_number: str
    missing_assets: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ProjectBootstrapReadiness:
    """Read-only result shared by bootstrap preflight and the mutating operation."""

    outcome: ProjectReadinessOutcome
    preview: ProjectBootstrapPreview
    readback: ProjectReadback | None
    complete: bool


def _json_object(result: CommandResult, operation: str) -> dict[str, object]:
    """Decode one successful provider result as a mutable JSON object.

    ``result`` is captured provider output and ``operation`` is a non-sensitive label used only in
    fixed error text. A nonzero status, invalid JSON, or non-object document raises
    ``ProjectOperationError`` without reflecting provider output. The function performs no external
    access, logging, mutation, or partial return.
    """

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
    """Decode one successful provider result as a mutable JSON array.

    ``result`` is captured provider output and ``operation`` is a non-sensitive label used only in
    fixed error text. A nonzero status, invalid JSON, or non-array document raises
    ``ProjectOperationError`` without reflecting provider output. The function performs no external
    access, logging, mutation, or partial return.
    """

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
    if operation == "platform-connect service enablement" and "PERMISSION_DENIED" in normalized:
        return (
            "platform-connect service enablement failed: the active gcloud identity cannot "
            "enable required APIs in FA_GCP_PROJECT_ID"
        )
    if (
        operation == "Cloud Run service identity materialization"
        and "PERMISSION_DENIED" in normalized
    ):
        return (
            "Cloud Run service identity materialization failed: the active gcloud identity "
            "cannot create the run.googleapis.com service identity in FA_GCP_PROJECT_ID"
        )
    if operation == "Cloud Run service-agent role grant" and "PERMISSION_DENIED" in normalized:
        return (
            "Cloud Run service-agent role grant failed: the active gcloud identity cannot update "
            "the IAM policy for FA_GCP_PROJECT_ID"
        )

    return f"{operation} failed"


def _parent_reference(value: object) -> str | None:
    """Normalize one supported Resource Manager parent representation.

    The input may be a canonical string or the legacy provider object shape. A validated
    ``folders/ID`` or ``organizations/ID`` reference is returned; unsupported or malformed values
    return ``None``. The pure helper never raises, performs external access, or chooses a parent.
    """

    if isinstance(value, str) and re.fullmatch(r"(?:folders|organizations)/[1-9][0-9]*", value):
        return value
    if isinstance(value, dict):
        parent_type = value.get("type")
        parent_id = value.get("id")
        if parent_type in {"folder", "organization"} and isinstance(parent_id, str):
            return f"{parent_type}s/{parent_id}"
    return None


def _service_name(value: object) -> str | None:
    """Extract one enabled service name from supported gcloud JSON shapes.

    A direct or nested provider name is normalized to its ``*.googleapis.com`` suffix. Unsupported
    input returns ``None``. The pure helper never raises, mutates input, performs provider access,
    or treats an unrecognized value as an enabled service.
    """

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


def cloud_run_service_agent_email(project_number: str) -> str:
    """Return the exact Google-managed Cloud Run service-agent email.

    ``project_number`` must already be provider-read and validated. The pure helper derives only
    the documented project-scoped identity and performs no provider access, IAM mutation, or
    identity creation.
    """

    if PROJECT_NUMBER_PATTERN.fullmatch(project_number) is None:
        raise ProjectOperationError("Cloud Run service-agent project number is invalid")
    return f"service-{project_number}@serverless-robot-prod.iam.gserviceaccount.com"


class GcpProjectLifecycle:
    """Create or verify the Finance project while keeping Terraform ownership separate.

    The module reads exact provider state and may create/repair only the project, billing link, and
    minimum bootstrap APIs after caller confirmation. It never creates Terraform state,
    Application State, workload, networking, route, registration, or Platform-owned resources.
    """

    def __init__(self, runner: CommandRunner) -> None:
        """Inject the bounded provider adapter without performing provider access.

        The runner supplies every later gcloud interaction and enables deterministic fake-based
        tests. Construction changes no lifecycle state and grants no mutation authority.
        """

        self._runner = runner

    def _run(self, arguments: Sequence[str], operation: str) -> CommandResult:
        """Execute one authorized provider mutation and return its successful result.

        ``arguments`` must already be the allow-listed vector selected by ``bootstrap``;
        ``operation`` selects fixed corrective guidance. The injected runner is the only external
        interaction. A nonzero provider status raises ``ProjectOperationError`` with redacted,
        bounded text; raw provider output is never returned through the exception.
        """

        result = self._runner.run(arguments)
        if result.returncode != 0:
            raise ProjectOperationError(_provider_failure_message(operation, result))
        return result

    def _read_project_document(self, project_id: str) -> dict[str, object] | None:
        """Read one exact project and distinguish absence from ambiguous access denial.

        The project ID is passed explicitly to gcloud; no active-project default is used. A valid
        provider object is returned, confirmed absence returns ``None``, and Google's combined
        inaccessible-or-missing response raises ``ProjectExistenceUnconfirmedError``. Every other
        provider or shape failure raises ``ProjectOperationError`` without raw output. This method
        is read-only and changes no project state.
        """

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
        """Return the sole active gcloud account after approved read-only inspection.

        The injected runner reads gcloud account configuration and returns the normalized account
        string only when exactly one entry is active. Missing, failed, malformed, empty, or
        ambiguous readback raises ``ProjectOperationError``. The method does not log in, switch
        accounts, select a project, or authorize mutation.
        """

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
        """Validate the exact selected parent and return its display name and active state.

        The immutable ``parent`` determines the organization/folder read command. Provider access
        is read-only. Reference, display-name, shape, or lifecycle drift raises
        ``ProjectOperationError``; only an exact active parent returns. The method never discovers,
        selects, creates, moves, or mutates a parent.
        """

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
        """Validate the selected billing account and return its display name and open state.

        The bare operator-selected ID is read exactly through gcloud. Provider failure, identity
        mismatch, incomplete shape, or a closed account raises ``ProjectOperationError``. The
        method is read-only and does not choose, link, print, or persist the account; callers may
        use the returned display name only in the separately approved confirmation ceremony.
        """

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

    def _read_cloud_run_service_agent(
        self,
        project_id: str,
        project_number: str,
        enabled_services: frozenset[str],
    ) -> tuple[str | None, bool]:
        """Read the exact Cloud Run service-agent grant from project IAM policy.

        Google-managed service agents are not customer-project service accounts and cannot be
        accessed directly through the IAM service-account API. After the Cloud Run and IAM APIs
        are confirmed enabled, this method therefore follows the provider-supported validation
        seam: it reads the Finance project policy and accepts only the exact project-number-derived
        principal with an unconditional ``roles/run.serviceAgent`` binding. The matching email is
        returned as established posture; absence returns no identity so an approved lifecycle can
        idempotently materialize it through Service Usage. Provider or policy-shape failures remain
        explicit. Raw IAM policy never leaves this adapter, and the method performs no mutation.
        """

        if not {"iam.googleapis.com", CLOUD_RUN_SERVICE}.issubset(enabled_services):
            return None, False
        expected_email = cloud_run_service_agent_email(project_number)
        policy = _json_object(
            self._runner.run(["projects", "get-iam-policy", project_id, "--format=json"]),
            "Finance project IAM readback",
        )
        bindings = policy.get("bindings")
        if not isinstance(bindings, list):
            raise ProjectOperationError("Finance project IAM readback is incomplete")
        member = f"serviceAccount:{expected_email}"
        role_granted = any(
            isinstance(binding, dict)
            and binding.get("role") == CLOUD_RUN_SERVICE_AGENT_ROLE
            and isinstance(binding.get("members"), list)
            and member in binding["members"]
            and "condition" not in binding
            for binding in bindings
        )
        return (expected_email if role_granted else None), role_granted

    def read(self, project_id: str) -> ProjectReadback | None:
        """Read exact project identity, billing linkage, and enabled-service posture.

        ``project_id`` is used for every project-scoped gcloud call, so no active-project default is
        consulted. Confirmed absence returns ``None``; an existing project returns immutable
        ``ProjectReadback`` only after its identity, parent, billing shape, and service response are
        structurally valid. Provider, access, parse, or shape failures raise
        ``ProjectOperationError``. The method performs read-only external calls and never mutates,
        prints, or persists provider state.
        """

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
        (
            cloud_run_service_agent,
            cloud_run_service_agent_role_granted,
        ) = self._read_cloud_run_service_agent(project_id, project_number, services)
        return ProjectReadback(
            project_id,
            project_number,
            lifecycle_state,
            parent,
            billing_account,
            billing_enabled,
            services,
            cloud_run_service_agent,
            cloud_run_service_agent_role_granted,
        )

    @staticmethod
    def _missing_platform_connect_assets(
        readback: ProjectReadback | None,
    ) -> tuple[str, ...]:
        """Return canonical Finance-owned prerequisites still absent from readback.

        The result is safe for an operator prompt and contains only fixed service/resource labels.
        It never includes provider payloads, authenticated identities, project policy members, or
        credentials. A missing project reports the complete prerequisite set because project
        bootstrap must create that posture before App Platform connection.
        """

        enabled_services = readback.enabled_services if readback is not None else frozenset()
        missing = [
            f"service:{service}" for service in sorted(PLATFORM_CONNECT_SERVICES - enabled_services)
        ]
        if readback is None or readback.cloud_run_service_agent_email is None:
            missing.append("identity:cloud-run-service-agent")
        if readback is None or not readback.cloud_run_service_agent_role_granted:
            missing.append(f"role:{CLOUD_RUN_SERVICE_AGENT_ROLE}")
        return tuple(missing)

    @staticmethod
    def _validate_identity(
        configuration: ProjectConfiguration,
        readback: ProjectReadback,
        *,
        require_services: bool,
    ) -> None:
        """Require readback to match the operator-selected project configuration exactly.

        The immutable configuration and provider readback are compared for project ID, optional
        assigned number, active lifecycle, parent, billing link, and—when ``require_services`` is
        true—the complete minimum bootstrap API set. Success returns ``None``; any drift raises
        ``ProjectOperationError``. The pure validation performs no provider access or mutation.
        """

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
            raise ProjectOperationError(
                "project prerequisite services are incomplete; run make enable-platform-connect"
            )
        if require_services and readback.cloud_run_service_agent_email != (
            cloud_run_service_agent_email(readback.project_number)
        ):
            raise ProjectOperationError(
                "Cloud Run service-agent binding is unavailable; run make enable-platform-connect"
            )
        if require_services and not readback.cloud_run_service_agent_role_granted:
            raise ProjectOperationError(
                "Cloud Run service-agent role is missing; run make enable-platform-connect"
            )

    def check(self, configuration: ProjectConfiguration) -> ProjectLifecycleResult:
        """Verify the complete selected project posture for a later infrastructure operation.

        ``configuration`` must include the provider-assigned project number. The method performs
        read-only provider access through ``read`` and returns a ``verified`` result only after
        exact identity, parent, billing, lifecycle, and bootstrap-service validation. Absence,
        ambiguity, or drift raises ``ProjectOperationError``. It never repairs or mutates cloud
        state and is the prerequisite for later separately authorized infrastructure actions.
        """

        readback = self.read(configuration.project_id)
        if readback is None:
            raise ProjectOperationError("Finance GCP project does not exist")
        self._validate_identity(configuration, readback, require_services=True)
        return ProjectLifecycleResult("verified", readback)

    def _repair_platform_connect_prerequisites(
        self,
        readback: ProjectReadback,
    ) -> None:
        """Materialize and authorize the exact project-derived Cloud Run service agent.

        The caller must have enabled every ``PLATFORM_CONNECT_SERVICES`` entry and obtained fresh
        project readback. A missing Google-managed identity is created through Service Usage and
        validated against the provider-assigned project number. The normal Cloud Run service-agent
        role is added only to that exact identity through an unconditional additive project
        binding. Provider failure or response mismatch fails closed. The method does not use the
        unsupported direct IAM lookup for a Google-managed service agent, create workloads,
        connect Shared VPC, or mutate App Platform.
        """

        if not PLATFORM_CONNECT_SERVICES.issubset(readback.enabled_services):
            raise ProjectOperationError("platform-connect services are incomplete")
        expected_email = cloud_run_service_agent_email(readback.project_number)
        if readback.cloud_run_service_agent_email is None:
            identity_result = self._run(
                [
                    "beta",
                    "services",
                    "identity",
                    "create",
                    f"--service={CLOUD_RUN_SERVICE}",
                    f"--project={readback.project_id}",
                    "--format=json",
                ],
                "Cloud Run service identity materialization",
            )
            identity = _json_object(
                identity_result,
                "Cloud Run service identity materialization",
            )
            if identity.get("email") != expected_email:
                raise ProjectOperationError(
                    "Cloud Run service identity materialization returned an unexpected identity"
                )
        if not readback.cloud_run_service_agent_role_granted:
            self._run(
                [
                    "projects",
                    "add-iam-policy-binding",
                    readback.project_id,
                    f"--member=serviceAccount:{expected_email}",
                    f"--role={CLOUD_RUN_SERVICE_AGENT_ROLE}",
                    "--condition=None",
                ],
                "Cloud Run service-agent role grant",
            )

    def enable_platform_connect(
        self,
        configuration: ProjectConfiguration,
        *,
        confirm: Callable[[PlatformConnectPreview], bool],
    ) -> ProjectLifecycleResult:
        """Repair Finance-owned prerequisites required before App Platform connection.

        Exact project, number, parent, billing, lifecycle, enabled services, Cloud Run identity,
        and normal service-agent role are read before any mutation. Complete posture returns
        ``unchanged`` without approval. Otherwise the active gcloud account and canonical missing
        asset labels are supplied to ``confirm``; denial leaves cloud state unchanged. Approval
        permits only missing API enablement, exact Cloud Run service-identity materialization, and
        an additive ``roles/run.serviceAgent`` binding inside the Finance project. Fresh readback
        must close every prerequisite before ``prepared`` is returned. No Terraform state,
        workload, Shared VPC connection, App Platform state, route, or registration is created.
        """

        before = self.read(configuration.project_id)
        if before is None:
            raise ProjectOperationError("Finance GCP project does not exist")
        self._validate_identity(configuration, before, require_services=False)
        missing_assets = self._missing_platform_connect_assets(before)
        if not missing_assets:
            return ProjectLifecycleResult("unchanged", before)
        active_account = self._read_authenticated_account()
        preview = PlatformConnectPreview(
            authenticated_account=active_account,
            project_id=before.project_id,
            project_number=before.project_number,
            missing_assets=missing_assets,
        )
        if not confirm(preview):
            raise ProjectOperationError("platform-connect prerequisite repair was not approved")

        missing_services = PLATFORM_CONNECT_SERVICES - before.enabled_services
        if missing_services:
            self._run(
                [
                    "services",
                    "enable",
                    *sorted(missing_services),
                    f"--project={before.project_id}",
                ],
                "platform-connect service enablement",
            )
        enabled = self.read(configuration.project_id)
        if enabled is None:
            raise ProjectOperationError("project disappeared during prerequisite repair")
        self._repair_platform_connect_prerequisites(enabled)
        after = self.read(configuration.project_id)
        if after is None:
            raise ProjectOperationError("project disappeared after prerequisite repair")
        self._validate_identity(configuration, after, require_services=False)
        if self._missing_platform_connect_assets(after):
            raise ProjectOperationError("platform-connect prerequisite readback is incomplete")
        return ProjectLifecycleResult("prepared", after)

    def bootstrap_check(self, configuration: ProjectConfiguration) -> ProjectBootstrapReadiness:
        """Resolve and validate every bootstrap prerequisite without mutation.

        The selected configuration supplies the exact project, parent, billing account, and
        optional assigned number. Read-only gcloud calls determine existing posture, the sole active
        account, active parent, and open billing account. The returned ``ready`` result contains a
        ``Create``, ``Repair``, or ``No change`` preview plus any project readback. Invalid,
        conflicting, inaccessible, or incomplete selections raise ``ProjectOperationError``;
        provider ambiguity is labelled for a confirmed create attempt. No confirmation is requested
        here and no project, billing, service, Terraform, network, workload, or Platform state is
        mutated.
        """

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
                and not self._missing_platform_connect_assets(before)
            )

        if configuration.project_name is None:
            raise ProjectOperationError("project name is required for project bootstrap")
        action: ProjectBootstrapAction = (
            "No change" if complete else "Create" if before is None else "Repair"
        )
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
            missing_platform_connect_assets=self._missing_platform_connect_assets(before),
        )
        return ProjectBootstrapReadiness("ready", preview, before, complete)

    def bootstrap(
        self,
        configuration: ProjectConfiguration,
        *,
        confirm: Callable[[ProjectBootstrapPreview], bool],
    ) -> ProjectLifecycleResult:
        """Create or repair the bounded project boundary and verify exact final readback.

        ``configuration`` names the exact target and ``confirm`` is invoked once with the resolved
        preview only when a mutation is required. The method repeats ``bootstrap_check`` before
        confirmation, returns ``unchanged`` for an already complete target, and otherwise may create
        the project, link billing, and enable only ``BOOTSTRAP_SERVICES``. Declined approval,
        provider failure, ambiguous state, or final drift raises ``ProjectOperationError``; partial
        provider success is not described as complete and a rerun enters the readback-driven repair
        path. Success returns ``bootstrapped`` with exact post-mutation readback. The method never
        creates Terraform state, Application State, workload, network attachment, route,
        registration, or another App Platform resource.
        """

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

        enabled = self.read(configuration.project_id)
        if enabled is None:
            raise ProjectOperationError("project disappeared after bootstrap")
        self._repair_platform_connect_prerequisites(enabled)
        after = self.read(configuration.project_id)
        if after is None:
            raise ProjectOperationError("project disappeared after prerequisite repair")
        self._validate_identity(configuration, after, require_services=True)
        return ProjectLifecycleResult("bootstrapped", after)
