import type {
  AccessAuthorization,
  AccessAuthorizationStatus,
  AccessDecision,
  AccessMechanism,
  AccessionAgreement,
  AccessQuery,
  AccessRequest,
  AdmissionCheckId,
  Appointment,
  Application,
  ApplicationQuery,
  ApplicationReceipt,
  BlockedDid,
  CatalogueOffering,
  CatalogueQuery,
  ChangeRequest,
  CommunityInterfaceInfo,
  CommunityMember,
  CommunitySummary,
  CommunityRegistration,
  CommunityRegistrationResult,
  ConformanceResult,
  Contact,
  ConnectorEndpoints,
  Credential,
  CredentialQuery,
  DataSpaceProfile,
  Delegation,
  DidChallenge,
  DirectoryEntry,
  DirectoryQuery,
  DirectorySummary,
  CatalogueKeyword,
  Evidence,
  Incident,
  LegalIdentifier,
  ListQuery,
  Measure,
  MeasureQuery,
  NewApplication,
  NewAccessGrant,
  NewAccessRequest,
  NewAppointment,
  NewBlockedDid,
  NewDelegation,
  NewExternalIssuer,
  NewIncident,
  NewMeasure,
  NewRecognition,
  OperatorEntry,
  Page,
  Participant,
  ParticipantQuery,
  RecognisedDataSpace,
  RecognitionPrerequisites,
  RegisteredDataChangeInput,
  RegistryLookupResult,
  Report,
  RequestDecision,
  RequestStatus,
  Session,
  SetupInput,
  SignedCopy,
  StatusList,
  SubstantialEvidence,
  TrustedIssuerDraft,
  TrustedIssuerList,
  WorklistItem,
} from "./types";

/** Error body of every non-2xx response: `{ "code": "...", "message": "..." }`. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export interface HubApi {
  // Public
  getProfile(): Promise<DataSpaceProfile>;
  getAccessionAgreement(): Promise<AccessionAgreement>;
  listOperators(): Promise<OperatorEntry[]>;
  listDirectory(query?: DirectoryQuery): Promise<Page<DirectoryEntry>>;
  getDirectorySummary(): Promise<DirectorySummary>;
  getDirectoryEntry(participantId: string): Promise<DirectoryEntry>;
  getTrustedIssuerList(): Promise<TrustedIssuerList>;
  listCatalogue(query?: CatalogueQuery): Promise<Page<CatalogueOffering>>;
  /** The most frequent keywords, at most 30. */
  listCatalogueKeywords(): Promise<CatalogueKeyword[]>;
  getCatalogueOffering(id: string): Promise<CatalogueOffering>;
  submitApplication(body: NewApplication): Promise<ApplicationReceipt>;
  confirmEmail(token: string): Promise<{ reference: string }>;

  getSession(): Promise<Session>;

  // Applications
  listApplications(query?: ApplicationQuery): Promise<Page<Application>>;
  getApplication(id: string): Promise<Application>;
  acceptAgreement(
    id: string,
    body: { version: string; signedBy: string; signedCopy?: SignedCopy; registerAuthority?: boolean },
  ): Promise<Application>;
  /** The PDF that the applicant uploaded. */
  getSignedCopy(applicationId: string): Promise<Blob>;
  recordCheck(
    id: string,
    checkId: AdmissionCheckId,
    body: { status: "passed" | "failed"; note?: string; evidence?: Evidence[]; substantialEvidence?: SubstantialEvidence },
  ): Promise<Application>;
  lookupRegistry(body: { identifier: LegalIdentifier; country: string }): Promise<RegistryLookupResult>;
  decideApplication(id: string, body: RequestDecision): Promise<Application>;
  saveSetup(id: string, body: SetupInput): Promise<Application>;
  createDidChallenge(id: string): Promise<DidChallenge>;
  submitDidProof(id: string, body: { jws: string }): Promise<Application>;
  runApplicationConformanceTest(id: string): Promise<Application>;

  // Participants
  listParticipants(query?: ParticipantQuery): Promise<Page<Participant>>;
  getParticipant(id: string): Promise<Participant>;
  updateContact(id: string, body: Contact): Promise<Participant>;
  updateConnector(id: string, body: ConnectorEndpoints): Promise<Participant>;
  listChangeRequests(query?: ListQuery & { participantId?: string; status?: RequestStatus }): Promise<Page<ChangeRequest>>;
  createDidChangeChallenge(participantId: string, body: { did: string }): Promise<DidChallenge>;
  requestChange(participantId: string, body: RegisteredDataChangeInput): Promise<ChangeRequest>;
  withdrawChange(id: string): Promise<void>;
  decideChange(id: string, body: RequestDecision): Promise<ChangeRequest>;
  requestWithdrawal(participantId: string, body: { effectiveAt: string; reason?: string }): Promise<Participant>;
  cancelWithdrawal(participantId: string): Promise<Participant>;
  relinquishAppointment(appointmentId: string, body: { reason?: string }): Promise<Appointment>;
  runConformanceTest(participantId: string): Promise<ConformanceResult>;

  // Credentials
  listCredentials(query?: CredentialQuery): Promise<Page<Credential>>;
  getCredential(id: string): Promise<Credential>;
  /** The issuer verifies again and issues the successor; the participant takes no step (10.4). */
  renewCredential(id: string, body: { registerConsulted: boolean }): Promise<Credential>;
  revokeCredential(id: string, body: { reason: string }): Promise<Credential>;
  suspendCredential(id: string, body: { reason: string; emergency?: boolean }): Promise<Credential>;
  reinstateCredential(id: string, body: { reason?: string }): Promise<Credential>;
  listStatusLists(): Promise<StatusList[]>;

  // Measures
  listMeasures(query?: MeasureQuery): Promise<Page<Measure>>;
  getMeasure(id: string): Promise<Measure>;
  createMeasure(participantId: string, body: NewMeasure): Promise<Measure>;
  addStatement(measureId: string, body: { text: string }): Promise<Measure>;
  fileAppeal(measureId: string, body: { grounds: string }): Promise<Measure>;
  liftSuspension(measureId: string, body: { reason: string }): Promise<Measure>;
  closeWarning(measureId: string, body: { outcome: "remedied" | "escalated"; reason?: string }): Promise<Measure>;
  decideExclusion(measureId: string, body: { exclude: boolean; reason: string }): Promise<Measure>;
  decideAppeal(measureId: string, body: { outcome: "upheld" | "dismissed"; reason: string }): Promise<Measure>;

  // Appointments and trust lists
  listAppointments(query?: ListQuery & { participantId?: string; status?: Appointment["status"] }): Promise<Page<Appointment>>;
  createAppointment(body: NewAppointment): Promise<Appointment>;
  reviewAppointment(id: string, body: { note?: string }): Promise<Appointment>;
  endAppointment(id: string, body: { status: "suspended" | "ended"; reason: string }): Promise<Appointment>;
  getTrustedIssuerDraft(): Promise<TrustedIssuerDraft>;
  addExternalIssuer(body: NewExternalIssuer): Promise<TrustedIssuerDraft>;
  removeExternalIssuer(entryId: string): Promise<TrustedIssuerDraft>;
  publishTrustedIssuerList(): Promise<TrustedIssuerList>;
  addBlockedDid(body: NewBlockedDid): Promise<BlockedDid>;
  removeBlockedDid(id: string): Promise<void>;
  listRecognisedDataSpaces(): Promise<RecognisedDataSpace[]>;
  createRecognition(body: NewRecognition): Promise<RecognisedDataSpace>;
  updateRecognitionPrerequisites(id: string, body: RecognitionPrerequisites): Promise<RecognisedDataSpace>;
  activateRecognition(id: string): Promise<RecognisedDataSpace>;
  endRecognition(id: string, body: { reason: string }): Promise<RecognisedDataSpace>;
  getReport(): Promise<Report>;
  getWorklist(): Promise<WorklistItem[]>;

  // Delegation
  /** `side` narrows `participantId` to the delegations it granted (`delegator`) or received (`delegate`). */
  listDelegations(query?: ListQuery & { participantId?: string; side?: "delegator" | "delegate"; status?: Delegation["status"] }): Promise<Page<Delegation>>;
  requestDelegation(body: NewDelegation): Promise<Delegation>;
  revokeDelegation(id: string): Promise<Delegation>;
  decideDelegation(id: string, body: RequestDecision): Promise<Delegation>;

  // Access authorization (P28)
  listAccessRequests(query?: AccessQuery & { status?: RequestStatus }): Promise<Page<AccessRequest>>;
  requestAccess(body: NewAccessRequest): Promise<AccessRequest>;
  /** By the provider, or by the community platform on the instruction of a member registered through it. */
  decideAccessRequest(id: string, body: AccessDecision): Promise<AccessRequest>;
  listAccessAuthorizations(query?: AccessQuery & { status?: AccessAuthorizationStatus[] }): Promise<Page<AccessAuthorization>>;
  /** By the provider's policy management or registry, or its community platform, once the authorization is in place. */
  confirmAccessAuthorization(id: string): Promise<AccessAuthorization>;
  /** By the provider's side, or by the participant that passed the authorization on. */
  withdrawAccessAuthorization(id: string, body: { reason?: string }): Promise<AccessAuthorization>;
  /** By the holder, where the authorization may be passed on; returns the authorization of the admitted participant. */
  passOnAccessAuthorization(id: string, body: NewAccessGrant): Promise<AccessAuthorization>;
  /** By the provider, or by the community platform for a member registered through it. */
  setAccessMechanism(participantId: string, body: { mechanism: AccessMechanism }): Promise<Participant>;

  // Communities
  listCommunityMembers(communityId: string, query?: ListQuery): Promise<Page<CommunityMember>>;
  getCommunitySummary(communityId: string): Promise<CommunitySummary>;
  getCommunityInterface(communityId: string): Promise<CommunityInterfaceInfo>;
  reportDeparture(communityId: string, participantId: string, body: { reason?: string }): Promise<CommunityMember>;
  submitCommunityRegistration(communityId: string, body: CommunityRegistration): Promise<CommunityRegistrationResult>;
  getCommunityRegistration(communityId: string, registrationId: string): Promise<CommunityRegistrationResult>;

  // Incidents
  listIncidents(query?: ListQuery & { participantId?: string; status?: Incident["status"] }): Promise<Page<Incident>>;
  reportIncident(body: NewIncident): Promise<Incident>;
  closeIncident(id: string, body: { report: string }): Promise<Incident>;
}
