"""Independent App Platform Verified Identity Context verification."""

from __future__ import annotations

import asyncio
import base64
import binascii
import json
import re
from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Any, Protocol
from urllib.parse import urlsplit

import httpx
import jwt

from ai_finance_assistant.identity.models import VerifiedIdentity

PLATFORM_IDENTITY_HEADER = "x-comfforts-verified-identity"
PLATFORM_IDENTITY_CONTRACT_VERSION = 2
ASSERTION_LIFETIME_SECONDS = 60
ASSERTION_CLOCK_SKEW_SECONDS = 30
JWKS_CACHE_SECONDS = 15 * 60
MAX_ASSERTION_BYTES = 4_096
MAX_JWKS_KEYS = 3
MAX_JWKS_BYTES = 65_536
MAX_CONTRACT_TIMESTAMP = 253_402_300_799
_KEY_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_SUBJECT = re.compile(r"^[^\s\x00-\x1F\x7F]+$")
_CORRELATION_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_PAYLOAD_KEYS = {
    "audience",
    "contract_version",
    "correlation_id",
    "expires_at",
    "issued_at",
    "issuer",
    "platform_member",
    "subject",
}
_JWK_KEYS = {"alg", "crv", "kid", "kty", "use", "x", "y"}


class JwksFetcher(Protocol):
    """Retrieve one bounded App Platform public-key document."""

    async def fetch(self) -> dict[str, Any]: ...


class InvalidPlatformAssertion(ValueError):
    """The App Platform assertion failed closed with a stable internal code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class HttpJwksFetcher:
    """Fetch an exact bounded App Platform JWKS document without redirects."""

    def __init__(self, jwks_uri: str) -> None:
        parsed = urlsplit(jwks_uri)
        if (
            parsed.scheme != "https"
            or not parsed.netloc
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path != "/.well-known/jwks.json"
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("JWKS URI must be an exact HTTPS App Platform endpoint")
        self._jwks_uri = jwks_uri

    async def fetch(self) -> dict[str, Any]:
        async with (
            httpx.AsyncClient(follow_redirects=False, timeout=5.0) as client,
            client.stream("GET", self._jwks_uri) as response,
        ):
            response.raise_for_status()
            if str(response.url) != self._jwks_uri or response.is_redirect:
                raise RuntimeError("verification key redirect is forbidden")
            payload = bytearray()
            async for chunk in response.aiter_bytes():
                payload.extend(chunk)
                if len(payload) > MAX_JWKS_BYTES:
                    raise RuntimeError("verification key response is too large")

        def reject_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
            result: dict[str, Any] = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError("duplicate JWKS key")
                result[key] = value
            return result

        document = json.loads(
            payload.decode("utf-8"),
            object_pairs_hook=reject_duplicates,
        )
        if not isinstance(document, dict):
            raise RuntimeError("verification key response is invalid")
        return document


def _canonical_json(value: Mapping[str, Any]) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _decode_segment(value: str) -> bytes:
    if not value or re.fullmatch(r"[A-Za-z0-9_-]+", value) is None:
        raise InvalidPlatformAssertion("assertion_malformed")
    try:
        decoded = base64.b64decode(
            value + "=" * (-len(value) % 4),
            altchars=b"-_",
            validate=True,
        )
    except (binascii.Error, ValueError, TypeError) as error:
        raise InvalidPlatformAssertion("assertion_malformed") from error
    encoded = base64.urlsafe_b64encode(decoded).rstrip(b"=").decode("ascii")
    if encoded != value:
        raise InvalidPlatformAssertion("assertion_malformed")
    return decoded


def _strict_json_object(value: bytes, *, code: str) -> dict[str, Any]:
    try:
        decoded = json.loads(value.decode("utf-8"))
        if not isinstance(decoded, dict) or _canonical_json(decoded) != value:
            raise ValueError("non-canonical JSON object")
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError) as error:
        raise InvalidPlatformAssertion(code) from error
    return decoded


class PlatformAssertionVerifier:
    """Verify assertions for one exact Finance issuer and audience.

    The interface deliberately exposes only assertion verification. Key caching, bounded refresh,
    contract validation and signature selection remain inside the module.
    """

    def __init__(
        self,
        *,
        expected_issuer: str,
        expected_audience: str,
        jwks_fetcher: JwksFetcher,
        clock: Callable[[], datetime],
    ) -> None:
        if not expected_issuer or not expected_audience:
            raise ValueError("platform issuer and audience are required")
        self._expected_issuer = expected_issuer
        self._expected_audience = expected_audience
        self._jwks_fetcher = jwks_fetcher
        self._clock = clock
        self._keys: dict[str, Any] = {}
        self._keys_fetched_at: int | None = None
        self._refresh_lock = asyncio.Lock()

    def _now(self) -> int:
        observed = self._clock()
        if observed.tzinfo is None or observed.utcoffset() is None:
            raise InvalidPlatformAssertion("identity_clock_invalid")
        return int(observed.timestamp())

    async def _refresh_keys(self, now: int) -> None:
        try:
            document = await self._jwks_fetcher.fetch()
            if set(document) != {"keys"} or not isinstance(document["keys"], list):
                raise ValueError("invalid JWKS document")
            if not 1 <= len(document["keys"]) <= MAX_JWKS_KEYS:
                raise ValueError("invalid JWKS document")
            keys: dict[str, Any] = {}
            for item in document["keys"]:
                if not isinstance(item, dict) or set(item) != _JWK_KEYS:
                    raise ValueError("invalid JWKS document")
                key_id = item.get("kid")
                if (
                    not isinstance(key_id, str)
                    or _KEY_ID.fullmatch(key_id) is None
                    or key_id in keys
                    or item.get("alg") != "ES256"
                    or item.get("crv") != "P-256"
                    or item.get("kty") != "EC"
                    or item.get("use") != "sig"
                ):
                    raise ValueError("invalid JWKS document")
                keys[key_id] = jwt.PyJWK.from_dict(item, algorithm="ES256").key
        except Exception as error:
            raise InvalidPlatformAssertion("verification_keys_unavailable") from error
        self._keys = keys
        self._keys_fetched_at = now

    async def _key(self, key_id: str, now: int) -> Any:
        async with self._refresh_lock:
            stale = (
                self._keys_fetched_at is None or now - self._keys_fetched_at >= JWKS_CACHE_SECONDS
            )
            if stale:
                await self._refresh_keys(now)
            key = self._keys.get(key_id)
            if key is None:
                await self._refresh_keys(now)
                key = self._keys.get(key_id)
        if key is None:
            raise InvalidPlatformAssertion("assertion_key_unknown")
        return key

    async def verify(self, assertion: str | None) -> VerifiedIdentity:
        """Return immutable issuer-and-subject identity or fail with a stable refusal code."""

        if assertion is None:
            raise InvalidPlatformAssertion("assertion_missing")
        try:
            assertion_bytes = assertion.encode("ascii")
        except UnicodeEncodeError as error:
            raise InvalidPlatformAssertion("assertion_malformed") from error
        if not assertion_bytes or len(assertion_bytes) > MAX_ASSERTION_BYTES:
            raise InvalidPlatformAssertion("assertion_malformed")
        segments = assertion.split(".")
        if len(segments) != 3:
            raise InvalidPlatformAssertion("assertion_malformed")
        header_bytes, payload_bytes, _ = (_decode_segment(segment) for segment in segments)
        header = _strict_json_object(header_bytes, code="assertion_malformed")
        if (
            set(header) != {"alg", "kid", "typ"}
            or header.get("alg") != "ES256"
            or header.get("typ") != "JWT"
            or not isinstance(header.get("kid"), str)
            or _KEY_ID.fullmatch(header["kid"]) is None
        ):
            raise InvalidPlatformAssertion("assertion_malformed")
        now = self._now()
        key = await self._key(header["kid"], now)
        try:
            jwt.decode(
                assertion,
                key,
                algorithms=["ES256"],
                options={
                    "verify_aud": False,
                    "verify_exp": False,
                    "verify_iat": False,
                    "verify_iss": False,
                    "verify_nbf": False,
                },
            )
        except jwt.PyJWTError as error:
            raise InvalidPlatformAssertion("assertion_signature_invalid") from error
        payload = _strict_json_object(payload_bytes, code="identity_contract_invalid")
        if set(payload) != _PAYLOAD_KEYS:
            raise InvalidPlatformAssertion("identity_contract_invalid")
        version = payload.get("contract_version")
        issued_at = payload.get("issued_at")
        expires_at = payload.get("expires_at")
        issuer = payload.get("issuer")
        subject = payload.get("subject")
        audience = payload.get("audience")
        correlation_id = payload.get("correlation_id")
        if (
            type(version) is not int
            or version != PLATFORM_IDENTITY_CONTRACT_VERSION
            or type(issued_at) is not int
            or not 0 <= issued_at <= MAX_CONTRACT_TIMESTAMP
            or type(expires_at) is not int
            or not 1 <= expires_at <= MAX_CONTRACT_TIMESTAMP
            or not isinstance(issuer, str)
            or not isinstance(subject, str)
            or not 1 <= len(subject) <= 255
            or _SUBJECT.fullmatch(subject) is None
            or not isinstance(audience, str)
            or not isinstance(correlation_id, str)
            or _CORRELATION_ID.fullmatch(correlation_id) is None
            or payload.get("platform_member") is not True
        ):
            raise InvalidPlatformAssertion("identity_contract_invalid")
        if issuer != self._expected_issuer:
            raise InvalidPlatformAssertion("identity_issuer_invalid")
        if audience != self._expected_audience:
            raise InvalidPlatformAssertion("identity_audience_invalid")
        if issued_at > now + ASSERTION_CLOCK_SKEW_SECONDS:
            raise InvalidPlatformAssertion("identity_not_yet_valid")
        if expires_at + ASSERTION_CLOCK_SKEW_SECONDS < now:
            raise InvalidPlatformAssertion("identity_expired")
        if expires_at <= issued_at or expires_at - issued_at > ASSERTION_LIFETIME_SECONDS:
            raise InvalidPlatformAssertion("identity_lifetime_invalid")
        return VerifiedIdentity(issuer=issuer, subject=subject, email=None)
