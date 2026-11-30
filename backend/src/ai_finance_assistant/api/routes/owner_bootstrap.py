"""Browser-bound, one-time initial Finance owner bootstrap."""

from __future__ import annotations

import re
from typing import Annotated

from fastapi import APIRouter, Cookie, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from ai_finance_assistant.api.errors import ApiProblem
from ai_finance_assistant.api.services import ApplicationServices
from ai_finance_assistant.contracts.errors import ErrorCategory
from ai_finance_assistant.identity.access import IdentityAccessError
from ai_finance_assistant.identity.models import VerifiedIdentity

router = APIRouter(prefix="/v1/identity", tags=["identity"])

_COOKIE_NAME = "__Secure-aifa-owner-bootstrap"
_BOOTSTRAP_TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{32,128}")
_CONFIRMATION_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Finance owner bootstrap</title></head>
<body><main><h1>Complete Finance owner bootstrap</h1>
<p>This one-time action makes the currently authenticated Platform Member the Finance owner.</p>
<form method="post"><button type="submit">Complete owner bootstrap</button></form>
</main></body></html>"""
_COMPLETED_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Finance owner bootstrap complete</title></head>
<body><main><h1>Finance owner bootstrap complete</h1>
<p>Return to the operator terminal for the bounded readback.</p></main></body></html>"""


def _services(request: Request) -> ApplicationServices:
    """Return the request-scoped service graph initialized by the application lifespan."""

    return request.app.state.services  # type: ignore[no-any-return]


async def _verified_identity(request: Request) -> VerifiedIdentity:
    """Verify the edge assertion while exposing only the generic application access error."""

    try:
        return await _services(request).identity_access.verify_platform_identity(request.headers)
    except IdentityAccessError as error:
        raise ApiProblem(
            error.status_code,
            error.code,
            ErrorCategory.AUTHORIZATION,
            "Authenticated application access is unavailable.",
        ) from error


def _harden(response: Response) -> Response:
    """Prevent bootstrap pages, tokens, and form transitions from being cached or embedded."""

    response.headers["cache-control"] = "no-store"
    response.headers["content-security-policy"] = (
        "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; "
        "base-uri 'none'; frame-ancestors 'none'"
    )
    response.headers["referrer-policy"] = "no-referrer"
    response.headers["x-content-type-options"] = "nosniff"
    return response


def _cookie_path(request: Request) -> str:
    """Bind the one-use HttpOnly cookie to the external Finance bootstrap route only."""

    return f"{request.app.state.settings.base_path}{request.url.path}"


def _canonical_bootstrap_token(token: str) -> str:
    """Return an unchanged canonical token or raise the generic bootstrap refusal.

    Cookie-bound values must be 32-128 ASCII URL-safe characters. The function performs no
    trimming or normalization, so alternate encodings and cookie syntax cannot become aliases for
    the operator-created challenge.
    """

    if _BOOTSTRAP_TOKEN_PATTERN.fullmatch(token) is None:
        raise ApiProblem(
            409,
            "OWNER_BOOTSTRAP_UNAVAILABLE",
            ErrorCategory.CONFLICT,
            "Owner bootstrap is unavailable.",
        )
    return token


def _require_challenge(request: Request, challenge: str) -> None:
    """Validate a pending challenge and collapse syntax, expiry, and mismatch failures."""

    try:
        _services(request).principal_repository.validate_platform_owner_bootstrap_challenge(
            challenge
        )
    except (RuntimeError, ValueError) as error:
        raise ApiProblem(
            409,
            "OWNER_BOOTSTRAP_UNAVAILABLE",
            ErrorCategory.CONFLICT,
            "Owner bootstrap is unavailable.",
        ) from error


@router.get("/bootstrap-owner", response_class=HTMLResponse, include_in_schema=False)
async def confirm_owner_bootstrap(
    request: Request,
    bootstrap_token: Annotated[str | None, Query()] = None,
    aifa_owner_bootstrap: Annotated[
        str | None,
        Cookie(alias=_COOKIE_NAME),
    ] = None,
) -> Response:
    """Exchange a valid query challenge for a route-bound cookie and show confirmation.

    Every request independently verifies the Platform assertion. The first request redirects to a
    clean URL so the challenge is absent from the rendered page; subsequent requests require the
    secure HttpOnly cookie. Invalid state is reported without identity or challenge details.
    """

    await _verified_identity(request)
    if bootstrap_token is not None:
        canonical_token = _canonical_bootstrap_token(bootstrap_token)
        _require_challenge(request, canonical_token)
        clean_path = _cookie_path(request)
        response = RedirectResponse(clean_path, status_code=303)
        response.set_cookie(
            _COOKIE_NAME,
            canonical_token,
            max_age=600,
            secure=True,
            httponly=True,
            samesite="strict",
            path=clean_path,
        )
        return _harden(response)
    if aifa_owner_bootstrap is None:
        raise ApiProblem(
            409,
            "OWNER_BOOTSTRAP_CHALLENGE_REQUIRED",
            ErrorCategory.CONFLICT,
            "Owner bootstrap is unavailable.",
        )
    canonical_token = _canonical_bootstrap_token(aifa_owner_bootstrap)
    _require_challenge(request, canonical_token)
    return _harden(HTMLResponse(_CONFIRMATION_HTML))


@router.post("/bootstrap-owner", response_class=HTMLResponse, include_in_schema=False)
async def complete_owner_bootstrap(
    request: Request,
    aifa_owner_bootstrap: Annotated[
        str | None,
        Cookie(alias=_COOKIE_NAME),
    ] = None,
) -> Response:
    """Atomically consume the browser challenge and create the verified identity as owner.

    The route never accepts an identity from form input. It uses only the independently verified
    Platform assertion, clears the one-use cookie after success, and maps all repository refusal
    cases to a generic conflict response.
    """

    identity = await _verified_identity(request)
    if aifa_owner_bootstrap is None:
        raise ApiProblem(
            409,
            "OWNER_BOOTSTRAP_CHALLENGE_REQUIRED",
            ErrorCategory.CONFLICT,
            "Owner bootstrap is unavailable.",
        )
    canonical_token = _canonical_bootstrap_token(aifa_owner_bootstrap)
    try:
        _services(request).principal_repository.bootstrap_platform_owner(
            identity,
            challenge=canonical_token,
        )
    except (RuntimeError, ValueError) as error:
        raise ApiProblem(
            409,
            "OWNER_BOOTSTRAP_UNAVAILABLE",
            ErrorCategory.CONFLICT,
            "Owner bootstrap is unavailable.",
        ) from error
    response = HTMLResponse(_COMPLETED_HTML)
    response.delete_cookie(
        _COOKIE_NAME,
        secure=True,
        httponly=True,
        samesite="strict",
        path=_cookie_path(request),
    )
    return _harden(response)
