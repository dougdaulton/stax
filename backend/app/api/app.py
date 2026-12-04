"""Application factory."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text
from starlette.middleware.sessions import SessionMiddleware

from .. import __version__
from ..adapters.sql.demo_reset import nightly_resets, parse_reset_at, reset_demo
from ..adapters.sql.demo_seed import seed_demo
from ..config import Settings, get_settings
from .container import Container
from .errors import install_error_handlers
from .v1 import assistant, auth, crew, people, projects, tasks

log = logging.getLogger("stax")


def _oauth(settings: Settings) -> OAuth | None:
    if not settings.google_enabled:
        return None
    oauth = OAuth()
    oauth.register(
        "google",
        client_id=settings.auth_google_id,
        client_secret=settings.auth_google_secret,
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email profile"},
    )
    return oauth


def create_app(settings: Settings | None = None, **overrides: object) -> FastAPI:
    """Build the app. ``overrides`` swap container parts (feeds, db) in tests."""
    settings = settings or get_settings()
    container = Container.build(settings, **overrides)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if settings.demo:
            async for s in container.db.session():
                if await seed_demo(
                    s,
                    tenant_id=settings.stax_tenant_id,
                    persona_id=settings.stax_persona_id,
                    clock=container.clock,
                ):
                    log.info("demo data seeded")
        resets: asyncio.Task[None] | None = None
        reset_at = parse_reset_at(settings.demo_reset_at) if settings.demo else None
        if reset_at is not None:

            async def run_reset() -> None:
                async for s in container.db.session():
                    await reset_demo(
                        s,
                        tenant_id=settings.stax_tenant_id,
                        persona_id=settings.stax_persona_id,
                        clock=container.clock,
                        uploads_dir=settings.uploads_dir,
                    )

            resets = asyncio.create_task(
                nightly_resets(
                    run_reset,
                    clock=container.clock,
                    at=reset_at,
                    timezone=settings.stax_timezone,
                )
            )
        yield
        if resets is not None:
            resets.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await resets
        await container.close()

    app = FastAPI(
        title="Stax API",
        version=__version__,
        lifespan=lifespan,
        docs_url="/api/v1/docs",
        openapi_url="/api/v1/openapi.json",
    )
    app.state.container = container
    app.state.oauth = _oauth(settings)
    # Holds only the OAuth state + post-login path between redirect and callback.
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.auth_secret,
        session_cookie="stax_oauth",
        max_age=600,
        https_only=settings.cookie_secure,
        same_site="lax",
    )
    install_error_handlers(app)

    v1 = APIRouter(prefix="/api/v1")

    @v1.get("/health", tags=["meta"])
    async def health() -> JSONResponse:
        """Health check at sane-core's path: the API is up and can reach its database."""
        try:
            async with container.db.engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
        except Exception:
            log.exception("health check: database unreachable")
            return JSONResponse(
                {"status": "error", "database": "unreachable", "version": __version__},
                status_code=503,
            )
        return JSONResponse({"status": "ok", "version": __version__})

    for module in (auth, tasks, people, crew, projects, assistant):
        v1.include_router(module.router)
    app.include_router(v1)
    # The Google client was registered with Auth.js's callback path; keep it working.
    app.add_api_route(
        settings.google_redirect_path,
        auth.google_callback,
        methods=["GET"],
        include_in_schema=False,
    )
    return app
