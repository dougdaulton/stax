"""The assistant's model port on the official Anthropic SDK (``core.assistant.AssistantModel``).

The key and model come from ``AiConfig`` on every call (the key is the
household's Sane Connection), so a key saved or cleared on Settings applies to
the next message without a restart. The key never leaves this module: errors are
turned into ``UpstreamError`` with a fixed message, and logs carry only the
status and request id.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from typing import Any

import anthropic

from ...domain.ai_settings import AiConfig
from ...domain.assistant import (
    NOT_SET_UP,
    AssistantNotConfigured,
    ChatTurn,
    ModelReply,
    ToolCall,
)
from ...domain.errors import UpstreamError

log = logging.getLogger("stax.assistant")

# What the screen shows when the model call fails, whatever the cause.
COULD_NOT_RESPOND = "Claude couldn't respond just now — try again in a moment"
COULD_NOT_RESPOND_KEY = "stax.error.assistant_could_not_respond"
# One chat turn; the SDK's ten-minute default would leave the page hanging.
TIMEOUT_SECONDS = 120.0


class AnthropicAssistantModel:
    def __init__(self, config: AiConfig) -> None:
        self.config = config

    async def configured(self) -> bool:
        return await self.config.configured()

    async def respond(
        self,
        *,
        system: str,
        tools: Sequence[Mapping[str, Any]],
        messages: Sequence[ChatTurn],
        max_tokens: int,
    ) -> ModelReply:
        key = await self.config.key()
        if not key:
            raise AssistantNotConfigured(NOT_SET_UP, key="stax.error.assistant_not_set_up")
        model = await self.config.model()
        try:
            async with anthropic.AsyncAnthropic(api_key=key, timeout=TIMEOUT_SECONDS) as client:
                res = await client.messages.create(
                    model=model,
                    max_tokens=max_tokens,
                    system=system,
                    tools=[dict(t) for t in tools],  # type: ignore[misc]
                    messages=[{"role": m.role, "content": m.content} for m in messages],
                )
        except anthropic.AuthenticationError as exc:
            log.warning("anthropic rejected the key (status %s)", exc.status_code)
            raise UpstreamError(
                COULD_NOT_RESPOND,
                key=COULD_NOT_RESPOND_KEY,
                hint="Check the Anthropic key in Settings",
                hint_key="stax.hint.check_ai_key",
            ) from None
        except anthropic.NotFoundError as exc:
            log.warning("anthropic model not found: %s (status %s)", model, exc.status_code)
            raise UpstreamError(
                COULD_NOT_RESPOND,
                key=COULD_NOT_RESPOND_KEY,
                hint="Check the model name in Settings",
                hint_key="stax.hint.check_ai_model",
            ) from None
        except anthropic.RateLimitError:
            log.warning("anthropic rate limited the assistant")
            raise UpstreamError(COULD_NOT_RESPOND, key=COULD_NOT_RESPOND_KEY) from None
        except anthropic.APIStatusError as exc:
            log.warning(
                "anthropic call failed (status %s, request %s)",
                exc.status_code,
                exc.request_id,
            )
            raise UpstreamError(COULD_NOT_RESPOND, key=COULD_NOT_RESPOND_KEY) from None
        except anthropic.APIConnectionError as exc:
            log.warning("anthropic unreachable: %s", type(exc).__name__)
            raise UpstreamError(COULD_NOT_RESPOND, key=COULD_NOT_RESPOND_KEY) from None

        text = ""
        calls: list[ToolCall] = []
        for block in res.content:
            # Thinking blocks (models that think by default) are not part of the chat.
            if block.type == "text":
                text += block.text
            elif block.type == "tool_use":
                calls.append(ToolCall(name=block.name, input=block.input))
        return ModelReply(text=text, tool_calls=calls)
