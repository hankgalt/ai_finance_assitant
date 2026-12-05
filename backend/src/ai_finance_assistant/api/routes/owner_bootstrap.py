"""Browser-bound, one-time initial Finance owner bootstrap."""

from __future__ import annotations

import re
from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.responses import HTMLResponse, Response

from ai_finance_assistant.api.errors import ApiProblem
from ai_finance_assistant.api.services import ApplicationServices
from ai_finance_assistant.contracts.errors import ErrorCategory
from ai_finance_assistant.identity.access import IdentityAccessError
from ai_finance_assistant.identity.models import VerifiedIdentity

router = APIRouter(prefix="/v1/identity", tags=["identity"])

_BOOTSTRAP_TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{32,128}")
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


def _canonical_bootstrap_token(token: str) -> str:
    """Return an unchanged URL-safe token or raise the generic bootstrap refusal."""

    if _BOOTSTRAP_TOKEN_PATTERN.fullmatch(token) is None:
        raise ApiProblem(
            409,
            "OWNER_BOOTSTRAP_UNAVAILABLE",
            ErrorCategory.CONFLICT,
            "Owner bootstrap is unavailable.",
        )
    return token


@router.get("/bootstrap-owner", response_class=HTMLResponse, include_in_schema=False)
async def confirm_owner_bootstrap(
    request: Request,
    bootstrap_token: Annotated[str | None, Query()] = None,
) -> Response:
    """Consume one operator-armed challenge for the independently verified Platform identity."""

    identity = await _verified_identity(request)
    if bootstrap_token is None:
        raise ApiProblem(
            409,
            "OWNER_BOOTSTRAP_CHALLENGE_REQUIRED",
            ErrorCategory.CONFLICT,
            "Owner bootstrap is unavailable.",
        )
    canonical_token = _canonical_bootstrap_token(bootstrap_token)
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
    return _harden(HTMLResponse(_COMPLETED_HTML))
