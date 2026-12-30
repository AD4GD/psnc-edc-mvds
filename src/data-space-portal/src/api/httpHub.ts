import { ApiError, type HubApi } from "./HubApi";
import type { CatalogueArea } from "./types";

type Query = Record<string, string | number | boolean | string[] | undefined>;

function areaParams(area?: CatalogueArea): Query {
  if (!area) return {};
  return area.kind === "point" ? { point: `${area.lon},${area.lat}` } : { bbox: area.bbox.join(","), relation: area.relation };
}

function queryString(query?: object): string {
  if (!query) return "";
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query as Query)) {
    if (value === undefined || value === "") continue;
    if (Array.isArray(value)) value.forEach((v) => params.append(key, v));
    else params.set(key, String(value));
  }
  const s = params.toString();
  return s ? `?${s}` : "";
}

const id = encodeURIComponent;

export function createHttpHub(baseUrl: string, getToken: () => string | null): HubApi {
  const root = `${baseUrl.replace(/\/$/, "")}/v2`;

  async function send(method: string, path: string, body?: unknown, accept = "application/json"): Promise<Response> {
    const headers: Record<string, string> = { Accept: accept };
    if (body !== undefined) headers["Content-Type"] = "application/json";
    const token = getToken();
    if (token) headers.Authorization = `Bearer ${token}`;

    const res = await fetch(`${root}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    if (!res.ok) {
      const text = await res.text();
      const data = text ? JSON.parse(text) : undefined;
      throw new ApiError(res.status, data?.code ?? "error", data?.message ?? res.statusText);
    }
    return res;
  }

  async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
    const res = await send(method, path, body);
    const text = res.status === 204 ? "" : await res.text();
    return (text ? JSON.parse(text) : undefined) as T;
  }

  const get = <T>(path: string, query?: object) => call<T>("GET", path + queryString(query));
  const post = <T>(path: string, body: unknown = {}) => call<T>("POST", path, body);
  const put = <T>(path: string, body: unknown) => call<T>("PUT", path, body);
  const patch = <T>(path: string, body: unknown) => call<T>("PATCH", path, body);
  const del = <T>(path: string) => call<T>("DELETE", path);

  return {
    getProfile: () => get("/profile"),
    getAccessionAgreement: () => get("/accession-agreement"),
    listOperators: () => get("/operators"),
    listDirectory: (q) => get("/directory", q),
    getDirectorySummary: () => get("/directory-summary"),
    getDirectoryEntry: (pid) => get(`/directory/${id(pid)}`),
    getTrustedIssuerList: () => get("/trusted-issuers"),
    listCatalogue: ({ area, ...q } = {}) => get("/catalogue", { ...q, ...areaParams(area) }),
    listCatalogueKeywords: () => get("/catalogue-keywords"),
    getCatalogueOffering: (oid) => get(`/catalogue/${id(oid)}`),
    submitApplication: (body) => post("/applications", body),
    confirmEmail: (token) => post("/applications/email-confirmations", { token }),

    getSession: () => get("/session"),

    listApplications: (q) => get("/applications", q),
    getApplication: (aid) => get(`/applications/${id(aid)}`),
    acceptAgreement: (aid, body) => post(`/applications/${id(aid)}/agreement`, body),
    getSignedCopy: async (aid) => (await send("GET", `/applications/${id(aid)}/agreement/signed-copy`, undefined, "application/pdf")).blob(),
    recordCheck: (aid, checkId, body) => put(`/applications/${id(aid)}/checks/${checkId}`, body),
    lookupRegistry: (body) => post("/registry-lookups", body),
    decideApplication: (aid, body) => post(`/applications/${id(aid)}/decision`, body),
    saveSetup: (aid, body) => put(`/applications/${id(aid)}/setup`, body),
    createDidChallenge: (aid) => post(`/applications/${id(aid)}/did-challenge`),
    submitDidProof: (aid, body) => post(`/applications/${id(aid)}/did-proof`, body),
    runApplicationConformanceTest: (aid) => post(`/applications/${id(aid)}/conformance-tests`),

    listParticipants: (q) => get("/participants", q),
    getParticipant: (pid) => get(`/participants/${id(pid)}`),
    updateContact: (pid, body) => patch(`/participants/${id(pid)}/contact`, body),
    updateConnector: (pid, body) => put(`/participants/${id(pid)}/connector`, body),
    listChangeRequests: (q) => get("/change-requests", q),
    createDidChangeChallenge: (pid, body) => post(`/participants/${id(pid)}/did-challenge`, body),
    requestChange: (pid, body) => post(`/participants/${id(pid)}/change-requests`, body),
    withdrawChange: (cid) => del(`/change-requests/${id(cid)}`),
    decideChange: (cid, body) => post(`/change-requests/${id(cid)}/decision`, body),
    requestWithdrawal: (pid, body) => post(`/participants/${id(pid)}/withdrawal`, body),
    cancelWithdrawal: (pid) => del(`/participants/${id(pid)}/withdrawal`),
    relinquishAppointment: (aid, body) => post(`/appointments/${id(aid)}/relinquishment`, body),
    runConformanceTest: (pid) => post(`/participants/${id(pid)}/conformance-tests`),

    listCredentials: (q) => get("/credentials", q),
    getCredential: (cid) => get(`/credentials/${id(cid)}`),
    renewCredential: (cid, body) => post(`/credentials/${id(cid)}/renewal`, body),
    revokeCredential: (cid, body) => post(`/credentials/${id(cid)}/revocation`, body),
    suspendCredential: (cid, body) => post(`/credentials/${id(cid)}/suspension`, body),
    reinstateCredential: (cid, body) => post(`/credentials/${id(cid)}/reinstatement`, body),
    listStatusLists: () => get("/status-lists"),

    listMeasures: (q) => get("/measures", q),
    getMeasure: (mid) => get(`/measures/${id(mid)}`),
    createMeasure: (pid, body) => post(`/participants/${id(pid)}/measures`, body),
    addStatement: (mid, body) => post(`/measures/${id(mid)}/statements`, body),
    fileAppeal: (mid, body) => post(`/measures/${id(mid)}/appeal`, body),
    liftSuspension: (mid, body) => post(`/measures/${id(mid)}/lift`, body),
    closeWarning: (mid, body) => post(`/measures/${id(mid)}/close`, body),
    decideExclusion: (mid, body) => post(`/measures/${id(mid)}/decision`, body),
    decideAppeal: (mid, body) => post(`/measures/${id(mid)}/appeal/decision`, body),

    listAppointments: (q) => get("/appointments", q),
    createAppointment: (body) => post("/appointments", body),
    reviewAppointment: (aid, body) => post(`/appointments/${id(aid)}/review`, body),
    endAppointment: (aid, body) => post(`/appointments/${id(aid)}/end`, body),
    getTrustedIssuerDraft: () => get("/trusted-issuers/draft"),
    addExternalIssuer: (body) => post("/trusted-issuers/external", body),
    removeExternalIssuer: (eid) => del(`/trusted-issuers/external/${id(eid)}`),
    publishTrustedIssuerList: () => post("/trusted-issuers/publication"),
    addBlockedDid: (body) => post("/block-list", body),
    removeBlockedDid: (bid) => del(`/block-list/${id(bid)}`),
    listRecognisedDataSpaces: () => get("/recognised-data-spaces"),
    createRecognition: (body) => post("/recognised-data-spaces", body),
    updateRecognitionPrerequisites: (rid, body) => put(`/recognised-data-spaces/${id(rid)}/prerequisites`, body),
    activateRecognition: (rid) => post(`/recognised-data-spaces/${id(rid)}/activation`),
    endRecognition: (rid, body) => post(`/recognised-data-spaces/${id(rid)}/end`, body),
    getReport: () => get("/reports/current"),
    getWorklist: () => get("/worklist"),

    listDelegations: (q) => get("/delegations", q),
    requestDelegation: (body) => post("/delegations", body),
    revokeDelegation: (did) => post(`/delegations/${id(did)}/revocation`),
    decideDelegation: (did, body) => post(`/delegations/${id(did)}/decision`, body),

    listAccessRequests: (q) => get("/access-requests", q),
    requestAccess: (body) => post("/access-requests", body),
    decideAccessRequest: (rid, body) => post(`/access-requests/${id(rid)}/decision`, body),
    listAccessAuthorizations: (q) => get("/access-authorizations", q),
    confirmAccessAuthorization: (aid) => post(`/access-authorizations/${id(aid)}/effect`),
    withdrawAccessAuthorization: (aid, body) => post(`/access-authorizations/${id(aid)}/withdrawal`, body),
    passOnAccessAuthorization: (aid, body) => post(`/access-authorizations/${id(aid)}/grants`, body),
    setAccessMechanism: (pid, body) => put(`/participants/${id(pid)}/access-mechanism`, body),

    listCommunityMembers: (cid, q) => get(`/communities/${id(cid)}/members`, q),
    getCommunitySummary: (cid) => get(`/communities/${id(cid)}/summary`),
    getCommunityInterface: (cid) => get(`/communities/${id(cid)}/interface`),
    reportDeparture: (cid, pid, body) => post(`/communities/${id(cid)}/members/${id(pid)}/departure`, body),
    submitCommunityRegistration: (cid, body) => post(`/communities/${id(cid)}/registrations`, body),
    getCommunityRegistration: (cid, rid) => get(`/communities/${id(cid)}/registrations/${id(rid)}`),

    listIncidents: (q) => get("/incidents", q),
    reportIncident: (body) => post("/incidents", body),
    closeIncident: (iid, body) => post(`/incidents/${id(iid)}/closure`, body),
  };
}
