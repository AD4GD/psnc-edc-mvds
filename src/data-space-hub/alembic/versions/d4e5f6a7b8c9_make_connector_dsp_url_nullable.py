"""make connector dsp_url nullable

dsp_url is only required when a connector is registered in the Federated
Catalog (visible_in_catalog). Connectors that stay out of the catalog no
longer need a DSP URL.

Revision ID: d4e5f6a7b8c9
Revises: c7d2f9a41b03
Create Date: 2026-07-20 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "d4e5f6a7b8c9"
down_revision: Union[str, Sequence[str], None] = "c7d2f9a41b03"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column("connector", "dsp_url", existing_type=sa.String(), nullable=True)


def downgrade() -> None:
    """Downgrade schema."""
    # Backfill so the NOT NULL constraint can be re-applied.
    op.execute("UPDATE connector SET dsp_url = '' WHERE dsp_url IS NULL")
    op.alter_column("connector", "dsp_url", existing_type=sa.String(), nullable=False)
