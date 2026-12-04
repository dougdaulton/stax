"""The AI task assistant (thin: the rules are in domain/assistant.py).

Replaces the old ``app/(app)/assistant/actions.ts`` and ``lib/ai-queries.ts``.
Every route needs an admin or a captain (``AssistantUser``) and a configured
key; the service re-checks both. Another person's chat or message is a 404.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, status

from ...adapters.sql.assistant import SqlAssistantRepository
from ...adapters.sql.tasks import SqlTaskRepository
from ...adapters.standalone.anthropic_client import AnthropicAssistantModel
from ...adapters.standalone.scripted_assistant import ScriptedAssistantModel
from ...domain.assistant import AssistantModel, AssistantService, Conversation, Message
from ..deps import AssistantUser, Audit, ClockDep, ContainerDep, DbSession, TenantScope
from ..schemas import ApiModel, Ok, Timestamp
from .ai_settings import AiConfigDep
from .crew_deps import Crew
from .people import People

router = APIRouter(tags=["assistant"])


def assistant_model(cfg: AiConfigDep, c: ContainerDep) -> AssistantModel:
    """The model port. Tests override this dependency with a fake (no network).

    The public demo always gets the scripted stand-in: it needs no key and a
    page anyone can type into never spends money, even if a key is set.
    """
    if c.settings.demo:
        return ScriptedAssistantModel()
    return AnthropicAssistantModel(cfg)


ModelDep = Annotated[AssistantModel, Depends(assistant_model)]


def assistant_service(
    s: DbSession,
    clock: ClockDep,
    audit: Audit,
    model: ModelDep,
    people: People,
    crew: Crew,
) -> AssistantService:
    return AssistantService(
        SqlAssistantRepository(s),
        model,
        SqlTaskRepository(s, clock),
        people,
        crew,
        clock,
        audit,
    )


Assistant = Annotated[AssistantService, Depends(assistant_service)]

# ---------------------------------------------------------------- shapes


class ConversationOut(ApiModel):
    """``AIConversationDTO``."""

    id: str
    title: str
    created_at: Timestamp
    updated_at: Timestamp


class MessageOut(ApiModel):
    """``AIMessageDTO``. ``proposal`` is the stored camelCase draft, passed through as is."""

    id: str
    role: Literal["user", "assistant"]
    content: str
    proposal: list[dict[str, Any]] | None
    committed_at: Timestamp | None
    created_at: Timestamp


class SentOut(ApiModel):
    user_message: MessageOut
    assistant_message: MessageOut


class RenameIn(ApiModel):
    title: str = ""


class SendIn(ApiModel):
    text: str = ""


class CommitIn(ApiModel):
    """The (possibly edited) batch; omitted means "the stored proposal".

    Kept loose here so the core's checks give the messages the screen shows.
    """

    tasks: list[Any] | None = None


class CommitOut(ApiModel):
    created: int
    assigned: int


def _conversation(c: Conversation) -> ConversationOut:
    return ConversationOut(id=c.id, title=c.title, created_at=c.created_at, updated_at=c.updated_at)


def _message(m: Message) -> MessageOut:
    return MessageOut(
        id=m.id,
        role=m.role,
        content=m.content,
        proposal=m.proposal,
        committed_at=m.committed_at,
        created_at=m.created_at,
    )


# ---------------------------------------------------------------- conversations


@router.get("/assistant/conversations", response_model=list[ConversationOut])
async def list_conversations(
    user: AssistantUser, scope: TenantScope, svc: Assistant
) -> list[ConversationOut]:
    """Active chats, newest-updated first."""
    return [_conversation(c) for c in await svc.conversations(scope, user)]


@router.get("/assistant/conversations/archived", response_model=list[ConversationOut])
async def list_archived(
    user: AssistantUser, scope: TenantScope, svc: Assistant
) -> list[ConversationOut]:
    """Archived chats, most-recently-archived first."""
    return [_conversation(c) for c in await svc.archived(scope, user)]


@router.post(
    "/assistant/conversations",
    response_model=ConversationOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_conversation(
    user: AssistantUser, scope: TenantScope, svc: Assistant
) -> ConversationOut:
    return _conversation(await svc.create(scope, user))


@router.patch("/assistant/conversations/{conversation_id}", response_model=Ok)
async def rename_conversation(
    conversation_id: str, body: RenameIn, user: AssistantUser, scope: TenantScope, svc: Assistant
) -> Ok:
    await svc.rename(scope, user, conversation_id, body.title)
    return Ok()


@router.delete("/assistant/conversations/{conversation_id}", response_model=Ok)
async def delete_conversation(
    conversation_id: str, user: AssistantUser, scope: TenantScope, svc: Assistant
) -> Ok:
    await svc.delete(scope, user, conversation_id)
    return Ok()


@router.post("/assistant/conversations/{conversation_id}/archive", response_model=Ok)
async def archive_conversation(
    conversation_id: str, user: AssistantUser, scope: TenantScope, svc: Assistant
) -> Ok:
    await svc.archive(scope, user, conversation_id)
    return Ok()


@router.post("/assistant/conversations/{conversation_id}/unarchive", response_model=ConversationOut)
async def unarchive_conversation(
    conversation_id: str, user: AssistantUser, scope: TenantScope, svc: Assistant
) -> ConversationOut:
    return _conversation(await svc.unarchive(scope, user, conversation_id))


# ---------------------------------------------------------------- chat


@router.get("/assistant/conversations/{conversation_id}/messages", response_model=list[MessageOut])
async def list_messages(
    conversation_id: str, user: AssistantUser, scope: TenantScope, svc: Assistant
) -> list[MessageOut]:
    """Oldest first."""
    return [_message(m) for m in await svc.messages(scope, user, conversation_id)]


@router.post("/assistant/conversations/{conversation_id}/messages", response_model=SentOut)
async def send_message(
    conversation_id: str, body: SendIn, user: AssistantUser, scope: TenantScope, svc: Assistant
) -> SentOut:
    """Store the user's turn, run one model turn, store the reply (with any draft batch)."""
    turn = await svc.send(scope, user, conversation_id, body.text)
    return SentOut(
        user_message=_message(turn.user_message),
        assistant_message=_message(turn.assistant_message),
    )


@router.post("/assistant/messages/{message_id}/commit", response_model=CommitOut)
async def commit_proposal(
    message_id: str, body: CommitIn, user: AssistantUser, scope: TenantScope, svc: Assistant
) -> CommitOut:
    """Create the batch's tasks (and assignments) once; a second commit is refused."""
    res = await svc.commit(scope, user, message_id, body.tasks)
    return CommitOut(created=res.created, assigned=res.assigned)
