"""merge the connector and participant migration heads

f7a1c2d3e4b5 branched off e3f1a2b4c5d6 while e5f6a7b8c9d0 was already the head, leaving
two heads - `alembic upgrade head`, which is what `make db-upgrade` runs, refuses to start
while both exist. This revision only joins them; it changes no schema.

Revision ID: a7c4e91b2d38
Revises: e5f6a7b8c9d0, f7a1c2d3e4b5
Create Date: 2026-09-20 00:00:00.000000

"""
from typing import Sequence, Union

# revision identifiers, used by Alembic.
revision: str = "a7c4e91b2d38"
down_revision: Union[str, Sequence[str], None] = ("e5f6a7b8c9d0", "f7a1c2d3e4b5")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""


def downgrade() -> None:
    """Downgrade schema."""
