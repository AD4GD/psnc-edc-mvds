// Types and helpers for Identity Hub credential resources, as returned by the
// IH identity API (proxied through the hub backend - the API key is forwarded
// for the single request and never stored).

export interface IhCredentialResource {
  id?: string;
  timeCreated?: number;
  state?: number | string;
  issuerId?: string;
  holderId?: string;
  participantContextId?: string;
  verifiableCredential?: {
    format?: string | number;
    rawVc?: string;
    credential?: {
      id?: string;
      type?: string[];
      issuer?: string | { id?: string };
      issuanceDate?: string;
      expirationDate?: string;
      credentialSubject?: unknown;
    };
  };
  [key: string]: unknown;
}

/** EDC VerifiableCredentialResource state codes (best effort - unknown codes are shown as-is). */
const IH_CREDENTIAL_STATES: Record<number, string> = {
  100: "INITIAL",
  200: "REQUESTING",
  300: "REQUESTED",
  400: "ISSUING",
  500: "ISSUED",
  600: "REISSUE_REQUESTING",
  700: "TERMINATED",
  800: "ERROR",
};

export function ihStateLabel(state: number | string | undefined): string | null {
  if (state === undefined || state === null) return null;
  if (typeof state === "string") return state;
  return IH_CREDENTIAL_STATES[state] ?? String(state);
}
