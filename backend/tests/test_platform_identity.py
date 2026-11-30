"""App Platform Verified Identity Context behavior."""

from __future__ import annotations

import asyncio
import base64
import json
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from fastapi.testclient import TestClient

from ai_finance_assistant.api.app import create_app
from ai_finance_assistant.core.config import Settings
from ai_finance_assistant.frontend_runtime import create_frontend_runtime
from ai_finance_assistant.identity.models import (
    ApplicationPrincipal,
    PrincipalRole,
    PrincipalStatus,
    VerifiedIdentity,
)
from ai_finance_assistant.identity.platform import (
    ASSERTION_CLOCK_SKEW_SECONDS,
    ASSERTION_LIFETIME_SECONDS,
    JWKS_CACHE_SECONDS,
    PLATFORM_IDENTITY_CONTRACT_VERSION,
    PLATFORM_IDENTITY_HEADER,
    InvalidPlatformAssertion,
    PlatformAssertionVerifier,
)
from ai_finance_assistant.identity.repositories import PrincipalRepository
from ai_finance_assistant.persistence.database import SQLiteDatabase

ISSUER = "https://apps-staging.comfforts.com/_platform"
AUDIENCE = "urn:comfforts:app-platform:audience:finance-assistant"
NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
INTEGRATION_BUNDLE_DIGEST = "sha256:" + "e" * 64
BOOTSTRAP_TOKEN = "bootstrap-token-0123456789abcdefghijklmnop"


def _begin_owner_bootstrap(
    repository: PrincipalRepository,
    *,
    now: datetime = NOW,
) -> None:
    repository.begin_platform_owner_bootstrap(
        challenge=BOOTSTRAP_TOKEN,
        integration_bundle_digest=INTEGRATION_BUNDLE_DIGEST,
        expires_at=now + timedelta(minutes=5),
        now=now,
    )


def _bootstrap_owner(
    repository: PrincipalRepository,
    identity: VerifiedIdentity,
    *,
    now: datetime = NOW,
) -> ApplicationPrincipal:
    _begin_owner_bootstrap(repository, now=now)
    return repository.bootstrap_platform_owner(
        identity,
        challenge=BOOTSTRAP_TOKEN,
        now=now + timedelta(seconds=1),
    )


REPO_ROOT = Path(__file__).resolve().parents[2]


def _segment(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


NON_FINITE_HEADER_ASSERTION = (
    _segment(b'{"alg":"ES256","kid":"platform-key-1","typ":NaN}') + ".e30.AA"
)


def _canonical(value: Mapping[str, object]) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


class SignedPlatformFixture:
    def __init__(self) -> None:
        self._private_key = ec.generate_private_key(ec.SECP256R1())
        public_numbers = self._private_key.public_key().public_numbers()
        coordinate_size = 32
        self.jwks = {
            "keys": [
                {
                    "alg": "ES256",
                    "crv": "P-256",
                    "kid": "platform-key-1",
                    "kty": "EC",
                    "use": "sig",
                    "x": _segment(public_numbers.x.to_bytes(coordinate_size, "big")),
                    "y": _segment(public_numbers.y.to_bytes(coordinate_size, "big")),
                }
            ]
        }

    def assertion(
        self,
        payload: Mapping[str, object] | None = None,
        *,
        key_id: str = "platform-key-1",
    ) -> str:
        selected = payload or {
            "audience": AUDIENCE,
            "contract_version": 2,
            "correlation_id": "request-1",
            "expires_at": int(NOW.timestamp()) + 60,
            "issued_at": int(NOW.timestamp()),
            "issuer": ISSUER,
            "platform_member": True,
            "subject": "platform-subject-1",
        }
        header = {"alg": "ES256", "kid": key_id, "typ": "JWT"}
        signing_input = b".".join(
            (
                _segment(_canonical(header)).encode(),
                _segment(_canonical(selected)).encode(),
            )
        )
        der_signature = self._private_key.sign(signing_input, ec.ECDSA(hashes.SHA256()))
        r, s = decode_dss_signature(der_signature)
        signature = r.to_bytes(32, "big") + s.to_bytes(32, "big")
        return f"{signing_input.decode()}.{_segment(signature)}"


class StaticJwksFetcher:
    def __init__(self, document: Mapping[str, Any]) -> None:
        self.document = dict(document)
        self.fetch_count = 0

    async def fetch(self) -> dict[str, Any]:
        self.fetch_count += 1
        return self.document


class RotatingJwksFetcher:
    def __init__(self, documents: list[Mapping[str, Any]]) -> None:
        self.documents = [dict(document) for document in documents]
        self.fetch_count = 0

    async def fetch(self) -> dict[str, Any]:
        selected = self.documents[min(self.fetch_count, len(self.documents) - 1)]
        self.fetch_count += 1
        return selected


class FailingJwksFetcher:
    async def fetch(self) -> dict[str, Any]:
        raise RuntimeError("synthetic unavailable JWKS")


class OneThenFailJwksFetcher:
    def __init__(self, document: Mapping[str, Any]) -> None:
        self.document = dict(document)
        self.fetch_count = 0

    async def fetch(self) -> dict[str, Any]:
        self.fetch_count += 1
        if self.fetch_count > 1:
            raise RuntimeError("synthetic stale JWKS")
        return self.document


def test_platform_identity_runtime_matches_finance_and_pinned_platform_contracts() -> None:
    access = json.loads(
        (REPO_ROOT / "contracts/deployment/application-access.v2.json").read_text(encoding="utf-8")
    )
    compatibility = json.loads(
        (REPO_ROOT / "contracts/deployment/app-platform-compatibility.v1.json").read_text(
            encoding="utf-8"
        )
    )
    platform = access["app_platform"]

    assert platform["assertion_header"] == PLATFORM_IDENTITY_HEADER
    assert platform["context_contract_version"] == PLATFORM_IDENTITY_CONTRACT_VERSION
    assert platform["assertion_lifetime_seconds"] == ASSERTION_LIFETIME_SECONDS
    assert platform["maximum_clock_skew_seconds"] == ASSERTION_CLOCK_SKEW_SECONDS
    assert platform["maximum_jwks_cache_seconds"] == JWKS_CACHE_SECONDS
    assert compatibility["schemas"]["verified_identity_context_v2"] == (
        f"sha256:{platform['context_schema_sha256']}"
    )


def test_valid_version_two_platform_assertion_returns_immutable_identity() -> None:
    signed = SignedPlatformFixture()
    fetcher = StaticJwksFetcher(signed.jwks)
    verifier = PlatformAssertionVerifier(
        expected_issuer=ISSUER,
        expected_audience=AUDIENCE,
        jwks_fetcher=fetcher,
        clock=lambda: NOW,
    )

    identity = asyncio.run(verifier.verify(signed.assertion()))

    assert identity.issuer == ISSUER
    assert identity.subject == "platform-subject-1"
    assert identity.email is None
    assert fetcher.fetch_count == 1


@pytest.mark.parametrize(
    ("updates", "code"),
    [
        ({"contract_version": 1}, "identity_contract_invalid"),
        ({"platform_member": False}, "identity_contract_invalid"),
        ({"issuer": "https://issuer.example/_platform"}, "identity_issuer_invalid"),
        (
            {"audience": "urn:comfforts:app-platform:audience:another-app"},
            "identity_audience_invalid",
        ),
        (
            {
                "issued_at": int(NOW.timestamp()) + 31,
                "expires_at": int(NOW.timestamp()) + 91,
            },
            "identity_not_yet_valid",
        ),
        (
            {
                "issued_at": int(NOW.timestamp()) - 91,
                "expires_at": int(NOW.timestamp()) - 31,
            },
            "identity_expired",
        ),
        ({"expires_at": int(NOW.timestamp()) + 61}, "identity_lifetime_invalid"),
        ({"issued_at": -1, "expires_at": 1}, "identity_contract_invalid"),
        ({"email": "not-an-allowed-claim@example.com"}, "identity_contract_invalid"),
        ({"role": "owner"}, "identity_contract_invalid"),
    ],
)
def test_platform_assertion_contract_fails_closed(
    updates: Mapping[str, object],
    code: str,
) -> None:
    signed = SignedPlatformFixture()
    payload: dict[str, object] = {
        "audience": AUDIENCE,
        "contract_version": 2,
        "correlation_id": "request-1",
        "expires_at": int(NOW.timestamp()) + 60,
        "issued_at": int(NOW.timestamp()),
        "issuer": ISSUER,
        "platform_member": True,
        "subject": "platform-subject-1",
    }
    payload.update(updates)
    verifier = PlatformAssertionVerifier(
        expected_issuer=ISSUER,
        expected_audience=AUDIENCE,
        jwks_fetcher=StaticJwksFetcher(signed.jwks),
        clock=lambda: NOW,
    )

    with pytest.raises(InvalidPlatformAssertion) as refused:
        asyncio.run(verifier.verify(signed.assertion(payload)))

    assert refused.value.code == code


def test_restricted_platform_identity_requires_positive_member_projection() -> None:
    signed = SignedPlatformFixture()
    payload: dict[str, object] = {
        "audience": AUDIENCE,
        "contract_version": 2,
        "correlation_id": "request-1",
        "expires_at": int(NOW.timestamp()) + 60,
        "issued_at": int(NOW.timestamp()),
        "issuer": ISSUER,
        "subject": "platform-subject-1",
    }
    verifier = PlatformAssertionVerifier(
        expected_issuer=ISSUER,
        expected_audience=AUDIENCE,
        jwks_fetcher=StaticJwksFetcher(signed.jwks),
        clock=lambda: NOW,
    )

    with pytest.raises(InvalidPlatformAssertion) as refused:
        asyncio.run(verifier.verify(signed.assertion(payload)))

    assert refused.value.code == "identity_contract_invalid"


def test_unknown_platform_key_refreshes_once_then_accepts_rotation() -> None:
    signed = SignedPlatformFixture()
    old_only = deepcopy(signed.jwks)
    old_only["keys"][0]["kid"] = "previous-key"
    fetcher = RotatingJwksFetcher([old_only, signed.jwks])
    verifier = PlatformAssertionVerifier(
        expected_issuer=ISSUER,
        expected_audience=AUDIENCE,
        jwks_fetcher=fetcher,
        clock=lambda: NOW,
    )

    identity = asyncio.run(verifier.verify(signed.assertion()))

    assert identity.subject == "platform-subject-1"
    assert fetcher.fetch_count == 2


def test_unknown_platform_key_is_refused_after_one_refresh() -> None:
    signed = SignedPlatformFixture()
    fetcher = StaticJwksFetcher(signed.jwks)
    verifier = PlatformAssertionVerifier(
        expected_issuer=ISSUER,
        expected_audience=AUDIENCE,
        jwks_fetcher=fetcher,
        clock=lambda: NOW,
    )

    with pytest.raises(InvalidPlatformAssertion) as refused:
        asyncio.run(verifier.verify(signed.assertion(key_id="unknown-key")))

    assert refused.value.code == "assertion_key_unknown"
    assert fetcher.fetch_count == 2


def test_bad_signature_and_unavailable_verification_material_fail_closed() -> None:
    signed = SignedPlatformFixture()
    attacker = SignedPlatformFixture()
    verifier = PlatformAssertionVerifier(
        expected_issuer=ISSUER,
        expected_audience=AUDIENCE,
        jwks_fetcher=StaticJwksFetcher(signed.jwks),
        clock=lambda: NOW,
    )
    unavailable = PlatformAssertionVerifier(
        expected_issuer=ISSUER,
        expected_audience=AUDIENCE,
        jwks_fetcher=FailingJwksFetcher(),
        clock=lambda: NOW,
    )

    with pytest.raises(InvalidPlatformAssertion) as bad_signature:
        asyncio.run(verifier.verify(attacker.assertion()))
    with pytest.raises(InvalidPlatformAssertion) as no_keys:
        asyncio.run(unavailable.verify(signed.assertion()))

    assert bad_signature.value.code == "assertion_signature_invalid"
    assert no_keys.value.code == "verification_keys_unavailable"


def test_stale_verification_material_is_not_used_when_refresh_fails() -> None:
    signed = SignedPlatformFixture()
    fetcher = OneThenFailJwksFetcher(signed.jwks)
    observed = [NOW]
    verifier = PlatformAssertionVerifier(
        expected_issuer=ISSUER,
        expected_audience=AUDIENCE,
        jwks_fetcher=fetcher,
        clock=lambda: observed[0],
    )
    assert asyncio.run(verifier.verify(signed.assertion())).subject == "platform-subject-1"
    observed[0] = datetime.fromtimestamp(int(NOW.timestamp()) + 901, tz=UTC)

    with pytest.raises(InvalidPlatformAssertion) as refused:
        asyncio.run(verifier.verify(signed.assertion()))

    assert refused.value.code == "verification_keys_unavailable"
    assert fetcher.fetch_count == 2


@pytest.mark.parametrize(
    "assertion",
    [
        None,
        "",
        "not-a-jws",
        "é.é.é",
        NON_FINITE_HEADER_ASSERTION,
    ],
)
def test_missing_and_malformed_platform_assertions_fail_closed(assertion: str | None) -> None:
    signed = SignedPlatformFixture()
    verifier = PlatformAssertionVerifier(
        expected_issuer=ISSUER,
        expected_audience=AUDIENCE,
        jwks_fetcher=StaticJwksFetcher(signed.jwks),
        clock=lambda: NOW,
    )

    with pytest.raises(InvalidPlatformAssertion) as refused:
        asyncio.run(verifier.verify(assertion))

    assert refused.value.code in {"assertion_missing", "assertion_malformed"}


def test_explicit_operator_bootstraps_exactly_one_platform_owner_and_never_reopens(
    tmp_path: Path,
) -> None:
    database = SQLiteDatabase(tmp_path / "platform-bootstrap.sqlite3")
    database.migrate()
    repository = PrincipalRepository(database)
    owner_identity = VerifiedIdentity(issuer=ISSUER, subject="owner-subject")
    later_identity = VerifiedIdentity(issuer=ISSUER, subject="later-subject")

    owner = _bootstrap_owner(
        repository,
        owner_identity,
        now=NOW,
    )
    repeated = repository.resolve_platform_identity(owner_identity)
    later = repository.resolve_platform_identity(later_identity)

    assert owner is not None
    assert owner.role == PrincipalRole.OWNER
    assert owner.email is None
    assert repeated == owner
    assert later is None
    database.close()


def test_concurrent_explicit_bootstrap_commands_create_only_one_owner(tmp_path: Path) -> None:
    database = SQLiteDatabase(tmp_path / "platform-concurrent-bootstrap.sqlite3")
    database.migrate()
    repository = PrincipalRepository(database)
    identities = (
        VerifiedIdentity(issuer=ISSUER, subject="candidate-owner-1"),
        VerifiedIdentity(issuer=ISSUER, subject="candidate-owner-2"),
    )
    _begin_owner_bootstrap(repository)

    def bootstrap(identity: VerifiedIdentity) -> str | None:
        try:
            principal = repository.bootstrap_platform_owner(
                identity,
                challenge=BOOTSTRAP_TOKEN,
                now=NOW + timedelta(seconds=1),
            )
        except RuntimeError:
            return None
        return principal.principal_id

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = tuple(executor.map(bootstrap, identities))
    with database.read() as connection:
        principal_count = connection.execute(
            "SELECT COUNT(*) AS principal_count FROM application_principals"
        ).fetchone()
        state = connection.execute(
            "SELECT owner_bootstrap_consumed, owner_principal_id "
            "FROM principal_bootstrap_state WHERE singleton = 1"
        ).fetchone()

    assert sum(result is not None for result in results) == 1
    assert principal_count is not None
    assert int(principal_count["principal_count"]) == 1
    assert state is not None
    assert int(state["owner_bootstrap_consumed"]) == 1
    assert state["owner_principal_id"] in results
    database.close()


def test_owner_bootstrap_refuses_expired_and_second_pending_challenges(tmp_path: Path) -> None:
    database = SQLiteDatabase(tmp_path / "platform-bootstrap-expiry.sqlite3")
    database.migrate()
    repository = PrincipalRepository(database)
    _begin_owner_bootstrap(repository)

    with pytest.raises(RuntimeError, match="already pending"):
        repository.begin_platform_owner_bootstrap(
            challenge="replacement-token-0123456789abcdefghijklmnop",
            integration_bundle_digest=INTEGRATION_BUNDLE_DIGEST,
            expires_at=NOW + timedelta(minutes=6),
            now=NOW + timedelta(minutes=1),
        )
    with pytest.raises(RuntimeError, match="expired"):
        repository.bootstrap_platform_owner(
            VerifiedIdentity(issuer=ISSUER, subject="expired-owner"),
            challenge=BOOTSTRAP_TOKEN,
            now=NOW + timedelta(minutes=6),
        )

    assert repository.owner_bootstrap_readback() is None
    assert (
        repository.resolve_platform_identity(
            VerifiedIdentity(issuer=ISSUER, subject="expired-owner")
        )
        is None
    )
    database.close()


def test_later_platform_principal_requires_explicit_finance_provisioning(tmp_path: Path) -> None:
    database = SQLiteDatabase(tmp_path / "platform-provisioning.sqlite3")
    database.migrate()
    repository = PrincipalRepository(database)
    owner_identity = VerifiedIdentity(issuer=ISSUER, subject="owner-subject")
    viewer_identity = VerifiedIdentity(issuer=ISSUER, subject="viewer-subject")
    assert _bootstrap_owner(repository, owner_identity, now=NOW) is not None
    assert repository.resolve_platform_identity(viewer_identity) is None

    provisioned = repository.provision_platform_identity(
        viewer_identity,
        role=PrincipalRole.VIEWER,
        display_email="viewer@example.com",
        now=NOW,
    )
    resolved = repository.resolve_platform_identity(viewer_identity)

    assert provisioned.role == PrincipalRole.VIEWER
    assert provisioned.email == "viewer@example.com"
    assert resolved == provisioned
    database.close()


def test_explicit_platform_principal_collision_does_not_change_authorization(
    tmp_path: Path,
) -> None:
    database = SQLiteDatabase(tmp_path / "platform-provisioning-collision.sqlite3")
    database.migrate()
    repository = PrincipalRepository(database)
    identity = VerifiedIdentity(issuer=ISSUER, subject="viewer-subject")
    original = repository.provision_platform_identity(
        identity,
        role=PrincipalRole.VIEWER,
        display_email="viewer@example.com",
        now=NOW,
    )

    with pytest.raises(RuntimeError, match="identity collision"):
        repository.provision_platform_identity(
            identity,
            role=PrincipalRole.OWNER,
            display_email="replacement@example.com",
            now=NOW,
        )

    retained = repository.resolve_platform_identity(identity)
    assert retained == original
    database.close()


def test_backend_platform_mode_never_bootstraps_and_resolves_operator_created_owner(
    tmp_path: Path,
) -> None:
    signed = SignedPlatformFixture()
    verifier = PlatformAssertionVerifier(
        expected_issuer=ISSUER,
        expected_audience=AUDIENCE,
        jwks_fetcher=StaticJwksFetcher(signed.jwks),
        clock=lambda: NOW,
    )
    settings = Settings(
        mode="test",
        host="127.0.0.1",
        identity_mode="app_platform",
        app_platform_issuer=ISSUER,
        app_platform_audience=AUDIENCE,
        app_platform_jwks_uri="https://apps-staging.comfforts.com/.well-known/jwks.json",
        storage_path=tmp_path / "platform-http.sqlite3",
        qdrant_url=None,
        observability_mode="in_memory",
        langsmith_tracing_enabled=False,
    )
    app = create_app(settings, platform_assertion_verifier=verifier)
    owner_token = signed.assertion()
    later_payload = {
        "audience": AUDIENCE,
        "contract_version": 2,
        "correlation_id": "request-2",
        "expires_at": int(NOW.timestamp()) + 60,
        "issued_at": int(NOW.timestamp()),
        "issuer": ISSUER,
        "platform_member": True,
        "subject": "later-subject",
    }
    with TestClient(app) as client:
        before_bootstrap = client.get(
            "/api/v1/identity",
            headers={"X-Comfforts-Verified-Identity": owner_token},
        )
        _bootstrap_owner(
            app.state.services.principal_repository,
            VerifiedIdentity(issuer=ISSUER, subject="platform-subject-1"),
            now=NOW,
        )
        owner = client.get(
            "/api/v1/identity",
            headers={"X-Comfforts-Verified-Identity": owner_token},
        )
        later = client.get(
            "/api/v1/identity",
            headers={"X-Comfforts-Verified-Identity": signed.assertion(later_payload)},
        )

    assert before_bootstrap.status_code == 403
    assert before_bootstrap.json()["error"]["code"] == "PRINCIPAL_NOT_ADMITTED"
    assert owner.status_code == 200
    assert owner.json()["role"] == "owner"
    assert owner.json()["email"] is None
    assert owner.json()["identity_mode"] == "app_platform"
    assert later.status_code == 403
    assert later.json()["error"]["code"] == "PRINCIPAL_NOT_ADMITTED"


def test_browser_bootstrap_uses_one_time_challenge_and_persists_provenance(
    tmp_path: Path,
) -> None:
    signed = SignedPlatformFixture()
    verifier = PlatformAssertionVerifier(
        expected_issuer=ISSUER,
        expected_audience=AUDIENCE,
        jwks_fetcher=StaticJwksFetcher(signed.jwks),
        clock=lambda: NOW,
    )
    settings = Settings(
        mode="test",
        host="127.0.0.1",
        identity_mode="app_platform",
        app_platform_issuer=ISSUER,
        app_platform_audience=AUDIENCE,
        app_platform_jwks_uri="https://apps-staging.comfforts.com/.well-known/jwks.json",
        storage_path=tmp_path / "browser-bootstrap.sqlite3",
        qdrant_url=None,
        observability_mode="in_memory",
        langsmith_tracing_enabled=False,
    )
    app = create_app(settings, platform_assertion_verifier=verifier)
    assertion = signed.assertion()
    path = "/api/v1/identity/bootstrap-owner"
    observed = datetime.now(UTC)

    with TestClient(
        app,
        base_url="https://apps-staging.comfforts.com",
    ) as client:
        app.state.services.principal_repository.begin_platform_owner_bootstrap(
            challenge=BOOTSTRAP_TOKEN,
            integration_bundle_digest=INTEGRATION_BUNDLE_DIGEST,
            expires_at=observed + timedelta(minutes=5),
            now=observed,
        )
        before = client.get(
            "/api/v1/identity",
            headers={"X-Comfforts-Verified-Identity": assertion},
        )
        start = client.get(
            path,
            params={"bootstrap_token": BOOTSTRAP_TOKEN},
            headers={"X-Comfforts-Verified-Identity": assertion},
            follow_redirects=False,
        )
        bootstrap_cookie = start.cookies.get("__Secure-aifa-owner-bootstrap")
        confirm = client.get(
            path,
            headers={
                "Cookie": f"__Secure-aifa-owner-bootstrap={bootstrap_cookie}",
                "X-Comfforts-Verified-Identity": assertion,
            },
        )
        complete = client.post(
            path,
            headers={
                "Cookie": f"__Secure-aifa-owner-bootstrap={bootstrap_cookie}",
                "X-Comfforts-Verified-Identity": assertion,
            },
        )
        owner = client.get(
            "/api/v1/identity",
            headers={"X-Comfforts-Verified-Identity": assertion},
        )
        readback = app.state.services.principal_repository.owner_bootstrap_readback()

    assert before.status_code == 403
    assert start.status_code == 303
    assert bootstrap_cookie == BOOTSTRAP_TOKEN
    assert start.headers["location"] == "/finance_assistant/api/v1/identity/bootstrap-owner"
    set_cookie = start.headers["set-cookie"]
    assert "HttpOnly" in set_cookie
    assert "Secure" in set_cookie
    assert "SameSite=strict" in set_cookie
    assert "Path=/finance_assistant/api/v1/identity/bootstrap-owner" in set_cookie
    assert confirm.status_code == 200
    assert "Complete Finance owner bootstrap" in confirm.text
    assert complete.status_code == 200
    assert BOOTSTRAP_TOKEN not in complete.text
    assert owner.status_code == 200
    assert owner.json()["role"] == "owner"
    assert readback is not None
    assert readback.owner_principal_id == owner.json()["principal_id"]
    assert readback.bootstrap_method == "app_platform_authenticated_login"
    assert readback.platform_integration_bundle_digest == INTEGRATION_BUNDLE_DIGEST
    assert readback.identity_contract_version == 2
    assert readback.consumed_at is not None


def test_browser_bootstrap_hides_invalid_challenge_and_identity_details(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    signed = SignedPlatformFixture()
    verifier = PlatformAssertionVerifier(
        expected_issuer=ISSUER,
        expected_audience=AUDIENCE,
        jwks_fetcher=StaticJwksFetcher(signed.jwks),
        clock=lambda: NOW,
    )
    settings = Settings(
        mode="test",
        host="127.0.0.1",
        identity_mode="app_platform",
        app_platform_issuer=ISSUER,
        app_platform_audience=AUDIENCE,
        app_platform_jwks_uri="https://apps-staging.comfforts.com/.well-known/jwks.json",
        storage_path=tmp_path / "invalid-browser-bootstrap.sqlite3",
        qdrant_url=None,
        observability_mode="in_memory",
        langsmith_tracing_enabled=False,
    )
    app = create_app(settings, platform_assertion_verifier=verifier)
    observed = datetime.now(UTC)
    with TestClient(
        app,
        base_url="https://apps-staging.comfforts.com",
        raise_server_exceptions=False,
    ) as client:
        app.state.services.principal_repository.begin_platform_owner_bootstrap(
            challenge=BOOTSTRAP_TOKEN,
            integration_bundle_digest=INTEGRATION_BUNDLE_DIGEST,
            expires_at=observed + timedelta(minutes=5),
            now=observed,
        )
        response = client.get(
            "/api/v1/identity/bootstrap-owner",
            params={"bootstrap_token": "wrong-bootstrap-token-0123456789abcdefghijklmnop"},
            headers={"X-Comfforts-Verified-Identity": signed.assertion()},
            follow_redirects=False,
        )
        malformed = client.get(
            "/api/v1/identity/bootstrap-owner",
            params={"bootstrap_token": "short"},
            headers={"X-Comfforts-Verified-Identity": signed.assertion()},
            follow_redirects=False,
        )
        monkeypatch.setattr(
            app.state.services.principal_repository,
            "validate_platform_owner_bootstrap_challenge",
            lambda _: None,
        )
        cookie_attribute_injection = client.get(
            "/api/v1/identity/bootstrap-owner",
            params={
                "bootstrap_token": ("attacker-controlled-bootstrap-token; Path=/; SameSite=None")
            },
            headers={"X-Comfforts-Verified-Identity": signed.assertion()},
            follow_redirects=False,
        )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "OWNER_BOOTSTRAP_UNAVAILABLE"
    assert malformed.status_code == 409
    assert malformed.json()["error"]["code"] == "OWNER_BOOTSTRAP_UNAVAILABLE"
    assert cookie_attribute_injection.status_code == 409
    assert "set-cookie" not in cookie_attribute_injection.headers
    assert "platform-subject-1" not in response.text
    assert BOOTSTRAP_TOKEN not in response.text


def test_backend_platform_mode_returns_generic_errors_and_denies_disabled_principal(
    tmp_path: Path,
) -> None:
    signed = SignedPlatformFixture()
    verifier = PlatformAssertionVerifier(
        expected_issuer=ISSUER,
        expected_audience=AUDIENCE,
        jwks_fetcher=StaticJwksFetcher(signed.jwks),
        clock=lambda: NOW,
    )
    settings = Settings(
        mode="test",
        host="127.0.0.1",
        identity_mode="app_platform",
        app_platform_issuer=ISSUER,
        app_platform_audience=AUDIENCE,
        app_platform_jwks_uri="https://apps-staging.comfforts.com/.well-known/jwks.json",
        storage_path=tmp_path / "platform-disabled-http.sqlite3",
        qdrant_url=None,
        observability_mode="in_memory",
        langsmith_tracing_enabled=False,
    )
    app = create_app(settings, platform_assertion_verifier=verifier)
    token = signed.assertion()
    with TestClient(app) as client:
        _bootstrap_owner(
            app.state.services.principal_repository,
            VerifiedIdentity(issuer=ISSUER, subject="platform-subject-1"),
            now=NOW,
        )
        missing = client.get("/api/v1/identity")
        malformed = client.get(
            "/api/v1/identity",
            headers={"X-Comfforts-Verified-Identity": "not-a-jws"},
        )
        owner = client.get(
            "/api/v1/identity",
            headers={"X-Comfforts-Verified-Identity": token},
        )
        app.state.services.principal_repository.set_status(
            owner.json()["principal_id"],
            PrincipalStatus.DISABLED,
            now=NOW,
        )
        disabled = client.get(
            "/api/v1/identity",
            headers={"X-Comfforts-Verified-Identity": token},
        )

    assert missing.status_code == 401
    assert missing.json()["error"]["code"] == "PLATFORM_ASSERTION_REQUIRED"
    assert malformed.status_code == 401
    assert malformed.json()["error"]["code"] == "PLATFORM_ASSERTION_INVALID"
    assert missing.json()["error"]["message"] == malformed.json()["error"]["message"]
    assert disabled.status_code == 403
    assert disabled.json()["error"]["code"] == "PRINCIPAL_DISABLED"


def test_frontend_runtime_independently_verifies_identity_before_serving_assets(
    tmp_path: Path,
) -> None:
    static_root = tmp_path / "static"
    assets = static_root / "assets"
    assets.mkdir(parents=True)
    (static_root / "index.html").write_text("<main>Finance Assistant</main>", encoding="utf-8")
    (assets / "app.js").write_text("console.log('app')", encoding="utf-8")
    signed = SignedPlatformFixture()
    verifier = PlatformAssertionVerifier(
        expected_issuer=ISSUER,
        expected_audience=AUDIENCE,
        jwks_fetcher=StaticJwksFetcher(signed.jwks),
        clock=lambda: NOW,
    )
    app = create_frontend_runtime(
        static_root=static_root,
        verifier=verifier,
        base_path="/finance_assistant",
    )

    with TestClient(app) as client:
        health = client.get("/finance_assistant/healthz")
        anonymous = client.get("/finance_assistant/")
        shell = client.get(
            "/finance_assistant/",
            headers={"X-Comfforts-Verified-Identity": signed.assertion()},
        )
        asset = client.get(
            "/finance_assistant/assets/app.js",
            headers={"X-Comfforts-Verified-Identity": signed.assertion()},
        )
        api = client.get(
            "/finance_assistant/api/v1/identity",
            headers={"X-Comfforts-Verified-Identity": signed.assertion()},
        )

    assert health.status_code == 200
    assert anonymous.status_code == 401
    assert anonymous.json() == {
        "error": {
            "code": "PLATFORM_ASSERTION_INVALID",
            "message": "Authenticated application access is unavailable.",
        }
    }
    assert shell.status_code == 200
    assert shell.text == "<main>Finance Assistant</main>"
    assert asset.status_code == 200
    assert api.status_code == 404
