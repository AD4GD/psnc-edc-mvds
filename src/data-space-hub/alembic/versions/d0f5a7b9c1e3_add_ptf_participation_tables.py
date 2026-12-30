"""add participation, measures, delegation and access authorization to the ptf_ tables

Revision ID: d0f5a7b9c1e3
Revises: c9e4f6a8b0d2
Create Date: 2026-12-28 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "d0f5a7b9c1e3"
down_revision: Union[str, Sequence[str], None] = "c9e4f6a8b0d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TZ = sa.DateTime(timezone=True)
PARTICIPANT = "ptf_participant"


def _column(name: str, type_: sa.types.TypeEngine, nullable: bool = False) -> sa.Column:
    return sa.Column(name, type_, nullable=nullable)


def _user(name: str, nullable: bool = False) -> sa.Column:
    return _column(name, sa.String(255), nullable)


def _table(name: str, *columns: sa.Column, references: dict[str, str], indexes: tuple[str, ...] = (), id_type: sa.types.TypeEngine = sa.Uuid()) -> None:
    op.create_table(
        name,
        sa.Column("id", id_type, nullable=False),
        *columns,
        sa.PrimaryKeyConstraint("id", name=f"pk_{name}"),
        *(sa.ForeignKeyConstraint([column], [f"{table}.id"], name=f"fk_{name}_{column}_{table}") for column, table in references.items()),
    )
    for column in indexes:
        op.create_index(f"ix_{name}_{column}", name, [column])


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(PARTICIPANT, _column("access_mechanism", sa.String(20), nullable=True))
    op.add_column(PARTICIPANT, _column("withdrawal_requested_at", TZ, nullable=True))
    op.add_column(PARTICIPANT, _column("withdrawal_effective_at", TZ, nullable=True))
    op.add_column(PARTICIPANT, _column("withdrawal_reason", sa.Text(), nullable=True))
    op.add_column("ptf_admission_check", _column("substantial_evidence", sa.String(30), nullable=True))
    op.drop_constraint("uq_ptf_participant_did", PARTICIPANT, type_="unique")
    op.create_index(
        "uq_ptf_participant_current_did", PARTICIPANT, ["did"], unique=True, postgresql_where=sa.text("status NOT IN ('withdrawn', 'excluded')")
    )

    op.create_table(
        "ptf_catalogue_entry",
        _column("participant_id", sa.Uuid()),
        _column("did", sa.String(500), nullable=True),
        _column("dsp_endpoint", sa.String(1000), nullable=True),
        sa.PrimaryKeyConstraint("participant_id", name="pk_ptf_catalogue_entry"),
        sa.ForeignKeyConstraint(["participant_id"], [f"{PARTICIPANT}.id"], name="fk_ptf_catalogue_entry_participant_id_ptf_participant"),
    )
    _table(
        "ptf_recognition",
        _column("name", sa.String(500)),
        _column("data_space_id", sa.String(200)),
        _column("governing_authority", sa.String(500)),
        _column("issuers", postgresql.JSONB()),
        _column("mutual", sa.Boolean()),
        _column("notice_hours", sa.Integer()),
        _column("prerequisites", postgresql.JSONB()),
        _column("valid_until", TZ),
        _column("status", sa.String(20)),
        _column("activated_at", TZ, nullable=True),
        _column("ended_at", TZ, nullable=True),
        _column("ended_reason", sa.Text(), nullable=True),
        _user("created_by_user_id"),
        sa.Column("created_at", TZ, server_default=sa.func.now(), nullable=False),
        references={},
    )
    _table(
        "ptf_change_request",
        _column("participant_id", sa.Uuid()),
        _column("changes", postgresql.JSONB()),
        _column("previous", postgresql.JSONB()),
        _column("requested_at", TZ),
        _user("requested_by_user_id"),
        _column("status", sa.String(10)),
        _column("decided_at", TZ, nullable=True),
        _user("decided_by_user_id", nullable=True),
        _column("reason", sa.Text(), nullable=True),
        _column("new_credential_id", sa.Uuid(), nullable=True),
        _column("did_proof", sa.Text(), nullable=True),
        references={"participant_id": PARTICIPANT, "new_credential_id": "ptf_credential"},
        indexes=("participant_id", "status"),
    )
    _table(
        "ptf_measure",
        _column("participant_id", sa.Uuid()),
        _column("type", sa.String(20)),
        _column("state", sa.String(20)),
        _column("breach", sa.Text()),
        _column("created_at", TZ),
        _column("created_by", sa.String(500)),
        _user("created_by_user_id"),
        _column("notified_at", TZ, nullable=True),
        _column("decided_by", sa.String(20)),
        _column("remedy_until", TZ, nullable=True),
        _column("emergency", sa.Boolean(), nullable=True),
        _column("closed_at", TZ, nullable=True),
        _user("closed_by_user_id", nullable=True),
        _column("outcome", sa.Text(), nullable=True),
        _column("appeal_due_by", TZ, nullable=True),
        _column("appeal_grounds", sa.Text(), nullable=True),
        _column("appeal_filed_at", TZ, nullable=True),
        _column("appeal_outcome", sa.String(20), nullable=True),
        _column("appeal_reason", sa.Text(), nullable=True),
        _column("appeal_decided_at", TZ, nullable=True),
        _user("appeal_decided_by_user_id", nullable=True),
        references={"participant_id": PARTICIPANT},
        indexes=("participant_id", "state"),
    )
    op.create_table(
        "ptf_statement",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        _column("measure_id", sa.Uuid()),
        _column("by", sa.String(20)),
        _column("author", sa.String(500)),
        _user("author_user_id"),
        _column("text", sa.Text()),
        _column("at", TZ),
        sa.PrimaryKeyConstraint("id", name="pk_ptf_statement"),
        sa.ForeignKeyConstraint(["measure_id"], ["ptf_measure.id"], ondelete="CASCADE", name="fk_ptf_statement_measure_id_ptf_measure"),
    )
    op.create_index("ix_ptf_statement_measure_id", "ptf_statement", ["measure_id"])
    _table(
        "ptf_incident",
        _column("participant_id", sa.Uuid()),
        _column("category", sa.String(20)),
        _column("description", sa.Text()),
        _column("aware_since", TZ),
        _column("affects_others", sa.Boolean()),
        _column("reported_at", TZ),
        _user("reported_by_user_id"),
        _column("status", sa.String(10)),
        _column("report", sa.Text(), nullable=True),
        _column("closed_at", TZ, nullable=True),
        _user("closed_by_user_id", nullable=True),
        references={"participant_id": PARTICIPANT},
        indexes=("participant_id", "status"),
    )
    _table(
        "ptf_delegation",
        _column("delegator_id", sa.Uuid()),
        _column("delegate_id", sa.Uuid()),
        _column("delegator_did", sa.String(500)),
        _column("delegate_did", sa.String(500)),
        _column("on_behalf_of", sa.String(500), nullable=True),
        _column("scope", postgresql.JSONB()),
        _column("valid_until", TZ),
        _column("requested_at", TZ),
        _column("signature", sa.Text()),
        _column("status", sa.String(20)),
        _column("credential_id", sa.Uuid(), nullable=True),
        _column("reason", sa.Text(), nullable=True),
        _user("decided_by_user_id", nullable=True),
        references={"delegator_id": PARTICIPANT, "delegate_id": PARTICIPANT, "credential_id": "ptf_credential"},
        indexes=("delegator_id", "delegate_id", "status"),
    )
    _table(
        "ptf_access_request",
        _column("consumer_id", sa.Uuid()),
        _column("provider_id", sa.Uuid()),
        _column("data", postgresql.JSONB()),
        _column("purpose", sa.Text()),
        _column("valid_until", TZ),
        _column("requested_at", TZ),
        _user("requested_by_user_id"),
        _column("decided_in", sa.String(20)),
        _column("status", sa.String(10)),
        _column("decided_at", TZ, nullable=True),
        _user("decided_by_user_id", nullable=True),
        _column("reason", sa.Text(), nullable=True),
        references={"consumer_id": PARTICIPANT, "provider_id": PARTICIPANT},
        indexes=("consumer_id", "provider_id", "status"),
    )
    _table(
        "ptf_access_authorization",
        _column("mechanism", sa.String(20)),
        _column("request_id", sa.Uuid(), nullable=True),
        _column("consumer_id", sa.Uuid()),
        _column("provider_id", sa.Uuid()),
        _column("consumer_did", sa.String(500)),
        _column("provider_did", sa.String(500)),
        _column("data", postgresql.JSONB()),
        _column("purpose", sa.Text(), nullable=True),
        _column("may_pass_on", sa.Boolean()),
        _column("passed_on_from_id", sa.Uuid(), nullable=True),
        _column("passed_on_by_id", sa.Uuid(), nullable=True),
        _column("passed_on_by_did", sa.String(500), nullable=True),
        _column("granted_at", TZ),
        _user("granted_by_user_id"),
        _column("valid_from", TZ, nullable=True),
        _column("valid_until", TZ),
        _column("status", sa.String(20)),
        _column("ended_at", TZ, nullable=True),
        _column("reason", sa.Text(), nullable=True),
        references={
            "request_id": "ptf_access_request",
            "consumer_id": PARTICIPANT,
            "provider_id": PARTICIPANT,
            "passed_on_by_id": PARTICIPANT,
        },
        indexes=("consumer_id", "provider_id", "passed_on_from_id", "passed_on_by_id", "status"),
    )
    op.create_unique_constraint("uq_ptf_access_authorization_request_id", "ptf_access_authorization", ["request_id"])
    # Named by hand: the conventional name is longer than PostgreSQL permits.
    op.create_foreign_key(
        "fk_ptf_access_authorization_passed_on_from_id", "ptf_access_authorization", "ptf_access_authorization", ["passed_on_from_id"], ["id"]
    )
    op.create_table(
        "ptf_agreement_document",
        _column("application_id", sa.Uuid()),
        _column("file_name", sa.String(500)),
        _column("content", sa.LargeBinary()),
        _column("sha256", sa.String(64)),
        _column("uploaded_at", TZ),
        _user("uploaded_by_user_id"),
        sa.PrimaryKeyConstraint("application_id", name="pk_ptf_agreement_document"),
        sa.ForeignKeyConstraint(
            ["application_id"], ["ptf_application.id"], ondelete="CASCADE", name="fk_ptf_agreement_document_application_id_ptf_application"
        ),
    )
    op.create_table(
        "ptf_did_change_challenge",
        _column("participant_id", sa.Uuid()),
        _column("did", sa.String(500)),
        _column("challenge", sa.String(100)),
        _column("expires_at", TZ),
        sa.PrimaryKeyConstraint("participant_id", name="pk_ptf_did_change_challenge"),
        sa.ForeignKeyConstraint(
            ["participant_id"], [f"{PARTICIPANT}.id"], ondelete="CASCADE", name="fk_ptf_did_change_challenge_participant_id_ptf_participant"
        ),
    )
    op.create_table(
        "ptf_audit_event",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        _column("at", TZ),
        _user("user_id"),
        _column("action", sa.String(50)),
        _column("subject", sa.String(500)),
        _column("detail", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_ptf_audit_event"),
    )
    for column in ("at", "subject"):
        op.create_index(f"ix_ptf_audit_event_{column}", "ptf_audit_event", [column])


def downgrade() -> None:
    """Downgrade schema. Fails while a DID belongs to more than one participant, one of which has left."""
    for table in (
        "ptf_audit_event",
        "ptf_did_change_challenge",
        "ptf_agreement_document",
        "ptf_access_authorization",
        "ptf_access_request",
        "ptf_delegation",
        "ptf_incident",
        "ptf_statement",
        "ptf_measure",
        "ptf_change_request",
        "ptf_recognition",
        "ptf_catalogue_entry",
    ):
        op.drop_table(table)
    op.drop_column("ptf_admission_check", "substantial_evidence")
    op.drop_index("uq_ptf_participant_current_did", PARTICIPANT)
    op.create_unique_constraint("uq_ptf_participant_did", PARTICIPANT, ["did"])
    for column in ("withdrawal_reason", "withdrawal_effective_at", "withdrawal_requested_at", "access_mechanism"):
        op.drop_column(PARTICIPANT, column)
