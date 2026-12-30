import type {
  AdmissionCheckId,
  AppointedRole,
  AssuranceLevel,
  ConformanceCheckId,
  Credential,
  EntityType,
  EvidenceKind,
  GovernanceFunction,
  IncidentCategory,
  LegalIdentifier,
  LegalIdentifierType,
  MeasureState,
  MeasureType,
  OnboardingStage,
  ParticipantStatus,
  RegisteredDataChange,
  RequestedRole,
  TimingValue,
} from "../api/types";

const DAY = 24 * 60 * 60 * 1000;

/** A credential this close to its end shows as expiring; the portal's choice, not a PTF value. */
export const EXPIRY_WARNING_DAYS = 60;

export function formatDate(iso?: string): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

export function formatDateTime(iso?: string): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

export function daysUntil(iso: string): number {
  return Math.ceil((new Date(iso).getTime() - Date.now()) / DAY);
}

export function isOverdue(iso?: string): boolean {
  return Boolean(iso) && new Date(iso!).getTime() < Date.now();
}

export function relativeDays(iso: string): string {
  const d = daysUntil(iso);
  if (d === 0) return "today";
  if (d === 1) return "tomorrow";
  if (d === -1) return "yesterday";
  return d > 0 ? `in ${d} days` : `${-d} days ago`;
}

export function todayPlusDays(days: number): string {
  return new Date(Date.now() + days * DAY).toISOString().slice(0, 10);
}

export function dateInputToIso(value: string): string {
  return new Date(`${value}T12:00:00Z`).toISOString();
}

const regionNames = new Intl.DisplayNames(["en"], { type: "region" });

export function countryName(code: string): string {
  try {
    return regionNames.of(code) ?? code;
  } catch {
    return code;
  }
}

export const EU_COUNTRIES = [
  "AT", "BE", "BG", "CH", "CY", "CZ", "DE", "DK", "EE", "ES", "FI", "FR", "GR", "HR", "HU", "IE", "IS", "IT",
  "LI", "LT", "LU", "LV", "MT", "NL", "NO", "PL", "PT", "RO", "SE", "SI", "SK", "UA", "GB",
];

export const STAGE_LABELS: Record<OnboardingStage, string> = {
  application: "Application",
  verification: "Verification",
  decision: "Decision",
  setup: "Set-up",
  issuance: "Issuance",
  testing: "Testing",
  active: "Active",
  rejected: "Rejected",
  cancelled: "Cancelled",
};

export const ONBOARDING_STEPS: { stage: OnboardingStage; title: string; detail: string }[] = [
  { stage: "application", title: "Application", detail: "Submit the application, confirm the email address and accept the accession agreement." },
  { stage: "verification", title: "Verification", detail: "The issuer verifies the register entry, the authority of the person applying and the signed agreement." },
  { stage: "decision", title: "Decision", detail: "The admission function approves or rejects the application and states the reason for a rejection." },
  { stage: "setup", title: "Set-up", detail: "Set up a connector and a wallet, or engage a hosting provider, and prove control of the DID." },
  { stage: "issuance", title: "Issuance", detail: "The issuer issues the MembershipCredential into the wallet, with no further step by the applicant." },
  { stage: "testing", title: "Testing", detail: "Pass the onboarding conformance test." },
  { stage: "active", title: "Activation", detail: "The participant is listed in the participant directory." },
];

export function stageIndex(stage: OnboardingStage): number {
  return ONBOARDING_STEPS.findIndex((s) => s.stage === stage);
}

export const ROLE_LABELS: Record<RequestedRole, string> = {
  participant: "Participant",
  issuer: "Issuer",
  hostingProvider: "Hosting provider",
  sharedServiceOperator: "Shared-service operator",
  communityRegistration: "Community registering its members",
};

export function roleLabel(role: RequestedRole | AppointedRole): string {
  return ROLE_LABELS[role];
}

export const FUNCTION_LABELS: Record<GovernanceFunction, string> = {
  steering: "Steering function",
  admission: "Admission function",
  technical: "Technical function",
};

export const CHECK_LABELS: Record<AdmissionCheckId, { title: string; evidence: string }> = {
  existence: { title: "The applicant exists", evidence: "Its legal identifier, found in an official register" },
  authorisation: {
    title: "The person applying is authorised to act for the applicant",
    evidence:
      "A declaration by an authorised representative and control of an email address in the applicant's domain; for a natural person registered through a community, confirmation of an email address",
  },
  agreement: { title: "The applicant accepts the rules", evidence: "The signed accession agreement" },
  didControl: { title: "The applicant controls its identifier", evidence: "Proof of control of its DID (set-up step)" },
};

export const ASSURANCE_EVIDENCE: Record<AssuranceLevel, string> = {
  basic: "The issuer verifies the register entry and the email domain.",
  substantial:
    "In addition, the accession agreement carries a qualified electronic signature, or the representative's authority is confirmed in the register.",
};

export const EVIDENCE_LABELS: Record<EvidenceKind, string> = {
  registerEntry: "Register entry",
  emailDomain: "Email domain",
  emailConfirmation: "Email confirmation",
  representativeDeclaration: "Declaration of authority",
  signedAgreement: "Accession agreement",
  qualifiedSignature: "Qualified electronic signature",
  registerAuthority: "Authority in the register",
  didProof: "DID control",
  communityConfirmation: "Community confirmation",
};

export const CONFORMANCE_LABELS: Record<ConformanceCheckId, string> = {
  didResolves: "The DID resolves",
  walletPresents: "The wallet presents a valid MembershipCredential",
  catalogueAnswers: "The connector answers a catalogue request",
  unauthenticatedRejected: "The connector rejects an unauthenticated request",
};

export const IDENTIFIER_LABELS: Record<LegalIdentifierType, string> = {
  vat: "VAT number",
  eori: "EORI number",
  lei: "LEI",
  nationalRegister: "National register number",
};

export function identifierInfo(type: LegalIdentifierType, register?: string): string {
  switch (type) {
    case "vat":
      return "The VAT number with its two-letter country prefix and without spaces, for example PL1234567890.";
    case "eori":
      return "The EORI number assigned by a customs authority, starting with the two-letter country code.";
    case "lei":
      return "The 20-character Legal Entity Identifier, as published in the GLEIF database.";
    case "nationalRegister":
      return `The number under which the ${register ? register.charAt(0).toLowerCase() + register.slice(1) : "national register"} lists the applicant.`;
  }
}

export const FIELD_INFO = {
  contactName: "The person the governing authority and the issuer contact about the application and, after admission, about the membership.",
  contactPosition: "The person's job title or function in the organisation, for example Head of Data Management.",
  contactPhone: "A number for urgent operational matters, such as a security incident, starting with the country code, for example +48.",
  website:
    "The organisation's own public website, for example https://www.organisation.eu, not a page about it on another site. The issuer may use it to confirm that the contact person's email domain belongs to the organisation.",
  did: "The identifier under which the organisation is known in the data space. Credentials are issued to it, and other participants resolve it to find its keys and service endpoints.",
  dspEndpoint: "The Dataspace Protocol address of the connector. Other participants call it to read the catalogue, negotiate contracts and start transfers.",
  credentialService: "The address of the wallet (Identity Hub), from which verifiers request the organisation's credentials.",
};

export function identifierText(id: LegalIdentifier): string {
  return `${IDENTIFIER_LABELS[id.type]} ${id.value}`;
}

export const ENTITY_LABELS: Record<EntityType, string> = {
  legalEntity: "Legal entity",
  naturalPerson: "Natural person",
};

export const PARTICIPANT_STATUS_LABELS: Record<ParticipantStatus, string> = {
  onboarding: "Onboarding",
  active: "Active",
  suspended: "Suspended",
  withdrawing: "Withdrawal pending",
  withdrawn: "Withdrawn",
  excluded: "Excluded",
};

export const MEASURE_LABELS: Record<MeasureType, string> = {
  warning: "Warning",
  suspension: "Suspension",
  exclusion: "Exclusion",
};

export const MEASURE_STATE_LABELS: Record<MeasureState, string> = {
  open: "In effect",
  remedied: "Remedied",
  escalated: "Escalated",
  lifted: "Lifted",
  hearing: "Hearing",
  excluded: "Excluded",
  notExcluded: "Not excluded",
};

export const INCIDENT_LABELS: Record<IncidentCategory, string> = {
  keyCompromise: "Compromised key",
  connectorBreach: "Breached connector",
  walletBreach: "Breached wallet",
  other: "Other",
};

export type CredentialDisplayStatus = Credential["status"] | "expiring";

export function credentialDisplayStatus(c: Credential): CredentialDisplayStatus {
  if (c.status === "valid" && daysUntil(c.validUntil) <= EXPIRY_WARNING_DAYS) return "expiring";
  return c.status;
}

const UNIT_LABELS: Record<TimingValue["unit"], string> = {
  days: "days",
  workingDays: "working days",
  hours: "hours",
  months: "months",
};

export function timingText(t: TimingValue): string {
  return `${t.value} ${UNIT_LABELS[t.unit]}`;
}

export function shortDid(did: string): string {
  return did.length > 48 ? `${did.slice(0, 30)}…${did.slice(-14)}` : did;
}

export interface ChangeRow<T> {
  key: string;
  request: T;
  field: string;
  value: string;
  previous: string;
  /** The first row of its request, which carries the request's actions. */
  first: boolean;
}

const CHANGE_FIELDS: { key: keyof RegisteredDataChange; label: string; text: (c: RegisteredDataChange) => string }[] = [
  { key: "legalName", label: "Legal name", text: (c) => c.legalName ?? "—" },
  { key: "legalIdentifier", label: "Legal identifier", text: (c) => (c.legalIdentifier ? identifierText(c.legalIdentifier) : "—") },
  { key: "country", label: "Country", text: (c) => (c.country ? countryName(c.country) : "—") },
  { key: "did", label: "DID", text: (c) => c.did ?? "—" },
];

/** One row per field a change request touches, so a table shows one value per column. */
export function changeRows<T extends { id: string; changes: RegisteredDataChange; previous: RegisteredDataChange }>(requests: T[]): ChangeRow<T>[] {
  return requests.flatMap((request) =>
    CHANGE_FIELDS.filter((f) => request.changes[f.key] !== undefined).map((f, i) => ({
      key: `${request.id}-${f.key}`,
      request,
      field: f.label,
      value: f.text(request.changes),
      previous: f.text(request.previous),
      first: i === 0,
    })),
  );
}

const MEDIA_TYPE_LABELS: Record<string, string> = {
  "text/csv": "CSV",
  "application/json": "JSON",
  "application/geo+json": "GeoJSON",
  "image/tiff": "TIFF",
};

export function mediaTypeLabel(mediaType: string): string {
  return MEDIA_TYPE_LABELS[mediaType] ?? mediaType;
}
