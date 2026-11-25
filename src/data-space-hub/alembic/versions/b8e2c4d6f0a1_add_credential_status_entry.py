"""add credential_status_entry (revocation status list)

Revision ID: b8e2c4d6f0a1
Revises: a7c4e91b2d38
Create Date: 2026-11-25 12:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b8e2c4d6f0a1"
down_revision: Union[str, Sequence[str], None] = "a7c4e91b2d38"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "credential_status_entry",
        sa.Column("status_index", sa.Integer(), sa.Identity(start=0, minvalue=0), primary_key=True),
        sa.Column("credential_id", postgresql.UUID(as_uuid=True), nullable=False, unique=True),
        sa.Column("credential_type", sa.String(), nullable=False),
        sa.Column("holder_did", sa.String(), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("revoked_at", sa.TIMESTAMP(timezone=True), nullable=True),
    )
    op.create_index("ix_credential_status_entry_holder_did", "credential_status_entry", ["holder_did"])


def downgrade() -> None:
    op.drop_index("ix_credential_status_entry_holder_did", table_name="credential_status_entry")
    op.drop_table("credential_status_entry")
