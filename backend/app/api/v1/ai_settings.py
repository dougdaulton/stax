"""Settings: the Anthropic key card (included by projects.py).

``AiConfigDep`` is also what the assistant uses to get the key and model.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from ...adapters.sql.instance_settings import SqlSettingsStore
from ...domain.ai_settings import AiConfig
from ...domain.errors import Forbidden
from ...domain.secrets import SecretBox
from ..deps import Audit, ClockDep, ContainerDep, CurrentUser, DbSession, TenantScope
from ..schemas import ApiModel, Ok

router = APIRouter(tags=["settings"])

# The demo's assistant is a script (adapters/standalone/scripted_assistant.py):
# it never calls Claude, so a key typed into the public demo is refused, not kept.
DEMO_NO_KEYS = "The demo's assistant is a script and doesn't use a key"


def ai_config(c: ContainerDep, s: DbSession, clock: ClockDep, audit: Audit) -> AiConfig:
    st = c.settings
    return AiConfig(
        SqlSettingsStore(s),
        SecretBox.from_env(st.encryption_key, st.auth_secret),
        env_key=st.anthropic_api_key,
        env_model=st.anthropic_model,
        clock=clock,
        audit=audit,
    )


AiConfigDep = Annotated[AiConfig, Depends(ai_config)]


class AiStatusOut(ApiModel):
    """Where the key comes from and the model. Never the key itself."""

    source: str
    model: str
    can_store_in_app: bool


class AiConfiguredOut(ApiModel):
    configured: bool


class AiKeyIn(ApiModel):
    key: str = ""
    model: str | None = None


@router.get("/settings/ai", response_model=AiStatusOut)
async def ai_status(user: CurrentUser, cfg: AiConfigDep) -> AiStatusOut:
    return AiStatusOut.model_validate(await cfg.status(user))


@router.get("/settings/ai/configured", response_model=AiConfiguredOut)
async def ai_configured(user: CurrentUser, cfg: AiConfigDep, c: ContainerDep) -> AiConfiguredOut:
    """Whether the assistant is usable: a key (env, or a saved one that decrypts), or the demo."""
    return AiConfiguredOut(configured=c.settings.demo or await cfg.configured())


@router.put("/settings/ai", response_model=Ok)
async def save_key(
    body: AiKeyIn, user: CurrentUser, scope: TenantScope, cfg: AiConfigDep, c: ContainerDep
) -> Ok:
    if c.settings.demo:
        raise Forbidden(DEMO_NO_KEYS, key="stax.error.ai_demo_no_key")
    await cfg.save(scope, user, body.key, body.model)
    return Ok()


@router.delete("/settings/ai", response_model=Ok)
async def clear_key(user: CurrentUser, scope: TenantScope, cfg: AiConfigDep) -> Ok:
    await cfg.clear(scope, user)
    return Ok()
