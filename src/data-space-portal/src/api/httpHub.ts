import { ApiError, type HubApi } from "./HubApi";

type Query = Record<string, string | number | boolean | string[] | undefined>;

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

  async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
    const headers: Record<string, string> = { Accept: "application/json" };
    if (body !== undefined) headers["Content-Type"] = "application/json";
    const token = getToken();
    if (token) headers.Authorization = `Bearer ${token}`;

    const res = await fetch(`${root}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    if (res.status === 204) return undefined as T;
    const text = await res.text();
    const data = text ? JSON.parse(text) : undefined;
    if (!res.ok) {
      throw new ApiError(res.status, data?.code ?? "error", data?.message ?? res.statusText);
    }
    return data as T;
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
    getDirectoryEntry: (pid) => get(`/directory/${id(pid)}`),
    getTrustedIssuerList: () => get("/trusted-issuers"),
    submitApplication: (body) => post("/applications", body),
    confirmEmail: (token) => post("/applications/email-confirmations", { token }),

    getSession: () => get("/session"),

    listApplications: (q) => get("/applications", q),
    getApplication: (aid) => get(`/applications/${id(aid)}`),
    acceptAgreement: (aid, body) => post(`/applications/${id(aid)}/agreement`, body),
    recordCheck: (aid, checkId, body) => put(`/applications/${id(aid)}/checks/${checkId}`, body),
    lookupRegistry: (body) => post("/registry-lookups", body),
    decideApplication: (aid, body) => post(`/applications/${id(aid)}/decision`, body),
    saveSetup: (aid, body) => put(`/applications/${id(aid)}/setup`, body),
    createDidChallenge: (aid) => post(`/applications/${id(aid)}/did-challenge`),
    submitDidProof: (aid, body) => post(`/applications/${id(aid)}/did-proof`, body),
    issueMembership: (aid) => post(`/applications/${id(aid)}/credential`),
    runApplicationConformanceTest: (aid) => post(`/applications/${id(aid)}/conformance-tests`),

    listParticipants: (q) => get("/participants", q),
    getParticipant: (pid) => get(`/participants/${id(pid)}`),
    updateContact: (pid, body) => patch(`/participants/${id(pid)}/contact`, body),
    updateConnector: (pid, body) => put(`/participants/${id(pid)}/connector`, body),
    listChangeRequests: (q) => get("/change-requests", q),
    requestChange: (pid, body) => post(`/participants/${id(pid)}/change-requests`, body),
    withdrawChange: (cid) => del(`/change-requests/${id(cid)}`),
    decideChange: (cid, body) => post(`/change-requests/${id(cid)}/decision`, body),
    requestWithdrawal: (pid, body) => post(`/participants/${id(pid)}/withdrawal`, body),
    cancelWithdrawal: (pid) => del(`/participants/${id(pid)}/withdrawal`),
    relinquishAppointment: (aid, body) => post(`/appointments/${id(aid)}/relinquishment`, body),
    runConformanceTest: (pid) => post(`/participants/${id(pid)}/conformance-tests`),

    listCredentials: (q) => get("/credentials", q),
    getCredential: (cid) => get(`/credentials/${id(cid)}`),
    requestRenewal: (cid) => post(`/credentials/${id(cid)}/renewal`),
    listRenewalRequests: (q) => get("/renewal-requests", q),
    decideRenewal: (rid, body) => post(`/renewal-requests/${id(rid)}/decision`, body),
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

    listDelegations: (q) => get("/delegations", q),
    requestDelegation: (body) => post("/delegations", body),
    revokeDelegation: (did) => post(`/delegations/${id(did)}/revocation`),
    decideDelegation: (did, body) => post(`/delegations/${id(did)}/decision`, body),

    listCommunityMembers: (cid) => get(`/communities/${id(cid)}/members`),
    getCommunityInterface: (cid) => get(`/communities/${id(cid)}/interface`),
    reportDeparture: (cid, pid, body) => post(`/communities/${id(cid)}/members/${id(pid)}/departure`, body),
    submitCommunityRegistration: (cid, body) => post(`/communities/${id(cid)}/registrations`, body),
    getCommunityRegistration: (cid, rid) => get(`/communities/${id(cid)}/registrations/${id(rid)}`),

    listIncidents: (q) => get("/incidents", q),
    reportIncident: (body) => post("/incidents", body),
    closeIncident: (iid, body) => post(`/incidents/${id(iid)}/closure`, body),
  };
}
