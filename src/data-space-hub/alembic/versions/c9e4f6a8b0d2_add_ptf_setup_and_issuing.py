"""add set-up, issuing and external issuers to the ptf_ tables

Revision ID: c9e4f6a8b0d2
Revises: b8d3e5f7a9c1
Create Date: 2026-12-28 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "c9e4f6a8b0d2"
down_revision: Union[str, Sequence[str], None] = "b8d3e5f7a9c1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TZ = sa.DateTime(timezone=True)
CREDENTIAL_FK = "fk_ptf_application_credential_id_ptf_credential"


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("ptf_participant", sa.Column("last_conformance", postgresql.JSONB(), nullable=True))

    op.add_column("ptf_application", sa.Column("setup", postgresql.JSONB(), nullable=True))
    op.add_column("ptf_application", sa.Column("did_verified_at", TZ, nullable=True))
    op.add_column("ptf_application", sa.Column("credential_id", sa.Uuid(), nullable=True))
    op.add_column("ptf_application", sa.Column("conformance", postgresql.JSONB(), nullable=True))
    op.add_column("ptf_application", sa.Column("activated_at", TZ, nullable=True))
    op.create_foreign_key(CREDENTIAL_FK, "ptf_application", "ptf_credential", ["credential_id"], ["id"])

    op.create_table(
        "ptf_did_challenge",
        sa.Column("application_id", sa.Uuid(), nullable=False),
        sa.Column("did", sa.String(500), nullable=False),
        sa.Column("challenge", sa.String(100), nullable=False),
        sa.Column("expires_at", TZ, nullable=False),
        sa.PrimaryKeyConstraint("application_id", name="pk_ptf_did_challenge"),
        sa.ForeignKeyConstraint(
            ["application_id"], ["ptf_application.id"], ondelete="CASCADE", name="fk_ptf_did_challenge_application_id_ptf_application"
        ),
    )

    op.add_column("ptf_status_list", sa.Column("jwt", sa.Text(), nullable=True))
    op.add_column("ptf_status_list", sa.Column("legacy_jwt", sa.Text(), nullable=True))

    op.add_column("ptf_credential", sa.Column("jwt", sa.Text(), nullable=True))
    op.add_column("ptf_credential", sa.Column("holder_pid", sa.String(255), nullable=True))
    op.add_column("ptf_credential", sa.Column("delivery_attempted_at", TZ, nullable=True))

    op.create_table(
        "ptf_external_issuer",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("did", sa.String(500), nullable=False),
        sa.Column("name", sa.String(500), nullable=False),
        sa.Column("credential_types", postgresql.JSONB(), nullable=False),
        sa.Column("population", sa.Text(), nullable=False),
        sa.Column("valid_from", TZ, nullable=False),
        sa.Column("valid_until", TZ, nullable=False),
        sa.Column("added_by_user_id", sa.String(255), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_ptf_external_issuer"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("ptf_external_issuer")
    for column in ("delivery_attempted_at", "holder_pid", "jwt"):
        op.drop_column("ptf_credential", column)
    for column in ("legacy_jwt", "jwt"):
        op.drop_column("ptf_status_list", column)
    op.drop_table("ptf_did_challenge")
    op.drop_constraint(CREDENTIAL_FK, "ptf_application", type_="foreignkey")
    for column in ("activated_at", "conformance", "credential_id", "did_verified_at", "setup"):
        op.drop_column("ptf_application", column)
    op.drop_column("ptf_participant", "last_conformance")
