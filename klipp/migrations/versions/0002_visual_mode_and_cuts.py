"""visual mode on jobs and text-edit cuts on clips

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-06 10:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("jobs") as batch:
        batch.add_column(
            sa.Column("visual_mode", sa.Boolean(), nullable=False, server_default=sa.false())
        )
    with op.batch_alter_table("clips") as batch:
        batch.add_column(sa.Column("cuts", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("clips") as batch:
        batch.drop_column("cuts")
    with op.batch_alter_table("jobs") as batch:
        batch.drop_column("visual_mode")
