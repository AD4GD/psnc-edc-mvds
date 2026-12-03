import type {
  AccessionAgreement,
  AdmissionCheckId,
  Appointment,
  Application,
  ApplicationQuery,
  ApplicationReceipt,
  BlockedDid,
  ChangeRequest,
  CommunityInterfaceInfo,
  CommunityMember,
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
  Evidence,
  Incident,
  LegalIdentifier,
  Measure,
  MeasureQuery,
  NewApplication,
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
  RegisteredDataChange,
  RegistryLookupResult,
  RenewalRequest,
  Report,
  RequestDecision,
  RequestStatus,
  Session,
  SetupInput,
  StatusList,
  TrustedIssuerDraft,
  TrustedIssuerList,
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
  getDirectoryEntry(participantId: string): Promise<DirectoryEntry>;
  getTrustedIssuerList(): Promise<TrustedIssuerList>;
  submitApplication(body: NewApplication): Promise<ApplicationReceipt>;
  confirmEmail(token: string): Promise<{ reference: string }>;

  getSession(): Promise<Session>;

  // Applications
  listApplications(query?: ApplicationQuery): Promise<Page<Application>>;
  getApplication(id: string): Promise<Application>;
  acceptAgreement(
    id: string,
    body: { version: string; signedBy: string; qualifiedSignatureFile?: string; registerAuthority?: boolean },
  ): Promise<Application>;
  recordCheck(id: string, checkId: AdmissionCheckId, body: { status: "passed" | "failed"; note?: string; evidence?: Evidence[] }): Promise<Application>;
  lookupRegistry(body: { identifier: LegalIdentifier; country: string }): Promise<RegistryLookupResult>;
  decideApplication(id: string, body: RequestDecision): Promise<Application>;
  saveSetup(id: string, body: SetupInput): Promise<Application>;
  createDidChallenge(id: string): Promise<DidChallenge>;
  submitDidProof(id: string, body: { jws: string }): Promise<Application>;
  issueMembership(id: string): Promise<Credential>;
  runApplicationConformanceTest(id: string): Promise<Application>;

  // Participants
  listParticipants(query?: ParticipantQuery): Promise<Page<Participant>>;
  getParticipant(id: string): Promise<Participant>;
  updateContact(id: string, body: Contact): Promise<Participant>;
  updateConnector(id: string, body: ConnectorEndpoints): Promise<Participant>;
  listChangeRequests(query?: { participantId?: string; status?: RequestStatus }): Promise<ChangeRequest[]>;
  requestChange(participantId: string, body: RegisteredDataChange): Promise<ChangeRequest>;
  withdrawChange(id: string): Promise<void>;
  decideChange(id: string, body: RequestDecision): Promise<ChangeRequest>;
  requestWithdrawal(participantId: string, body: { effectiveAt: string; reason?: string }): Promise<Participant>;
  cancelWithdrawal(participantId: string): Promise<Participant>;
  relinquishAppointment(appointmentId: string, body: { reason?: string }): Promise<Appointment>;
  runConformanceTest(participantId: string): Promise<ConformanceResult>;

  // Credentials
  listCredentials(query?: CredentialQuery): Promise<Page<Credential>>;
  getCredential(id: string): Promise<Credential>;
  requestRenewal(credentialId: string): Promise<RenewalRequest>;
  listRenewalRequests(query?: { participantId?: string; status?: RequestStatus }): Promise<RenewalRequest[]>;
  decideRenewal(id: string, body: RequestDecision): Promise<RenewalRequest>;
  revokeCredential(id: string, body: { reason: string }): Promise<Credential>;
  suspendCredential(id: string, body: { reason: string; emergency?: boolean }): Promise<Credential>;
  reinstateCredential(id: string, body: { reason?: string }): Promise<Credential>;
  listStatusLists(): Promise<StatusList[]>;

  // Measures
  listMeasures(query?: MeasureQuery): Promise<Measure[]>;
  getMeasure(id: string): Promise<Measure>;
  createMeasure(participantId: string, body: NewMeasure): Promise<Measure>;
  addStatement(measureId: string, body: { text: string }): Promise<Measure>;
  fileAppeal(measureId: string, body: { grounds: string }): Promise<Measure>;
  liftSuspension(measureId: string, body: { reason: string }): Promise<Measure>;
  closeWarning(measureId: string, body: { outcome: "remedied" | "escalated"; reason?: string }): Promise<Measure>;
  decideExclusion(measureId: string, body: { exclude: boolean; reason: string }): Promise<Measure>;
  decideAppeal(measureId: string, body: { outcome: "upheld" | "dismissed"; reason: string }): Promise<Measure>;

  // Appointments and trust lists
  listAppointments(query?: { participantId?: string; status?: Appointment["status"] }): Promise<Appointment[]>;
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

  // Delegation
  listDelegations(query?: { participantId?: string; status?: Delegation["status"] }): Promise<Delegation[]>;
  requestDelegation(body: NewDelegation): Promise<Delegation>;
  revokeDelegation(id: string): Promise<Delegation>;
  decideDelegation(id: string, body: RequestDecision): Promise<Delegation>;

  // Communities
  listCommunityMembers(communityId: string): Promise<CommunityMember[]>;
  getCommunityInterface(communityId: string): Promise<CommunityInterfaceInfo>;
  reportDeparture(communityId: string, participantId: string, body: { reason?: string }): Promise<CommunityMember>;
  submitCommunityRegistration(communityId: string, body: CommunityRegistration): Promise<CommunityRegistrationResult>;
  getCommunityRegistration(communityId: string, registrationId: string): Promise<CommunityRegistrationResult>;

  // Incidents
  listIncidents(query?: { participantId?: string; status?: Incident["status"] }): Promise<Incident[]>;
  reportIncident(body: NewIncident): Promise<Incident>;
  closeIncident(id: string, body: { report: string }): Promise<Incident>;
}
