"""Small App Platform-verifying runtime for the Finance React attachment."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from starlette.responses import FileResponse, JSONResponse, PlainTextResponse, Response

from ai_finance_assistant.identity.platform import (
    PLATFORM_IDENTITY_HEADER,
    HttpJwksFetcher,
    InvalidPlatformAssertion,
    PlatformAssertionVerifier,
)


class FrontendRuntimeSettings(BaseSettings):
    """Non-secret configuration for the independently verifying frontend target."""

    model_config = SettingsConfigDict(env_prefix="AIFA_", extra="ignore")

    base_path: str = Field(default="/finance_assistant", pattern=r"^/[A-Za-z0-9_-]+$")
    app_platform_issuer: str = Field(min_length=1, max_length=512)
    app_platform_audience: str = Field(min_length=1, max_length=512)
    app_platform_jwks_uri: str = Field(min_length=1, max_length=512)
    frontend_static_root: Path = Path("/app/frontend")

    @model_validator(mode="after")
    def validate_platform_identity(self) -> FrontendRuntimeSettings:
        issuer = urlsplit(self.app_platform_issuer)
        jwks = urlsplit(self.app_platform_jwks_uri)
        if (
            issuer.scheme != "https"
            or not issuer.netloc
            or issuer.username is not None
            or issuer.password is not None
            or issuer.path != "/_platform"
            or issuer.query
            or issuer.fragment
            or jwks.scheme != "https"
            or jwks.netloc != issuer.netloc
            or jwks.username is not None
            or jwks.password is not None
            or jwks.path != "/.well-known/jwks.json"
            or jwks.query
            or jwks.fragment
        ):
            raise ValueError("App Platform identity endpoints must use one exact HTTPS origin")
        if self.app_platform_audience != ("urn:comfforts:app-platform:audience:finance-assistant"):
            raise ValueError("App Platform identity requires the Finance application audience")
        return self


def create_frontend_runtime(
    *,
    static_root: Path,
    verifier: PlatformAssertionVerifier,
    base_path: str,
) -> FastAPI:
    """Build the protected static runtime around one shared assertion verifier."""

    root = static_root.resolve()
    index = root / "index.html"
    if not index.is_file():
        raise ValueError("frontend static root must contain index.html")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    health_path = f"{base_path}/healthz"

    @app.middleware("http")
    async def verify_platform_identity(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if request.url.path == health_path:
            return await call_next(request)
        if request.url.path != base_path and not request.url.path.startswith(f"{base_path}/"):
            return JSONResponse(status_code=404, content={"detail": "Not Found"})
        assertion = request.headers.get(PLATFORM_IDENTITY_HEADER)
        try:
            await verifier.verify(assertion)
        except InvalidPlatformAssertion:
            return JSONResponse(
                status_code=401,
                content={
                    "error": {
                        "code": "PLATFORM_ASSERTION_INVALID",
                        "message": "Authenticated application access is unavailable.",
                    }
                },
            )
        return await call_next(request)

    @app.get(health_path, include_in_schema=False)
    async def health() -> PlainTextResponse:
        return PlainTextResponse("ok\n")

    @app.get(base_path, include_in_schema=False)
    @app.get(f"{base_path}/{{requested_path:path}}", include_in_schema=False)
    async def static_content(requested_path: str = "") -> Response:
        if requested_path == "api" or requested_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "Not Found"})
        candidate = (root / requested_path).resolve()
        try:
            candidate.relative_to(root)
        except ValueError:
            return JSONResponse(status_code=404, content={"detail": "Not Found"})
        selected = candidate if candidate.is_file() else index
        return FileResponse(selected)

    return app


def create_live_frontend_runtime() -> FastAPI:
    """Create the immutable Cloud Run frontend process from non-secret environment values."""

    settings = FrontendRuntimeSettings()
    verifier = PlatformAssertionVerifier(
        expected_issuer=settings.app_platform_issuer,
        expected_audience=settings.app_platform_audience,
        jwks_fetcher=HttpJwksFetcher(settings.app_platform_jwks_uri),
        clock=lambda: datetime.now(UTC),
    )
    return create_frontend_runtime(
        static_root=settings.frontend_static_root,
        verifier=verifier,
        base_path=settings.base_path,
    )
