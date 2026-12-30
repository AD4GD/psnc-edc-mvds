"""Merge the PTF and the data space description heads

Revision ID: e1a6b8c0d2f4
Revises: d0f5a7b9c1e3, c3f5a7b9d1e2

"""

from typing import Sequence, Union

revision: str = "e1a6b8c0d2f4"
down_revision: Union[str, Sequence[str], None] = ("d0f5a7b9c1e3", "c3f5a7b9d1e2")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
