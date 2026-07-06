"""add is_external to participant

Revision ID: f7a1c2d3e4b5
Revises: e3f1a2b4c5d6
Create Date: 2026-07-06 00:00:00.000000

Adds a nullable is_external boolean (server_default false) to the participant
table. It marks accounts that authenticated via an external identity provider
(e.g. the Participants Registry, brokered into the dataspace realm) and were
auto-provisioned rather than fully onboarded. Existing rows default to false.

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f7a1c2d3e4b5"
down_revision: Union[str, Sequence[str], None] = "e3f1a2b4c5d6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "participant",
        sa.Column("is_external", sa.Boolean(), nullable=True, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("participant", "is_external")
