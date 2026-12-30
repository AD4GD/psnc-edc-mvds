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
  /** 25 when omitted, at most 100. */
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

/** How a provider's decision takes effect in its connector (access authorization module). */
export type AccessMechanism = "policy" | "registry" | "credential";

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
  | "authorizationValidity"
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
  /** P23: delegation (12.5); its maximum validity is `timing.delegationValidity`. */
  delegation: { enabled: boolean };
  /**
   * P28: access authorization (12.7), with the mechanisms providers may use, whether holders may pass an
   * authorization on, the access request service and the issuers of the AccessAuthorizationCredential; its
   * maximum validity is `timing.authorizationValidity`.
   */
  accessAuthorization: { enabled: boolean; mechanisms: AccessMechanism[]; passingOn: boolean; service: string | null; issuers: string | null };
  /** P27: the catalogue service (11.1), and whether it lists the offerings open to all members for the public (12.1). */
  catalogue: { enabled: boolean; visibleToVisitors: boolean };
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
  | "emailConfirmation"
  | "representativeDeclaration"
  | "signedAgreement"
  | "qualifiedSignature"
  | "registerAuthority"
  | "didProof"
  | "communityConfirmation";

/** What gives substantial assurance (3.2): the signature on the uploaded agreement, or the signatory's authority in the register. */
export type SubstantialEvidence = "qualifiedSignature" | "registerAuthority";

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
  /** The issuer, or the community that confirmed the check, verified it. */
  substantialEvidence?: SubstantialEvidence;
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

/** The signed agreement as a PDF in base64, at most 10 MB before the encoding. */
export interface SignedCopy {
  fileName: string;
  content: string;
}

export interface AgreementAcceptance {
  version: string;
  acceptedAt: IsoDate;
  signedBy: string;
  /** The name of the uploaded signed copy. */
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
  /** The mechanism the provider uses for all its offerings available on request (P28). */
  accessMechanism?: AccessMechanism;
  appointments: Appointment[];
  withdrawal?: Withdrawal;
  /** Absent for a participant that was not admitted through the hub, such as the first issuer. */
  applicationId?: string;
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

export interface DirectorySummary {
  participants: number;
  naturalPersons: number;
  communities: number;
  /** The countries of the listed participants. */
  countries: CountryCode[];
}

/** Fields of the MembershipCredential a participant can ask to change (3.5, 10.4). */
export interface RegisteredDataChange {
  legalName?: string;
  legalIdentifier?: LegalIdentifier;
  country?: CountryCode;
  did?: Did;
}

export interface RegisteredDataChangeInput extends RegisteredDataChange {
  /** Required for a new DID: the challenge for it, signed as a compact JWS with a key of its DID document. */
  didProof?: string;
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

// ── Catalogue (11.1, 12) ───────────────────────────────────────────

/** An offering indexed by the catalogue service, as DCAT describes it in the provider's catalogue. */
export interface CatalogueOffering {
  /** Opaque key of the hub; the provider's catalogue knows the offering by `datasetId`. */
  id: string;
  datasetId: string;
  title: string;
  description: string;
  keywords: string[];
  provider: { participantId: string; name: string; did: Did; country: CountryCode };
  dspEndpoint: string;
  /** dcat:mediaType of each distribution. */
  mediaTypes: string[];
  license?: string;
  conformsTo?: string;
  spatial?: string;
  /** The extent of dct:spatial: its dcat:bbox, or the envelope of its geometry. */
  bbox?: Bbox;
  temporal?: { start: IsoDate; end?: IsoDate };
  landingPage?: string;
  /**
   * A preview image, from the dataset's foaf:depiction. The hub serves a copy the catalogue service
   * fetched, so the browser never contacts the provider.
   */
  image?: string;
  /** The visibility policy (EDC: access policy): whom the catalogue lists the offering for, in words (12.2). */
  visibility: { openToAllMembers: boolean; conditions: string[] };
  offers: ContractOffer[];
  modified: IsoDate;
  indexedAt: IsoDate;
}

/** A contract offer (odrl:hasPolicy), stated by the hub in words so that the portal does not interpret ODRL. */
export interface ContractOffer {
  id: string;
  /** The constraints the provider's connector evaluates (12.2). */
  conditions: string[];
  /** Standard usage terms (12.3): binding as contract terms, never evaluated by a connector. */
  usageTerms: string[];
  /** The policy contains the `authorization` constraint, so the offering is available on request (12.7). */
  onRequest: boolean;
}

/** West, south, east, north, in degrees (WGS 84). */
export type Bbox = [west: number, south: number, east: number, north: number];

/** Offerings whose area contains a point, or overlaps (`intersects`) or lies inside (`within`) a box. */
export type CatalogueArea = { kind: "point"; lon: number; lat: number } | { kind: "box"; bbox: Bbox; relation: "intersects" | "within" };

export interface CatalogueQuery extends ListQuery {
  providerId?: string;
  keyword?: string;
  area?: CatalogueArea;
}

export interface CatalogueKeyword {
  value: string;
  offerings: number;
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
  /** Valid credentials the issuer renews (10.4): not replaced, expiring within 30 days, not a delegation or an authorization. */
  renewalDue?: boolean;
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
  /** When the participant was notified, which starts the hearing before an exclusion. */
  notifiedAt?: IsoDate;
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

export interface MeasureQuery extends ListQuery {
  participantId?: string;
  type?: MeasureType;
  open?: boolean;
  appealPending?: boolean;
  /** Only measures with an appeal, the pending appeals first. */
  appealed?: boolean;
}

// ── Appointments and trust lists (1.3, 7, 9.2, 9.3, 11.2) ──────────

export interface AppointmentScope {
  credentialTypes?: string[];
  population?: string;
  /** Issuers only: the appointment covers the members of the issuer's own organisation and nobody else (9.2, P8). */
  membersOnly?: boolean;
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
  /** Of the issuer, when it is a recognised one (7.2). */
  dataSpace?: string;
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

export type WorklistKind =
  | "applicationsAwaitingDecision"
  | "applicationsInVerification"
  | "openWarnings"
  | "suspensions"
  | "exclusionHearings"
  | "pendingAppeals"
  | "openIncidents"
  | "appointmentReviews";

/** What awaits the governing authority; the hub leaves out the kinds with nothing pending. */
export interface WorklistItem {
  kind: WorklistKind;
  count: number;
  /** The earliest decision deadline, remedy date, filing date or review date among them. */
  next?: IsoDate;
}

// ── Delegation (module, P23) ───────────────────────────────────────

export type DelegationAction = "read" | "transfer";

/** Offerings by the dataset id in the provider's catalogue (12.1), or all offerings of the provider in question. */
export type OfferingScope = { offerings: string[] } | { allOfferings: true };

export interface DelegationScope {
  providers: Did[] | "any";
  data: OfferingScope;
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

/** The delegator signs its DID in `iss` together with every field except `signature`. */
export interface NewDelegation {
  delegateDid: Did;
  onBehalfOf?: string;
  scope: DelegationScope;
  validUntil: IsoDate;
  /** JWS over the request, signed with a key from the delegator's DID document. */
  signature: string;
}

// ── Access authorization (module, 12.7, P28) ───────────────────────

interface AccessParties {
  consumerId: string;
  consumerName: string;
  consumerDid: Did;
  providerId: string;
  providerName: string;
  providerDid: Did;
}

export interface AccessRequest extends AccessParties {
  id: string;
  /** Offerings of the provider that are available on request, or all of them. */
  data: OfferingScope;
  /** The intended purpose, as the consumer states it. */
  purpose: string;
  /** End of the requested period, which starts when the authorization takes effect. */
  validUntil: IsoDate;
  requestedAt: IsoDate;
  /** A member registered through a community decides in the community's platform (3.4). */
  decidedIn: "portal" | "communityPlatform";
  /** The consumer sees an approval as pending until the authorization has taken effect. */
  status: RequestStatus;
  decidedAt?: IsoDate;
  /** Of a rejection; the provider should state one. */
  reason?: string;
  authorizationId?: string;
}

export interface NewAccessRequest {
  providerDid: Did;
  data: OfferingScope;
  purpose: string;
  validUntil: IsoDate;
}

/** An approval grants the requested or a narrower scope and period. */
export type AccessDecision =
  | { outcome: "approved"; data: OfferingScope; validUntil: IsoDate; purpose?: string; mayPassOn?: boolean }
  | { outcome: "rejected"; reason?: string };

/**
 * `pendingEffect`: decided, but not yet put into effect by the provider's policy management or registry.
 * `withdrawn`: ended by the provider or the participant that passed it on. `revoked`: ended with a
 * membership, with its credential or with the authorization it was passed on from.
 */
export type AccessAuthorizationStatus = "pendingEffect" | "active" | "withdrawn" | "revoked" | "expired";

/** The consumer fields name the holder, whether the provider approved its request or it was passed on to it. */
export interface AccessAuthorization extends AccessParties {
  /** Under the credential mechanism, the id of the AccessAuthorizationCredential. */
  id: string;
  mechanism: AccessMechanism;
  /** Absent on an authorization passed on, which has no request. */
  requestId?: string;
  data: OfferingScope;
  /** The purpose of use, binding as a usage term (12.3). */
  purpose?: string;
  mayPassOn: boolean;
  passedOnBy?: { participantId: string; name: string; did: Did };
  /** The id of the original authorization. */
  passedOnFrom?: string;
  grantedAt: IsoDate;
  /** Set once the authorization takes effect. */
  validFrom?: IsoDate;
  validUntil: IsoDate;
  status: AccessAuthorizationStatus;
  endedAt?: IsoDate;
  reason?: string;
}

/** A grant with which the holder of an authorization admits another participant. */
export interface NewAccessGrant {
  recipientDid: Did;
  /** Within the scope of the original. */
  data: OfferingScope;
  /** Only where the original states no purpose; otherwise the original's applies. */
  purpose?: string;
  /** No later than the end of the original. */
  validUntil: IsoDate;
}

export interface AccessQuery extends ListQuery {
  participantId?: string;
  /**
   * Narrows `participantId` to its offerings (`provider`), to what it requested or holds (`consumer`) or to
   * the authorizations it passed on to others (`passer`).
   */
  side?: "provider" | "consumer" | "passer";
  providerId?: string;
  /** The requests to and authorizations from the members of this community. */
  communityId?: string;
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

export interface CommunitySummary {
  registered: number;
  activeParticipants: number;
  /** Of the active participants. */
  naturalPersons: number;
  onboarding: number;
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
  /**
   * `acceptanceRecord` identifies the community's record of the member's explicit acceptance; acceptance of
   * the platform's own terms of use does not count (3.4).
   */
  agreement: { version: string; signedAt: IsoDate; signedBy: string; acceptanceRecord: string };
  confirmedChecks: { id: Exclude<AdmissionCheckId, "didControl">; evidence: string; checkedAt: IsoDate; substantialEvidence?: SubstantialEvidence }[];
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
  /** Stated by a community that reports for its member. */
  participantId?: string;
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
