"""add connector table and clean identity profile json

Revision ID: c7d2f9a41b03
Revises: e3f1a2b4c5d6
Create Date: 2026-07-15 00:00:00.000000

"""
import json
import uuid
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "c7d2f9a41b03"
down_revision: Union[str, Sequence[str], None] = "e3f1a2b4c5d6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "connector",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("participant_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("did", sa.String(), nullable=False),
        sa.Column("participant_context_id", sa.String(), nullable=False),
        sa.Column("dsp_url", sa.String(), nullable=False),
        sa.Column("identity_hub_url", sa.String(), nullable=True),
        sa.Column("visible_in_catalog", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()"), nullable=True),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("now()"), nullable=True),
        sa.ForeignKeyConstraint(["participant_id"], ["participant.id"], name=op.f("fk_connector_participant_id_participant")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_connector")),
    )
    op.create_index(op.f("ix_connector_participant_id"), "connector", ["participant_id"], unique=False)

    # Data migration: turn the legacy data_space_components blob into a connector
    # row (connector = DID + participant context ID + DSP URL), and drop the
    # stored identity_hub_api_key (never persist keys).
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT id, data_space_components FROM participant WHERE data_space_components IS NOT NULL")).fetchall()
    for participant_id, dsc in rows:
        if isinstance(dsc, str):
            try:
                dsc = json.loads(dsc)
            except ValueError:
                continue
        if not isinstance(dsc, dict):
            continue

        did = dsc.pop("connector_did", None)
        participant_context_id = dsc.pop("participant_context_id", None)
        dsp_url = dsc.pop("connector_dsp_url", None)
        identity_hub_url = dsc.pop("identity_hub_identity_url", None) or dsc.pop("identity_hub_url", None)
        dsc.pop("identity_hub_api_key", None)

        if did and participant_context_id and dsp_url:
            bind.execute(
                sa.text(
                    "INSERT INTO connector (id, participant_id, name, did, participant_context_id, dsp_url, identity_hub_url, visible_in_catalog) "
                    "VALUES (:id, :participant_id, :name, :did, :participant_context_id, :dsp_url, :identity_hub_url, false)"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "participant_id": participant_id,
                    "name": "default",
                    "did": did,
                    "participant_context_id": participant_context_id,
                    "dsp_url": dsp_url,
                    "identity_hub_url": identity_hub_url,
                },
            )

        bind.execute(
            sa.text("UPDATE participant SET data_space_components = :dsc WHERE id = :id"),
            {"dsc": json.dumps(dsc), "id": participant_id},
        )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_connector_participant_id"), table_name="connector")
    op.drop_table("connector")
