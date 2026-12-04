"""Per-request crew services, built from the shared dependencies."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from ...adapters.sql.chores import SqlChoreRepository
from ...adapters.sql.comments import SqlCommentRepository, SqlMediaRepository
from ...adapters.sql.crew import SqlCrewRepository
from ...adapters.sql.pool import SqlPoolRepository
from ...adapters.standalone.media import LocalMediaFiles, PillowImageProcessor
from ...domain.chores import ChoreService
from ...domain.comments import CommentService
from ...domain.crew import CrewService
from ...domain.media import MediaService
from ...domain.pool import PoolService
from ..deps import Audit, ClockDep, ContainerDep, DbSession, NotifierDep


def crew_service(s: DbSession, clock: ClockDep, audit: Audit, notifier: NotifierDep) -> CrewService:
    return CrewService(SqlCrewRepository(s, clock), clock, audit, notifier)


Crew = Annotated[CrewService, Depends(crew_service)]


def pool_service(
    s: DbSession, clock: ClockDep, audit: Audit, notifier: NotifierDep, crew: Crew
) -> PoolService:
    return PoolService(SqlPoolRepository(s, clock), crew, clock, audit, notifier)


Pool = Annotated[PoolService, Depends(pool_service)]


def chore_service(
    s: DbSession, clock: ClockDep, audit: Audit, notifier: NotifierDep
) -> ChoreService:
    return ChoreService(SqlChoreRepository(s, clock), clock, audit, notifier)


Chores = Annotated[ChoreService, Depends(chore_service)]


def comment_service(
    s: DbSession, clock: ClockDep, audit: Audit, notifier: NotifierDep
) -> CommentService:
    return CommentService(SqlCommentRepository(s), clock, audit, notifier)


Comments = Annotated[CommentService, Depends(comment_service)]


def media_service(c: ContainerDep, s: DbSession, clock: ClockDep, audit: Audit) -> MediaService:
    # Read per request, so the uploads folder follows the settings in force.
    return MediaService(
        SqlMediaRepository(s),
        LocalMediaFiles(c.settings.uploads_dir),
        PillowImageProcessor(),
        clock,
        audit,
    )


Media = Annotated[MediaService, Depends(media_service)]
