"""The assistant's storage on SQLAlchemy (``core.assistant.AssistantRepository``).

Conversations are tenant-scoped and read through ``scoped()``. Messages have no
tenant columns of their own: they are only ever reached through a conversation
that was, so a message id from another household (or another person's chat)
is simply not found.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ...domain.assistant import Conversation, Message, Role
from ...domain.models import Scope
from .base import scoped
from .common import ensure_team_list
from .tables import AiConversationRow, AiMessageRow, TaskRow


def _conversation(r: AiConversationRow) -> Conversation:
    return Conversation(
        id=r.id,
        owner_user_id=r.owner_user_id,
        title=r.title,
        archived_at=r.archived_at,
        created_at=r.created_at,
        updated_at=r.updated_at,
    )


def _message(r: AiMessageRow) -> Message:
    return Message(
        id=r.id,
        conversation_id=r.conversation_id,
        role=r.role,  # type: ignore[arg-type]
        content=r.content,
        proposal=r.proposal,
        committed_at=r.committed_at,
        created_at=r.created_at,
    )


class SqlAssistantRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.s = session

    # ---- conversations

    async def list_conversations(
        self, scope: Scope, owner_id: str, *, archived: bool
    ) -> list[Conversation]:
        stmt = scoped(
            select(AiConversationRow).where(AiConversationRow.owner_user_id == owner_id),
            AiConversationRow,
            scope,
        )
        if archived:
            stmt = stmt.where(AiConversationRow.archived_at.is_not(None)).order_by(
                AiConversationRow.archived_at.desc(), AiConversationRow.id
            )
        else:
            stmt = stmt.where(AiConversationRow.archived_at.is_(None)).order_by(
                AiConversationRow.updated_at.desc(), AiConversationRow.id
            )
        return [_conversation(r) for r in (await self.s.execute(stmt)).scalars()]

    async def get_conversation(self, scope: Scope, conversation_id: str) -> Conversation | None:
        stmt = scoped(
            select(AiConversationRow).where(AiConversationRow.id == conversation_id),
            AiConversationRow,
            scope,
        )
        row = (
            await self.s.execute(stmt.execution_options(populate_existing=True))
        ).scalar_one_or_none()
        return _conversation(row) if row else None

    async def insert_conversation(
        self, scope: Scope, owner_id: str, title: str, at: datetime
    ) -> Conversation:
        row = AiConversationRow(
            owner_user_id=owner_id,
            title=title,
            created_at=at,
            updated_at=at,
            tenant_id=scope.tenant_id,
            persona_id=scope.persona_id,
        )
        self.s.add(row)
        await self.s.flush()
        return _conversation(row)

    async def update_conversation(
        self, scope: Scope, conversation_id: str, **values: Any
    ) -> Conversation:
        await self.s.execute(
            update(AiConversationRow)
            .where(
                AiConversationRow.id == conversation_id,
                AiConversationRow.tenant_id == scope.tenant_id,
                AiConversationRow.persona_id == scope.persona_id,
            )
            .values(**values)
        )
        found = await self.get_conversation(scope, conversation_id)
        assert found is not None  # the service checked ownership first
        return found

    async def delete_conversation(self, scope: Scope, conversation_id: str) -> None:
        # Messages first: SQLite only cascades with foreign keys switched on.
        await self.s.execute(
            delete(AiMessageRow).where(AiMessageRow.conversation_id == conversation_id)
        )
        await self.s.execute(
            delete(AiConversationRow).where(
                AiConversationRow.id == conversation_id,
                AiConversationRow.tenant_id == scope.tenant_id,
                AiConversationRow.persona_id == scope.persona_id,
            )
        )

    # ---- messages

    async def messages(self, conversation_id: str) -> list[Message]:
        stmt = (
            select(AiMessageRow)
            .where(AiMessageRow.conversation_id == conversation_id)
            .order_by(AiMessageRow.created_at, AiMessageRow.id)
        )
        return [_message(r) for r in (await self.s.execute(stmt)).scalars()]

    async def insert_message(
        self,
        conversation_id: str,
        role: Role,
        content: str,
        proposal: list[dict[str, Any]] | None,
        at: datetime,
    ) -> Message:
        row = AiMessageRow(
            conversation_id=conversation_id,
            role=role,
            content=content,
            proposal=proposal,
            created_at=at,
        )
        self.s.add(row)
        await self.s.flush()
        return _message(row)

    async def get_message(self, scope: Scope, message_id: str) -> tuple[Message, str] | None:
        stmt = scoped(
            select(AiMessageRow, AiConversationRow.owner_user_id)
            .join(AiConversationRow, AiConversationRow.id == AiMessageRow.conversation_id)
            .where(AiMessageRow.id == message_id),
            AiConversationRow,
            scope,
        )
        row = (await self.s.execute(stmt.execution_options(populate_existing=True))).one_or_none()
        return (_message(row[0]), row[1]) if row else None

    async def claim_commit(self, message_id: str, at: datetime) -> bool:
        res = await self.s.execute(
            update(AiMessageRow)
            .where(AiMessageRow.id == message_id, AiMessageRow.committed_at.is_(None))
            .values(committed_at=at)
        )
        return res.rowcount == 1  # type: ignore[attr-defined]

    async def keep(self) -> None:
        await self.s.commit()

    # ---- task placement (captain commits)

    async def ensure_team_list(self, scope: Scope, team_id: str, team_name: str) -> str:
        return await ensure_team_list(self.s, scope, team_id, team_name)

    async def set_assignee(
        self, scope: Scope, task_id: str, user_id: str | None, team_id: str | None
    ) -> None:
        await self.s.execute(
            update(TaskRow)
            .where(
                TaskRow.id == task_id,
                TaskRow.tenant_id == scope.tenant_id,
                TaskRow.persona_id == scope.persona_id,
            )
            .values(assigned_to_user_id=user_id, assigned_team_id=team_id)
        )
