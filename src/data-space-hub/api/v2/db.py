"""Tables of API v2. They carry the prefix ptf_ and leave the v1 tables untouched.

A separate declarative base keeps the class names (Participant, ...) apart from v1's, whose
relationships resolve classes by name. Enumerations are plain strings checked by the API models.
"""
from datetime import datetime
from typing import Any, Optional
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    Sequence,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncAttrs
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class PtfBase(AsyncAttrs, DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True), dict[str, Any]: JSONB, list[Any]: JSONB}
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


def _created() -> Mapped[datetime]:
    return mapped_column(server_default=func.now())


def _updated() -> Mapped[datetime]:
    return mapped_column(server_default=func.now(), onupdate=func.now())


APPLICATION_NUMBER = Sequence("ptf_application_number_seq", metadata=PtfBase.metadata)


class Participant(PtfBase):
    __tablename__ = "ptf_participant"
    # One DID per participant and data space (9.1). Whoever left may be admitted again with its DID (3.4).
    __table_args__ = (
        Index("uq_ptf_participant_current_did", "did", unique=True, postgresql_where=text("status NOT IN ('withdrawn', 'excluded')")),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    # Unset until set-up.
    did: Mapped[Optional[str]] = mapped_column(String(500))
    entity_type: Mapped[str] = mapped_column(String(20))
    legal_name: Mapped[str] = mapped_column(String(500))
    identifier_type: Mapped[str] = mapped_column(String(20))
    identifier_value: Mapped[str] = mapped_column(String(100))
    identifier_register: Mapped[Optional[str]] = mapped_column(String(200))
    country: Mapped[str] = mapped_column(String(2))
    contact: Mapped[dict[str, Any]]
    assurance_level: Mapped[str] = mapped_column(String(20))
    public_administration: Mapped[bool] = mapped_column(default=False)
    status: Mapped[str] = mapped_column(String(20), index=True)
    member_of_id: Mapped[Optional[UUID]] = mapped_column(ForeignKey("ptf_participant.id"))
    # Unset for participants that came from API v1 without an application.
    application_id: Mapped[Optional[UUID]] = mapped_column(ForeignKey("ptf_application.id", use_alter=True), unique=True)
    dsp_endpoint: Mapped[Optional[str]] = mapped_column(String(1000))
    credential_service: Mapped[Optional[str]] = mapped_column(String(1000))
    hosting_provider_id: Mapped[Optional[UUID]] = mapped_column(ForeignKey("ptf_participant.id"))
    # How the provider puts its decisions on access requests into effect (P28).
    access_mechanism: Mapped[Optional[str]] = mapped_column(String(20))
    last_conformance: Mapped[Optional[dict[str, Any]]]
    withdrawal_requested_at: Mapped[Optional[datetime]]
    withdrawal_effective_at: Mapped[Optional[datetime]]
    withdrawal_reason: Mapped[Optional[str]] = mapped_column(Text)
    admitted_at: Mapped[datetime]
    listed_since: Mapped[Optional[datetime]]
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _updated()

    member_of: Mapped[Optional["Participant"]] = relationship(remote_side=[id], foreign_keys=[member_of_id], lazy="joined", join_depth=1)
    hosting_provider: Mapped[Optional["Participant"]] = relationship(
        remote_side=[id], foreign_keys=[hosting_provider_id], lazy="selectin", join_depth=1
    )
    appointments: Mapped[list["Appointment"]] = relationship(back_populates="participant", lazy="selectin", order_by="Appointment.appointed_at")


class CatalogueEntry(PtfBase):
    """What the Federated Catalog was last told of a participant; without a DID it has no entry there."""

    __tablename__ = "ptf_catalogue_entry"

    participant_id: Mapped[UUID] = mapped_column(ForeignKey("ptf_participant.id"), primary_key=True)
    did: Mapped[Optional[str]] = mapped_column(String(500))
    dsp_endpoint: Mapped[Optional[str]] = mapped_column(String(1000))


class Application(PtfBase):
    __tablename__ = "ptf_application"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    number: Mapped[int] = mapped_column(BigInteger, unique=True)
    reference: Mapped[str] = mapped_column(String(50), unique=True)
    stage: Mapped[str] = mapped_column(String(20), index=True)
    source: Mapped[str] = mapped_column(String(20))
    community_id: Mapped[Optional[UUID]] = mapped_column(ForeignKey("ptf_participant.id"), index=True)
    entity_type: Mapped[str] = mapped_column(String(20))
    legal_name: Mapped[str] = mapped_column(String(500))
    identifier_type: Mapped[str] = mapped_column(String(20))
    identifier_value: Mapped[str] = mapped_column(String(100))
    identifier_register: Mapped[Optional[str]] = mapped_column(String(200))
    country: Mapped[str] = mapped_column(String(2))
    contact: Mapped[dict[str, Any]]
    requested_roles: Mapped[list[Any]]
    public_administration: Mapped[bool]
    website: Mapped[Optional[str]] = mapped_column(String(1000))
    representative_declaration: Mapped[bool]
    required_assurance: Mapped[str] = mapped_column(String(20))
    submitted_at: Mapped[datetime]
    email_confirmed_at: Mapped[Optional[datetime]]
    # The applicant's Keycloak user, created when the email address is confirmed.
    account_user_id: Mapped[Optional[str]] = mapped_column(String(255))
    agreement_version: Mapped[Optional[str]] = mapped_column(String(50))
    agreement_accepted_at: Mapped[Optional[datetime]]
    agreement_signed_by: Mapped[Optional[str]] = mapped_column(String(500))
    agreement_signature_file: Mapped[Optional[str]] = mapped_column(String(500))
    agreement_register_authority: Mapped[Optional[bool]]
    decision_due_at: Mapped[Optional[datetime]]
    # The contract's Setup object, as the applicant saved it.
    setup: Mapped[Optional[dict[str, Any]]]
    did_verified_at: Mapped[Optional[datetime]]
    credential_id: Mapped[Optional[UUID]] = mapped_column(ForeignKey("ptf_credential.id", use_alter=True))
    conformance: Mapped[Optional[dict[str, Any]]]
    activated_at: Mapped[Optional[datetime]]
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _updated()

    community: Mapped[Optional[Participant]] = relationship(foreign_keys=[community_id], lazy="joined")
    checks: Mapped[list["AdmissionCheck"]] = relationship(lazy="selectin", order_by="AdmissionCheck.position", cascade="all, delete-orphan")
    decision: Mapped[Optional["Decision"]] = relationship(lazy="selectin", cascade="all, delete-orphan")
    participant: Mapped[Optional[Participant]] = relationship(
        primaryjoin="Participant.application_id == Application.id", foreign_keys="Participant.application_id", lazy="selectin", viewonly=True
    )


class AdmissionCheck(PtfBase):
    __tablename__ = "ptf_admission_check"

    application_id: Mapped[UUID] = mapped_column(ForeignKey("ptf_application.id", ondelete="CASCADE"), primary_key=True)
    check_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    position: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10), default="pending")
    confirmed_by: Mapped[Optional[str]] = mapped_column(String(10))
    repeated_by_issuer: Mapped[Optional[bool]]
    # What the check verified beyond the basic level (3.2). Unset, it supports basic assurance only.
    substantial_evidence: Mapped[Optional[str]] = mapped_column(String(30))
    note: Mapped[Optional[str]] = mapped_column(Text)
    checked_at: Mapped[Optional[datetime]]
    checked_by: Mapped[Optional[str]] = mapped_column(String(500))
    # The person who recorded the check: administrative access is personal and logged (11.2).
    checked_by_user_id: Mapped[Optional[str]] = mapped_column(String(255))

    evidence: Mapped[list["Evidence"]] = relationship(lazy="selectin", order_by="Evidence.id", cascade="all, delete-orphan")


class Evidence(PtfBase):
    __tablename__ = "ptf_evidence"
    __table_args__ = (
        ForeignKeyConstraint(
            ["application_id", "check_id"],
            ["ptf_admission_check.application_id", "ptf_admission_check.check_id"],
            ondelete="CASCADE",
            name="fk_ptf_evidence_check",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    application_id: Mapped[UUID] = mapped_column(index=True)
    check_id: Mapped[str] = mapped_column(String(20))
    kind: Mapped[str] = mapped_column(String(40))
    summary: Mapped[str] = mapped_column(Text)
    recorded_at: Mapped[datetime]
    recorded_by_user_id: Mapped[Optional[str]] = mapped_column(String(255))


class Decision(PtfBase):
    __tablename__ = "ptf_decision"

    application_id: Mapped[UUID] = mapped_column(ForeignKey("ptf_application.id", ondelete="CASCADE"), primary_key=True)
    outcome: Mapped[str] = mapped_column(String(10))
    reason: Mapped[Optional[str]] = mapped_column(Text)
    decided_at: Mapped[datetime]
    decided_by: Mapped[str] = mapped_column(String(500))
    decided_by_user_id: Mapped[str] = mapped_column(String(255))


class EmailConfirmation(PtfBase):
    __tablename__ = "ptf_email_confirmation"

    # SHA-256 of the token in the link; the token itself is not stored.
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    application_id: Mapped[UUID] = mapped_column(ForeignKey("ptf_application.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = _created()
    expires_at: Mapped[datetime]


class DidChallenge(PtfBase):
    """The challenge an applicant signs to prove control of its DID (3.3 step 4)."""

    __tablename__ = "ptf_did_challenge"

    application_id: Mapped[UUID] = mapped_column(ForeignKey("ptf_application.id", ondelete="CASCADE"), primary_key=True)
    did: Mapped[str] = mapped_column(String(500))
    challenge: Mapped[str] = mapped_column(String(100))
    expires_at: Mapped[datetime]


class AgreementDocument(PtfBase):
    """The accession agreement as the applicant signed and uploaded it (8.1)."""

    __tablename__ = "ptf_agreement_document"

    application_id: Mapped[UUID] = mapped_column(ForeignKey("ptf_application.id", ondelete="CASCADE"), primary_key=True)
    file_name: Mapped[str] = mapped_column(String(500))
    content: Mapped[bytes] = mapped_column(LargeBinary)
    sha256: Mapped[str] = mapped_column(String(64))
    uploaded_at: Mapped[datetime]
    uploaded_by_user_id: Mapped[str] = mapped_column(String(255))


class RegistryLookup(PtfBase):
    __tablename__ = "ptf_registry_lookup"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    provider: Mapped[str] = mapped_column(String(50))
    identifier_type: Mapped[str] = mapped_column(String(20))
    identifier_value: Mapped[str] = mapped_column(String(100), index=True)
    country: Mapped[str] = mapped_column(String(2))
    found: Mapped[bool]
    result: Mapped[dict[str, Any]]
    checked_at: Mapped[datetime]
    checked_by_user_id: Mapped[str] = mapped_column(String(255))


class Appointment(PtfBase):
    __tablename__ = "ptf_appointment"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    participant_id: Mapped[UUID] = mapped_column(ForeignKey("ptf_participant.id"), index=True)
    role: Mapped[str] = mapped_column(String(30))
    scope: Mapped[dict[str, Any]]
    appointed_at: Mapped[datetime]
    valid_until: Mapped[datetime]
    next_review_at: Mapped[datetime]
    last_reviewed_at: Mapped[Optional[datetime]]
    baseline_verified: Mapped[bool]
    role_requirements_verified: Mapped[bool]
    status: Mapped[str] = mapped_column(String(20), index=True)
    status_reason: Mapped[Optional[str]] = mapped_column(Text)

    participant: Mapped[Participant] = relationship(back_populates="appointments", lazy="joined")


class StatusList(PtfBase):
    """A Bitstring Status List of one issuer for one purpose (10.6)."""

    __tablename__ = "ptf_status_list"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    issuer_did: Mapped[str] = mapped_column(String(500))
    purpose: Mapped[str] = mapped_column(String(20))
    url: Mapped[str] = mapped_column(String(1000), unique=True)
    # Bits; the Bitstring Status List specification requires at least 131072.
    size: Mapped[int] = mapped_column(Integer, default=131072)
    next_index: Mapped[int] = mapped_column(Integer, default=0)
    # The signed list, renewed whenever a bit changes, and the form of it that EDC 0.17 reads.
    jwt: Mapped[Optional[str]] = mapped_column(Text)
    legacy_jwt: Mapped[Optional[str]] = mapped_column(Text)
    updated_at: Mapped[datetime]


class Credential(PtfBase):
    __tablename__ = "ptf_credential"

    # Also the credential's own identifier, as urn:uuid:<id>.
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    type: Mapped[str] = mapped_column(String(100), index=True)
    holder_id: Mapped[UUID] = mapped_column(ForeignKey("ptf_participant.id"), index=True)
    holder_did: Mapped[str] = mapped_column(String(500))
    # Unset when the governing authority issued it, as it is not a participant (1.2).
    issuer_id: Mapped[Optional[UUID]] = mapped_column(ForeignKey("ptf_participant.id"), index=True)
    issuer_did: Mapped[str] = mapped_column(String(500))
    issuer_name: Mapped[str] = mapped_column(String(500))
    # The admission decision the credential rests on (11.2).
    application_id: Mapped[Optional[UUID]] = mapped_column(ForeignKey("ptf_application.id"))
    issued_at: Mapped[datetime]
    valid_from: Mapped[datetime]
    valid_until: Mapped[datetime]
    status: Mapped[str] = mapped_column(String(20), index=True)
    status_reason: Mapped[Optional[str]] = mapped_column(Text)
    status_changed_at: Mapped[Optional[datetime]]
    claims: Mapped[dict[str, Any]]
    replaces_id: Mapped[Optional[UUID]] = mapped_column(ForeignKey("ptf_credential.id"))
    delivery: Mapped[str] = mapped_column(String(20), default="pending")
    jwt: Mapped[Optional[str]] = mapped_column(Text)
    jwt_sha256: Mapped[Optional[str]] = mapped_column(String(64))
    # The wallet's identifier of its request for the credential (DCP), which the delivery quotes.
    holder_pid: Mapped[Optional[str]] = mapped_column(String(255))
    delivery_attempted_at: Mapped[Optional[datetime]]
    created_at: Mapped[datetime] = _created()

    holder: Mapped[Participant] = relationship(foreign_keys=[holder_id], lazy="joined")
    status_entries: Mapped[list["StatusEntry"]] = relationship(lazy="selectin", order_by="StatusEntry.purpose", cascade="all, delete-orphan")
    replaced_by: Mapped[Optional["Credential"]] = relationship(
        primaryjoin="Credential.id == foreign(Credential.replaces_id)", uselist=False, viewonly=True, lazy="selectin", join_depth=1
    )


class StatusEntry(PtfBase):
    """A credential's position in a status list: one entry for revocation and one for suspension."""

    __tablename__ = "ptf_status_entry"
    __table_args__ = (UniqueConstraint("status_list_id", "position", name="uq_ptf_status_entry_list_position"),)

    credential_id: Mapped[UUID] = mapped_column(ForeignKey("ptf_credential.id", ondelete="CASCADE"), primary_key=True)
    purpose: Mapped[str] = mapped_column(String(20), primary_key=True)
    status_list_id: Mapped[UUID] = mapped_column(ForeignKey("ptf_status_list.id"))
    position: Mapped[int] = mapped_column(Integer)

    status_list: Mapped[StatusList] = relationship(lazy="joined")


class TrustedIssuerListVersion(PtfBase):
    """A published version of the trusted issuer list (9.3), kept as it was published."""

    __tablename__ = "ptf_trusted_issuer_list"

    version: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    published_at: Mapped[datetime]
    signed_by: Mapped[str] = mapped_column(String(500))
    issuers: Mapped[list[Any]]
    block_list: Mapped[list[Any]]
    published_by_user_id: Mapped[Optional[str]] = mapped_column(String(255))
    jwt: Mapped[Optional[str]] = mapped_column(Text)


class ExternalIssuer(PtfBase):
    """An issuer of external credentials that the steering function recognised (9.2, 10.1)."""

    __tablename__ = "ptf_external_issuer"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    did: Mapped[str] = mapped_column(String(500))
    name: Mapped[str] = mapped_column(String(500))
    credential_types: Mapped[list[Any]]
    population: Mapped[str] = mapped_column(Text)
    valid_from: Mapped[datetime]
    valid_until: Mapped[datetime]
    added_by_user_id: Mapped[str] = mapped_column(String(255))


class BlockedDid(PtfBase):
    """The block list as the steering function edits it (7.3); a published version holds a copy."""

    __tablename__ = "ptf_blocked_did"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    did: Mapped[str] = mapped_column(String(500), unique=True)
    data_space: Mapped[Optional[str]] = mapped_column(String(200))
    reason: Mapped[str] = mapped_column(Text)
    added_at: Mapped[datetime]
    added_by_user_id: Mapped[Optional[str]] = mapped_column(String(255))


class Recognition(PtfBase):
    """Another data space whose issuers the governing authority recognises (7.2)."""

    __tablename__ = "ptf_recognition"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(500))
    data_space_id: Mapped[str] = mapped_column(String(200))
    governing_authority: Mapped[str] = mapped_column(String(500))
    issuers: Mapped[list[Any]]
    mutual: Mapped[bool]
    notice_hours: Mapped[int] = mapped_column(Integer)
    prerequisites: Mapped[dict[str, Any]]
    valid_until: Mapped[datetime]
    status: Mapped[str] = mapped_column(String(20))
    activated_at: Mapped[Optional[datetime]]
    ended_at: Mapped[Optional[datetime]]
    ended_reason: Mapped[Optional[str]] = mapped_column(Text)
    created_by_user_id: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = _created()


class ChangeRequest(PtfBase):
    """A change of registered data that the issuer verifies before it reissues the credential (3.5, 10.4)."""

    __tablename__ = "ptf_change_request"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    participant_id: Mapped[UUID] = mapped_column(ForeignKey("ptf_participant.id"), index=True)
    # The contract's RegisteredDataChange, limited to the fields that change.
    changes: Mapped[dict[str, Any]]
    previous: Mapped[dict[str, Any]]
    requested_at: Mapped[datetime]
    requested_by_user_id: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(10), index=True)
    decided_at: Mapped[Optional[datetime]]
    decided_by_user_id: Mapped[Optional[str]] = mapped_column(String(255))
    reason: Mapped[Optional[str]] = mapped_column(Text)
    new_credential_id: Mapped[Optional[UUID]] = mapped_column(ForeignKey("ptf_credential.id"))
    # The signed proof of control of a new DID, kept as evidence.
    did_proof: Mapped[Optional[str]] = mapped_column(Text)

    participant: Mapped[Participant] = relationship(lazy="selectin")


class DidChangeChallenge(PtfBase):
    """The challenge a participant signs to prove control of the DID it changes to (3.2, 3.5)."""

    __tablename__ = "ptf_did_change_challenge"

    participant_id: Mapped[UUID] = mapped_column(ForeignKey("ptf_participant.id", ondelete="CASCADE"), primary_key=True)
    did: Mapped[str] = mapped_column(String(500))
    challenge: Mapped[str] = mapped_column(String(100))
    expires_at: Mapped[datetime]


class Measure(PtfBase):
    """A warning, a suspension or an exclusion with its hearing and its appeal (3.7)."""

    __tablename__ = "ptf_measure"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    participant_id: Mapped[UUID] = mapped_column(ForeignKey("ptf_participant.id"), index=True)
    type: Mapped[str] = mapped_column(String(20))
    state: Mapped[str] = mapped_column(String(20), index=True)
    breach: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime]
    created_by: Mapped[str] = mapped_column(String(500))
    created_by_user_id: Mapped[str] = mapped_column(String(255))
    # When the participant was sent the notice of the measure. The hearing period runs from then.
    notified_at: Mapped[Optional[datetime]]
    # The function of the governing authority that decides on it (2.2).
    decided_by: Mapped[str] = mapped_column(String(20))
    remedy_until: Mapped[Optional[datetime]]
    emergency: Mapped[Optional[bool]]
    closed_at: Mapped[Optional[datetime]]
    closed_by_user_id: Mapped[Optional[str]] = mapped_column(String(255))
    outcome: Mapped[Optional[str]] = mapped_column(Text)
    appeal_due_by: Mapped[Optional[datetime]]
    appeal_grounds: Mapped[Optional[str]] = mapped_column(Text)
    appeal_filed_at: Mapped[Optional[datetime]]
    appeal_outcome: Mapped[Optional[str]] = mapped_column(String(20))
    appeal_reason: Mapped[Optional[str]] = mapped_column(Text)
    appeal_decided_at: Mapped[Optional[datetime]]
    appeal_decided_by_user_id: Mapped[Optional[str]] = mapped_column(String(255))

    participant: Mapped[Participant] = relationship(lazy="selectin")
    statements: Mapped[list["Statement"]] = relationship(lazy="selectin", order_by="Statement.id", cascade="all, delete-orphan")


class Statement(PtfBase):
    __tablename__ = "ptf_statement"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    measure_id: Mapped[UUID] = mapped_column(ForeignKey("ptf_measure.id", ondelete="CASCADE"), index=True)
    by: Mapped[str] = mapped_column(String(20))
    author: Mapped[str] = mapped_column(String(500))
    author_user_id: Mapped[str] = mapped_column(String(255))
    text: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime]


class Incident(PtfBase):
    """A security incident that a participant reported (5.1)."""

    __tablename__ = "ptf_incident"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    participant_id: Mapped[UUID] = mapped_column(ForeignKey("ptf_participant.id"), index=True)
    category: Mapped[str] = mapped_column(String(20))
    description: Mapped[str] = mapped_column(Text)
    aware_since: Mapped[datetime]
    affects_others: Mapped[bool]
    reported_at: Mapped[datetime]
    reported_by_user_id: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(10), index=True)
    report: Mapped[Optional[str]] = mapped_column(Text)
    closed_at: Mapped[Optional[datetime]]
    closed_by_user_id: Mapped[Optional[str]] = mapped_column(String(255))

    participant: Mapped[Participant] = relationship(lazy="selectin")


class Delegation(PtfBase):
    """A delegation requested by the delegator (delegation module, P23)."""

    __tablename__ = "ptf_delegation"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    delegator_id: Mapped[UUID] = mapped_column(ForeignKey("ptf_participant.id"), index=True)
    delegate_id: Mapped[UUID] = mapped_column(ForeignKey("ptf_participant.id"), index=True)
    delegator_did: Mapped[str] = mapped_column(String(500))
    delegate_did: Mapped[str] = mapped_column(String(500))
    on_behalf_of: Mapped[Optional[str]] = mapped_column(String(500))
    scope: Mapped[dict[str, Any]]
    valid_until: Mapped[datetime]
    requested_at: Mapped[datetime]
    # The delegator's signed request, kept as evidence.
    signature: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), index=True)
    credential_id: Mapped[Optional[UUID]] = mapped_column(ForeignKey("ptf_credential.id"))
    reason: Mapped[Optional[str]] = mapped_column(Text)
    decided_by_user_id: Mapped[Optional[str]] = mapped_column(String(255))

    delegator: Mapped[Participant] = relationship(foreign_keys=[delegator_id], lazy="selectin")
    delegate: Mapped[Participant] = relationship(foreign_keys=[delegate_id], lazy="selectin")


class AccessRequest(PtfBase):
    """A consumer's request for offerings that a provider makes available on request (P28)."""

    __tablename__ = "ptf_access_request"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    consumer_id: Mapped[UUID] = mapped_column(ForeignKey("ptf_participant.id"), index=True)
    provider_id: Mapped[UUID] = mapped_column(ForeignKey("ptf_participant.id"), index=True)
    data: Mapped[dict[str, Any]]
    purpose: Mapped[str] = mapped_column(Text)
    valid_until: Mapped[datetime]
    requested_at: Mapped[datetime]
    requested_by_user_id: Mapped[str] = mapped_column(String(255))
    decided_in: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(10), index=True)
    decided_at: Mapped[Optional[datetime]]
    decided_by_user_id: Mapped[Optional[str]] = mapped_column(String(255))
    reason: Mapped[Optional[str]] = mapped_column(Text)

    consumer: Mapped[Participant] = relationship(foreign_keys=[consumer_id], lazy="selectin")
    provider: Mapped[Participant] = relationship(foreign_keys=[provider_id], lazy="selectin")
    authorization: Mapped[Optional["AccessAuthorization"]] = relationship(uselist=False, lazy="selectin", viewonly=True)


class AccessAuthorization(PtfBase):
    """What a provider approved, or what the holder of an approval passed on (P28)."""

    __tablename__ = "ptf_access_authorization"

    # Under the credential mechanism, also the id of the AccessAuthorizationCredential.
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    mechanism: Mapped[str] = mapped_column(String(20))
    # Unset on an authorization passed on, which has no request.
    request_id: Mapped[Optional[UUID]] = mapped_column(ForeignKey("ptf_access_request.id"), unique=True)
    consumer_id: Mapped[UUID] = mapped_column(ForeignKey("ptf_participant.id"), index=True)
    provider_id: Mapped[UUID] = mapped_column(ForeignKey("ptf_participant.id"), index=True)
    consumer_did: Mapped[str] = mapped_column(String(500))
    provider_did: Mapped[str] = mapped_column(String(500))
    data: Mapped[dict[str, Any]]
    purpose: Mapped[Optional[str]] = mapped_column(Text)
    may_pass_on: Mapped[bool]
    passed_on_from_id: Mapped[Optional[UUID]] = mapped_column(
        ForeignKey("ptf_access_authorization.id", name="fk_ptf_access_authorization_passed_on_from_id"), index=True
    )
    passed_on_by_id: Mapped[Optional[UUID]] = mapped_column(ForeignKey("ptf_participant.id"), index=True)
    passed_on_by_did: Mapped[Optional[str]] = mapped_column(String(500))
    granted_at: Mapped[datetime]
    granted_by_user_id: Mapped[str] = mapped_column(String(255))
    valid_from: Mapped[Optional[datetime]]
    valid_until: Mapped[datetime]
    status: Mapped[str] = mapped_column(String(20), index=True)
    ended_at: Mapped[Optional[datetime]]
    reason: Mapped[Optional[str]] = mapped_column(Text)

    consumer: Mapped[Participant] = relationship(foreign_keys=[consumer_id], lazy="selectin")
    provider: Mapped[Participant] = relationship(foreign_keys=[provider_id], lazy="selectin")
    passed_on_by: Mapped[Optional[Participant]] = relationship(foreign_keys=[passed_on_by_id], lazy="selectin")


class AuditEvent(PtfBase):
    """Who changed what, for the actions whose own record does not name the person (11.2)."""

    __tablename__ = "ptf_audit_event"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    at: Mapped[datetime] = mapped_column(index=True)
    user_id: Mapped[str] = mapped_column(String(255))
    action: Mapped[str] = mapped_column(String(50))
    subject: Mapped[str] = mapped_column(String(500), index=True)
    detail: Mapped[Optional[str]] = mapped_column(Text)
