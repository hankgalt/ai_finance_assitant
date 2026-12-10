"""Secret redaction rules for untrusted operator diagnostic text.

Fake secrets are assembled at runtime so the repository secret scanners never see a
token-shaped literal in this file.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

from finance_assistant_infrastructure.redaction import (
    MINIMUM_REDACTED_VALUE_LENGTH,
    REDACTED,
    SECRET_VARIABLE_NAMES,
    known_secret_values,
    redact_secrets,
)
from finance_assistant_infrastructure.terraform_operator import (
    SubprocessCommandRunner,
    TerraformOperatorError,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
FAKE = "fake" + "Secret" + "Value" + "7Q9"


def _token(prefix: str, length: int = 40) -> str:
    """Return a fake provider token with the given prefix and body length."""

    return prefix + ("Ab3" * length)[:length]


TOKEN_FORMAT_CASES = {
    "openai": _token("sk-" + "proj-"),
    "openai legacy": _token("sk-"),
    "tavily": _token("tvly-" + "dev-"),
    "langsmith": _token("lsv2" + "_pt_"),
    "google oauth": "ya" + "29.a0AfH6SM" + FAKE,
    "google api key": _token("AI" + "za", 35),
    "github classic": _token("gh" + "p_", 36),
    "github fine grained": _token("github" + "_pat_", 60),
    "jwt": "eyJ" + "hbGciOiJIUzI1NiJ9" + ".eyJ" + "zdWIiOiIxMjM0NSJ9" + ".c2lnbmF0dXJlLXZhbHVl",
}


@pytest.mark.parametrize(
    "text",
    [
        # Leaks the earlier denylist let through.
        f"db_password={FAKE}",
        f"client_secret: {FAKE}",
        f"AIFA_OPENAI_API_KEY={FAKE}",
        f"private_key = {FAKE}",
        f"token={FAKE}",
        f'{{"password": "{FAKE}"}}',
        # Key spellings the earlier denylist already caught.
        f"api_key={FAKE}",
        f"Credential: {FAKE}",
        # Other assignment forms.
        f"export AIFA_TAVILY_API_KEY={FAKE}",
        f'AIFA_LANGSMITH_API_KEY = "{FAKE}"',
        f"'AIFA_QDRANT_API_KEY': '{FAKE}'",
        f"AIFA_LOCAL_ADMIN_TOKEN: {FAKE}",
        f"--db-password={FAKE}",
        f'"secret_key": "{FAKE} with spaces"',
        f"GOOGLE_CREDENTIALS={FAKE}",
    ],
)
def test_assignments_to_credential_keys_are_redacted(text: str) -> None:
    """Hide values assigned to Finance secret names and credential-like keys."""

    redacted = redact_secrets(text, environment={})

    assert FAKE not in redacted
    assert REDACTED in redacted


@pytest.mark.parametrize("name", sorted(SECRET_VARIABLE_NAMES))
def test_every_named_secret_is_redacted_in_each_assignment_form(name: str) -> None:
    """Cover each defined Finance and operator secret name explicitly."""

    for template in ("{n}={v}", "{n}: {v}", '"{n}": "{v}"', "{n} = '{v}'"):
        text = "Error: " + template.format(n=name, v=FAKE) + " rejected"
        redacted = redact_secrets(text, environment={})
        assert FAKE not in redacted, text
        assert name in redacted
        assert redacted.endswith(" rejected")


@pytest.mark.parametrize(
    "header",
    [
        "Authorization: Bearer {v}",
        "authorization=Basic {v}",
        '"Authorization": "Bearer {v}"',
        "Proxy-Authorization: Bearer {v}",
        "Authorization: {v}",
    ],
)
def test_authorization_header_credentials_are_fully_redacted(header: str) -> None:
    """Remove both the scheme and the credential, not just the scheme word."""

    token = "ya" + "29." + FAKE
    redacted = redact_secrets(header.format(v=token), environment={})

    assert FAKE not in redacted
    assert "Bearer" not in redacted
    assert "Basic" not in redacted
    assert REDACTED in redacted


def test_standalone_bearer_token_is_redacted() -> None:
    """Hide a bearer credential that appears without a header name."""

    redacted = redact_secrets(f"request used bearer {FAKE}.part", environment={})

    assert redacted == f"request used bearer {REDACTED}"


@pytest.mark.parametrize("token", TOKEN_FORMAT_CASES.values(), ids=TOKEN_FORMAT_CASES.keys())
def test_known_token_formats_are_redacted_without_a_key(token: str) -> None:
    """Identify provider tokens by their prefix even when no key names them."""

    redacted = redact_secrets(f"unexpected value {token} in response", environment={})

    assert token not in redacted
    assert redacted == f"unexpected value {REDACTED} in response"


@pytest.mark.parametrize("terminated", [True, False])
def test_private_key_blocks_are_redacted(terminated: bool) -> None:
    """Hide PEM private keys, including blocks truncated by output limits."""

    block = "-----BEGIN " + "PRIVATE KEY-----\n" + FAKE + "\n" + FAKE + "\n"
    if terminated:
        block += "-----END " + "PRIVATE KEY-----\ntrailing context"
    redacted = redact_secrets(f"key material:\n{block}", environment={})

    assert FAKE not in redacted
    assert "PRIVATE KEY" not in redacted
    if terminated:
        assert redacted.endswith("trailing context")


def test_url_user_info_is_redacted() -> None:
    """Hide credentials embedded in a URL's user info."""

    redacted = redact_secrets(f"fetch https://user:{FAKE}@example.invalid/x", environment={})

    assert redacted == f"fetch https://{REDACTED}@example.invalid/x"


def test_environment_secret_values_are_redacted_wherever_they_appear() -> None:
    """Replace exact environment secret values even inside unrelated text."""

    environment = {
        "AIFA_OPENAI_API_KEY": FAKE,
        "TF_VAR_db_password": FAKE + "Db",
        "AIFA_OPENAI_SECRET_VERSION": "projects/p/secrets/openai/versions/3",
        "HOME": "/Users/operator",
    }
    text = f"provider said: {FAKE}Db; also <{FAKE}> appeared; home=/Users/operator"
    redacted = redact_secrets(text, environment=environment)

    assert FAKE not in redacted
    assert redacted == (
        f"provider said: {REDACTED}; also <{REDACTED}> appeared; home=/Users/operator"
    )


def test_known_secret_values_skip_short_and_unrelated_values() -> None:
    """Leave short values and non-credential variables out of verbatim replacement."""

    short = "x" * (MINIMUM_REDACTED_VALUE_LENGTH - 1)
    values = known_secret_values(
        {
            "AIFA_TAVILY_API_KEY": short,
            "GITHUB_TOKEN": f"  {FAKE}  ",
            "AIFA_MASSIVE_API_KEY": FAKE + "Longer",
            "PATH": "/usr/local/bin:/usr/bin",
            "AIFA_NEWS_SECRET_VERSION": "projects/p/secrets/news/versions/latest",
        }
    )

    assert values == (FAKE + "Longer", FAKE)


@pytest.mark.parametrize(
    "text",
    [
        "Error: Error creating Bucket: googleapi: Error 409: bucket already exists",
        'module.attachments.google_secret_manager_secret_iam_member.live_provider_runtime["model"]',
        "AIFA_OPENAI_SECRET_VERSION=projects/p/secrets/aifa-openai/versions/3",
        'secret_id = "aifa-openai-api-key"',
        "token_count: 42",
        "Plan: 3 to add, 0 to change, 0 to destroy.",
        "path=<WORKSPACE>/infrastructure/terraform/staging",
        "risk-free sk-short tvly-x",
    ],
)
def test_non_secret_diagnostics_are_preserved(text: str) -> None:
    """Keep diagnostics and secret references readable."""

    assert redact_secrets(text, environment={}) == text


def test_redaction_is_idempotent() -> None:
    """Applying redaction twice changes nothing further."""

    text = "\n".join(
        [
            f"Authorization: Bearer {FAKE}",
            f"db_password={FAKE}",
            f"AIFA_OPENAI_API_KEY: {FAKE}",
            TOKEN_FORMAT_CASES["openai"],
            f"https://u:{FAKE}@example.invalid",
        ]
    )
    once = redact_secrets(text, environment={"GH_TOKEN": FAKE})

    assert redact_secrets(once, environment={"GH_TOKEN": FAKE}) == once
    assert FAKE not in once


def test_default_environment_is_the_process_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Read os.environ when the caller supplies no mapping."""

    monkeypatch.setenv("AIFA_ALPHA_VANTAGE_API_KEY", FAKE)

    assert redact_secrets(f"echo {FAKE}") == f"echo {REDACTED}"


def test_secret_names_cover_every_secret_in_env_example() -> None:
    """Fail when .env.example gains a secret that the redaction list does not name."""

    text = (REPO_ROOT / ".env.example").read_text(encoding="utf-8")
    documented = set(re.findall(r"\bAIFA_[A-Z0-9_]*(?:API_KEY|TOKEN|PASSWORD|SECRET)\b", text))

    assert documented, "expected .env.example to document secret variables"
    assert documented <= SECRET_VARIABLE_NAMES, sorted(documented - SECRET_VARIABLE_NAMES)


def test_terraform_failure_message_never_contains_planted_secrets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Keep every planted secret out of the error and debug output of a failed run."""

    monkeypatch.setenv("AIFA_OPENAI_API_KEY", FAKE + "Env")
    stderr_lines = [
        "Error: provider request failed",
        f"db_password={FAKE}A",
        f"client_secret: {FAKE}B",
        f'{{"password": "{FAKE}C"}}',
        f"Authorization: Bearer {FAKE}D",
        f"echoed key {FAKE}Env",
        TOKEN_FORMAT_CASES["github classic"],
        "AIFA_OPENAI_SECRET_VERSION=projects/p/secrets/aifa-openai/versions/3",
    ]
    script = "import sys; sys.stderr.write(sys.argv[1]); raise SystemExit(3)"
    runner = SubprocessCommandRunner(executable=sys.executable, debug=True)

    with pytest.raises(TerraformOperatorError) as failure:
        runner.run(
            ["terraform", "-c", script, "\n".join(stderr_lines)],
            cwd=tmp_path,
            environment={},
            timeout_seconds=30,
        )

    message = str(failure.value)
    debug = capsys.readouterr().err
    for output in (message, debug):
        assert FAKE not in output
        assert TOKEN_FORMAT_CASES["github classic"] not in output
    assert "exit 3" in message
    assert "provider request failed" in message
    assert "AIFA_OPENAI_SECRET_VERSION=projects/p/secrets/aifa-openai/versions/3" in message
