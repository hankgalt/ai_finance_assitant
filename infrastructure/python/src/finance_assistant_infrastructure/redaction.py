"""Deterministic secret redaction for untrusted operator diagnostic text.

External command output, such as Terraform or gcloud stderr, is untrusted data. The
repository error-handling and diagnostic-logging standard
(``docs/engineering/error_handling_and_diagnostic_logging.md``) allows such text into
normal-mode diagnostics only through an explicit, tested rule set.
This module is that rule set. Its rules run in a fixed order, and each one replaces matches
with ``<REDACTED>``:

1. **Known secret values.** Exact values held in the process environment by the secret
   variables Finance knows about, and by any variable whose name ends in a credential word.
2. **Private key blocks.** PEM ``PRIVATE KEY`` blocks, whether terminated or truncated.
3. **Authorization headers.** The whole credential, including its scheme (``Bearer`` or
   ``Basic``), plus any standalone ``Bearer <token>``.
4. **Named Finance secrets.** Assignments to the exact names in :data:`SECRET_VARIABLE_NAMES`,
   in env, shell, JSON, YAML and HCL forms.
5. **Credential-like keys.** Assignments to any key whose name *ends* in a credential word,
   such as ``db_password``, ``client_secret`` or ``"private_key"``. Anchoring on the suffix
   keeps secret references like ``AIFA_OPENAI_SECRET_VERSION`` and ``secret_id`` visible.
6. **Known token formats.** Provider token prefixes that identify a secret even without a key.
7. **URL user info.** Credentials embedded in ``https://user:pass@host`` URLs.

Redaction is best-effort defence in depth for untrusted text; it does not authorize
printing raw provider payloads, process environments or command stdout. The functions here
have no side effects and read the process environment only when no mapping is supplied.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping

REDACTED = "<REDACTED>"

#: Secret variables the Finance application and its operators use. Keep this in step with
#: ``.env.example``; ``test_redaction.py`` fails when a secret there is missing here.
SECRET_VARIABLE_NAMES: frozenset[str] = frozenset(
    {
        # Application provider and service credentials.
        "AIFA_OPENAI_API_KEY",
        "AIFA_ALPHA_VANTAGE_API_KEY",
        "AIFA_MASSIVE_API_KEY",
        "AIFA_TAVILY_API_KEY",
        "AIFA_LANGSMITH_API_KEY",
        "AIFA_QDRANT_API_KEY",
        "AIFA_LOCAL_ADMIN_TOKEN",
        # Operator credentials that Terraform, gcloud, gh and docker may inherit.
        "GOOGLE_OAUTH_ACCESS_TOKEN",
        "GOOGLE_CREDENTIALS",
        "CLOUDSDK_AUTH_ACCESS_TOKEN",
        "GITHUB_TOKEN",
        "GH_TOKEN",
    }
)

#: Shorter environment values are not replaced verbatim, so ordinary words stay readable.
MINIMUM_REDACTED_VALUE_LENGTH = 8

_CREDENTIAL_WORDS = (
    r"(?:password|passwd|passphrase|secret|secret[_-]?key|token|api[_-]?key|apikey"
    r"|private[_-]?key|access[_-]?key|auth[_-]?key|credentials?)"
)
_KEY_CHARACTER = r"[A-Za-z0-9_.-]"
# A quoted value may span escaped quotes and lines; an unquoted value ends at a delimiter.
_VALUE = r"(?:\"(?:[^\"\\]|\\.)*\"|'[^']*'|[^\s,;}\]\"']+)"

_CREDENTIAL_ENVIRONMENT_NAME = re.compile(rf"(?i)^{_KEY_CHARACTER}*{_CREDENTIAL_WORDS}$")
_PRIVATE_KEY_BLOCK = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)"
)
_AUTHORIZATION_HEADER = re.compile(
    r"(?i)(?<![A-Za-z0-9_-])((?:proxy-)?authorization[\"']?\s*[=:]\s*[\"']?)"
    r"(?:[A-Za-z]+\s+)?[^\s\"',;]+"
)
_BEARER_TOKEN = re.compile(r"(?i)\b(bearer)\s+[A-Za-z0-9._~+/=-]+")
_NAMED_SECRET_ASSIGNMENT = re.compile(
    r"(?<![A-Za-z0-9_])([\"']?)("
    + "|".join(re.escape(name) for name in sorted(SECRET_VARIABLE_NAMES))
    + rf")\1(\s*[=:]\s*){_VALUE}"
)
_CREDENTIAL_ASSIGNMENT = re.compile(
    rf"(?i)(?<!{_KEY_CHARACTER})([\"']?)({_KEY_CHARACTER}*{_CREDENTIAL_WORDS})\1(\s*[=:]\s*){_VALUE}"
)
_TOKEN_FORMATS = re.compile(
    r"\b(?:"
    r"sk-(?:proj-|svcacct-|admin-)?[A-Za-z0-9_-]{16,}"  # OpenAI
    r"|tvly-(?:dev-|prod-)?[A-Za-z0-9_-]{16,}"  # Tavily
    r"|lsv2_(?:pt|sk)_[A-Za-z0-9_]{16,}"  # LangSmith
    r"|ya29\.[A-Za-z0-9._-]+"  # Google OAuth access token
    r"|AIza[0-9A-Za-z_-]{35}"  # Google API key
    r"|gh[pousr]_[A-Za-z0-9]{20,}"  # GitHub token
    r"|github_pat_[A-Za-z0-9_]{20,}"  # GitHub fine-grained token
    r"|eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*"  # JWT
    r")"
)
_URL_CREDENTIAL = re.compile(r"(?i)(https?://)[^/@\s]+@")


def known_secret_values(environment: Mapping[str, str] | None = None) -> tuple[str, ...]:
    """Return environment secret values to replace verbatim, longest first.

    Args:
        environment: Variables to inspect. ``None`` reads :data:`os.environ`.

    Returns:
        The distinct, stripped values of variables named in :data:`SECRET_VARIABLE_NAMES`
        or whose names end in a credential word. Values shorter than
        :data:`MINIMUM_REDACTED_VALUE_LENGTH` are left out. Longest values come first, so a
        value that contains another is replaced whole.

    Reads the environment only; it has no side effects and raises nothing.
    """

    source = os.environ if environment is None else environment
    values = {
        value.strip()
        for name, value in source.items()
        if (name in SECRET_VARIABLE_NAMES or _CREDENTIAL_ENVIRONMENT_NAME.match(name))
        and len(value.strip()) >= MINIMUM_REDACTED_VALUE_LENGTH
    }
    return tuple(sorted(values, key=lambda value: (-len(value), value)))


def redact_secrets(text: str, *, environment: Mapping[str, str] | None = None) -> str:
    """Return ``text`` with every rule in this module's ordered rule set applied.

    Args:
        text: Untrusted diagnostic text, such as command stderr or a command line. Callers
            should first turn escaped ``\\n`` sequences into real line breaks, so keys that
            follow them are matched.
        environment: Variables whose secret values are replaced verbatim. ``None`` reads
            :data:`os.environ`; tests pass an explicit mapping.

    Returns:
        The redacted text. Non-secret text, including secret *references* such as Secret
        Manager IDs and version selectors, is kept. Applying it twice gives the same result.

    It has no side effects and raises nothing for any string input.
    """

    redacted = text
    for value in known_secret_values(environment):
        redacted = redacted.replace(value, REDACTED)
    redacted = _PRIVATE_KEY_BLOCK.sub(REDACTED, redacted)
    redacted = _AUTHORIZATION_HEADER.sub(rf"\1{REDACTED}", redacted)
    redacted = _BEARER_TOKEN.sub(rf"\1 {REDACTED}", redacted)
    redacted = _NAMED_SECRET_ASSIGNMENT.sub(rf"\1\2\1\3{REDACTED}", redacted)
    redacted = _CREDENTIAL_ASSIGNMENT.sub(rf"\1\2\1\3{REDACTED}", redacted)
    redacted = _TOKEN_FORMATS.sub(REDACTED, redacted)
    return _URL_CREDENTIAL.sub(rf"\1{REDACTED}@", redacted)
