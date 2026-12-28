"""add dataspace_description

Revision ID: c3f5a7b9d1e2
Revises: b8e2c4d6f0a1
Create Date: 2026-12-28 16:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c3f5a7b9d1e2"
down_revision: Union[str, Sequence[str], None] = "b8e2c4d6f0a1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "dataspace_description",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("description", postgresql.JSONB(), nullable=False),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("id = 1", name="single_row"),
    )


def downgrade() -> None:
    op.drop_table("dataspace_description")
