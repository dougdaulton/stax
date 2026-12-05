"""Application factory: Stax on the sane-core substrate.

``create_sane_app`` builds the app (logging, request ids, security headers,
CSRF origin check, locale, rate limits, the error envelope) and Sane's own
routes, sign-in among them: ``/api/v1/auth/*`` (session cookie, providers,
logout, Google and emailed-link sign-in). Stax adds its routers through
``extra_routers``; they mount first, so where a path is in both
(``/api/v1/health``) Stax's answers. Stax's tables live in the ``stax`` schema
beside Sane's.

Who may use Stax is the household's people (``deps.current_user``); the
captain role is registered with Sane here (app/roles.py).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI
from fastapi.responses import JSONResponse
from sane_core.i18n import add_catalog
from sane_core.main import create_sane_app
from sane_core.plugins.builtin.oauth_connect import oauth as sane_oauth
from sane_core.security.ratelimit import rate_limit
from sqlalchemy import text

from .. import __version__
from ..adapters.sql.connections import seed_from_env
from ..adapters.sql.demo_reset import nightly_resets, parse_reset_at, reset_demo
from ..adapters.sql.demo_seed import seed_demo
from ..config import Settings, get_settings
from ..domain.secrets import SecretBox
from ..roles import register_roles
from .container import Container
from .errors import install_error_handlers
from .v1 import assistant, auth, crew, people, projects, tasks

log = logging.getLogger("stax")

# Stax's own strings (``stax.*`` keys), one .po file per language; see
# docs/TRANSLATIONS.md.
LOCALES = Path(__file__).resolve().parent.parent / "locales"


# Sane's own callback path, kept so an empty OAUTH_CALLBACK_PATH restores it.
SANE_CALLBACK_PATH = sane_oauth.CALLBACK_PATH


def _use_callback_path(settings: Settings) -> str:
    """Point Sane's Google sign-in at Stax's registered callback path.

    The Google client was registered with ``/api/auth/callback/google`` (the
    path Auth.js used). Sane builds the ``redirect_uri`` it sends Google from
    ``oauth.CALLBACK_PATH``, so setting it here keeps that registration
    working; the same handler is mounted at that path below.
    """
    path = settings.oauth_callback_path or SANE_CALLBACK_PATH
    sane_oauth.CALLBACK_PATH = path
    return path


def create_app(settings: Settings | None = None, **overrides: object) -> FastAPI:
    """Build the app. ``overrides`` swap container parts (feeds, db) in tests."""
    settings = settings or get_settings()
    container = Container.build(settings, **overrides)
    register_roles()
    # Loading again (each test app) just replaces Stax's strings.
    add_catalog(LOCALES, domain="stax")

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        # Runs inside sane-core's lifespan (FastAPI merges a router's lifespan
        # into the app's).
        if not settings.demo:
            # The demo's assistant is a script and never holds a key.
            await seed_from_env(
                container.db,
                settings.anthropic_api_key,
                SecretBox.from_env(settings.encryption_key, settings.auth_secret),
            )
        if settings.demo:
            async for s in container.db.session():
                if await seed_demo(
                    s,
                    tenant_id=await container.group_id(),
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
                        tenant_id=await container.group_id(),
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

    v1 = APIRouter(prefix="/api/v1", lifespan=lifespan)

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

    routers = [v1]
    path = _use_callback_path(settings)
    if path != SANE_CALLBACK_PATH:
        callback = APIRouter()
        callback.add_api_route(
            path,
            sane_oauth.callback,
            methods=["GET"],
            include_in_schema=False,
            dependencies=[Depends(rate_limit("oauth"))],
        )
        routers.append(callback)

    app = create_sane_app(
        title="Stax API",
        description="Stax: household tasks, crew and allowance, on sane-core.",
        extra_routers=routers,
        enable_tenancy=False,
    )
    app.version = __version__
    app.state.container = container
    # After sane-core's handlers, so Stax's envelope wins for its own errors.
    install_error_handlers(app)
    return app
