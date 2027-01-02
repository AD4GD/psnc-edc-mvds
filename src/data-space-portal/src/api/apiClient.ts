import { useEffect, useRef } from "react";
import { useConfig } from "../config/ConfigContext";
import { useAuth } from "../auth/AuthContext";

// ── Shared types ───────────────────────────────────────────────────

export interface RegistrationRequest {
  id: string;
  status: string;
  email_confirmed: boolean;
  error_detail: string;
  request_form: {
    name?: string;
    full_name?: string;
    VAT_number?: string;
    email?: string;
    location?: {
      country: string;
      city: string;
      postal_code: string;
      street: string;
      building_number: string;
    };
  } | null;
  created_at: string;
  updated_at: string;
}

/** A credential used in this data space. */
export interface DataspaceCredential {
  type: string;
  issuer: string;
  issued_by: "hub" | "issuer";
  /** Who may have it: the hub issues and orders it for nobody else. */
  holders: ("participant" | "federated-catalog")[];
  schemaUrl: string | null;
  /** Allowed values of the claims the holder declares when requesting it. */
  claims: { region?: string[]; purpose?: string[] };
}

/** What the data space's members agree on: the admin edits it, connectors import it. */
export interface DataspaceDescription {
  /** True until an admin saved one. */
  default: boolean;
  dataspaceId: string | null;
  catalogRole: string | null;
  credentials: DataspaceCredential[];
}

export type DataspaceDescriptionUpdate = Pick<DataspaceDescription, "dataspaceId" | "catalogRole"> & {
  credentials: Pick<DataspaceCredential, "type" | "issuer" | "holders" | "schemaUrl">[];
};

/** Identity Hub of an own connector; managed connectors need none (the hub uses its own access). */
export interface IdentityHubAccess {
  identity_hub_identity_url?: string;
  identity_hub_api_key?: string;
}

export interface CredentialRow {
  type: string;
  state: "missing" | "valid" | "expired" | "revoked" | "suspended" | "not_stored";
  /** False when the status list could not be read, so a revocation would go unseen. */
  revocation_checked?: boolean;
  issuer?: string;
  issued_at?: string;
  expires_at?: string;
  credential_id?: string;
  /** Identity Hub id, what deleting a credential refers to. */
  resource_id?: string;
  /** Older credentials of the same type, newest first. */
  older?: CredentialRow[];
}

export interface ConnectorCredentialsState {
  holder_did: string;
  credentials: CredentialRow[];
}

export interface CredentialOrder {
  type: string;
  outcome: "requested" | "pending" | "issued" | "rejected" | "failed";
  holder_pid?: string;
  known_credential_ids?: string[];
  reason?: string | null;
  also_known_as_missing?: boolean;
  holder_did?: string;
  error?: unknown;
}

export interface Connector {
  id: string;
  participant_id: string;
  name: string;
  did: string;
  participant_context_id: string;
  dsp_url: string | null;
  identity_hub_url: string | null;
  visible_in_catalog: boolean;
  /** True for the managed virtual-connector registration (read-only in the list). */
  is_virtual?: boolean;
  created_at: string | null;
  updated_at: string | null;
}

/** The iSHARE party a managed connector acts as; the key stays in the connector's vault. */
export interface IShareIdentityInfo {
  client_id: string;
  certificate_subject?: string | null;
  certificate_expires_at?: string | null;
}

/** Either a PKCS#12 bundle or a PEM chain + key - never both. */
export interface IShareIdentityInput {
  /** Omitted normally: the hub reads the party id from the certificate. */
  client_id?: string;
  certificate_chain_pem?: string;
  private_key_pem?: string;
  private_key_password?: string;
  pkcs12_base64?: string;
  pkcs12_password?: string;
}

export interface VirtualConnectorRegistration {
  message: string;
  connector_id: string;
  did: string;
  participant_context_id: string;
  keycloak_username: string;
  sts_secret_alias: string;
  visible_in_catalog: boolean;
  dsp_endpoint: string;
  credentials_emailed: boolean;
  credentials_emailed_to?: string | null;
  dashboard_url?: string | null;
  /** null when the connector inherits the virtual connector's own iSHARE party. */
  ishare?: IShareIdentityInfo | null;
}

export interface VirtualConnectorInfo {
  registered: boolean;
  connector_id?: string;
  did?: string;
  participant_context_id?: string;
  keycloak_username?: string;
  sts_secret_alias?: string;
  visible_in_catalog?: boolean;
  dsp_endpoint?: string;
  /** null/undefined when Keycloak could not be asked - distinct from false. */
  password_temporary?: boolean | null;
  dashboard_url?: string | null;
  ishare?: IShareIdentityInfo | null;
}

export interface ConnectorInput {
  name: string;
  did: string;
  /** Optional - the backend defaults it to the last segment of the DID when omitted. */
  participant_context_id?: string;
  /** Optional - required only when visible_in_catalog. */
  dsp_url?: string;
  identity_hub_url?: string;
  visible_in_catalog?: boolean;
}

export interface Participant {
  id: string;
  name: string;
  full_name: string;
  VAT_number: string;
  email: string;
  keycloak_id: string | null;
  location: {
    country: string;
    city: string;
    postal_code: string;
    street: string;
    building_number: string;
  } | null;
  /** Legacy blob - connector/identity data now lives in `connectors`. */
  data_space_components: Record<string, string | undefined>;
  connectors: Connector[];
  created_at: string;
  updated_at: string;
}

export interface IssuedVc {
  id: string;
  participant_id: string;
  credential_id: string;
  credential_hash: string;
  credential_storage_ref: string | null;
  issued_at: string | null;
  expires_at: string | null;
  status: "active" | "revoked" | "expired";
  credential_type: string | null;
  credential_metadata: {
    connector_id?: string;
    connector_name?: string;
    connector_did?: string;
    participant_context_id?: string;
    raw_vc?: string;
    [key: string]: string | undefined;
  } | null;
}

/** The hub connector behind a catalog entry - absent for entries with no stored connector. */
export interface FcTargetConnector {
  id: string;
  name: string;
  participant_id: string;
  participant_name: string;
  is_virtual: boolean;
  visible_in_catalog: boolean;
}

export interface FcTarget {
  id: string;
  url: string;
  name?: string;
  supportedProtocols?: string[];
  connector?: FcTargetConnector | null;
}

export interface FcTargetDeleteResult {
  message: string;
  participant_id: string;
  removed_from_catalog: boolean;
  connector_id?: string | null;
  connector_name?: string | null;
  visibility_disabled: boolean;
}

/** What the hub needs to follow an order. */
const orderedCredentials = (orders: CredentialOrder[]) =>
  orders.map(({ type, holder_pid, known_credential_ids }) => ({ type, holder_pid, known_credential_ids }));

/**
 * Returns a set of API helper functions that automatically include
 * the Keycloak bearer token on authenticated requests.
 */
/** The sentence in the hub's answer, without the JSON around it. */
async function failure(res: Response): Promise<Error> {
  try {
    const body = await res.json();
    const reason = body.message ?? body.detail;
    const text = reason && typeof reason === "object" ? Object.values(reason).join(", ") : reason;
    if (text) return new Error(String(text).replace("Value error, ", ""));
  } catch { /* not from the hub, e.g. a proxy's error page */ }
  return new Error(`The request failed (${res.status}). Try again in a few minutes.`);
}

export function useApi() {
  const { apiBaseUrl } = useConfig();
  const { token } = useAuth();
  // Page helpers capture the API object once (useCallback with []), so a token
  // captured here would go stale. Read it from a ref: always the current one.
  const tokenRef = useRef(token);
  useEffect(() => {
    tokenRef.current = token;
  }, [token]);

  function authHeaders(): Record<string, string> {
    const h: Record<string, string> = { "Content-Type": "application/json" };
    if (tokenRef.current) {
      h["Authorization"] = `Bearer ${tokenRef.current}`;
    }
    return h;
  }

  // ── Registration (public) ──────────────────────────────────────────

  async function submitRegistration(data: {
    name: string;
    full_name: string;
    VAT_number: string;
    email: string;
    location: {
      country: string;
      city: string;
      postal_code: string;
      street: string;
      building_number: string;
    };
  }) {
    const res = await fetch(`${apiBaseUrl}/v1/registration/request`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
    if (!res.ok) throw await failure(res);
    return res.json();
  }

  // ── Auth ───────────────────────────────────────────────────────────

  async function getMe() {
    const res = await fetch(`${apiBaseUrl}/v1/auth/me`, {
      headers: authHeaders(),
    });
    if (!res.ok) throw await failure(res);
    return res.json();
  }

  // ── Registration admin ────────────────────────────────────────────

  async function listRegistrations(offset = 0, limit = 100): Promise<RegistrationRequest[]> {
    const res = await fetch(
      `${apiBaseUrl}/v1/registration/request/list?offset=${offset}&limit=${limit}`,
      { headers: authHeaders() }
    );
    if (res.status === 204 || res.status === 404) return [];
    if (!res.ok) throw await failure(res);
    return res.json();
  }

  async function getRegistration(id: string) {
    const res = await fetch(`${apiBaseUrl}/v1/registration/request/${id}`, {
      headers: authHeaders(),
    });
    if (!res.ok) throw await failure(res);
    return res.json();
  }

  async function approveRegistration(id: string) {
    const res = await fetch(`${apiBaseUrl}/v1/registration/request/${id}/approve`, {
      method: "PUT",
      headers: authHeaders(),
    });
    if (!res.ok) throw await failure(res);
    return res.json();
  }

  async function rejectRegistration(id: string, reason: string) {
    const res = await fetch(`${apiBaseUrl}/v1/registration/request/${id}/reject`, {
      method: "PUT",
      headers: authHeaders(),
      body: JSON.stringify({ reason }),
    });
    if (!res.ok) throw await failure(res);
    return res.json();
  }

  async function retryOnboarding(id: string) {
    const res = await fetch(`${apiBaseUrl}/v1/registration/request/${id}/retry`, {
      method: "PUT",
      headers: authHeaders(),
    });
    if (!res.ok) throw await failure(res);
    return res.json();
  }

  // ── Offboarding ───────────────────────────────────────────────────

  async function offboardParticipant(id: string, reason?: string) {
    const url = new URL(`${apiBaseUrl}/v1/participants/${id}`);
    if (reason) url.searchParams.set("reason", reason);
    const res = await fetch(url.toString(), {
      method: "DELETE",
      headers: authHeaders(),
    });
    if (!res.ok) throw await failure(res);
    return res.json();
  }

  async function offboardSelf(reason?: string) {
    const url = new URL(`${apiBaseUrl}/v1/participants/me`);
    if (reason) url.searchParams.set("reason", reason);
    const res = await fetch(url.toString(), {
      method: "DELETE",
      headers: authHeaders(),
    });
    if (!res.ok) throw await failure(res);
    return res.json();
  }

  // ── Participants admin ────────────────────────────────────────────

  async function listParticipants(offset = 0, limit = 100): Promise<Participant[]> {
    const res = await fetch(
      `${apiBaseUrl}/v1/participants/list?offset=${offset}&limit=${limit}`,
      { headers: authHeaders() }
    );
    if (res.status === 204 || res.status === 404) return [];
    if (!res.ok) throw await failure(res);
    return res.json();
  }

  async function getParticipant(id: string) {
    const res = await fetch(`${apiBaseUrl}/v1/participants/${id}`, {
      headers: authHeaders(),
    });
    if (!res.ok) throw await failure(res);
    return res.json();
  }

  // ── Federated Catalog ─────────────────────────────────────────────

  async function getFcTargets(): Promise<FcTarget[]> {
    const res = await fetch(`${apiBaseUrl}/v1/fc/targets`, {
      headers: authHeaders(),
    });
    if (res.status === 204 || res.status === 404) return [];
    if (!res.ok) throw await failure(res);
    return res.json();
  }

  /** Drops the catalog entry and hides the stored connector; the connector itself is kept.
   * The DID goes in the body - a did:web with a port carries a literal %3A that a URL path
   * would decode away. */
  async function deleteFcTarget(participantId: string): Promise<FcTargetDeleteResult> {
    const res = await fetch(`${apiBaseUrl}/v1/fc/targets/delete`, {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({ participant_id: participantId }),
    });
    if (!res.ok) throw await failure(res);
    return res.json();
  }

  /** The catalog's own credentials; the hub knows its Identity Hub, so no access is sent. */
  async function catalogCredentialsCall<T>(action: string, body?: object): Promise<T> {
    const res = await fetch(`${apiBaseUrl}/v1/fc/credentials/${action}`, {
      method: body ? "POST" : "GET",
      headers: authHeaders(),
      body: body && JSON.stringify(body),
    });
    if (!res.ok) throw await failure(res);
    return res.json();
  }

  /** What applying the data space's description to the catalog would change; PUT applies it. */
  async function catalogTrust(method: "GET" | "PUT"): Promise<string[]> {
    const res = await fetch(`${apiBaseUrl}/v1/fc/dataspace`, { method, headers: authHeaders() });
    if (!res.ok) throw await failure(res);
    return (await res.json()).differences;
  }

  async function orderCatalogCredentials(credentialTypes: string[]): Promise<CredentialOrder[]> {
    return (await catalogCredentialsCall<{ orders: CredentialOrder[] }>("order", { credential_types: credentialTypes })).orders;
  }

  async function getCatalogOrderStatus(orders: CredentialOrder[]): Promise<CredentialOrder[]> {
    return (await catalogCredentialsCall<{ orders: CredentialOrder[] }>("order-status", { orders: orderedCredentials(orders) })).orders;
  }

  // ── Self-service: own participant & connectors ────────────────────

  async function getMyParticipant(): Promise<Participant> {
    const res = await fetch(`${apiBaseUrl}/v1/participants/me`, {
      headers: authHeaders(),
    });
    if (!res.ok) throw await failure(res);
    return res.json();
  }

  async function listMyConnectors(): Promise<Connector[]> {
    const res = await fetch(`${apiBaseUrl}/v1/participants/me/connectors`, {
      headers: authHeaders(),
    });
    if (res.status === 204 || res.status === 404) return [];
    if (!res.ok) throw await failure(res);
    return res.json();
  }

  async function getVirtualConnectorRegistration(): Promise<VirtualConnectorInfo> {
    const res = await fetch(`${apiBaseUrl}/v1/participants/me/virtual-connector-registration`, {
      headers: authHeaders(),
    });
    if (!res.ok) throw await failure(res);
    return res.json();
  }

  async function registerVirtualConnector(
    login: string,
    visibleInCatalog: boolean,
    ishare?: IShareIdentityInput
  ): Promise<VirtualConnectorRegistration> {
    const res = await fetch(`${apiBaseUrl}/v1/participants/me/virtual-connector-registration`, {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({ login, visible_in_catalog: visibleInCatalog, ishare }),
    });
    if (!res.ok) throw await failure(res);
    return res.json();
  }

  async function setIshareIdentity(
    data: IShareIdentityInput
  ): Promise<{ message: string; ishare?: IShareIdentityInfo | null }> {
    const res = await fetch(
      `${apiBaseUrl}/v1/participants/me/virtual-connector-registration/ishare-identity`,
      { method: "PUT", headers: authHeaders(), body: JSON.stringify(data) }
    );
    if (!res.ok) throw await failure(res);
    return res.json();
  }

  async function removeIshareIdentity(): Promise<{ message: string }> {
    const res = await fetch(
      `${apiBaseUrl}/v1/participants/me/virtual-connector-registration/ishare-identity`,
      { method: "DELETE", headers: authHeaders() }
    );
    if (!res.ok) throw await failure(res);
    return res.json();
  }

  async function offboardVirtualConnector(): Promise<{ message: string }> {
    const res = await fetch(`${apiBaseUrl}/v1/participants/me/virtual-connector-registration`, {
      method: "DELETE",
      headers: authHeaders(),
    });
    if (!res.ok) throw await failure(res);
    return res.json();
  }

  async function createConnector(data: ConnectorInput): Promise<Connector> {
    const res = await fetch(`${apiBaseUrl}/v1/participants/me/connectors`, {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify(data),
    });
    if (!res.ok) throw await failure(res);
    return res.json();
  }

  async function updateConnector(id: string, data: Partial<ConnectorInput>): Promise<Connector> {
    const res = await fetch(`${apiBaseUrl}/v1/participants/me/connectors/${id}`, {
      method: "PUT",
      headers: authHeaders(),
      body: JSON.stringify(data),
    });
    if (!res.ok) throw await failure(res);
    return res.json();
  }

  async function deleteConnector(id: string) {
    const res = await fetch(`${apiBaseUrl}/v1/participants/me/connectors/${id}`, {
      method: "DELETE",
      headers: authHeaders(),
    });
    if (!res.ok) throw await failure(res);
    return res.json();
  }

  // ── VC request (authenticated participant) ────────────────────────

  async function requestVc(
    connectorId: string,
    credentialTypes: string[],
    claims?: { region: string; purpose: string }
  ): Promise<IssuedVc[]> {
    const res = await fetch(`${apiBaseUrl}/v1/verifiable-credentials/request`, {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({
        connector_id: connectorId,
        credential_types: credentialTypes,
        ...(claims ? { claims } : {}),
      }),
    });
    if (!res.ok) throw await failure(res);
    return (await res.json()).credentials;
  }

  // ── Connector credentials ─────────────────────────────────────────
  // The Identity Hub key travels with each call and is never stored by the hub.

  async function connectorCredentialsCall<T>(connectorId: string, action: string, body: object): Promise<T> {
    const res = await fetch(`${apiBaseUrl}/v1/verifiable-credentials/connectors/${connectorId}/credentials/${action}`, {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify(body),
    });
    if (!res.ok) throw await failure(res);
    return res.json();
  }

  const dataspaceUrl = new URL(`${apiBaseUrl}/v1/dataspace/credentials`, window.location.href).href;

  async function getDataspace(): Promise<DataspaceDescription> {
    const res = await fetch(dataspaceUrl);
    if (!res.ok) throw await failure(res);
    return res.json();
  }

  async function changeDataspace(method: "PUT" | "DELETE", body?: DataspaceDescriptionUpdate): Promise<DataspaceDescription> {
    const res = await fetch(dataspaceUrl, { method, headers: authHeaders(), body: body && JSON.stringify(body) });
    if (!res.ok) throw await failure(res);
    return res.json();
  }

  async function getDataspaceCredentials(): Promise<DataspaceCredential[]> {
    return (await getDataspace()).credentials;
  }

  function getConnectorCredentials(connectorId: string, access: IdentityHubAccess): Promise<ConnectorCredentialsState> {
    return connectorCredentialsCall(connectorId, "state", access);
  }

  async function orderConnectorCredentials(
    connectorId: string,
    access: IdentityHubAccess,
    credentialTypes: string[],
    claims?: { region: string; purpose: string }
  ): Promise<CredentialOrder[]> {
    const body = await connectorCredentialsCall<{ orders: CredentialOrder[] }>(connectorId, "order", {
      ...access,
      credential_types: credentialTypes,
      ...(claims ? { claims } : {}),
    });
    return body.orders;
  }

  async function getOrderStatus(connectorId: string, access: IdentityHubAccess, orders: CredentialOrder[]): Promise<CredentialOrder[]> {
    const body = await connectorCredentialsCall<{ orders: CredentialOrder[] }>(connectorId, "order-status", {
      ...access,
      orders: orderedCredentials(orders),
    });
    return body.orders;
  }

  async function deleteConnectorCredential(connectorId: string, access: IdentityHubAccess, resourceId: string): Promise<void> {
    await connectorCredentialsCall(connectorId, "delete", { ...access, resource_id: resourceId });
  }

  return {
    submitRegistration,
    getMe,
    listRegistrations,
    getRegistration,
    approveRegistration,
    rejectRegistration,
    retryOnboarding,
    offboardParticipant,
    offboardSelf,
    listParticipants,
    getParticipant,
    getFcTargets,
    deleteFcTarget,
    getCatalogCredentials: () => catalogCredentialsCall<ConnectorCredentialsState>("state"),
    orderCatalogCredentials,
    getCatalogOrderStatus,
    deleteCatalogCredential: (resourceId: string) => catalogCredentialsCall<void>("delete", { resource_id: resourceId }),
    getMyParticipant,
    listMyConnectors,
    getVirtualConnectorRegistration,
    registerVirtualConnector,
    offboardVirtualConnector,
    setIshareIdentity,
    removeIshareIdentity,
    createConnector,
    updateConnector,
    deleteConnector,
    requestVc,
    dataspaceUrl,
    getDataspace,
    updateDataspace: (description: DataspaceDescriptionUpdate) => changeDataspace("PUT", description),
    resetDataspace: () => changeDataspace("DELETE"),
    getDataspaceCredentials,
    getCatalogTrustDifferences: () => catalogTrust("GET"),
    applyCatalogTrust: () => catalogTrust("PUT"),
    getConnectorCredentials,
    orderConnectorCredentials,
    getOrderStatus,
    deleteConnectorCredential,
  };
}
