// The contract between the portal and the Data Space Hub (API v2). API.md maps each endpoint to
// the PTF section it serves; section numbers below refer to ptf/spec/core.md.

export type Did = string;
/** ISO 8601 timestamp. */
export type IsoDate = string;
/** ISO 3166-1 alpha-2. */
export type CountryCode = string;

export interface Page<T> {
  items: T[];
  total: number;
}

export interface ListQuery {
  offset?: number;
  limit?: number;
  q?: string;
}

// ── Identity and roles (1, 9.1) ────────────────────────────────────

export type AssuranceLevel = "basic" | "substantial";
export type LegalIdentifierType = "vat" | "eori" | "lei" | "nationalRegister";
export type EntityType = "legalEntity" | "naturalPerson";

export interface LegalIdentifier {
  type: LegalIdentifierType;
  value: string;
  /** Which national register, e.g. a register of agricultural holdings (P7); not a credential claim. */
  register?: string;
}

export type AppointedRole = "issuer" | "hostingProvider" | "sharedServiceOperator" | "communityRegistration";
export type RequestedRole = "participant" | AppointedRole;
export type GovernanceFunction = "steering" | "admission" | "technical";
export type ActorRole = "applicant" | "participant" | "community" | "issuer" | "governingAuthority";

export interface Contact {
  name: string;
  email: string;
  phone?: string;
  position?: string;
}

// ── Profile (14.1) ─────────────────────────────────────────────────

export type AssuranceSubject = "participant" | "naturalPerson" | "publicAdministration" | AppointedRole;

export interface AssuranceRule {
  appliesTo: AssuranceSubject;
  level: AssuranceLevel;
}

export interface IdentifierOption {
  type: LegalIdentifierType;
  label: string;
  register?: string;
}

export interface AcceptedCredential {
  type: string;
  kind: "profileDefined" | "external";
  schema?: string;
  issuers: string[];
  purpose: string;
  maxValidityMonths: number | null;
}

export type TimingKey =
  | "admissionDecision"
  | "changeReporting"
  | "withdrawalNotice"
  | "remedyPeriod"
  | "appealPeriod"
  | "membershipValidity"
  | "delegationValidity"
  | "statusUpdate"
  | "emergencySuspension"
  | "appointedRoleReview"
  | "incidentReporting";

export interface TimingValue {
  value: number;
  unit: "days" | "workingDays" | "hours" | "months";
  /** True while the value is a placeholder of core Annex B. */
  provisional: boolean;
}

export interface DataSpaceProfile {
  dataSpace: { id: string; name: string };
  profileVersion: string;
  coreVersion: string;
  /** Public address of the PCSS Trust Framework documents. */
  frameworkUrl?: string;
  governingAuthority: string;
  functions: Record<GovernanceFunction, string>;
  representation: string;
  eligibility: string | null;
  assuranceLevels: AssuranceRule[];
  acceptedIdentifiers: { legalEntity: IdentifierOption[]; naturalPerson: IdentifierOption[] };
  issuers: string;
  acceptedCredentials: AcceptedCredential[];
  naturalPersons: { admitted: boolean; onlyThroughCommunity: boolean; description: string | null };
  communityRegistration: { enabled: boolean; repeatedChecks: AdmissionCheckId[] };
  delegation: { enabled: boolean; categories: string[] };
  didMethods: string[];
  superiorRules: string | null;
  standards: { area: string; standard: string }[];
  timing: Record<TimingKey, TimingValue>;
}

export interface AccessionAgreement {
  version: string;
  title: string;
  publishedAt: IsoDate;
  /** Paragraphs of the agreement text. */
  text: string[];
}

export interface OperatorEntry {
  participantId: string;
  role: Exclude<AppointedRole, "communityRegistration">;
  service: string;
  operator: string;
  did: Did;
  since: IsoDate;
}

// ── Applications and onboarding (3.2, 3.3, 3.4) ────────────────────

export type AdmissionCheckId = "existence" | "authorisation" | "agreement" | "didControl";
export type CheckStatus = "pending" | "passed" | "failed";

export type EvidenceKind =
  | "registerEntry"
  | "emailDomain"
  | "representativeDeclaration"
  | "signedAgreement"
  | "qualifiedSignature"
  | "registerAuthority"
  | "didProof"
  | "communityConfirmation";

export interface Evidence {
  kind: EvidenceKind;
  summary: string;
  recordedAt: IsoDate;
}

export interface AdmissionCheck {
  id: AdmissionCheckId;
  status: CheckStatus;
  confirmedBy: "issuer" | "community" | null;
  /** Community submissions only: the issuer repeats this check (P26). */
  repeatedByIssuer?: boolean;
  evidence: Evidence[];
  note?: string;
  checkedAt?: IsoDate;
  checkedBy?: string;
}

export type OnboardingStage =
  | "application"
  | "verification"
  | "decision"
  | "setup"
  | "issuance"
  | "testing"
  | "active"
  | "rejected"
  | "cancelled";

export type ApplicationSource =
  | { kind: "portal" }
  | { kind: "community"; communityId: string; communityName: string };

export interface ApplicantData {
  entityType: EntityType;
  legalName: string;
  legalIdentifier: LegalIdentifier;
  country: CountryCode;
  contact: Contact;
  requestedRoles: RequestedRole[];
  publicAdministration: boolean;
  website?: string;
  /** The person applying declares that it may act for the applicant (3.2). */
  representativeDeclaration: boolean;
}

export interface AgreementAcceptance {
  version: string;
  acceptedAt: IsoDate;
  signedBy: string;
  qualifiedSignatureFile?: string;
  /** The register lists the signatory as a representative, which also gives substantial assurance. */
  registerAuthority?: boolean;
}

export interface Decision {
  outcome: "approved" | "rejected";
  reason?: string;
  decidedAt: IsoDate;
  decidedBy: string;
}

export type Setup =
  | { mode: "own"; did: Did; dspEndpoint: string; credentialService: string }
  | {
      mode: "hosted";
      hostingProviderId: string;
      hostingProviderName: string;
      hostingAgreementAcceptedAt: IsoDate;
      provisioning: "requested" | "ready";
      did?: Did;
    };

export type SetupInput =
  | { mode: "own"; did: Did; dspEndpoint: string; credentialService: string }
  | { mode: "hosted"; hostingProviderId: string; acceptHostingAgreement: true };

export interface DidChallenge {
  did: Did;
  challenge: string;
  audience: Did;
  expiresAt: IsoDate;
}

export type ConformanceCheckId = "didResolves" | "walletPresents" | "catalogueAnswers" | "unauthenticatedRejected";

export interface ConformanceResult {
  ranAt: IsoDate;
  passed: boolean;
  checks: { id: ConformanceCheckId; passed: boolean; detail: string }[];
}

export interface Application {
  id: string;
  reference: string;
  stage: OnboardingStage;
  source: ApplicationSource;
  applicant: ApplicantData;
  requiredAssurance: AssuranceLevel;
  submittedAt: IsoDate;
  emailConfirmedAt?: IsoDate;
  agreement?: AgreementAcceptance;
  checks: AdmissionCheck[];
  /** Set once the application is complete (3.3 step 3, admission decision time). */
  decisionDueAt?: IsoDate;
  decision?: Decision;
  setup?: Setup;
  didVerifiedAt?: IsoDate;
  credentialId?: string;
  conformance?: ConformanceResult;
  participantId?: string;
  activatedAt?: IsoDate;
}

export interface NewApplication {
  applicant: ApplicantData;
}

export interface ApplicationReceipt {
  id: string;
  reference: string;
  email: string;
  /** Mock only: the link the hub would send by email. */
  confirmationLink?: string;
}

export interface ApplicationQuery extends ListQuery {
  stage?: OnboardingStage[];
  source?: "portal" | "community";
  communityId?: string;
}

export interface RegistryLookupResult {
  identifier: LegalIdentifier;
  country: CountryCode;
  register: string;
  found: boolean;
  registeredName?: string;
  status?: "active" | "dissolved";
  representatives?: string[];
  checkedAt: IsoDate;
}

// ── Participants (3.5, 3.6, 9.5, 11.1) ─────────────────────────────

export type ParticipantStatus = "onboarding" | "active" | "suspended" | "withdrawing" | "withdrawn" | "excluded";

export interface ConnectorEndpoints {
  dspEndpoint: string;
  credentialService: string;
}

export interface Withdrawal {
  requestedAt: IsoDate;
  effectiveAt: IsoDate;
  reason?: string;
}

export interface Participant {
  id: string;
  did: Did;
  entityType: EntityType;
  legalName: string;
  legalIdentifier: LegalIdentifier;
  country: CountryCode;
  contact: Contact;
  assuranceLevel: AssuranceLevel;
  publicAdministration: boolean;
  status: ParticipantStatus;
  memberOf?: { participantId: string; name: string; did: Did };
  connector: ConnectorEndpoints | null;
  hosting?: { providerId: string; providerName: string };
  appointments: Appointment[];
  withdrawal?: Withdrawal;
  applicationId: string;
  admittedAt: IsoDate;
  listedSince?: IsoDate;
  lastConformance?: ConformanceResult;
}

export interface ParticipantQuery extends ListQuery {
  status?: ParticipantStatus[];
  memberOf?: string;
}

export interface DirectoryEntry {
  participantId: string;
  did: Did;
  name: string;
  country: CountryCode;
  entityType: EntityType;
  connectorEndpoint: string | null;
  memberOf?: { participantId: string; name: string };
  roles: AppointedRole[];
  listedSince: IsoDate;
}

export interface DirectoryQuery extends ListQuery {
  country?: CountryCode;
  entityType?: EntityType;
}

/** Fields of the MembershipCredential a participant can ask to change (3.5, 10.4). */
export interface RegisteredDataChange {
  legalName?: string;
  legalIdentifier?: LegalIdentifier;
  country?: CountryCode;
  did?: Did;
}

export type RequestStatus = "pending" | "approved" | "rejected";

export interface ChangeRequest {
  id: string;
  participantId: string;
  participantName: string;
  changes: RegisteredDataChange;
  previous: RegisteredDataChange;
  requestedAt: IsoDate;
  status: RequestStatus;
  decidedAt?: IsoDate;
  reason?: string;
  newCredentialId?: string;
}

// ── Credentials (10) ───────────────────────────────────────────────

export type CredentialStatus = "valid" | "suspended" | "revoked" | "expired";

/** A BitstringStatusListEntry; a credential carries one per purpose (see API.md on the schema). */
export interface StatusEntry {
  purpose: "revocation" | "suspension";
  statusListId: string;
  /** URL of the status list credential. */
  statusListCredential: string;
  index: number;
}

export interface Credential {
  id: string;
  type: string;
  holderId: string;
  holderDid: Did;
  holderName: string;
  issuerId: string;
  issuerDid: Did;
  issuerName: string;
  issuedAt: IsoDate;
  validFrom: IsoDate;
  validUntil: IsoDate;
  status: CredentialStatus;
  statusReason?: string;
  statusChangedAt?: IsoDate;
  claims: Record<string, unknown>;
  replaces?: string;
  replacedBy?: string;
  delivery: "pending" | "delivered";
  statusEntries: StatusEntry[];
}

export interface CredentialQuery extends ListQuery {
  holderId?: string;
  issuerId?: string;
  status?: CredentialStatus[];
  type?: string;
}

export interface RenewalRequest {
  id: string;
  credentialId: string;
  credentialType: string;
  participantId: string;
  participantName: string;
  requestedAt: IsoDate;
  status: RequestStatus;
  decidedAt?: IsoDate;
  reason?: string;
  newCredentialId?: string;
}

export interface StatusList {
  id: string;
  url: string;
  purpose: "revocation" | "suspension";
  size: number;
  used: number;
  set: number;
  updatedAt: IsoDate;
}

export interface RequestDecision {
  outcome: "approved" | "rejected";
  reason?: string;
}

// ── Measures (3.7) ─────────────────────────────────────────────────

export type MeasureType = "warning" | "suspension" | "exclusion";

/** warning: open → remedied | escalated; suspension: open → lifted; exclusion: hearing → excluded | notExcluded */
export type MeasureState = "open" | "remedied" | "escalated" | "lifted" | "hearing" | "excluded" | "notExcluded";

export interface Statement {
  by: "participant" | "governingAuthority";
  author: string;
  text: string;
  at: IsoDate;
}

export interface Appeal {
  grounds: string;
  filedAt: IsoDate;
  outcome?: "upheld" | "dismissed";
  reason?: string;
  decidedAt?: IsoDate;
}

export interface Measure {
  id: string;
  participantId: string;
  participantName: string;
  type: MeasureType;
  state: MeasureState;
  breach: string;
  createdAt: IsoDate;
  createdBy: string;
  decidedBy: GovernanceFunction;
  remedyUntil?: IsoDate;
  emergency?: boolean;
  /** Suspensions from creation, exclusions from the decision (appeal period). */
  appealDueBy?: IsoDate;
  statements: Statement[];
  appeal?: Appeal;
  closedAt?: IsoDate;
  outcome?: string;
}

export type NewMeasure =
  | { type: "warning"; breach: string; remedyUntil: IsoDate }
  | { type: "suspension"; breach: string; emergency: boolean }
  | { type: "exclusion"; breach: string };

export interface MeasureQuery {
  participantId?: string;
  type?: MeasureType;
  open?: boolean;
  appealPending?: boolean;
}

// ── Appointments and trust lists (1.3, 7, 9.2, 9.3, 11.2) ──────────

export interface AppointmentScope {
  credentialTypes?: string[];
  population?: string;
  service?: string;
  repeatedChecks?: AdmissionCheckId[];
}

export type AppointmentStatus = "active" | "suspended" | "ended";

export interface Appointment {
  id: string;
  participantId: string;
  organisationName: string;
  did: Did;
  role: AppointedRole;
  scope: AppointmentScope;
  appointedAt: IsoDate;
  validUntil: IsoDate;
  nextReviewAt: IsoDate;
  lastReviewedAt?: IsoDate;
  baselineVerified: boolean;
  roleRequirementsVerified: boolean;
  status: AppointmentStatus;
  statusReason?: string;
}

export interface NewAppointment {
  participantId: string;
  role: AppointedRole;
  scope: AppointmentScope;
  validUntil: IsoDate;
  baselineVerified: boolean;
  roleRequirementsVerified: boolean;
}

export type TrustBasis = "governingAuthority" | "appointment" | "externalRecognition" | "recognisedDataSpace";

export interface TrustedIssuerEntry {
  id: string;
  did: Did;
  name: string;
  credentialTypes: string[];
  population: string;
  validFrom: IsoDate;
  validUntil: IsoDate;
  basis: TrustBasis;
  sourceId?: string;
}

export interface BlockedDid {
  id: string;
  did: Did;
  dataSpace?: string;
  reason: string;
  addedAt: IsoDate;
}

export interface TrustedIssuerList {
  version: number;
  publishedAt: IsoDate;
  signedBy: Did;
  issuers: TrustedIssuerEntry[];
  blockList: BlockedDid[];
}

export interface TrustedIssuerDraft {
  basedOnVersion: number;
  issuers: TrustedIssuerEntry[];
  blockList: BlockedDid[];
  changes: string[];
}

export interface NewExternalIssuer {
  did: Did;
  name: string;
  credentialTypes: string[];
  population: string;
  validUntil: IsoDate;
}

export interface NewBlockedDid {
  did: Did;
  dataSpace?: string;
  reason: string;
}

export interface RecognitionPrerequisites {
  checksEquivalent: boolean;
  standardVersions: boolean;
  didMethods: boolean;
  conformanceTestedWith?: Did;
}

export interface RecognisedDataSpace {
  id: string;
  name: string;
  dataSpaceId: string;
  governingAuthority: string;
  issuers: { did: Did; name: string; population: string }[];
  mutual: boolean;
  noticeHours: number;
  prerequisites: RecognitionPrerequisites;
  validUntil: IsoDate;
  status: "inPreparation" | "active" | "ended";
  activatedAt?: IsoDate;
  endedAt?: IsoDate;
  endedReason?: string;
}

export type NewRecognition = Omit<RecognisedDataSpace, "id" | "status" | "activatedAt" | "endedAt" | "endedReason">;

export interface Report {
  generatedAt: IsoDate;
  participants: number;
  naturalPersons: number;
  admissions: number;
  rejections: number;
  suspensions: number;
  exclusions: number;
  withdrawals: number;
  incidents: number;
  pendingApplications: number;
  overdueApplications: number;
  credentialsValid: number;
  credentialsSuspended: number;
}

// ── Delegation (module, P23) ───────────────────────────────────────

export type DelegationAction = "read" | "transfer";

export interface DelegationScope {
  providers: Did[] | "any";
  data: { offerings?: string[]; category?: string };
  actions: DelegationAction[];
}

export interface Delegation {
  id: string;
  delegatorId: string;
  delegatorName: string;
  delegatorDid: Did;
  delegateId: string;
  delegateName: string;
  delegateDid: Did;
  onBehalfOf?: string;
  scope: DelegationScope;
  validUntil: IsoDate;
  requestedAt: IsoDate;
  status: "requested" | "active" | "rejected" | "revoked" | "expired";
  credentialId?: string;
  reason?: string;
}

export interface NewDelegation {
  delegateDid: Did;
  onBehalfOf?: string;
  scope: DelegationScope;
  validUntil: IsoDate;
  /** JWS over the request, signed with a key from the delegator's DID document. */
  signature: string;
}

// ── Communities (3.4) ──────────────────────────────────────────────

export interface CommunityMember {
  applicationId: string;
  participantId?: string;
  name: string;
  entityType: EntityType;
  legalIdentifier: LegalIdentifier;
  country: CountryCode;
  stage: OnboardingStage;
  participantStatus?: ParticipantStatus;
  credentialStatus?: CredentialStatus;
  hosted: boolean;
  registeredAt: IsoDate;
}

export interface CommunityInterfaceInfo {
  communityId: string;
  appointmentId: string;
  endpoint: string;
  clientId: string;
  population: string;
  repeatedChecks: AdmissionCheckId[];
}

export interface CommunityRegistration {
  applicant: Omit<ApplicantData, "representativeDeclaration" | "requestedRoles">;
  agreement: { version: string; signedAt: IsoDate; signedBy: string };
  confirmedChecks: { id: Exclude<AdmissionCheckId, "didControl">; evidence: string; checkedAt: IsoDate }[];
  setup: { mode: "hosted"; hostingProviderId: string } | { mode: "own"; did: Did; dspEndpoint: string; credentialService: string };
}

export interface CommunityRegistrationResult {
  registrationId: string;
  stage: OnboardingStage;
  did?: Did;
  credentialId?: string;
  rejectionReason?: string;
}

// ── Incidents (5.1) ────────────────────────────────────────────────

export type IncidentCategory = "keyCompromise" | "connectorBreach" | "walletBreach" | "other";

export interface Incident {
  id: string;
  participantId: string;
  participantName: string;
  category: IncidentCategory;
  description: string;
  awareSince: IsoDate;
  reportedAt: IsoDate;
  affectsOthers: boolean;
  status: "reported" | "closed";
  report?: string;
  closedAt?: IsoDate;
}

export interface NewIncident {
  category: IncidentCategory;
  description: string;
  awareSince: IsoDate;
  affectsOthers: boolean;
}

// ── Session ────────────────────────────────────────────────────────

export interface Session {
  user: { id: string; name: string; email: string };
  roles: ActorRole[];
  functions: GovernanceFunction[];
  participantId?: string;
  applicationId?: string;
  /** The participant id of the community the user operates. */
  communityId?: string;
  /** The participant id of the issuer the user operates. */
  issuerId?: string;
}
