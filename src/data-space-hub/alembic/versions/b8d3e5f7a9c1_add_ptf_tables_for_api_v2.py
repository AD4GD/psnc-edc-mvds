"""add the ptf_ tables of API v2

Applications with their checks, evidence and decisions, participants with one DID each,
appointments, credentials with their status list positions, and the trusted issuer list with its
block list (README, "API v2"). The v1 tables are left unchanged.

Revision ID: b8d3e5f7a9c1
Revises: a7c4e91b2d38
Create Date: 2026-12-14 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "b8d3e5f7a9c1"
down_revision: Union[str, Sequence[str], None] = "a7c4e91b2d38"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TZ = sa.DateTime(timezone=True)


def _timestamps(*, updated: bool = True) -> list:
    columns = [sa.Column("created_at", TZ, server_default=sa.func.now(), nullable=False)]
    if updated:
        columns.append(sa.Column("updated_at", TZ, server_default=sa.func.now(), nullable=False))
    return columns


def _legal_identity() -> list:
    return [
        sa.Column("entity_type", sa.String(20), nullable=False),
        sa.Column("legal_name", sa.String(500), nullable=False),
        sa.Column("identifier_type", sa.String(20), nullable=False),
        sa.Column("identifier_value", sa.String(100), nullable=False),
        sa.Column("identifier_register", sa.String(200), nullable=True),
        sa.Column("country", sa.String(2), nullable=False),
        sa.Column("contact", postgresql.JSONB(), nullable=False),
    ]


def upgrade() -> None:
    """Upgrade schema."""
    op.execute(sa.schema.CreateSequence(sa.Sequence("ptf_application_number_seq")))

    op.create_table(
        "ptf_participant",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("did", sa.String(500), nullable=True),
        *_legal_identity(),
        sa.Column("assurance_level", sa.String(20), nullable=False),
        sa.Column("public_administration", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("member_of_id", sa.Uuid(), nullable=True),
        sa.Column("application_id", sa.Uuid(), nullable=True),
        sa.Column("dsp_endpoint", sa.String(1000), nullable=True),
        sa.Column("credential_service", sa.String(1000), nullable=True),
        sa.Column("hosting_provider_id", sa.Uuid(), nullable=True),
        sa.Column("admitted_at", TZ, nullable=False),
        sa.Column("listed_since", TZ, nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name="pk_ptf_participant"),
        sa.UniqueConstraint("did", name="uq_ptf_participant_did"),
        sa.UniqueConstraint("application_id", name="uq_ptf_participant_application_id"),
        sa.ForeignKeyConstraint(["member_of_id"], ["ptf_participant.id"], name="fk_ptf_participant_member_of_id_ptf_participant"),
        sa.ForeignKeyConstraint(["hosting_provider_id"], ["ptf_participant.id"], name="fk_ptf_participant_hosting_provider_id_ptf_participant"),
    )
    op.create_index("ix_ptf_participant_status", "ptf_participant", ["status"])

    op.create_table(
        "ptf_application",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.BigInteger(), nullable=False),
        sa.Column("reference", sa.String(50), nullable=False),
        sa.Column("stage", sa.String(20), nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=True),
        *_legal_identity(),
        sa.Column("requested_roles", postgresql.JSONB(), nullable=False),
        sa.Column("public_administration", sa.Boolean(), nullable=False),
        sa.Column("website", sa.String(1000), nullable=True),
        sa.Column("representative_declaration", sa.Boolean(), nullable=False),
        sa.Column("required_assurance", sa.String(20), nullable=False),
        sa.Column("submitted_at", TZ, nullable=False),
        sa.Column("email_confirmed_at", TZ, nullable=True),
        sa.Column("account_user_id", sa.String(255), nullable=True),
        sa.Column("agreement_version", sa.String(50), nullable=True),
        sa.Column("agreement_accepted_at", TZ, nullable=True),
        sa.Column("agreement_signed_by", sa.String(500), nullable=True),
        sa.Column("agreement_signature_file", sa.String(500), nullable=True),
        sa.Column("agreement_register_authority", sa.Boolean(), nullable=True),
        sa.Column("decision_due_at", TZ, nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name="pk_ptf_application"),
        sa.UniqueConstraint("number", name="uq_ptf_application_number"),
        sa.UniqueConstraint("reference", name="uq_ptf_application_reference"),
        sa.ForeignKeyConstraint(["community_id"], ["ptf_participant.id"], name="fk_ptf_application_community_id_ptf_participant"),
    )
    op.create_index("ix_ptf_application_stage", "ptf_application", ["stage"])
    op.create_index("ix_ptf_application_community_id", "ptf_application", ["community_id"])
    op.create_foreign_key(
        "fk_ptf_participant_application_id_ptf_application", "ptf_participant", "ptf_application", ["application_id"], ["id"]
    )

    op.create_table(
        "ptf_admission_check",
        sa.Column("application_id", sa.Uuid(), nullable=False),
        sa.Column("check_id", sa.String(20), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("confirmed_by", sa.String(10), nullable=True),
        sa.Column("repeated_by_issuer", sa.Boolean(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("checked_at", TZ, nullable=True),
        sa.Column("checked_by", sa.String(500), nullable=True),
        sa.Column("checked_by_user_id", sa.String(255), nullable=True),
        sa.PrimaryKeyConstraint("application_id", "check_id", name="pk_ptf_admission_check"),
        sa.ForeignKeyConstraint(
            ["application_id"], ["ptf_application.id"], ondelete="CASCADE", name="fk_ptf_admission_check_application_id_ptf_application"
        ),
    )

    op.create_table(
        "ptf_evidence",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("application_id", sa.Uuid(), nullable=False),
        sa.Column("check_id", sa.String(20), nullable=False),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("recorded_at", TZ, nullable=False),
        sa.Column("recorded_by_user_id", sa.String(255), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_ptf_evidence"),
        sa.ForeignKeyConstraint(
            ["application_id", "check_id"],
            ["ptf_admission_check.application_id", "ptf_admission_check.check_id"],
            ondelete="CASCADE",
            name="fk_ptf_evidence_check",
        ),
    )
    op.create_index("ix_ptf_evidence_application_id", "ptf_evidence", ["application_id"])

    op.create_table(
        "ptf_decision",
        sa.Column("application_id", sa.Uuid(), nullable=False),
        sa.Column("outcome", sa.String(10), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("decided_at", TZ, nullable=False),
        sa.Column("decided_by", sa.String(500), nullable=False),
        sa.Column("decided_by_user_id", sa.String(255), nullable=False),
        sa.PrimaryKeyConstraint("application_id", name="pk_ptf_decision"),
        sa.ForeignKeyConstraint(
            ["application_id"], ["ptf_application.id"], ondelete="CASCADE", name="fk_ptf_decision_application_id_ptf_application"
        ),
    )

    op.create_table(
        "ptf_email_confirmation",
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("application_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", TZ, server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", TZ, nullable=False),
        sa.PrimaryKeyConstraint("token_hash", name="pk_ptf_email_confirmation"),
        sa.ForeignKeyConstraint(
            ["application_id"], ["ptf_application.id"], ondelete="CASCADE", name="fk_ptf_email_confirmation_application_id_ptf_application"
        ),
    )
    op.create_index("ix_ptf_email_confirmation_application_id", "ptf_email_confirmation", ["application_id"])

    op.create_table(
        "ptf_registry_lookup",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(50), nullable=False),
        sa.Column("identifier_type", sa.String(20), nullable=False),
        sa.Column("identifier_value", sa.String(100), nullable=False),
        sa.Column("country", sa.String(2), nullable=False),
        sa.Column("found", sa.Boolean(), nullable=False),
        sa.Column("result", postgresql.JSONB(), nullable=False),
        sa.Column("checked_at", TZ, nullable=False),
        sa.Column("checked_by_user_id", sa.String(255), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_ptf_registry_lookup"),
    )
    op.create_index("ix_ptf_registry_lookup_identifier_value", "ptf_registry_lookup", ["identifier_value"])

    op.create_table(
        "ptf_appointment",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("participant_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(30), nullable=False),
        sa.Column("scope", postgresql.JSONB(), nullable=False),
        sa.Column("appointed_at", TZ, nullable=False),
        sa.Column("valid_until", TZ, nullable=False),
        sa.Column("next_review_at", TZ, nullable=False),
        sa.Column("last_reviewed_at", TZ, nullable=True),
        sa.Column("baseline_verified", sa.Boolean(), nullable=False),
        sa.Column("role_requirements_verified", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("status_reason", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_ptf_appointment"),
        sa.ForeignKeyConstraint(["participant_id"], ["ptf_participant.id"], name="fk_ptf_appointment_participant_id_ptf_participant"),
    )
    op.create_index("ix_ptf_appointment_participant_id", "ptf_appointment", ["participant_id"])
    op.create_index("ix_ptf_appointment_status", "ptf_appointment", ["status"])

    op.create_table(
        "ptf_status_list",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("issuer_did", sa.String(500), nullable=False),
        sa.Column("purpose", sa.String(20), nullable=False),
        sa.Column("url", sa.String(1000), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("next_index", sa.Integer(), nullable=False),
        sa.Column("updated_at", TZ, server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_ptf_status_list"),
        sa.UniqueConstraint("url", name="uq_ptf_status_list_url"),
    )

    op.create_table(
        "ptf_credential",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("type", sa.String(100), nullable=False),
        sa.Column("holder_id", sa.Uuid(), nullable=False),
        sa.Column("holder_did", sa.String(500), nullable=False),
        sa.Column("issuer_id", sa.Uuid(), nullable=True),
        sa.Column("issuer_did", sa.String(500), nullable=False),
        sa.Column("issuer_name", sa.String(500), nullable=False),
        sa.Column("application_id", sa.Uuid(), nullable=True),
        sa.Column("issued_at", TZ, nullable=False),
        sa.Column("valid_from", TZ, nullable=False),
        sa.Column("valid_until", TZ, nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("status_reason", sa.Text(), nullable=True),
        sa.Column("status_changed_at", TZ, nullable=True),
        sa.Column("claims", postgresql.JSONB(), nullable=False),
        sa.Column("replaces_id", sa.Uuid(), nullable=True),
        sa.Column("delivery", sa.String(20), nullable=False),
        sa.Column("jwt_sha256", sa.String(64), nullable=True),
        *_timestamps(updated=False),
        sa.PrimaryKeyConstraint("id", name="pk_ptf_credential"),
        sa.ForeignKeyConstraint(["holder_id"], ["ptf_participant.id"], name="fk_ptf_credential_holder_id_ptf_participant"),
        sa.ForeignKeyConstraint(["issuer_id"], ["ptf_participant.id"], name="fk_ptf_credential_issuer_id_ptf_participant"),
        sa.ForeignKeyConstraint(["application_id"], ["ptf_application.id"], name="fk_ptf_credential_application_id_ptf_application"),
        sa.ForeignKeyConstraint(["replaces_id"], ["ptf_credential.id"], name="fk_ptf_credential_replaces_id_ptf_credential"),
    )
    op.create_index("ix_ptf_credential_type", "ptf_credential", ["type"])
    op.create_index("ix_ptf_credential_holder_id", "ptf_credential", ["holder_id"])
    op.create_index("ix_ptf_credential_issuer_id", "ptf_credential", ["issuer_id"])
    op.create_index("ix_ptf_credential_status", "ptf_credential", ["status"])

    op.create_table(
        "ptf_status_entry",
        sa.Column("credential_id", sa.Uuid(), nullable=False),
        sa.Column("purpose", sa.String(20), nullable=False),
        sa.Column("status_list_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("credential_id", "purpose", name="pk_ptf_status_entry"),
        sa.UniqueConstraint("status_list_id", "position", name="uq_ptf_status_entry_list_position"),
        sa.ForeignKeyConstraint(
            ["credential_id"], ["ptf_credential.id"], ondelete="CASCADE", name="fk_ptf_status_entry_credential_id_ptf_credential"
        ),
        sa.ForeignKeyConstraint(["status_list_id"], ["ptf_status_list.id"], name="fk_ptf_status_entry_status_list_id_ptf_status_list"),
    )

    op.create_table(
        "ptf_trusted_issuer_list",
        sa.Column("version", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("published_at", TZ, nullable=False),
        sa.Column("signed_by", sa.String(500), nullable=False),
        sa.Column("issuers", postgresql.JSONB(), nullable=False),
        sa.Column("block_list", postgresql.JSONB(), nullable=False),
        sa.Column("published_by_user_id", sa.String(255), nullable=True),
        sa.Column("jwt", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("version", name="pk_ptf_trusted_issuer_list"),
    )

    op.create_table(
        "ptf_blocked_did",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("did", sa.String(500), nullable=False),
        sa.Column("data_space", sa.String(200), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("added_at", TZ, nullable=False),
        sa.Column("added_by_user_id", sa.String(255), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_ptf_blocked_did"),
        sa.UniqueConstraint("did", name="uq_ptf_blocked_did_did"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("ptf_blocked_did")
    op.drop_table("ptf_trusted_issuer_list")
    op.drop_table("ptf_status_entry")
    op.drop_table("ptf_credential")
    op.drop_table("ptf_status_list")
    op.drop_table("ptf_appointment")
    op.drop_table("ptf_registry_lookup")
    op.drop_table("ptf_email_confirmation")
    op.drop_table("ptf_decision")
    op.drop_table("ptf_evidence")
    op.drop_table("ptf_admission_check")
    op.drop_constraint("fk_ptf_participant_application_id_ptf_application", "ptf_participant", type_="foreignkey")
    op.drop_table("ptf_application")
    op.drop_table("ptf_participant")
    op.execute(sa.schema.DropSequence(sa.Sequence("ptf_application_number_seq")))
