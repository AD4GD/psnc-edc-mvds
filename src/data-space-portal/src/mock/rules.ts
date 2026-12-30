import { ApiError } from "../api/HubApi";
import type {
  AccessAuthorization,
  ActorRole,
  AdmissionCheck,
  AdmissionCheckId,
  Application,
  Appointment,
  ConformanceResult,
  Credential,
  DataSpaceProfile,
  Evidence,
  GovernanceFunction,
  Participant,
  Session,
  TrustedIssuerEntry,
} from "../api/types";
import { GOVERNANCE, PROFILE_VERSION, membershipClaims, type MockState, type StoredParticipant } from "./store";
import { addMonths, isPast, nowIso } from "./time";

export interface Ctx {
  state: MockState;
  session: Session | null;
  profile: DataSpaceProfile;
}

export function fail(status: number, code: string, message: string): never {
  throw new ApiError(status, code, message);
}

// ── Access ─────────────────────────────────────────────────────────

export function requireSession(ctx: Ctx): Session {
  if (!ctx.session) fail(401, "unauthenticated", "Sign in to continue.");
  return ctx.session;
}

export function hasRole(ctx: Ctx, role: ActorRole): boolean {
  return Boolean(ctx.session?.roles.includes(role));
}

export function requireRole(ctx: Ctx, ...roles: ActorRole[]): Session {
  const session = requireSession(ctx);
  if (!roles.some((r) => session.roles.includes(r))) fail(403, "forbidden", "This action is not available for your role.");
  return session;
}

export function requireFunction(ctx: Ctx, fn: GovernanceFunction): Session {
  const session = requireRole(ctx, "governingAuthority");
  if (!session.functions.includes(fn)) {
    fail(403, "wrongFunction", `Only the ${fn} function of the governing authority may do this (2.2).`);
  }
  return session;
}

export function isAuthority(ctx: Ctx): boolean {
  return hasRole(ctx, "governingAuthority");
}

/** A community acts for the members it registered (3.4), also after its appointment ended. */
export function actsFor(ctx: Ctx, participantId: string): boolean {
  const s = ctx.session;
  if (!s) return false;
  if (s.roles.includes("participant") && s.participantId === participantId) return true;
  return s.roles.includes("community") && ctx.state.participants.some((p) => p.id === participantId && p.memberOf?.participantId === s.communityId);
}

/** The participant itself and its community act on a participant; the issuer and the governing authority may read it. */
export function requireParticipantAccess(ctx: Ctx, participantId: string, write = false): Session {
  const session = requireSession(ctx);
  if (actsFor(ctx, participantId)) return session;
  if (!write && (session.roles.includes("governingAuthority") || session.roles.includes("issuer"))) return session;
  fail(403, "forbidden", "You may only act on your own participant.");
}

export function actorName(ctx: Ctx): string {
  const s = ctx.session;
  if (!s) return "Anonymous";
  if (s.roles.includes("governingAuthority")) {
    return s.functions.includes("steering") ? "Steering function" : "Admission function";
  }
  if (s.roles.includes("issuer")) return issuerOf(ctx).name + " issuer service";
  return s.user.name;
}

// ── Lookups ────────────────────────────────────────────────────────

export function findApplication(ctx: Ctx, id: string): Application {
  return ctx.state.applications.find((a) => a.id === id) ?? fail(404, "notFound", "Application not found.");
}

export function findParticipant(ctx: Ctx, id: string): StoredParticipant {
  return ctx.state.participants.find((p) => p.id === id) ?? fail(404, "notFound", "Participant not found.");
}

export function findCredential(ctx: Ctx, id: string): Credential {
  return ctx.state.credentials.find((c) => c.id === id) ?? fail(404, "notFound", "Credential not found.");
}

export function participantView(state: MockState, p: StoredParticipant): Participant {
  return { ...p, appointments: state.appointments.filter((a) => a.participantId === p.id) };
}

export function check(app: Application, id: AdmissionCheckId): AdmissionCheck {
  return app.checks.find((c) => c.id === id)!;
}

export function addEvidence(app: Application, id: AdmissionCheckId, evidence: Evidence): void {
  check(app, id).evidence.push(evidence);
}

export function evidence(kind: Evidence["kind"], summary: string): Evidence {
  return { kind, summary, recordedAt: nowIso() };
}

// ── Profile rules ──────────────────────────────────────────────────

export { requiredAssurance } from "../profile/assurance";

export function didMethodAllowed(profile: DataSpaceProfile, did: string): boolean {
  const method = did.split(":")[1];
  return did.startsWith("did:") && profile.didMethods.includes(method) && did.split(":").length >= 3;
}

export function months(profile: DataSpaceProfile, key: "membershipValidity" | "delegationValidity" | "authorizationValidity" | "appointedRoleReview"): number {
  return profile.timing[key].value;
}

export function days(profile: DataSpaceProfile, key: "withdrawalNotice" | "remedyPeriod" | "appealPeriod" | "changeReporting"): number {
  return profile.timing[key].value;
}

// ── Credentials ────────────────────────────────────────────────────

export function inEffect(a: Appointment): boolean {
  return a.status === "active" && !isPast(a.validUntil);
}

/** The issuer organisation acting in this session, or the data space's appointed issuer. */
export function issuerOf(ctx: Ctx): { id: string; did: string; name: string } {
  const issuerId = ctx.session?.issuerId;
  const appointment =
    ctx.state.appointments.find((a) => a.role === "issuer" && inEffect(a) && a.participantId === issuerId) ??
    ctx.state.appointments.find((a) => a.role === "issuer" && inEffect(a));
  if (!appointment) fail(409, "noIssuer", "No issuer is appointed.");
  return { id: appointment.participantId, did: appointment.did, name: appointment.organisationName };
}

export function requireIssuerScope(ctx: Ctx, credentialType: string): { id: string; did: string; name: string } {
  const issuer = issuerOf(ctx);
  const inScope = ctx.state.appointments.some(
    (a) => a.participantId === issuer.id && a.role === "issuer" && inEffect(a) && (a.scope.credentialTypes ?? []).includes(credentialType),
  );
  if (!inScope) fail(403, "outOfScope", `The issuer is not appointed for ${credentialType} (9.3).`);
  return issuer;
}

/** Refuses an organisation that the issuer's appointment does not cover (9.2, P8). */
export function requireCovered(ctx: Ctx, memberOfId?: string): void {
  const issuer = requireRole(ctx, "issuer");
  const covers = ctx.state.appointments.some(
    (a) => a.participantId === issuer.issuerId && a.role === "issuer" && inEffect(a) && (!a.scope.membersOnly || a.participantId === memberOfId),
  );
  if (!covers) fail(403, "outOfScope", "The appointment of your issuer covers only the members of its own organisation (9.2, P8).");
}

function nextStatusIndex(state: MockState): number {
  return Math.max(4200, ...state.credentials.flatMap((c) => c.statusEntries.map((e) => e.index))) + 1;
}

export function touchStatusLists(state: MockState): void {
  const at = nowIso();
  state.statusLists.forEach((l) => (l.updatedAt = at));
}

export function issueCredential(
  ctx: Ctx,
  args: {
    type: string;
    holder: StoredParticipant;
    holderDid?: string;
    claims: Record<string, unknown>;
    validUntil?: string;
    replaces?: Credential;
  },
): Credential {
  let issuer = requireIssuerScope(ctx, args.type);
  // An issuer must not issue its own MembershipCredential (1.2).
  if (args.holder.id === issuer.id && args.type === "MembershipCredential") issuer = GOVERNANCE;
  const index = nextStatusIndex(ctx.state);
  const issuedAt = nowIso();
  const credential: Credential = {
    id: `c-${ctx.state.seq + 1}-${args.type.replace("Credential", "").toLowerCase()}`,
    type: args.type,
    holderId: args.holder.id,
    holderDid: args.holderDid ?? args.holder.did,
    holderName: args.holder.legalName,
    issuerId: issuer.id,
    issuerDid: issuer.did,
    issuerName: issuer.name,
    issuedAt,
    validFrom: issuedAt,
    validUntil: args.validUntil ?? addMonths(issuedAt, months(ctx.profile, "membershipValidity")),
    status: "valid",
    claims: args.claims,
    delivery: "delivered",
    replaces: args.replaces?.id,
    statusEntries: [
      { purpose: "revocation", statusListId: "sl-revocation-1", statusListCredential: "https://ceads.pcss.example/status/1", index },
      { purpose: "suspension", statusListId: "sl-suspension-1", statusListCredential: "https://ceads.pcss.example/status/2", index },
    ],
  };
  ctx.state.seq += 1;
  if (args.replaces) args.replaces.replacedBy = credential.id;
  ctx.state.credentials.push(credential);
  return credential;
}

export function issueMembership(ctx: Ctx, holder: StoredParticipant, replaces?: Credential): Credential {
  return issueCredential(ctx, { type: "MembershipCredential", holder, claims: { ...membershipClaims(holder), profileVersion: PROFILE_VERSION }, replaces });
}

export function setCredentialStatus(ctx: Ctx, credential: Credential, status: "revoked" | "suspended" | "valid", reason?: string): void {
  credential.status = status;
  credential.statusReason = reason;
  credential.statusChangedAt = nowIso();
  touchStatusLists(ctx.state);
}

export const SUSPENSION_REASON = "Suspension of the participant (3.7).";

export function suspendAll(ctx: Ctx, participantId: string): void {
  ctx.state.credentials
    .filter((c) => c.holderId === participantId && c.status === "valid")
    .forEach((c) => setCredentialStatus(ctx, c, "suspended", SUSPENSION_REASON));
}

export function reinstateAll(ctx: Ctx, participantId: string): void {
  ctx.state.credentials
    .filter((c) => c.holderId === participantId && c.status === "suspended" && c.statusReason?.startsWith("Suspension of the participant"))
    .forEach((c) => setCredentialStatus(ctx, c, "valid", undefined));
}

export function revokeAll(ctx: Ctx, participantId: string, reason: string): void {
  ctx.state.credentials
    .filter((c) => c.holderId === participantId && (c.status === "valid" || c.status === "suspended"))
    .forEach((c) => setCredentialStatus(ctx, c, "revoked", reason));
}

export function isCurrent(a: AccessAuthorization): boolean {
  return a.status === "active" || a.status === "pendingEffect";
}

/** Ends an authorization, its credential (10.6) and every authorization passed on from it. */
export function endAuthorization(ctx: Ctx, a: AccessAuthorization, status: "withdrawn" | "revoked", reason: string): void {
  a.status = status;
  a.endedAt = nowIso();
  a.reason = reason;
  const credential = a.mechanism === "credential" && ctx.state.credentials.find((c) => c.id === a.id);
  if (credential && credential.status !== "revoked") setCredentialStatus(ctx, credential, "revoked", reason);
  for (const derived of ctx.state.authorizations) {
    if (derived.passedOnFrom === a.id && isCurrent(derived)) endAuthorization(ctx, derived, "revoked", "The authorization it was passed on from has ended.");
  }
}

const GRANTS_ENDED = {
  authorizations: "The membership of the provider or the holder was suspended or ended.",
  delegations: "The membership of the delegator or the delegate was suspended or ended.",
};

/** Ends the delegations and access authorizations granted by or to the participant. */
export function revokeGrantsOf(ctx: Ctx, participantId: string, reasons = GRANTS_ENDED): void {
  for (const a of ctx.state.authorizations) {
    if ((a.providerId === participantId || a.consumerId === participantId) && isCurrent(a)) {
      endAuthorization(ctx, a, "revoked", reasons.authorizations);
    }
  }
  for (const d of ctx.state.delegations) {
    if ((d.delegatorId === participantId || d.delegateId === participantId) && (d.status === "active" || d.status === "requested")) {
      d.status = "revoked";
      d.reason = reasons.delegations;
      const credential = d.credentialId && ctx.state.credentials.find((c) => c.id === d.credentialId);
      if (credential && credential.status !== "revoked") setCredentialStatus(ctx, credential, "revoked", d.reason);
    }
  }
}

export function endParticipation(ctx: Ctx, p: StoredParticipant, status: "withdrawn" | "excluded", reason: string): void {
  revokeAll(ctx, p.id, reason);
  revokeGrantsOf(ctx, p.id);
  p.status = status;
  p.listedSince = undefined;
  for (const a of ctx.state.appointments) {
    if (a.participantId === p.id && a.status !== "ended") {
      a.status = "ended";
      a.statusReason = reason;
    }
  }
}

// ── Housekeeping run before every call ─────────────────────────────

export function housekeeping(ctx: Ctx): void {
  for (const c of ctx.state.credentials) {
    if ((c.status === "valid" || c.status === "suspended") && isPast(c.validUntil)) {
      c.status = "expired";
      c.statusChangedAt = c.validUntil;
    }
  }
  for (const d of ctx.state.delegations) {
    if (d.status === "active" && isPast(d.validUntil)) d.status = "expired";
  }
  for (const a of ctx.state.authorizations) {
    if (isCurrent(a) && isPast(a.validUntil)) {
      a.status = "expired";
      a.endedAt = a.validUntil;
    }
  }
  for (const p of ctx.state.participants) {
    if (p.status === "withdrawing" && p.withdrawal && isPast(p.withdrawal.effectiveAt)) {
      endParticipation(ctx, p, "withdrawn", "Withdrawal of the participant (3.6).");
    }
  }
}

// ── Renewal (10.4) ─────────────────────────────────────────────────

const RENEWAL_WINDOW_MS = 30 * 86_400_000;

/** Delegations and authorizations last as long as their grantor decided, so the issuer does not renew them. */
export function renewalDue(c: Credential): boolean {
  return (
    c.status === "valid" &&
    !c.replacedBy &&
    c.type !== "DelegationCredential" &&
    c.type !== "AccessAuthorizationCredential" &&
    Date.parse(c.validUntil) - Date.now() <= RENEWAL_WINDOW_MS
  );
}

// ── Conformance (4.1) ──────────────────────────────────────────────

/** The mock fails the test for endpoints containing "fail", so the failure path can be shown. */
export function conformanceTest(did: string, dspEndpoint: string | undefined, hasMembership: boolean): ConformanceResult {
  const reachable = Boolean(dspEndpoint) && !dspEndpoint!.includes("fail");
  const checks: ConformanceResult["checks"] = [
    { id: "didResolves", passed: Boolean(did), detail: did ? `${did} resolved over HTTPS.` : "No DID registered." },
    {
      id: "walletPresents",
      passed: hasMembership,
      detail: hasMembership ? "The wallet presented a valid MembershipCredential." : "The wallet presented no valid MembershipCredential.",
    },
    {
      id: "catalogueAnswers",
      passed: reachable,
      detail: reachable ? "The connector answered an authenticated catalogue request." : `No answer from ${dspEndpoint ?? "the connector"}.`,
    },
    {
      id: "unauthenticatedRejected",
      passed: reachable,
      detail: reachable ? "The connector rejected an unauthenticated catalogue request." : "Not tested: the connector is unreachable.",
    },
  ];
  return { ranAt: nowIso(), passed: checks.every((c) => c.passed), checks };
}

// ── Trusted issuer list (9.3) ──────────────────────────────────────

export function currentIssuerEntries(state: MockState): TrustedIssuerEntry[] {
  const entries: TrustedIssuerEntry[] = [
    {
      id: "til-governing-authority",
      did: GOVERNANCE.did,
      name: GOVERNANCE.name,
      credentialTypes: ["MembershipCredential", "FederatedCatalogCredential"],
      population: "Holders of appointed roles and the catalogue service",
      validFrom: "2026-01-01T00:00:00Z",
      validUntil: "2028-03-31T23:59:59Z",
      basis: "governingAuthority",
    },
  ];
  for (const a of state.appointments) {
    if (a.role === "issuer" && inEffect(a)) {
      entries.push({
        id: `til-${a.id}`,
        did: a.did,
        name: a.organisationName,
        credentialTypes: a.scope.credentialTypes ?? [],
        population: a.scope.population ?? "",
        validFrom: a.appointedAt,
        validUntil: a.validUntil,
        basis: "appointment",
        sourceId: a.id,
      });
    }
  }
  entries.push(...state.externalIssuers);
  for (const r of state.recognitions) {
    if (r.status !== "active") continue;
    r.issuers.forEach((issuer, i) =>
      entries.push({
        id: `til-${r.id}-${i}`,
        did: issuer.did,
        name: `${issuer.name} (${r.name})`,
        credentialTypes: ["MembershipCredential"],
        population: issuer.population,
        validFrom: r.activatedAt ?? nowIso(),
        validUntil: r.validUntil,
        basis: "recognisedDataSpace",
        sourceId: r.id,
      }),
    );
  }
  return entries;
}

function entryKey(e: TrustedIssuerEntry): string {
  return `${e.did}|${[...e.credentialTypes].sort().join(",")}|${e.population}`;
}

export function draftChanges(state: MockState): string[] {
  const issuers = currentIssuerEntries(state);
  const published = new Map(state.published.issuers.map((e) => [entryKey(e), e]));
  const current = new Map(issuers.map((e) => [entryKey(e), e]));
  const changes: string[] = [];
  for (const [key, e] of current) if (!published.has(key)) changes.push(`Add ${e.name} for ${e.credentialTypes.join(", ")}`);
  for (const [key, e] of published) if (!current.has(key)) changes.push(`Remove ${e.name} for ${e.credentialTypes.join(", ")}`);
  const publishedBlocked = new Set(state.published.blockList.map((b) => b.did));
  const blocked = new Set(state.blockList.map((b) => b.did));
  for (const did of blocked) if (!publishedBlocked.has(did)) changes.push(`Block ${did}`);
  for (const did of publishedBlocked) if (!blocked.has(did)) changes.push(`Unblock ${did}`);
  return changes;
}
