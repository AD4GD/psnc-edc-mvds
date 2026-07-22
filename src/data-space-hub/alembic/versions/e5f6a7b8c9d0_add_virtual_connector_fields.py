"""add virtual-connector self-registration fields to connector

Tracks participant contexts the hub provisioned in the shared virtual connector
(is_virtual), the connector's generated @id (connector_ctx_id, for offboarding),
the STS secret alias, and the created Keycloak user. The connector password is
emailed, never stored.

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-07-20 00:00:01.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "e5f6a7b8c9d0"
down_revision: Union[str, Sequence[str], None] = "d4e5f6a7b8c9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("connector", sa.Column("is_virtual", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("connector", sa.Column("connector_ctx_id", sa.String(), nullable=True))
    op.add_column("connector", sa.Column("sts_secret_alias", sa.String(), nullable=True))
    op.add_column("connector", sa.Column("keycloak_user_id", sa.String(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("connector", "keycloak_user_id")
    op.drop_column("connector", "sts_secret_alias")
    op.drop_column("connector", "connector_ctx_id")
    op.drop_column("connector", "is_virtual")
