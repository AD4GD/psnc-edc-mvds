import type {
  AccessAuthorization,
  AccessRequest,
  Application,
  Appointment,
  BlockedDid,
  ChangeRequest,
  Credential,
  Delegation,
  DidChallenge,
  Incident,
  Measure,
  Participant,
  RecognisedDataSpace,
  StatusList,
  TrustedIssuerEntry,
  TrustedIssuerList,
} from "../api/types";

export const GOVERNANCE = {
  id: "governing-authority",
  did: "did:web:governance.ceads.example",
  name: "CEADS governing authority",
};

export const HUB_DID = "did:web:hub.ceads.pcss.example";
export const HOSTING_DID_PREFIX = "did:web:hosting.ceads.pcss.example";
export const DATA_SPACE_ID = "ceads";
export const PROFILE_VERSION = "0.2";
export const ACCESS_REQUEST_SERVICE = "Access requests";

/** Participants are stored without their appointments, which are joined in on read. */
export type StoredParticipant = Omit<Participant, "appointments">;

export interface MockState {
  seq: number;
  applications: Application[];
  participants: StoredParticipant[];
  appointments: Appointment[];
  credentials: Credential[];
  changes: ChangeRequest[];
  measures: Measure[];
  externalIssuers: TrustedIssuerEntry[];
  blockList: BlockedDid[];
  published: TrustedIssuerList;
  recognitions: RecognisedDataSpace[];
  delegations: Delegation[];
  accessRequests: AccessRequest[];
  authorizations: AccessAuthorization[];
  incidents: Incident[];
  statusLists: Omit<StatusList, "used" | "set">[];
  emailTokens: Record<string, string>;
  didChallenges: Record<string, DidChallenge>;
}

const STATE_KEY = "ptf-portal-mock-state-v4";
const OLD_STATE_KEYS = ["ptf-portal-mock-state-v1", "ptf-portal-mock-state-v2", "ptf-portal-mock-state-v3"];

export function loadState(): MockState | null {
  try {
    // States of earlier contracts, which this version cannot read.
    OLD_STATE_KEYS.forEach((key) => localStorage.removeItem(key));
    const raw = localStorage.getItem(STATE_KEY);
    return raw ? (JSON.parse(raw) as MockState) : null;
  } catch {
    return null;
  }
}

export function saveState(state: MockState): void {
  try {
    localStorage.setItem(STATE_KEY, JSON.stringify(state));
  } catch {
    // Private windows and blocked storage: the demo then lasts until the next reload.
  }
}

export function clearState(): void {
  try {
    localStorage.removeItem(STATE_KEY);
  } catch {
    // see saveState
  }
}

export function membershipClaims(p: StoredParticipant): Record<string, unknown> {
  return {
    id: p.did,
    legalName: p.legalName,
    legalIdentifier: { type: p.legalIdentifier.type, value: p.legalIdentifier.value },
    country: p.country,
    dataSpace: DATA_SPACE_ID,
    profileVersion: PROFILE_VERSION,
    assuranceLevel: p.assuranceLevel,
    ...(p.memberOf ? { memberOf: p.memberOf.did } : {}),
  };
}

export function authorizationClaims(a: Omit<AccessAuthorization, "id" | "status" | "grantedAt">): Record<string, unknown> {
  return {
    id: a.consumerDid,
    provider: a.providerDid,
    data: a.data,
    ...(a.purpose ? { purpose: a.purpose } : {}),
    ...(a.mayPassOn ? { mayPassOn: true } : {}),
    ...(a.passedOnBy ? { passedOnBy: a.passedOnBy.did, passedOnFrom: a.passedOnFrom } : {}),
  };
}

export function nextId(state: MockState, prefix: string): string {
  state.seq += 1;
  return `${prefix}-${state.seq}`;
}

export function slug(name: string): string {
  return name
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "")
    .slice(0, 40);
}
