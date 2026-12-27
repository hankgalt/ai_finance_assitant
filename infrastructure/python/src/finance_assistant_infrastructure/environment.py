"""Load non-secret environment settings for Finance deployments and operators."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from finance_assistant_infrastructure.operator_diagnostics import OperatorDiagnostics

DEPLOYMENT_PROFILE_ENVIRONMENT_KEYS = frozenset(
    {
        "AIFA_PROVIDER_MODE",
        "AIFA_MODEL_PROVIDER",
        "AIFA_MODEL_MODE",
        "AIFA_MODEL",
        "AIFA_PREDECESSOR_DEPLOYMENT_ID",
        "AIFA_OPENAI_SECRET_VERSION",
        "AIFA_MARKET_SECRET_VERSION",
        "AIFA_NEWS_SECRET_VERSION",
    }
)
RUNTIME_OVERRIDE_ENVIRONMENT_KEYS = frozenset(
    {
        "AIFA_LOG_LEVEL",
        "AIFA_OBSERVABILITY_MODE",
        "AIFA_OTEL_EXPORT_ENABLED",
        "AIFA_OTEL_EXPORTER_OTLP_ENDPOINT",
        "AIFA_OTEL_METRIC_EXPORT_INTERVAL_MILLIS",
        "AIFA_WORKFLOW_MAXIMUM_GRAPH_HOPS",
    }
)
FINANCE_ENVIRONMENT_KEYS = DEPLOYMENT_PROFILE_ENVIRONMENT_KEYS | RUNTIME_OVERRIDE_ENVIRONMENT_KEYS
DEFAULT_MAX_REMOVALS = 5
DEFAULT_OPERATOR_ENVIRONMENT_FILE = Path(__file__).resolve().parents[4] / ".env" / ".operator.env"


class FinanceEnvironmentError(ValueError):
    """Raised when the non-secret Finance runtime profile is malformed."""


class RetentionLimitError(ValueError):
    """Raised when the operator supplies an invalid image removal limit."""


def load_retention_max_removals(
    override: str | None,
    environment: Mapping[str, str],
    diagnostics: OperatorDiagnostics,
    *,
    environment_file: Path | None = None,
) -> int:
    """Resolve the per-package limit from a command argument, process, or private operator file.

    Read only MAX_REMOVALS from the optional UTF-8 file as data. Missing configuration defaults to
    five; zero allows a no-removal review. Invalid or duplicate values refuse the operation without
    exposing their text. Unexpected filesystem errors receive a bounded diagnostic.
    """

    value = override if override is not None else environment.get("MAX_REMOVALS")
    if value is None:
        try:
            contents = (environment_file or DEFAULT_OPERATOR_ENVIRONMENT_FILE).read_text(
                encoding="utf-8"
            )
        except FileNotFoundError:
            return DEFAULT_MAX_REMOVALS
        except UnicodeError as error:
            raise RetentionLimitError(
                "the operator environment file must be valid UTF-8"
            ) from error
        except Exception as error:
            raise diagnostics.unexpected("read-operator-environment", error) from error

        values = []
        for line in contents.splitlines():
            key, _, raw = line.partition("=")
            if key.strip() == "MAX_REMOVALS":
                values.append(raw.strip())
        if not values:
            return DEFAULT_MAX_REMOVALS
        if len(values) != 1:
            raise RetentionLimitError("the operator environment file repeats MAX_REMOVALS")
        (value,) = values

    if len(value) >= 2 and value[0] in {"'", '"'} and value[0] == value[-1]:
        value = value[1:-1]
    if not value.isascii() or not value.isdecimal():
        raise RetentionLimitError("MAX_REMOVALS must be a nonnegative integer")
    try:
        return int(value)
    except ValueError as error:
        raise RetentionLimitError("MAX_REMOVALS must be a nonnegative integer") from error


def load_finance_environment(
    environment: Mapping[str, str],
    environment_file: Path,
) -> dict[str, str]:
    """Load one optional allow-listed non-secret Finance profile with process overrides.

    ``environment_file`` is read as UTF-8 data without shell evaluation; a missing file is treated
    as empty. Only provider/model deployment selectors, one optional predecessor deployment ID,
    optional positive numeric provider-secret version selectors, and the small
    observability/diagnostic override set are accepted. Deployment stage, source revisions, images,
    document paths/digests, secret identifiers, and secret payloads remain unsupported because
    immutable operator records or repository policy own them. A process value may replace a
    diagnostic/runtime override, but deployment-profile selectors come only from this file or the
    separate interactive resolver. The function performs no external access and does not validate
    cross-field profile semantics.
    """

    file_values: dict[str, str] = {}
    try:
        contents = environment_file.read_text(encoding="utf-8")
    except FileNotFoundError:
        contents = ""
    except OSError as error:
        raise FinanceEnvironmentError(
            "Finance runtime environment file could not be read"
        ) from error

    for line_number, source_line in enumerate(contents.splitlines(), start=1):
        line = source_line.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, raw_value = line.partition("=")
        key = key.strip()
        if not separator or not key:
            raise FinanceEnvironmentError(
                f"Finance runtime environment file line {line_number} must use KEY=VALUE syntax"
            )
        if key not in FINANCE_ENVIRONMENT_KEYS:
            raise FinanceEnvironmentError(
                "Finance runtime environment file line "
                f"{line_number} contains unsupported key {key}"
            )
        if key in file_values:
            raise FinanceEnvironmentError(
                f"Finance runtime environment file line {line_number} repeats {key}"
            )
        value = raw_value.strip()
        begins_with_quote = value.startswith(("'", '"'))
        ends_with_quote = value.endswith(("'", '"'))
        if begins_with_quote or ends_with_quote:
            if len(value) < 2 or value[0] != value[-1] or value[0] not in {"'", '"'}:
                raise FinanceEnvironmentError(
                    f"Finance runtime environment file line {line_number} has unmatched quotes"
                )
            value = value[1:-1]
        file_values[key] = value

    for key in RUNTIME_OVERRIDE_ENVIRONMENT_KEYS:
        if key in environment:
            file_values[key] = environment[key]
    return file_values
