"""Request and response shapes of API v2, as defined by the portal's src/api/types.ts."""
from datetime import datetime, timezone
from typing import Annotated, Any, Generic, Literal, TypeVar

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, PlainSerializer, field_validator, model_serializer, model_validator
from pydantic.alias_generators import to_camel


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


IsoDate = Annotated[datetime, PlainSerializer(_iso, return_type=str)]


class ApiModel(BaseModel):
    """camelCase on the wire. A field with a default is left out while it is None, as the portal
    expects `field?: T`; a field without a default is sent as null (`field: T | null`)."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    @model_serializer(mode="wrap")
    def _omit_unset(self, handler):
        data = handler(self)
        for name, field in type(self).model_fields.items():
            if not field.is_required() and getattr(self, name) is None:
                data.pop(field.alias or name, None)
                data.pop(name, None)
        return data


T = TypeVar("T")


class Page(ApiModel, Generic[T]):
    items: list[T]
    total: int


class ErrorBody(ApiModel):
    code: str
    message: str


# ── Identity and roles ────────────────────────────────────────────

AssuranceLevel = Literal["basic", "substantial"]
LegalIdentifierType = Literal["vat", "eori", "lei", "nationalRegister"]
EntityType = Literal["legalEntity", "naturalPerson"]
AppointedRole = Literal["issuer", "hostingProvider", "sharedServiceOperator", "communityRegistration"]
RequestedRole = Literal["participant", "issuer", "hostingProvider", "sharedServiceOperator", "communityRegistration"]
GovernanceFunction = Literal["steering", "admission", "technical"]
ActorRole = Literal["applicant", "participant", "community", "issuer", "governingAuthority"]


class LegalIdentifier(ApiModel):
    type: LegalIdentifierType
    value: str
    register_name: str | None = Field(None, alias="register")


class Contact(ApiModel):
    name: str
    email: str
    phone: str | None = None
    position: str | None = None


# ── Profile (14.1) ────────────────────────────────────────────────


class ProfileModel(ApiModel):
    model_config = ConfigDict(extra="forbid")


AssuranceSubject = Literal[
    "participant", "naturalPerson", "publicAdministration", "issuer", "hostingProvider", "sharedServiceOperator", "communityRegistration"
]


class DataSpaceName(ProfileModel):
    id: str
    name: str


class Functions(ProfileModel):
    steering: str
    admission: str
    technical: str


class AssuranceRule(ProfileModel):
    applies_to: AssuranceSubject
    level: AssuranceLevel


class IdentifierOption(ProfileModel):
    type: LegalIdentifierType
    label: str
    register_name: str | None = Field(None, alias="register")


class AcceptedIdentifiers(ProfileModel):
    legal_entity: list[IdentifierOption]
    natural_person: list[IdentifierOption]


class AcceptedCredential(ProfileModel):
    type: str
    kind: Literal["profileDefined", "external"]
    schema_url: str | None = Field(None, alias="schema")
    issuers: list[str]
    purpose: str
    max_validity_months: int | None


class NaturalPersons(ProfileModel):
    admitted: bool
    only_through_community: bool
    description: str | None


class CommunityRegistrationOption(ProfileModel):
    enabled: bool
    repeated_checks: list[Literal["existence", "authorisation", "agreement", "didControl"]]


class DelegationOption(ProfileModel):
    enabled: bool


class AccessAuthorizationOption(ProfileModel):
    enabled: bool
    mechanisms: list[Literal["policy", "registry", "credential"]]
    passing_on: bool
    service: str | None
    issuers: str | None

    @model_validator(mode="after")
    def _enabled_needs_a_mechanism(self):
        if self.enabled and not self.mechanisms:
            raise ValueError("Access authorization (P28) needs at least one permitted mechanism.")
        if self.enabled and "credential" in self.mechanisms and not self.issuers:
            raise ValueError("The credential mechanism (P28) needs an issuer of the AccessAuthorizationCredential.")
        return self


class CatalogueOption(ProfileModel):
    enabled: bool
    visible_to_visitors: bool


class Standard(ProfileModel):
    area: str
    standard: str


class TimingValue(ProfileModel):
    value: int
    unit: Literal["days", "workingDays", "hours", "months", "years"]
    provisional: bool


class Timing(ProfileModel):
    """Annex B. The first eleven keys are the portal's TimingKey; the others complete the annex."""

    admission_decision: TimingValue
    change_reporting: TimingValue
    withdrawal_notice: TimingValue
    remedy_period: TimingValue
    appeal_period: TimingValue
    membership_validity: TimingValue
    delegation_validity: TimingValue
    status_update: TimingValue
    emergency_suspension: TimingValue
    appointed_role_review: TimingValue
    incident_reporting: TimingValue
    major_change_notice: TimingValue
    risk_review: TimingValue
    service_change_notice: TimingValue
    reporting_interval: TimingValue
    federation_notice: TimingValue
    issuer_list_refresh: TimingValue
    key_rotation: TimingValue
    status_cache_age: TimingValue
    maintenance_notice: TimingValue
    operator_notice: TimingValue
    evidence_retention: TimingValue
    security_update: TimingValue
    critical_update: TimingValue
    admin_log_retention: TimingValue
    authorization_validity: TimingValue


class ServiceLevel(ProfileModel):
    value: float
    unit: Literal["percent"]
    provisional: bool


class ServiceLevels(ProfileModel):
    verification: ServiceLevel
    discovery: ServiceLevel
    onboarding: ServiceLevel


class RecognisedDataSpaceParameter(ProfileModel):
    name: str
    data_space_id: str
    issuers: list[str]


class UseCase(ProfileModel):
    """A use case mapped to the cases of core "Supported use cases", one list per dimension (P22)."""

    name: str
    who_may_obtain: list[Literal["members", "attribute", "onRequest"]] = Field(min_length=1)
    on_whose_behalf: list[Literal["ownRights", "rightsHolder", "delegated"]] | None = None
    how_data_moves: list[Literal["delivery", "service", "computation", "subscription"]] = Field(min_length=1)


class DataSpaceProfile(ProfileModel):
    data_space: DataSpaceName  # P1
    profile_version: str
    core_version: str
    framework_url: str | None = None
    governing_authority: str  # P2
    functions: Functions  # P3
    representation: str  # P4
    eligibility: str | None  # P5
    assurance_levels: list[AssuranceRule]  # P6
    accepted_identifiers: AcceptedIdentifiers  # P7
    issuers: str  # P8
    accepted_credentials: list[AcceptedCredential]  # P9
    natural_persons: NaturalPersons  # P25
    community_registration: CommunityRegistrationOption  # P26
    delegation: DelegationOption  # P23
    access_authorization: AccessAuthorizationOption  # P28
    catalogue: CatalogueOption  # P27
    did_methods: list[str]  # P24
    superior_rules: str | None  # P14
    standards: list[Standard]  # P12
    timing: Timing  # P13, Annex B
    service_levels: ServiceLevels  # P13, Annex B
    policy_constraints: list[str]  # P10
    metadata: str | None  # P11
    governing_law: str | None  # P15
    regulation: str | None  # P16
    costs: str | None  # P17
    fees: str | None  # P18
    continuation: str | None  # P19
    recognised_data_spaces: list[RecognisedDataSpaceParameter]  # P20
    external_evidence: list[str]  # P21
    use_cases: list[UseCase]  # P22

    @model_validator(mode="after")
    def _use_cases_need_their_modules(self):
        for case in self.use_cases:
            if "onRequest" in case.who_may_obtain and not self.access_authorization.enabled:
                raise ValueError(f"Use case {case.name!r} needs access authorization (P28), which the profile does not enable.")
            if "delegated" in (case.on_whose_behalf or []) and not self.delegation.enabled:
                raise ValueError(f"Use case {case.name!r} needs delegation (P23), which the profile does not enable.")
        return self


class AccessionAgreement(ProfileModel):
    version: str
    title: str
    published_at: IsoDate
    text: list[str]


# ── Public pages ──────────────────────────────────────────────────


class OperatorEntry(ApiModel):
    participant_id: str
    role: Literal["issuer", "hostingProvider", "sharedServiceOperator"]
    service: str
    operator: str
    did: str
    since: IsoDate


class DirectoryMemberOf(ApiModel):
    participant_id: str
    name: str


class DirectoryEntry(ApiModel):
    participant_id: str
    did: str
    name: str
    country: str
    entity_type: EntityType
    connector_endpoint: str | None
    member_of: DirectoryMemberOf | None = None
    roles: list[AppointedRole]
    listed_since: IsoDate


class DirectorySummary(ApiModel):
    participants: int
    natural_persons: int
    communities: int
    countries: list[str]


TrustBasis = Literal["governingAuthority", "appointment", "externalRecognition", "recognisedDataSpace"]


class TrustedIssuerEntry(ApiModel):
    id: str
    did: str
    name: str
    credential_types: list[str]
    population: str
    valid_from: IsoDate
    valid_until: IsoDate
    basis: TrustBasis
    source_id: str | None = None
    data_space: str | None = None  # of the issuer, when it is a recognised one (7.2)


class BlockedDid(ApiModel):
    id: str
    did: str
    data_space: str | None = None
    reason: str
    added_at: IsoDate


class TrustedIssuerList(ApiModel):
    version: int
    published_at: IsoDate
    signed_by: str
    issuers: list[TrustedIssuerEntry]
    block_list: list[BlockedDid]


class TrustedIssuerDraft(ApiModel):
    based_on_version: int
    issuers: list[TrustedIssuerEntry]
    block_list: list[BlockedDid]
    changes: list[str]


class NewExternalIssuer(ApiModel):
    did: str
    name: str
    credential_types: list[str]
    population: str
    valid_until: AwareDatetime


# ── Credentials (10) ──────────────────────────────────────────────

CredentialStatus = Literal["valid", "suspended", "revoked", "expired"]


class StatusEntry(ApiModel):
    purpose: Literal["revocation", "suspension"]
    status_list_id: str
    status_list_credential: str
    index: int


class Credential(ApiModel):
    id: str
    type: str
    holder_id: str
    holder_did: str
    holder_name: str
    issuer_id: str
    issuer_did: str
    issuer_name: str
    issued_at: IsoDate
    valid_from: IsoDate
    valid_until: IsoDate
    status: CredentialStatus
    status_reason: str | None = None
    status_changed_at: IsoDate | None = None
    claims: dict[str, Any]
    replaces: str | None = None
    replaced_by: str | None = None
    delivery: Literal["pending", "delivered"]
    status_entries: list[StatusEntry]


class StatusList(ApiModel):
    id: str
    url: str
    purpose: Literal["revocation", "suspension"]
    size: int
    used: int
    set: int
    updated_at: IsoDate


class ReasonInput(ApiModel):
    reason: str = ""


class SuspensionInput(ReasonInput):
    emergency: bool = False


class RenewalInput(ApiModel):
    # The issuer's statement that it found the organisation and its data unchanged in the register.
    register_consulted: bool = False


class ReinstatementInput(ApiModel):
    reason: str | None = None


# ── Applications (3.2, 3.3) ───────────────────────────────────────

AdmissionCheckId = Literal["existence", "authorisation", "agreement", "didControl"]
CheckStatus = Literal["pending", "passed", "failed"]
EvidenceKind = Literal[
    "registerEntry",
    "emailDomain",
    "representativeDeclaration",
    "signedAgreement",
    "qualifiedSignature",
    "registerAuthority",
    "didProof",
    "communityConfirmation",
]
# What raises the assurance level from basic to substantial (3.2).
SubstantialEvidence = Literal["qualifiedSignature", "registerAuthority"]
OnboardingStage = Literal["application", "verification", "decision", "setup", "issuance", "testing", "active", "rejected", "cancelled"]


class Evidence(ApiModel):
    kind: EvidenceKind
    summary: str
    recorded_at: IsoDate


class AdmissionCheck(ApiModel):
    id: AdmissionCheckId
    status: CheckStatus
    confirmed_by: Literal["issuer", "community"] | None
    repeated_by_issuer: bool | None = None
    substantial_evidence: SubstantialEvidence | None = None
    evidence: list[Evidence]
    note: str | None = None
    checked_at: IsoDate | None = None
    checked_by: str | None = None


class ApplicationSource(ApiModel):
    kind: Literal["portal", "community"]
    community_id: str | None = None
    community_name: str | None = None


class ApplicantData(ApiModel):
    entity_type: EntityType
    legal_name: str
    legal_identifier: LegalIdentifier
    country: str
    contact: Contact
    requested_roles: list[RequestedRole]
    public_administration: bool
    website: str | None = None
    representative_declaration: bool


class AgreementAcceptance(ApiModel):
    version: str
    accepted_at: IsoDate
    signed_by: str
    qualified_signature_file: str | None = None
    register_authority: bool | None = None


class Decision(ApiModel):
    outcome: Literal["approved", "rejected"]
    reason: str | None = None
    decided_at: IsoDate
    decided_by: str


class OwnSetup(ApiModel):
    mode: Literal["own"]
    did: str = Field(max_length=500)
    dsp_endpoint: str = Field(max_length=1000)
    credential_service: str = Field(max_length=1000)


class HostedSetup(ApiModel):
    mode: Literal["hosted"]
    hosting_provider_id: str
    hosting_provider_name: str
    hosting_agreement_accepted_at: IsoDate
    provisioning: Literal["requested", "ready"]
    did: str | None = None


Setup = Annotated[OwnSetup | HostedSetup, Field(discriminator="mode")]


class HostedSetupInput(ApiModel):
    mode: Literal["hosted"]
    hosting_provider_id: str
    accept_hosting_agreement: bool = False


SetupInput = Annotated[OwnSetup | HostedSetupInput, Field(discriminator="mode")]


class DidChallenge(ApiModel):
    did: str
    challenge: str
    audience: str
    expires_at: IsoDate


class DidProofInput(ApiModel):
    jws: str


class ConformanceCheck(ApiModel):
    id: Literal["didResolves", "walletPresents", "catalogueAnswers", "unauthenticatedRejected"]
    passed: bool
    detail: str


class ConformanceResult(ApiModel):
    ran_at: IsoDate
    passed: bool
    checks: list[ConformanceCheck]


class Application(ApiModel):
    id: str
    reference: str
    stage: OnboardingStage
    source: ApplicationSource
    applicant: ApplicantData
    required_assurance: AssuranceLevel
    submitted_at: IsoDate
    email_confirmed_at: IsoDate | None = None
    agreement: AgreementAcceptance | None = None
    checks: list[AdmissionCheck]
    decision_due_at: IsoDate | None = None
    decision: Decision | None = None
    participant_id: str | None = None
    setup: Setup | None = None
    did_verified_at: IsoDate | None = None
    credential_id: str | None = None
    conformance: ConformanceResult | None = None
    activated_at: IsoDate | None = None


class NewApplication(ApiModel):
    applicant: ApplicantData


class ApplicationReceipt(ApiModel):
    id: str
    reference: str
    email: str


class EmailConfirmation(ApiModel):
    token: str


class EmailConfirmed(ApiModel):
    reference: str


class SignedCopy(ApiModel):
    file_name: str = Field(min_length=1, max_length=500)
    # The PDF in base64, up to 10 MiB before the encoding.
    content: str = Field(max_length=14_000_000)


class AgreementInput(ApiModel):
    version: str
    signed_by: str
    signed_copy: SignedCopy | None = None
    register_authority: bool | None = None


class EvidenceInput(ApiModel):
    kind: EvidenceKind
    summary: str


class CheckInput(ApiModel):
    status: Literal["passed", "failed"]
    note: str | None = None
    evidence: list[EvidenceInput] = []
    substantial_evidence: SubstantialEvidence | None = None


class RegistryLookupInput(ApiModel):
    identifier: LegalIdentifier
    country: str


class RegistryLookupResult(ApiModel):
    identifier: LegalIdentifier
    country: str
    register_name: str = Field(alias="register")
    found: bool
    registered_name: str | None = None
    status: Literal["active", "dissolved"] | None = None
    representatives: list[str] | None = None
    checked_at: IsoDate


RequestStatus = Literal["pending", "approved", "rejected"]


class RequestDecision(ApiModel):
    outcome: Literal["approved", "rejected"]
    reason: str | None = None


# ── Participants (3.5, 3.6, 9.5, 11.1) ────────────────────────────

ParticipantStatus = Literal["onboarding", "active", "suspended", "withdrawing", "withdrawn", "excluded"]
AccessMechanism = Literal["policy", "registry", "credential"]
AppointmentStatus = Literal["active", "suspended", "ended"]


class AppointmentScope(ApiModel):
    credential_types: list[str] | None = None
    population: str | None = None
    # An issuer's appointment that covers only the members of its own organisation (9.2, P8).
    members_only: bool | None = None
    service: str | None = None
    repeated_checks: list[AdmissionCheckId] | None = None


class Appointment(ApiModel):
    id: str
    participant_id: str
    organisation_name: str
    did: str
    role: AppointedRole
    scope: AppointmentScope
    appointed_at: IsoDate
    valid_until: IsoDate
    next_review_at: IsoDate
    last_reviewed_at: IsoDate | None = None
    baseline_verified: bool
    role_requirements_verified: bool
    status: AppointmentStatus
    status_reason: str | None = None


class NewAppointment(ApiModel):
    participant_id: str
    role: AppointedRole
    scope: AppointmentScope
    valid_until: AwareDatetime
    baseline_verified: bool
    role_requirements_verified: bool


class AppointmentReview(ApiModel):
    note: str | None = None


class AppointmentEnd(ApiModel):
    status: Literal["suspended", "ended"]
    reason: str = ""


class OptionalReason(ApiModel):
    reason: str | None = None


class ConnectorEndpoints(ApiModel):
    dsp_endpoint: str = Field(max_length=1000)
    credential_service: str = Field(max_length=1000)


class ParticipantReference(ApiModel):
    participant_id: str
    name: str
    did: str


class HostingReference(ApiModel):
    provider_id: str
    provider_name: str


class Withdrawal(ApiModel):
    requested_at: IsoDate
    effective_at: IsoDate
    reason: str | None = None


class WithdrawalInput(ApiModel):
    effective_at: AwareDatetime
    reason: str | None = None


class Participant(ApiModel):
    id: str
    did: str
    entity_type: EntityType
    legal_name: str
    legal_identifier: LegalIdentifier
    country: str
    contact: Contact
    assurance_level: AssuranceLevel
    public_administration: bool
    status: ParticipantStatus
    member_of: ParticipantReference | None = None
    connector: ConnectorEndpoints | None
    hosting: HostingReference | None = None
    access_mechanism: AccessMechanism | None = None
    appointments: list[Appointment]
    withdrawal: Withdrawal | None = None
    application_id: str | None = None
    admitted_at: IsoDate
    listed_since: IsoDate | None = None
    last_conformance: ConformanceResult | None = None


class RegisteredDataChange(ApiModel):
    legal_name: str | None = Field(None, max_length=500)
    legal_identifier: LegalIdentifier | None = None
    country: str | None = None
    did: str | None = Field(None, max_length=500)


class RegisteredDataChangeInput(RegisteredDataChange):
    # Required for a new DID: the challenge of POST /participants/{id}/did-challenge, signed with one of its keys.
    did_proof: str | None = Field(None, max_length=20_000)


class DidChangeInput(ApiModel):
    did: str = Field(max_length=500)


class ChangeRequest(ApiModel):
    id: str
    participant_id: str
    participant_name: str
    changes: RegisteredDataChange
    previous: RegisteredDataChange
    requested_at: IsoDate
    status: RequestStatus
    decided_at: IsoDate | None = None
    reason: str | None = None
    new_credential_id: str | None = None


# ── Measures (3.7) ────────────────────────────────────────────────

MeasureType = Literal["warning", "suspension", "exclusion"]
MeasureState = Literal["open", "remedied", "escalated", "lifted", "hearing", "excluded", "notExcluded"]


class Statement(ApiModel):
    by: Literal["participant", "governingAuthority"]
    author: str
    text: str
    at: IsoDate


class Appeal(ApiModel):
    grounds: str
    filed_at: IsoDate
    outcome: Literal["upheld", "dismissed"] | None = None
    reason: str | None = None
    decided_at: IsoDate | None = None


class Measure(ApiModel):
    id: str
    participant_id: str
    participant_name: str
    type: MeasureType
    state: MeasureState
    breach: str
    created_at: IsoDate
    created_by: str
    notified_at: IsoDate | None = None
    decided_by: GovernanceFunction
    remedy_until: IsoDate | None = None
    emergency: bool | None = None
    appeal_due_by: IsoDate | None = None
    statements: list[Statement]
    appeal: Appeal | None = None
    closed_at: IsoDate | None = None
    outcome: str | None = None


class NewWarning(ApiModel):
    type: Literal["warning"]
    breach: str
    remedy_until: AwareDatetime


class NewSuspension(ApiModel):
    type: Literal["suspension"]
    breach: str
    emergency: bool


class NewExclusion(ApiModel):
    type: Literal["exclusion"]
    breach: str


NewMeasure = Annotated[NewWarning | NewSuspension | NewExclusion, Field(discriminator="type")]


class StatementInput(ApiModel):
    text: str


class AppealInput(ApiModel):
    grounds: str


class WarningOutcome(ApiModel):
    outcome: Literal["remedied", "escalated"]
    reason: str | None = None


class ExclusionDecision(ApiModel):
    exclude: bool
    reason: str


class AppealDecision(ApiModel):
    outcome: Literal["upheld", "dismissed"]
    reason: str


# ── Recognised data spaces, reports (5.3, 7) ──────────────────────


class NewBlockedDid(ApiModel):
    did: str = Field(max_length=500)
    data_space: str | None = Field(None, max_length=200)
    reason: str


class RecognitionPrerequisites(ApiModel):
    checks_equivalent: bool
    standard_versions: bool
    did_methods: bool
    conformance_tested_with: str | None = None


class RecognisedIssuer(ApiModel):
    did: str
    name: str
    population: str


class NewRecognition(ApiModel):
    name: str = Field(max_length=500)
    data_space_id: str = Field(max_length=200)
    governing_authority: str = Field(max_length=500)
    issuers: list[RecognisedIssuer]
    mutual: bool
    notice_hours: int
    prerequisites: RecognitionPrerequisites
    valid_until: AwareDatetime


class RecognisedDataSpace(ApiModel):
    id: str
    name: str
    data_space_id: str
    governing_authority: str
    issuers: list[RecognisedIssuer]
    mutual: bool
    notice_hours: int
    prerequisites: RecognitionPrerequisites
    valid_until: IsoDate
    status: Literal["inPreparation", "active", "ended"]
    activated_at: IsoDate | None = None
    ended_at: IsoDate | None = None
    ended_reason: str | None = None


class Report(ApiModel):
    generated_at: IsoDate
    participants: int
    natural_persons: int
    admissions: int
    rejections: int
    suspensions: int
    exclusions: int
    withdrawals: int
    incidents: int
    pending_applications: int
    overdue_applications: int
    credentials_valid: int
    credentials_suspended: int


WorklistKind = Literal[
    "applicationsAwaitingDecision",
    "applicationsInVerification",
    "openWarnings",
    "suspensions",
    "exclusionHearings",
    "pendingAppeals",
    "openIncidents",
    "appointmentReviews",
]


class WorklistItem(ApiModel):
    kind: WorklistKind
    count: int
    next: IsoDate | None = None


# ── Delegation (module, P23) and access authorization (module, P28) ──


class NamedOfferings(ApiModel):
    model_config = ConfigDict(extra="forbid")

    offerings: list[Annotated[str, Field(min_length=1)]]

    @field_validator("offerings")
    @classmethod
    def _without_repetitions(cls, value: list[str]) -> list[str]:
        return list(dict.fromkeys(value))


class AllOfferings(ApiModel):
    model_config = ConfigDict(extra="forbid")

    all_offerings: Literal[True]


OfferingScope = NamedOfferings | AllOfferings
DelegationAction = Literal["read", "transfer"]


class DelegationScope(ApiModel):
    providers: list[str] | Literal["any"]
    data: OfferingScope
    actions: list[DelegationAction]

    @field_validator("providers", "actions")
    @classmethod
    def _without_repetitions(cls, value: list[str] | str) -> list[str] | str:
        return value if isinstance(value, str) else list(dict.fromkeys(value))


class DelegationTerms(ApiModel):
    """What the delegator signs, together with its DID in `iss`."""

    delegate_did: str
    on_behalf_of: str | None = Field(None, max_length=500)
    scope: DelegationScope
    valid_until: AwareDatetime


class NewDelegation(DelegationTerms):
    signature: str


class Delegation(ApiModel):
    id: str
    delegator_id: str
    delegator_name: str
    delegator_did: str
    delegate_id: str
    delegate_name: str
    delegate_did: str
    on_behalf_of: str | None = None
    scope: DelegationScope
    valid_until: IsoDate
    requested_at: IsoDate
    status: Literal["requested", "active", "rejected", "revoked", "expired"]
    credential_id: str | None = None
    reason: str | None = None


class AccessParties(ApiModel):
    consumer_id: str
    consumer_name: str
    consumer_did: str
    provider_id: str
    provider_name: str
    provider_did: str


class AccessRequest(AccessParties):
    id: str
    data: OfferingScope
    purpose: str
    valid_until: IsoDate
    requested_at: IsoDate
    decided_in: Literal["portal", "communityPlatform"]
    status: RequestStatus
    decided_at: IsoDate | None = None
    reason: str | None = None
    authorization_id: str | None = None


class NewAccessRequest(ApiModel):
    provider_did: str
    data: OfferingScope
    purpose: str
    valid_until: AwareDatetime


class AccessApproval(ApiModel):
    outcome: Literal["approved"]
    data: OfferingScope
    valid_until: AwareDatetime
    purpose: str | None = None
    may_pass_on: bool = False


class AccessRejection(ApiModel):
    outcome: Literal["rejected"]
    reason: str | None = None


AccessDecision = Annotated[AccessApproval | AccessRejection, Field(discriminator="outcome")]
AccessAuthorizationStatus = Literal["pendingEffect", "active", "withdrawn", "revoked", "expired"]


class AccessAuthorization(AccessParties):
    id: str
    mechanism: AccessMechanism
    request_id: str | None = None
    data: OfferingScope
    purpose: str | None = None
    may_pass_on: bool
    passed_on_by: ParticipantReference | None = None
    passed_on_from: str | None = None
    granted_at: IsoDate
    valid_from: IsoDate | None = None
    valid_until: IsoDate
    status: AccessAuthorizationStatus
    ended_at: IsoDate | None = None
    reason: str | None = None


class NewAccessGrant(ApiModel):
    recipient_did: str
    data: OfferingScope
    purpose: str | None = None
    valid_until: AwareDatetime


class MechanismInput(ApiModel):
    mechanism: AccessMechanism


# ── Communities (3.4) ─────────────────────────────────────────────


class CommunityMember(ApiModel):
    application_id: str
    participant_id: str | None = None
    name: str
    entity_type: EntityType
    legal_identifier: LegalIdentifier
    country: str
    stage: OnboardingStage
    participant_status: ParticipantStatus | None = None
    credential_status: CredentialStatus | None = None
    hosted: bool
    registered_at: IsoDate


class CommunitySummary(ApiModel):
    registered: int
    active_participants: int
    natural_persons: int
    onboarding: int


class CommunityInterfaceInfo(ApiModel):
    community_id: str
    appointment_id: str
    endpoint: str
    client_id: str
    population: str
    repeated_checks: list[AdmissionCheckId]


class RegisteredApplicant(ApiModel):
    entity_type: EntityType
    legal_name: str
    legal_identifier: LegalIdentifier
    country: str
    contact: Contact
    public_administration: bool
    website: str | None = None


class RegisteredAgreement(ApiModel):
    version: str
    signed_at: AwareDatetime
    signed_by: str
    acceptance_record: str = ""


class ConfirmedCheck(ApiModel):
    id: Literal["existence", "authorisation", "agreement"]
    evidence: str
    checked_at: AwareDatetime
    substantial_evidence: SubstantialEvidence | None = None


class HostedRegistration(ApiModel):
    mode: Literal["hosted"]
    hosting_provider_id: str


class CommunityRegistration(ApiModel):
    applicant: RegisteredApplicant
    agreement: RegisteredAgreement
    confirmed_checks: list[ConfirmedCheck]
    setup: Annotated[OwnSetup | HostedRegistration, Field(discriminator="mode")]


class CommunityRegistrationResult(ApiModel):
    registration_id: str
    stage: OnboardingStage
    did: str | None = None
    credential_id: str | None = None
    rejection_reason: str | None = None


class FirstIssuer(ApiModel):
    """The organisation whose checks nobody else can perform, as no issuer is appointed yet (9.2)."""

    organisation: RegisteredApplicant
    connector: ConnectorEndpoints | None = None
    agreement: RegisteredAgreement
    checks: list[ConfirmedCheck]
    scope: AppointmentScope
    valid_until: AwareDatetime
    baseline_verified: bool
    role_requirements_verified: bool


# ── Incidents (5.1) ───────────────────────────────────────────────

IncidentStatus = Literal["reported", "closed"]


class NewIncident(ApiModel):
    # Stated by a community that reports for its member (3.5).
    participant_id: str | None = None
    category: Literal["keyCompromise", "connectorBreach", "walletBreach", "other"]
    description: str
    aware_since: AwareDatetime
    affects_others: bool


class Incident(ApiModel):
    id: str
    participant_id: str
    participant_name: str
    category: Literal["keyCompromise", "connectorBreach", "walletBreach", "other"]
    description: str
    aware_since: IsoDate
    reported_at: IsoDate
    affects_others: bool
    status: IncidentStatus
    report: str | None = None
    closed_at: IsoDate | None = None


class IncidentClosure(ApiModel):
    report: str


# ── Session ───────────────────────────────────────────────────────


class SessionUser(ApiModel):
    id: str
    name: str
    email: str


class Session(ApiModel):
    user: SessionUser
    roles: list[ActorRole]
    functions: list[GovernanceFunction]
    participant_id: str | None = None
    application_id: str | None = None
    community_id: str | None = None
    issuer_id: str | None = None

    def has_role(self, *roles: ActorRole) -> bool:
        return any(role in self.roles for role in roles)
