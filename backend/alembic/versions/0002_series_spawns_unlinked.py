"""A series' next instance is linked by series_id only, not source_task_id.

``source_task_id`` used to mean two things: a worker's copy pointing at its
master, and a recurring task's next instance pointing at the one it followed.
Code that wanted only copies (colour mirroring, the admin's review badge, the
project board, payments) had to tell the two apart, and some of it didn't, so a
recolour reached next week's instance too. Spawns now carry only
``series_id``. This clears the old link on rows that were spawned: recurring
rows on the same list as the row they point at. Copies always sit on another
list (a person's or a team's), so they keep theirs.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE tasks SET source_task_id = NULL
        WHERE source_task_id IS NOT NULL
          AND recurrence_rule IS NOT NULL
          AND EXISTS (
            SELECT 1 FROM tasks AS prior
            WHERE prior.id = tasks.source_task_id
              AND prior.list_id = tasks.list_id
          )
        """
    )


def downgrade() -> None:
    # The old links can't be rebuilt exactly; series_id still ties each series together.
    pass
