import type { HubApi } from "../api/HubApi";
import type {
  AdmissionCheck,
  Application,
  ApplicationQuery,
  CommunityMember,
  CommunityRegistration,
  Credential,
  DataSpaceProfile,
  DirectoryEntry,
  Measure,
  NewApplication,
  Page,
  Participant,
  RegisteredDataChange,
  Session,
} from "../api/types";
import { ACCESSION_AGREEMENT, CEADS_DEFAULTS, buildProfile, type ProfileOverrides } from "./profile";
import {
  SUSPENSION_REASON,
  actorName,
  addEvidence,
  check,
  conformanceTest,
  currentIssuerEntries,
  days,
  didMethodAllowed,
  draftChanges,
  endParticipation,
  evidence,
  fail,
  findApplication,
  findCredential,
  findParticipant,
  housekeeping,
  isAuthority,
  issueCredential,
  issueMembership,
  months,
  participantView,
  reinstateAll,
  requireFunction,
  requireIssuerScope,
  requireParticipantAccess,
  requireRole,
  requireSession,
  requiredAssurance,
  revokeAll,
  revokeDelegationsOf,
  setCredentialStatus,
  suspendAll,
  type Ctx,
} from "./rules";
import { buildSeed } from "./seed";
import { HOSTING_DID_PREFIX, HUB_DID, clearState, loadState, nextId, saveState, slug, type MockState, type StoredParticipant } from "./store";
import { addDays, addMonths, addWorkingDays, isPast, nowIso } from "./time";

export interface MockSnapshot {
  state: MockState;
  profile: DataSpaceProfile;
  overrides: ProfileOverrides;
}

const OVERRIDES_KEY = "ptf-portal-mock-profile-v1";
const LATENCY_MS = 220;

function loadOverrides(): ProfileOverrides {
  try {
    const raw = localStorage.getItem(OVERRIDES_KEY);
    return raw ? { ...CEADS_DEFAULTS, ...(JSON.parse(raw) as Partial<ProfileOverrides>) } : CEADS_DEFAULTS;
  } catch {
    return CEADS_DEFAULTS;
  }
}

function freshState(): MockState {
  const state = buildSeed();
  state.published.issuers = currentIssuerEntries(state);
  return state;
}

function page<T>(items: T[], query?: { offset?: number; limit?: number }): Page<T> {
  const offset = query?.offset ?? 0;
  const limit = query?.limit ?? 200;
  return { items: items.slice(offset, offset + limit), total: items.length };
}

function matches(q: string | undefined, ...values: (string | undefined)[]): boolean {
  if (!q) return true;
  const needle = q.toLowerCase();
  return values.some((v) => v?.toLowerCase().includes(needle));
}

function isJws(value: string): boolean {
  return value.trim().split(".").length === 3;
}

function isHttps(url: string): boolean {
  return /^https:\/\/[^\s/]+/.test(url);
}

function token(): string {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
}

export class MockHub implements HubApi {
  private state: MockState;
  private overrides: ProfileOverrides;
  private session: Session | null = null;
  private listeners = new Set<() => void>();
  private cached: MockSnapshot | null = null;

  constructor() {
    this.state = loadState() ?? freshState();
    this.overrides = loadOverrides();
  }

  // ── Mock controls (not part of HubApi) ────────────────────────────

  subscribe(listener: () => void): () => void {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  }

  /** Stable until the next change, as useSyncExternalStore requires. */
  snapshot(): MockSnapshot {
    this.cached ??= { state: this.state, profile: buildProfile(this.overrides), overrides: this.overrides };
    return this.cached;
  }

  setSession(session: Session | null): void {
    this.session = session;
  }

  setOverrides(overrides: ProfileOverrides): void {
    this.overrides = overrides;
    try {
      localStorage.setItem(OVERRIDES_KEY, JSON.stringify(overrides));
    } catch {
      // storage unavailable: the toggle lasts until reload
    }
    this.notify();
  }

  reset(): void {
    clearState();
    try {
      localStorage.removeItem(OVERRIDES_KEY);
    } catch {
      // see setOverrides
    }
    this.state = freshState();
    this.overrides = CEADS_DEFAULTS;
    saveState(this.state);
    this.notify();
  }

  private notify(): void {
    this.cached = null;
    this.listeners.forEach((l) => l());
  }

  private async run<T>(fn: (ctx: Ctx) => T, write = false): Promise<T> {
    await new Promise((resolve) => setTimeout(resolve, LATENCY_MS));
    const ctx: Ctx = { state: this.state, session: this.session, profile: buildProfile(this.overrides) };
    housekeeping(ctx);
    const result = fn(ctx);
    if (write) {
      saveState(this.state);
      this.notify();
    }
    return structuredClone(result);
  }

  private write<T>(fn: (ctx: Ctx) => T): Promise<T> {
    return this.run(fn, true);
  }

  // ── Public ────────────────────────────────────────────────────────

  getProfile() {
    return this.run((ctx) => ctx.profile);
  }

  getAccessionAgreement() {
    return this.run(() => ACCESSION_AGREEMENT);
  }

  listOperators() {
    return this.run((ctx) =>
      ctx.state.appointments
        .filter((a) => a.status === "active" && a.role !== "communityRegistration")
        .map((a) => ({
          participantId: a.participantId,
          role: a.role as Exclude<typeof a.role, "communityRegistration">,
          service:
            a.role === "issuer"
              ? "Issuer service"
              : a.role === "hostingProvider"
                ? "Hosting"
                : (a.scope.service ?? "Shared service"),
          operator: a.organisationName,
          did: a.did,
          since: a.appointedAt,
        })),
    );
  }

  private directoryEntries(ctx: Ctx): DirectoryEntry[] {
    return ctx.state.participants
      .filter((p) => p.listedSince && ["active", "suspended", "withdrawing"].includes(p.status))
      .map((p) => ({
        participantId: p.id,
        did: p.did,
        name: p.legalName,
        country: p.country,
        entityType: p.entityType,
        connectorEndpoint: p.connector?.dspEndpoint ?? null,
        memberOf: p.memberOf ? { participantId: p.memberOf.participantId, name: p.memberOf.name } : undefined,
        roles: [
          ...new Set(ctx.state.appointments.filter((a) => a.participantId === p.id && a.status === "active").map((a) => a.role)),
        ],
        listedSince: p.listedSince!,
      }))
      .sort((a, b) => a.name.localeCompare(b.name));
  }

  listDirectory(query?: Parameters<HubApi["listDirectory"]>[0]) {
    return this.run((ctx) => {
      const items = this.directoryEntries(ctx).filter(
        (e) =>
          matches(query?.q, e.name, e.did) &&
          (!query?.country || e.country === query.country) &&
          (!query?.entityType || e.entityType === query.entityType),
      );
      return page(items, query);
    });
  }

  getDirectoryEntry(participantId: string) {
    return this.run((ctx) => this.directoryEntries(ctx).find((e) => e.participantId === participantId) ?? fail(404, "notFound", "Not listed in the directory."));
  }

  getTrustedIssuerList() {
    return this.run((ctx) => ctx.state.published);
  }

  submitApplication(body: NewApplication) {
    return this.write((ctx) => {
      const a = body.applicant;
      if (!a.legalName.trim() || !a.legalIdentifier.value.trim() || !a.contact.name.trim() || !a.contact.email.includes("@")) {
        fail(422, "invalid", "Name, legal identifier, contact person and email are required.");
      }
      if (!/^[A-Z]{2}$/.test(a.country)) fail(422, "invalid", "The country must be an ISO 3166-1 alpha-2 code.");
      if (!a.representativeDeclaration) fail(422, "invalid", "The declaration of authority is required (3.2).");
      if (a.entityType === "naturalPerson") {
        if (!ctx.profile.naturalPersons.admitted) fail(422, "notEligible", "This data space does not admit natural persons (3.1).");
        if (ctx.profile.naturalPersons.onlyThroughCommunity) {
          fail(422, "throughCommunity", "Natural persons are admitted only through a community (3.4, P25).");
        }
      }
      const allowed = a.entityType === "naturalPerson" ? ctx.profile.acceptedIdentifiers.naturalPerson : ctx.profile.acceptedIdentifiers.legalEntity;
      if (!allowed.some((o) => o.type === a.legalIdentifier.type)) fail(422, "identifier", "This identifier type is not accepted (9.1, P7).");
      const roles = a.requestedRoles.includes("participant") ? a.requestedRoles : ["participant" as const, ...a.requestedRoles];

      const id = nextId(ctx.state, "a");
      const at = nowIso();
      const app: Application = {
        id,
        reference: `CEADS-APP-${String(ctx.state.applications.length + 1).padStart(4, "0")}`,
        stage: "application",
        source: { kind: "portal" },
        applicant: { ...a, requestedRoles: roles },
        requiredAssurance: requiredAssurance(ctx.profile, { ...a, requestedRoles: roles }),
        submittedAt: at,
        checks: (["existence", "authorisation", "agreement", "didControl"] as const).map(
          (cid): AdmissionCheck => ({ id: cid, status: "pending", confirmedBy: null, evidence: [] }),
        ),
      };
      addEvidence(app, "authorisation", evidence("representativeDeclaration", `${a.contact.name} declared to be an authorised representative.`));
      ctx.state.applications.push(app);
      const t = token();
      ctx.state.emailTokens[t] = id;
      return { id, reference: app.reference, email: a.contact.email, confirmationLink: `/apply/confirm?token=${t}` };
    });
  }

  confirmEmail(t: string) {
    return this.write((ctx) => {
      const id = ctx.state.emailTokens[t] ?? fail(404, "invalidToken", "The confirmation link is invalid or has expired.");
      const app = findApplication(ctx, id);
      if (!app.emailConfirmedAt) {
        app.emailConfirmedAt = nowIso();
        addEvidence(app, "authorisation", evidence("emailDomain", `Control of ${app.applicant.contact.email} confirmed.`));
        this.completeIfReady(ctx, app);
      }
      return { reference: app.reference };
    });
  }

  getSession() {
    return this.run((ctx) => requireSession(ctx));
  }

  // ── Applications ──────────────────────────────────────────────────

  private canSeeApplication(ctx: Ctx, app: Application): boolean {
    const s = ctx.session;
    if (!s) return false;
    if (s.roles.includes("governingAuthority") || s.roles.includes("issuer")) return true;
    if (s.applicationId === app.id) return true;
    if (s.roles.includes("participant") && s.participantId && app.participantId === s.participantId) return true;
    return s.roles.includes("community") && app.source.kind === "community" && app.source.communityId === s.communityId;
  }

  private ownApplication(ctx: Ctx, id: string): Application {
    const s = requireSession(ctx);
    const app = findApplication(ctx, id);
    if (s.applicationId !== app.id) fail(403, "forbidden", "Only the applicant may do this.");
    return app;
  }

  private completeIfReady(ctx: Ctx, app: Application): void {
    if (app.stage === "application" && app.emailConfirmedAt && app.agreement) {
      app.stage = "verification";
      app.decisionDueAt = addWorkingDays(nowIso(), ctx.profile.timing.admissionDecision.value);
    }
  }

  listApplications(query?: ApplicationQuery) {
    return this.run((ctx) => {
      requireSession(ctx);
      const items = ctx.state.applications
        .filter((a) => this.canSeeApplication(ctx, a))
        .filter(
          (a) =>
            (!query?.stage?.length || query.stage.includes(a.stage)) &&
            (!query?.source || a.source.kind === query.source) &&
            (!query?.communityId || (a.source.kind === "community" && a.source.communityId === query.communityId)) &&
            matches(query?.q, a.applicant.legalName, a.reference, a.applicant.legalIdentifier.value),
        )
        .sort((a, b) => b.submittedAt.localeCompare(a.submittedAt));
      return page(items, query);
    });
  }

  getApplication(id: string) {
    return this.run((ctx) => {
      const app = findApplication(ctx, id);
      if (!this.canSeeApplication(ctx, app)) fail(403, "forbidden", "You may not see this application.");
      return app;
    });
  }

  acceptAgreement(id: string, body: Parameters<HubApi["acceptAgreement"]>[1]) {
    return this.write((ctx) => {
      const app = this.ownApplication(ctx, id);
      if (!["application", "verification"].includes(app.stage)) fail(409, "stage", "The agreement can no longer be changed.");
      if (!app.emailConfirmedAt) fail(409, "emailUnconfirmed", "Confirm your email address first.");
      if (body.version !== ACCESSION_AGREEMENT.version) fail(409, "version", "A newer version of the agreement is in force.");
      if (!body.signedBy.trim()) fail(422, "invalid", "State who signs the agreement.");
      if (app.requiredAssurance === "substantial" && !body.qualifiedSignatureFile && !body.registerAuthority) {
        fail(422, "assurance", "Substantial assurance requires a qualified electronic signature or the representative's authority in the register (3.2).");
      }
      app.agreement = { version: body.version, acceptedAt: nowIso(), signedBy: body.signedBy, qualifiedSignatureFile: body.qualifiedSignatureFile, registerAuthority: body.registerAuthority };
      addEvidence(app, "agreement", evidence("signedAgreement", `Accession agreement ${body.version} accepted by ${body.signedBy}.`));
      if (body.qualifiedSignatureFile) addEvidence(app, "agreement", evidence("qualifiedSignature", `Signed copy uploaded: ${body.qualifiedSignatureFile}.`));
      if (body.registerAuthority) addEvidence(app, "authorisation", evidence("registerAuthority", `${body.signedBy} is stated to be listed as a representative in the register.`));
      this.completeIfReady(ctx, app);
      return app;
    });
  }

  recordCheck(id: string, checkId: Parameters<HubApi["recordCheck"]>[1], body: Parameters<HubApi["recordCheck"]>[2]) {
    return this.write((ctx) => {
      requireRole(ctx, "issuer");
      const app = findApplication(ctx, id);
      if (checkId === "didControl") fail(422, "invalid", "DID control is proven by the applicant in the set-up step (3.3).");
      if (!["verification", "decision"].includes(app.stage)) fail(409, "stage", "Checks are recorded during verification.");
      if (body.status === "failed" && !body.note?.trim()) fail(422, "invalid", "State why the check failed.");
      const c = check(app, checkId);
      c.status = body.status;
      c.note = body.note;
      c.checkedAt = nowIso();
      c.checkedBy = actorName(ctx);
      if (app.source.kind === "portal" || c.repeatedByIssuer) c.confirmedBy = "issuer";
      c.evidence.push(...(body.evidence ?? []));
      const done = (["existence", "authorisation", "agreement"] as const).every((k) => check(app, k).status !== "pending");
      if (done && app.stage === "verification") app.stage = "decision";
      return app;
    });
  }

  lookupRegistry(body: Parameters<HubApi["lookupRegistry"]>[0]) {
    return this.run((ctx) => {
      requireRole(ctx, "issuer");
      const known = [...ctx.state.applications].reverse().find((a) => a.applicant.legalIdentifier.value === body.identifier.value);
      const found = !/0000000/.test(body.identifier.value);
      return {
        identifier: body.identifier,
        country: body.country,
        register: body.identifier.register ?? (body.identifier.type === "vat" ? "VIES and the national business register" : "National business register"),
        found,
        registeredName: found ? (known?.applicant.legalName ?? "Registered entity") : undefined,
        status: found ? ("active" as const) : undefined,
        representatives: found && known ? [known.applicant.contact.name] : undefined,
        checkedAt: nowIso(),
      };
    });
  }

  decideApplication(id: string, body: Parameters<HubApi["decideApplication"]>[1]) {
    return this.write((ctx) => {
      requireFunction(ctx, "admission");
      const app = findApplication(ctx, id);
      if (!["application", "verification", "decision"].includes(app.stage)) fail(409, "stage", "This application has already been decided.");
      const at = nowIso();
      if (body.outcome === "rejected") {
        if (!body.reason?.trim()) fail(422, "reasonRequired", "A rejection states its reason (3.3).");
        app.decision = { outcome: "rejected", reason: body.reason, decidedAt: at, decidedBy: actorName(ctx) };
        app.stage = "rejected";
        return app;
      }
      const failing = (["existence", "authorisation", "agreement"] as const).filter((k) => check(app, k).status !== "passed");
      if (failing.length) fail(409, "checksIncomplete", `The issuer has not passed these checks yet: ${failing.join(", ")}.`);
      app.decision = { outcome: "approved", reason: body.reason, decidedAt: at, decidedBy: actorName(ctx) };
      const community = app.source.kind === "community" ? findParticipant(ctx, app.source.communityId) : undefined;
      const participant: StoredParticipant = {
        id: nextId(ctx.state, "p"),
        did: "",
        entityType: app.applicant.entityType,
        legalName: app.applicant.legalName,
        legalIdentifier: app.applicant.legalIdentifier,
        country: app.applicant.country,
        contact: app.applicant.contact,
        assuranceLevel: app.requiredAssurance,
        publicAdministration: app.applicant.publicAdministration,
        status: "onboarding",
        memberOf: community ? { participantId: community.id, name: community.legalName, did: community.did } : undefined,
        connector: null,
        applicationId: app.id,
        admittedAt: at,
      };
      ctx.state.participants.push(participant);
      app.participantId = participant.id;
      app.stage = "setup";
      if (app.setup) this.applySetup(app, participant);
      return app;
    });
  }

  private applySetup(app: Application, participant: StoredParticipant): void {
    const setup = app.setup!;
    if (setup.mode === "hosted") {
      const did = `${HOSTING_DID_PREFIX}:${slug(app.applicant.legalName)}`;
      app.setup = { ...setup, provisioning: "ready", did };
      participant.did = did;
      participant.connector = {
        dspEndpoint: `https://hosting.ceads.pcss.example/${slug(app.applicant.legalName)}/api/dsp`,
        credentialService: `https://hosting.ceads.pcss.example/${slug(app.applicant.legalName)}/api/credentials/v1/participants`,
      };
      participant.hosting = { providerId: setup.hostingProviderId, providerName: setup.hostingProviderName };
      this.didProven(app, "didProof", "DID created by the hosting provider on the applicant's instruction (9.5).");
    } else if (app.source.kind === "community") {
      participant.did = setup.did;
      participant.connector = { dspEndpoint: setup.dspEndpoint, credentialService: setup.credentialService };
      this.didProven(app, "communityConfirmation", "DID control confirmed through the community platform.");
    }
  }

  private didProven(app: Application, kind: "didProof" | "communityConfirmation", summary: string): void {
    const c = check(app, "didControl");
    c.status = "passed";
    c.confirmedBy = "issuer";
    c.checkedAt = nowIso();
    c.evidence.push(evidence(kind, summary));
    app.didVerifiedAt = nowIso();
    app.stage = "issuance";
  }

  saveSetup(id: string, body: Parameters<HubApi["saveSetup"]>[1]) {
    return this.write((ctx) => {
      const app = this.ownApplication(ctx, id);
      if (app.stage !== "setup") fail(409, "stage", "Set-up follows the admission decision (3.3 step 4).");
      const participant = findParticipant(ctx, app.participantId!);
      if (body.mode === "own") {
        if (!didMethodAllowed(ctx.profile, body.did)) {
          fail(422, "didMethod", `The DID must use a permitted method: ${ctx.profile.didMethods.map((m) => `did:${m}`).join(", ")} (9.1, P24).`);
        }
        if (!isHttps(body.dspEndpoint) || !isHttps(body.credentialService)) fail(422, "invalid", "Endpoints must be HTTPS URLs (13.2).");
        app.setup = { mode: "own", did: body.did, dspEndpoint: body.dspEndpoint, credentialService: body.credentialService };
        delete ctx.state.didChallenges[app.id];
        return app;
      }
      const provider = ctx.state.appointments.find((a) => a.role === "hostingProvider" && a.status === "active" && a.participantId === body.hostingProviderId);
      if (!provider) fail(422, "hostingProvider", "Choose an appointed hosting provider (9.5).");
      if (!body.acceptHostingAgreement) fail(422, "hostingAgreement", "The hosting agreement must be accepted (8.1).");
      app.setup = {
        mode: "hosted",
        hostingProviderId: provider.participantId,
        hostingProviderName: provider.organisationName,
        hostingAgreementAcceptedAt: nowIso(),
        provisioning: "requested",
      };
      this.applySetup(app, participant);
      return app;
    });
  }

  createDidChallenge(id: string) {
    return this.write((ctx) => {
      const app = this.ownApplication(ctx, id);
      if (app.stage !== "setup" || app.setup?.mode !== "own") fail(409, "stage", "Register your own DID first.");
      const challenge = { did: app.setup.did, challenge: token(), audience: HUB_DID, expiresAt: addDays(nowIso(), 1 / 144) };
      ctx.state.didChallenges[app.id] = challenge;
      return challenge;
    });
  }

  submitDidProof(id: string, body: { jws: string }) {
    return this.write((ctx) => {
      const app = this.ownApplication(ctx, id);
      const challenge = ctx.state.didChallenges[app.id] ?? fail(409, "noChallenge", "Request a challenge first.");
      if (isPast(challenge.expiresAt)) fail(409, "expired", "The challenge has expired. Request a new one.");
      if (!isJws(body.jws)) fail(422, "invalidProof", "The proof must be a compact JWS (header.payload.signature).");
      if (app.setup?.mode !== "own") fail(409, "stage", "Register your own DID first.");
      const participant = findParticipant(ctx, app.participantId!);
      participant.did = app.setup.did;
      participant.connector = { dspEndpoint: app.setup.dspEndpoint, credentialService: app.setup.credentialService };
      this.didProven(app, "didProof", `Challenge signed with a key from the DID document of ${app.setup.did}.`);
      delete ctx.state.didChallenges[app.id];
      return app;
    });
  }

  issueMembership(id: string) {
    return this.write((ctx) => {
      requireRole(ctx, "issuer");
      const app = findApplication(ctx, id);
      // The issuer service cannot issue without a recorded admission decision (11.2).
      if (app.decision?.outcome !== "approved") fail(409, "noDecision", "There is no recorded admission decision (11.2).");
      if (app.stage !== "issuance") fail(409, "stage", "The applicant has not proven control of its DID yet (3.3 step 4).");
      const participant = findParticipant(ctx, app.participantId!);
      const credential = issueMembership(ctx, participant);
      app.credentialId = credential.id;
      app.stage = "testing";
      return credential;
    });
  }

  runApplicationConformanceTest(id: string) {
    return this.write((ctx) => {
      // A member registered through a community has no portal account: its community runs the test (3.4).
      const viaCommunity = (() => {
        const a = findApplication(ctx, id);
        const s = requireSession(ctx);
        return a.source.kind === "community" && s.roles.includes("community") && s.communityId === a.source.communityId ? a : null;
      })();
      const app = viaCommunity ?? this.ownApplication(ctx, id);
      if (app.stage !== "testing") fail(409, "stage", "The test follows issuance (3.3 step 6).");
      const participant = findParticipant(ctx, app.participantId!);
      const result = conformanceTest(participant.did, participant.connector?.dspEndpoint, this.hasValidMembership(ctx, participant.id));
      app.conformance = result;
      participant.lastConformance = result;
      if (result.passed) {
        app.stage = "active";
        app.activatedAt = result.ranAt;
        participant.status = "active";
        participant.listedSince = result.ranAt;
      }
      return app;
    });
  }

  private hasValidMembership(ctx: Ctx, participantId: string): boolean {
    return ctx.state.credentials.some((c) => c.holderId === participantId && c.type === "MembershipCredential" && c.status === "valid");
  }

  // ── Participants ──────────────────────────────────────────────────

  listParticipants(query?: Parameters<HubApi["listParticipants"]>[0]) {
    return this.run((ctx) => {
      const s = requireSession(ctx);
      const staff = s.roles.includes("governingAuthority") || s.roles.includes("issuer");
      const items = ctx.state.participants
        .filter((p) => staff || (s.roles.includes("community") && p.memberOf?.participantId === s.communityId) || p.id === s.participantId)
        .filter(
          (p) =>
            (!query?.status?.length || query.status.includes(p.status)) &&
            (!query?.memberOf || p.memberOf?.participantId === query.memberOf) &&
            matches(query?.q, p.legalName, p.did, p.legalIdentifier.value),
        )
        .sort((a, b) => a.legalName.localeCompare(b.legalName))
        .map((p) => participantView(ctx.state, p));
      return page(items, query);
    });
  }

  getParticipant(id: string) {
    return this.run((ctx) => {
      requireParticipantAccess(ctx, id);
      return participantView(ctx.state, findParticipant(ctx, id));
    });
  }

  updateContact(id: string, body: Participant["contact"]) {
    return this.write((ctx) => {
      requireParticipantAccess(ctx, id, true);
      if (!body.name.trim() || !body.email.includes("@")) fail(422, "invalid", "Name and email are required.");
      const p = findParticipant(ctx, id);
      p.contact = body;
      return participantView(ctx.state, p);
    });
  }

  updateConnector(id: string, body: Participant["connector"] & object) {
    return this.write((ctx) => {
      requireParticipantAccess(ctx, id, true);
      const p = findParticipant(ctx, id);
      if (p.hosting) fail(409, "hosted", "The hosting provider manages the endpoints of a hosted participant (9.5).");
      if (!isHttps(body.dspEndpoint) || !isHttps(body.credentialService)) fail(422, "invalid", "Endpoints must be HTTPS URLs (13.2).");
      p.connector = { dspEndpoint: body.dspEndpoint, credentialService: body.credentialService };
      return participantView(ctx.state, p);
    });
  }

  listChangeRequests(query?: Parameters<HubApi["listChangeRequests"]>[0]) {
    return this.run((ctx) => {
      const s = requireSession(ctx);
      const staff = s.roles.includes("issuer") || s.roles.includes("governingAuthority");
      return ctx.state.changes
        .filter((c) => (staff || c.participantId === s.participantId) && (!query?.participantId || c.participantId === query.participantId) && (!query?.status || c.status === query.status))
        .sort((a, b) => b.requestedAt.localeCompare(a.requestedAt));
    });
  }

  requestChange(participantId: string, body: RegisteredDataChange) {
    return this.write((ctx) => {
      requireParticipantAccess(ctx, participantId, true);
      const p = findParticipant(ctx, participantId);
      if (!["active", "suspended"].includes(p.status)) fail(409, "status", "Only admitted participants can change their registered data.");
      if (ctx.state.changes.some((c) => c.participantId === p.id && c.status === "pending")) fail(409, "pending", "A change is already being verified.");
      const changes: RegisteredDataChange = {};
      const previous: RegisteredDataChange = {};
      if (body.legalName && body.legalName !== p.legalName) {
        changes.legalName = body.legalName;
        previous.legalName = p.legalName;
      }
      if (body.country && body.country !== p.country) {
        changes.country = body.country;
        previous.country = p.country;
      }
      if (body.legalIdentifier && (body.legalIdentifier.value !== p.legalIdentifier.value || body.legalIdentifier.type !== p.legalIdentifier.type)) {
        changes.legalIdentifier = body.legalIdentifier;
        previous.legalIdentifier = p.legalIdentifier;
      }
      if (body.did && body.did !== p.did) {
        if (p.hosting) fail(409, "hosted", "The DID of a hosted participant is changed by moving to another provider (9.5).");
        if (!didMethodAllowed(ctx.profile, body.did)) fail(422, "didMethod", "The DID must use a permitted method (9.1).");
        changes.did = body.did;
        previous.did = p.did;
      }
      if (!Object.keys(changes).length) fail(422, "noChange", "Nothing differs from the registered data.");
      const request = {
        id: nextId(ctx.state, "ch"),
        participantId: p.id,
        participantName: p.legalName,
        changes,
        previous,
        requestedAt: nowIso(),
        status: "pending" as const,
      };
      ctx.state.changes.push(request);
      return request;
    });
  }

  withdrawChange(id: string) {
    return this.write((ctx) => {
      const request = ctx.state.changes.find((c) => c.id === id) ?? fail(404, "notFound", "Change request not found.");
      requireParticipantAccess(ctx, request.participantId, true);
      if (request.status !== "pending") fail(409, "decided", "The issuer has already decided on this request.");
      ctx.state.changes = ctx.state.changes.filter((c) => c.id !== id);
    });
  }

  decideChange(id: string, body: Parameters<HubApi["decideChange"]>[1]) {
    return this.write((ctx) => {
      requireRole(ctx, "issuer");
      const request = ctx.state.changes.find((c) => c.id === id) ?? fail(404, "notFound", "Change request not found.");
      if (request.status !== "pending") fail(409, "decided", "This request has already been decided.");
      request.decidedAt = nowIso();
      if (body.outcome === "rejected") {
        if (!body.reason?.trim()) fail(422, "reasonRequired", "State why the change was not accepted.");
        request.status = "rejected";
        request.reason = body.reason;
        return request;
      }
      const p = findParticipant(ctx, request.participantId);
      Object.assign(p, request.changes);
      const old = ctx.state.credentials.find((c) => c.holderId === p.id && c.type === "MembershipCredential" && ["valid", "suspended"].includes(c.status));
      const credential = issueMembership(ctx, p, old);
      if (p.status === "suspended") setCredentialStatus(ctx, credential, "suspended", SUSPENSION_REASON);
      // A credential is never modified: the replaced one is revoked (10.4).
      if (old) setCredentialStatus(ctx, old, "revoked", "Replaced after a change of registered data (10.4).");
      request.status = "approved";
      request.reason = body.reason;
      request.newCredentialId = credential.id;
      return request;
    });
  }

  requestWithdrawal(participantId: string, body: { effectiveAt: string; reason?: string }) {
    return this.write((ctx) => {
      requireParticipantAccess(ctx, participantId, true);
      const p = findParticipant(ctx, participantId);
      if (!["active", "suspended"].includes(p.status)) fail(409, "status", "Only a participant can withdraw.");
      const earliest = addDays(nowIso(), days(ctx.profile, "withdrawalNotice"));
      if (body.effectiveAt.slice(0, 10) < earliest.slice(0, 10)) {
        fail(422, "notice", `The withdrawal takes effect at the earliest after ${days(ctx.profile, "withdrawalNotice")} days' notice (3.6).`);
      }
      p.withdrawal = { requestedAt: nowIso(), effectiveAt: body.effectiveAt, reason: body.reason };
      p.status = "withdrawing";
      return participantView(ctx.state, p);
    });
  }

  cancelWithdrawal(participantId: string) {
    return this.write((ctx) => {
      requireParticipantAccess(ctx, participantId, true);
      const p = findParticipant(ctx, participantId);
      if (p.status !== "withdrawing") fail(409, "status", "No withdrawal is pending.");
      p.withdrawal = undefined;
      const suspended = ctx.state.measures.some((m) => m.participantId === p.id && m.type === "suspension" && m.state === "open");
      p.status = suspended ? "suspended" : "active";
      return participantView(ctx.state, p);
    });
  }

  relinquishAppointment(appointmentId: string, body: { reason?: string }) {
    return this.write((ctx) => {
      const a = ctx.state.appointments.find((x) => x.id === appointmentId) ?? fail(404, "notFound", "Appointment not found.");
      requireParticipantAccess(ctx, a.participantId, true);
      if (a.status === "ended") fail(409, "ended", "The appointment has already ended.");
      a.status = "ended";
      a.statusReason = body.reason?.trim() ? `Relinquished by the holder: ${body.reason}` : "Relinquished by the holder (3.6).";
      return a;
    });
  }

  runConformanceTest(participantId: string) {
    return this.write((ctx) => {
      requireParticipantAccess(ctx, participantId, true);
      const p = findParticipant(ctx, participantId);
      const result = conformanceTest(p.did, p.connector?.dspEndpoint, this.hasValidMembership(ctx, p.id));
      p.lastConformance = result;
      return result;
    });
  }

  // ── Credentials ───────────────────────────────────────────────────

  private visibleCredentials(ctx: Ctx): Credential[] {
    const s = requireSession(ctx);
    const delegation = ctx.profile.delegation.enabled;
    return ctx.state.credentials
      .filter((c) => delegation || c.type !== "DelegationCredential")
      .filter((c) => {
        if (s.roles.includes("governingAuthority")) return true;
        if (s.roles.includes("issuer") && c.issuerId === s.issuerId) return true;
        if (s.roles.includes("community")) {
          const holder = ctx.state.participants.find((p) => p.id === c.holderId);
          if (holder?.memberOf?.participantId === s.communityId) return true;
        }
        return s.roles.includes("participant") && c.holderId === s.participantId;
      });
  }

  listCredentials(query?: Parameters<HubApi["listCredentials"]>[0]) {
    return this.run((ctx) => {
      const items = this.visibleCredentials(ctx)
        .filter(
          (c) =>
            (!query?.holderId || c.holderId === query.holderId) &&
            (!query?.issuerId || c.issuerId === query.issuerId) &&
            (!query?.status?.length || query.status.includes(c.status)) &&
            (!query?.type || c.type === query.type) &&
            matches(query?.q, c.holderName, c.holderDid, c.id),
        )
        .sort((a, b) => b.issuedAt.localeCompare(a.issuedAt));
      return page(items, query);
    });
  }

  getCredential(id: string) {
    return this.run((ctx) => this.visibleCredentials(ctx).find((c) => c.id === id) ?? fail(404, "notFound", "Credential not found."));
  }

  requestRenewal(credentialId: string) {
    return this.write((ctx) => {
      const s = requireRole(ctx, "participant");
      const c = findCredential(ctx, credentialId);
      if (c.holderId !== s.participantId) fail(403, "forbidden", "Only the holder can request a renewal.");
      if (c.status !== "valid") fail(409, "status", "Only a valid credential can be renewed.");
      if (c.replacedBy) fail(409, "replaced", "This credential has already been replaced.");
      if (ctx.state.renewals.some((r) => r.credentialId === c.id && r.status === "pending")) fail(409, "pending", "A renewal is already requested.");
      const request = {
        id: nextId(ctx.state, "r"),
        credentialId: c.id,
        credentialType: c.type,
        participantId: c.holderId,
        participantName: c.holderName,
        requestedAt: nowIso(),
        status: "pending" as const,
      };
      ctx.state.renewals.push(request);
      return request;
    });
  }

  listRenewalRequests(query?: Parameters<HubApi["listRenewalRequests"]>[0]) {
    return this.run((ctx) => {
      const s = requireSession(ctx);
      const staff = s.roles.includes("issuer") || s.roles.includes("governingAuthority");
      return ctx.state.renewals
        .filter((r) => (staff || r.participantId === s.participantId) && (!query?.participantId || r.participantId === query.participantId) && (!query?.status || r.status === query.status))
        .sort((a, b) => b.requestedAt.localeCompare(a.requestedAt));
    });
  }

  decideRenewal(id: string, body: Parameters<HubApi["decideRenewal"]>[1]) {
    return this.write((ctx) => {
      requireRole(ctx, "issuer");
      const request = ctx.state.renewals.find((r) => r.id === id) ?? fail(404, "notFound", "Renewal request not found.");
      if (request.status !== "pending") fail(409, "decided", "This request has already been decided.");
      request.decidedAt = nowIso();
      if (body.outcome === "rejected") {
        if (!body.reason?.trim()) fail(422, "reasonRequired", "State why the renewal was refused.");
        request.status = "rejected";
        request.reason = body.reason;
        return request;
      }
      const old = findCredential(ctx, request.credentialId);
      const holder = findParticipant(ctx, request.participantId);
      const credential =
        old.type === "MembershipCredential"
          ? issueMembership(ctx, holder, old)
          : issueCredential(ctx, { type: old.type, holder, holderDid: old.holderDid, claims: old.claims, replaces: old });
      request.status = "approved";
      request.newCredentialId = credential.id;
      return request;
    });
  }

  private issuedCredential(ctx: Ctx, id: string): Credential {
    const s = requireRole(ctx, "issuer");
    const c = findCredential(ctx, id);
    if (c.issuerId !== s.issuerId) fail(403, "forbidden", "An issuer manages only the credentials it issued.");
    return c;
  }

  revokeCredential(id: string, body: { reason: string }) {
    return this.write((ctx) => {
      const c = this.issuedCredential(ctx, id);
      if (!body.reason.trim()) fail(422, "reasonRequired", "State the reason for the revocation.");
      if (c.status === "revoked" || c.status === "expired") fail(409, "status", "The credential is no longer valid.");
      setCredentialStatus(ctx, c, "revoked", body.reason);
      return c;
    });
  }

  suspendCredential(id: string, body: { reason: string; emergency?: boolean }) {
    return this.write((ctx) => {
      const c = this.issuedCredential(ctx, id);
      if (!body.reason.trim()) fail(422, "reasonRequired", "State the reason for the suspension.");
      if (c.status !== "valid") fail(409, "status", "Only a valid credential can be suspended.");
      setCredentialStatus(ctx, c, "suspended", body.emergency ? `Emergency suspension: ${body.reason}` : body.reason);
      return c;
    });
  }

  reinstateCredential(id: string, body: { reason?: string }) {
    return this.write((ctx) => {
      const c = this.issuedCredential(ctx, id);
      if (c.status !== "suspended") fail(409, "status", "Only a suspended credential can be reinstated.");
      const holder = findParticipant(ctx, c.holderId);
      if (holder.status === "suspended") fail(409, "participantSuspended", "The participant is suspended; the admission function lifts the suspension (3.7).");
      setCredentialStatus(ctx, c, "valid", body.reason);
      return c;
    });
  }

  listStatusLists() {
    return this.run((ctx) => {
      requireRole(ctx, "issuer", "governingAuthority");
      return ctx.state.statusLists.map((l) => {
        const entries = ctx.state.credentials.filter((c) => c.statusEntries.some((e) => e.statusListId === l.id));
        const set = entries.filter((c) => (l.purpose === "revocation" ? c.status === "revoked" : c.status === "suspended")).length;
        return { ...l, used: entries.length, set };
      });
    });
  }

  // ── Measures ──────────────────────────────────────────────────────

  private visibleMeasure(ctx: Ctx, id: string) {
    const s = requireSession(ctx);
    const m = ctx.state.measures.find((x) => x.id === id) ?? fail(404, "notFound", "Measure not found.");
    if (!s.roles.includes("governingAuthority") && m.participantId !== s.participantId) fail(403, "forbidden", "You may not see this measure.");
    return m;
  }

  listMeasures(query?: Parameters<HubApi["listMeasures"]>[0]) {
    return this.run((ctx) => {
      const s = requireSession(ctx);
      return ctx.state.measures
        .filter((m) => s.roles.includes("governingAuthority") || m.participantId === s.participantId)
        .filter(
          (m) =>
            (!query?.participantId || m.participantId === query.participantId) &&
            (!query?.type || m.type === query.type) &&
            (query?.open === undefined || ["open", "hearing"].includes(m.state) === query.open) &&
            (!query?.appealPending || (m.appeal && !m.appeal.outcome)),
        )
        .sort((a, b) => b.createdAt.localeCompare(a.createdAt));
    });
  }

  getMeasure(id: string) {
    return this.run((ctx) => this.visibleMeasure(ctx, id));
  }

  createMeasure(participantId: string, body: Parameters<HubApi["createMeasure"]>[1]) {
    return this.write((ctx) => {
      const fn = body.type === "exclusion" ? "steering" : "admission";
      requireFunction(ctx, fn);
      const p = findParticipant(ctx, participantId);
      if (!["active", "suspended", "withdrawing"].includes(p.status)) fail(409, "status", "Measures apply to participants only.");
      if (!body.breach.trim()) fail(422, "invalid", "Describe the breach.");
      const open = ctx.state.measures.filter((m) => m.participantId === p.id && ["open", "hearing"].includes(m.state));
      if (open.some((m) => m.type === body.type)) fail(409, "duplicate", `A ${body.type} is already in effect.`);
      const at = nowIso();
      const measure: Measure = {
        id: nextId(ctx.state, "m"),
        participantId: p.id,
        participantName: p.legalName,
        type: body.type,
        state: body.type === "exclusion" ? "hearing" : "open",
        breach: body.breach,
        createdAt: at,
        createdBy: actorName(ctx),
        decidedBy: fn,
        statements: [],
      };
      if (body.type === "warning") {
        const earliest = addDays(at, days(ctx.profile, "remedyPeriod"));
        if (body.remedyUntil.slice(0, 10) < earliest.slice(0, 10)) {
          fail(422, "remedyPeriod", `The remedy period is at least ${days(ctx.profile, "remedyPeriod")} days (3.7).`);
        }
        measure.remedyUntil = body.remedyUntil;
      }
      if (body.type === "suspension") {
        measure.emergency = body.emergency;
        measure.appealDueBy = addDays(at, days(ctx.profile, "appealPeriod"));
        suspendAll(ctx, p.id);
        revokeDelegationsOf(ctx, p.id);
        if (p.status !== "withdrawing") p.status = "suspended";
      }
      ctx.state.measures.push(measure);
      return measure;
    });
  }

  addStatement(measureId: string, body: { text: string }) {
    return this.write((ctx) => {
      const m = this.visibleMeasure(ctx, measureId);
      if (!body.text.trim()) fail(422, "invalid", "The statement is empty.");
      if (!["open", "hearing"].includes(m.state)) fail(409, "closed", "The measure is closed.");
      const authority = isAuthority(ctx);
      m.statements.push({ by: authority ? "governingAuthority" : "participant", author: actorName(ctx), text: body.text, at: nowIso() });
      return m;
    });
  }

  fileAppeal(measureId: string, body: { grounds: string }) {
    return this.write((ctx) => {
      const s = requireRole(ctx, "participant");
      const m = this.visibleMeasure(ctx, measureId);
      if (m.participantId !== s.participantId) fail(403, "forbidden", "Only the participant concerned can appeal.");
      const appealable = (m.type === "suspension" && ["open", "lifted"].includes(m.state)) || (m.type === "exclusion" && m.state === "excluded");
      if (!appealable) fail(409, "notAppealable", "Only a suspension or an exclusion can be appealed (3.7).");
      if (m.appeal) fail(409, "duplicate", "An appeal has already been filed.");
      if (!m.appealDueBy || isPast(m.appealDueBy)) fail(409, "late", "The appeal period has ended (3.7).");
      if (!body.grounds.trim()) fail(422, "invalid", "State the grounds of the appeal.");
      m.appeal = { grounds: body.grounds, filedAt: nowIso() };
      return m;
    });
  }

  liftSuspension(measureId: string, body: { reason: string }) {
    return this.write((ctx) => {
      requireFunction(ctx, "admission");
      const m = this.visibleMeasure(ctx, measureId);
      if (m.type !== "suspension" || m.state !== "open") fail(409, "state", "Only a suspension in effect can be lifted.");
      this.lift(ctx, m, body.reason || "Suspension lifted.");
      return m;
    });
  }

  private lift(ctx: Ctx, m: Measure, outcome: string): void {
    m.state = "lifted";
    m.closedAt = nowIso();
    m.outcome = outcome;
    const p = findParticipant(ctx, m.participantId);
    reinstateAll(ctx, p.id);
    if (p.status === "suspended") p.status = "active";
  }

  closeWarning(measureId: string, body: { outcome: "remedied" | "escalated"; reason?: string }) {
    return this.write((ctx) => {
      requireFunction(ctx, "admission");
      const m = this.visibleMeasure(ctx, measureId);
      if (m.type !== "warning" || m.state !== "open") fail(409, "state", "Only an open warning can be closed.");
      m.state = body.outcome;
      m.closedAt = nowIso();
      m.outcome = body.reason || (body.outcome === "remedied" ? "Remedied." : "Not remedied within the remedy period.");
      return m;
    });
  }

  decideExclusion(measureId: string, body: { exclude: boolean; reason: string }) {
    return this.write((ctx) => {
      requireFunction(ctx, "steering");
      const m = this.visibleMeasure(ctx, measureId);
      if (m.type !== "exclusion" || m.state !== "hearing") fail(409, "state", "Only a proposed exclusion can be decided.");
      if (!body.reason.trim()) fail(422, "reasonRequired", "State the reason for the decision.");
      const heard = m.statements.some((st) => st.by === "participant");
      const hearingOver = isPast(addDays(m.createdAt, days(ctx.profile, "remedyPeriod")));
      if (!heard && !hearingOver) {
        fail(409, "notHeard", `The participant must be heard before an exclusion (3.7): wait for its statement or ${days(ctx.profile, "remedyPeriod")} days.`);
      }
      m.closedAt = nowIso();
      m.outcome = body.reason;
      if (!body.exclude) {
        m.state = "notExcluded";
        return m;
      }
      m.state = "excluded";
      m.appealDueBy = addDays(nowIso(), days(ctx.profile, "appealPeriod"));
      ctx.state.measures.filter((x) => x.participantId === m.participantId && x.id !== m.id && x.state === "open").forEach((x) => {
        x.state = x.type === "suspension" ? "lifted" : "escalated";
        x.closedAt = nowIso();
        x.outcome = "Superseded by the exclusion.";
      });
      endParticipation(ctx, findParticipant(ctx, m.participantId), "excluded", "Exclusion of the participant (3.7).");
      return m;
    });
  }

  decideAppeal(measureId: string, body: { outcome: "upheld" | "dismissed"; reason: string }) {
    return this.write((ctx) => {
      requireFunction(ctx, "steering");
      const m = this.visibleMeasure(ctx, measureId);
      if (!m.appeal || m.appeal.outcome) fail(409, "state", "There is no pending appeal.");
      if (!body.reason.trim()) fail(422, "reasonRequired", "State the reason for the decision.");
      m.appeal = { ...m.appeal, outcome: body.outcome, reason: body.reason, decidedAt: nowIso() };
      if (body.outcome === "upheld") {
        if (m.type === "suspension" && m.state === "open") this.lift(ctx, m, `Lifted on appeal: ${body.reason}`);
        if (m.type === "exclusion" && m.state === "excluded") {
          const p = findParticipant(ctx, m.participantId);
          p.status = "active";
          p.listedSince = nowIso();
          // Revocation is permanent (10.6): the readmitted participant receives a new credential.
          issueMembership(ctx, p);
          m.outcome = `Exclusion reversed on appeal: ${body.reason}`;
        }
      }
      return m;
    });
  }

  // ── Appointments and trust lists ──────────────────────────────────

  listAppointments(query?: Parameters<HubApi["listAppointments"]>[0]) {
    return this.run((ctx) => {
      const s = requireSession(ctx);
      return ctx.state.appointments
        .filter((a) => s.roles.includes("governingAuthority") || a.participantId === s.participantId)
        .filter((a) => (!query?.participantId || a.participantId === query.participantId) && (!query?.status || a.status === query.status));
    });
  }

  createAppointment(body: Parameters<HubApi["createAppointment"]>[0]) {
    return this.write((ctx) => {
      requireFunction(ctx, "steering");
      const p = findParticipant(ctx, body.participantId);
      if (p.status !== "active") fail(409, "status", "Only an active participant can be appointed.");
      if (!body.baselineVerified || !body.roleRequirementsVerified) {
        fail(422, "unverified", "The security baseline (13.2) and the requirements of the role must be verified before the appointment (1.3).");
      }
      if (p.assuranceLevel !== "substantial" && ctx.profile.assuranceLevels.some((r) => r.appliesTo === body.role && r.level === "substantial")) {
        fail(422, "assurance", "The profile requires substantial assurance for this role (P6); the participant was admitted at basic level.");
      }
      if (body.role === "issuer" && (!body.scope.credentialTypes?.length || !body.scope.population?.trim())) {
        fail(422, "scope", "An issuer is appointed for credential types and a population (9.2).");
      }
      if (body.role === "communityRegistration" && !ctx.profile.communityRegistration.enabled) {
        fail(409, "notEnabled", "The profile does not provide for community registration (P26).");
      }
      if (body.role === "sharedServiceOperator" && !body.scope.service?.trim()) fail(422, "scope", "Name the shared service.");
      if (isPast(body.validUntil)) fail(422, "invalid", "The end of the appointment must be in the future.");
      const at = nowIso();
      const appointment = {
        id: nextId(ctx.state, "ap"),
        participantId: p.id,
        organisationName: p.legalName,
        did: p.did,
        role: body.role,
        scope: body.role === "communityRegistration" ? { ...body.scope, repeatedChecks: body.scope.repeatedChecks ?? ctx.profile.communityRegistration.repeatedChecks } : body.scope,
        appointedAt: at,
        validUntil: body.validUntil,
        nextReviewAt: addMonths(at, months(ctx.profile, "appointedRoleReview")),
        baselineVerified: true,
        roleRequirementsVerified: true,
        status: "active" as const,
      };
      ctx.state.appointments.push(appointment);
      return appointment;
    });
  }

  reviewAppointment(id: string, body: { note?: string }) {
    return this.write((ctx) => {
      requireFunction(ctx, "steering");
      const a = ctx.state.appointments.find((x) => x.id === id) ?? fail(404, "notFound", "Appointment not found.");
      if (a.status === "ended") fail(409, "ended", "The appointment has ended.");
      a.lastReviewedAt = nowIso();
      a.nextReviewAt = addMonths(a.lastReviewedAt, months(ctx.profile, "appointedRoleReview"));
      if (body.note) a.statusReason = body.note;
      return a;
    });
  }

  endAppointment(id: string, body: { status: "suspended" | "ended"; reason: string }) {
    return this.write((ctx) => {
      requireFunction(ctx, "steering");
      const a = ctx.state.appointments.find((x) => x.id === id) ?? fail(404, "notFound", "Appointment not found.");
      if (a.status === "ended") fail(409, "ended", "The appointment has already ended.");
      if (!body.reason.trim()) fail(422, "reasonRequired", "State the reason.");
      a.status = body.status;
      a.statusReason = body.reason;
      return a;
    });
  }

  getTrustedIssuerDraft() {
    return this.run((ctx) => {
      requireRole(ctx, "governingAuthority");
      return { basedOnVersion: ctx.state.published.version, issuers: currentIssuerEntries(ctx.state), blockList: ctx.state.blockList, changes: draftChanges(ctx.state) };
    });
  }

  addExternalIssuer(body: Parameters<HubApi["addExternalIssuer"]>[0]) {
    return this.write((ctx) => {
      requireFunction(ctx, "steering");
      if (!body.did.startsWith("did:") || !body.name.trim() || !body.population.trim()) fail(422, "invalid", "DID, name and population are required.");
      if (!body.credentialTypes.length) fail(422, "invalid", "Name at least one credential type.");
      if (body.credentialTypes.some((t) => t === "MembershipCredential" || t === "DelegationCredential")) {
        fail(422, "coreCredential", "External issuers are recognised for attribute credentials only (9.2, 10.1).");
      }
      ctx.state.externalIssuers.push({
        id: nextId(ctx.state, "til-ext"),
        did: body.did,
        name: body.name,
        credentialTypes: body.credentialTypes,
        population: body.population,
        validFrom: nowIso(),
        validUntil: body.validUntil,
        basis: "externalRecognition",
      });
      return { basedOnVersion: ctx.state.published.version, issuers: currentIssuerEntries(ctx.state), blockList: ctx.state.blockList, changes: draftChanges(ctx.state) };
    });
  }

  removeExternalIssuer(entryId: string) {
    return this.write((ctx) => {
      requireFunction(ctx, "steering");
      ctx.state.externalIssuers = ctx.state.externalIssuers.filter((e) => e.id !== entryId);
      return { basedOnVersion: ctx.state.published.version, issuers: currentIssuerEntries(ctx.state), blockList: ctx.state.blockList, changes: draftChanges(ctx.state) };
    });
  }

  publishTrustedIssuerList() {
    return this.write((ctx) => {
      requireFunction(ctx, "steering");
      if (!draftChanges(ctx.state).length) fail(409, "noChanges", "The draft does not differ from the published list.");
      ctx.state.published = {
        version: ctx.state.published.version + 1,
        publishedAt: nowIso(),
        signedBy: ctx.state.published.signedBy,
        issuers: currentIssuerEntries(ctx.state),
        blockList: structuredClone(ctx.state.blockList),
      };
      return ctx.state.published;
    });
  }

  addBlockedDid(body: Parameters<HubApi["addBlockedDid"]>[0]) {
    return this.write((ctx) => {
      requireFunction(ctx, "steering");
      if (!body.did.startsWith("did:")) fail(422, "invalid", "Enter a DID.");
      if (!body.reason.trim()) fail(422, "reasonRequired", "State the reason.");
      if (ctx.state.participants.some((p) => p.did === body.did)) {
        fail(422, "ownParticipant", "This DID belongs to a participant of this data space: act on its MembershipCredential instead (3.7).");
      }
      if (ctx.state.blockList.some((b) => b.did === body.did)) fail(409, "duplicate", "The DID is already on the block list.");
      const entry = { id: nextId(ctx.state, "bl"), did: body.did, dataSpace: body.dataSpace, reason: body.reason, addedAt: nowIso() };
      ctx.state.blockList.push(entry);
      return entry;
    });
  }

  removeBlockedDid(id: string) {
    return this.write((ctx) => {
      requireFunction(ctx, "steering");
      ctx.state.blockList = ctx.state.blockList.filter((b) => b.id !== id);
    });
  }

  listRecognisedDataSpaces() {
    return this.run((ctx) => {
      requireRole(ctx, "governingAuthority");
      return ctx.state.recognitions;
    });
  }

  createRecognition(body: Parameters<HubApi["createRecognition"]>[0]) {
    return this.write((ctx) => {
      requireFunction(ctx, "steering");
      if (!body.name.trim() || !body.issuers.length || body.issuers.some((i) => !i.did.startsWith("did:"))) {
        fail(422, "invalid", "Name the data space and at least one issuer DID.");
      }
      const recognition = { ...body, id: nextId(ctx.state, "rds"), status: "inPreparation" as const };
      ctx.state.recognitions.push(recognition);
      return recognition;
    });
  }

  updateRecognitionPrerequisites(id: string, body: Parameters<HubApi["updateRecognitionPrerequisites"]>[1]) {
    return this.write((ctx) => {
      requireFunction(ctx, "steering");
      const r = ctx.state.recognitions.find((x) => x.id === id) ?? fail(404, "notFound", "Recognition not found.");
      if (r.status !== "inPreparation") fail(409, "status", "Prerequisites are recorded before the recognition takes effect.");
      r.prerequisites = body;
      return r;
    });
  }

  activateRecognition(id: string) {
    return this.write((ctx) => {
      requireFunction(ctx, "steering");
      const r = ctx.state.recognitions.find((x) => x.id === id) ?? fail(404, "notFound", "Recognition not found.");
      if (r.status !== "inPreparation") fail(409, "status", "The recognition is not in preparation.");
      const p = r.prerequisites;
      if (!p.checksEquivalent || !p.standardVersions || !p.didMethods || !p.conformanceTestedWith) {
        fail(409, "prerequisites", "Equivalent checks, standard versions, DID methods and a conformance test with a member are required first (7.2).");
      }
      r.status = "active";
      r.activatedAt = nowIso();
      return r;
    });
  }

  endRecognition(id: string, body: { reason: string }) {
    return this.write((ctx) => {
      requireFunction(ctx, "steering");
      const r = ctx.state.recognitions.find((x) => x.id === id) ?? fail(404, "notFound", "Recognition not found.");
      if (r.status === "ended") fail(409, "status", "The recognition has already ended.");
      if (!body.reason.trim()) fail(422, "reasonRequired", "State the reason.");
      r.status = "ended";
      r.endedAt = nowIso();
      r.endedReason = body.reason;
      return r;
    });
  }

  getReport() {
    return this.run((ctx) => {
      requireRole(ctx, "governingAuthority");
      const s = ctx.state;
      const current = s.participants.filter((p) => ["active", "suspended", "withdrawing"].includes(p.status));
      const pending = s.applications.filter((a) => ["application", "verification", "decision"].includes(a.stage));
      return {
        generatedAt: nowIso(),
        participants: current.length,
        naturalPersons: current.filter((p) => p.entityType === "naturalPerson").length,
        admissions: s.applications.filter((a) => a.decision?.outcome === "approved").length,
        rejections: s.applications.filter((a) => a.decision?.outcome === "rejected").length,
        suspensions: s.measures.filter((m) => m.type === "suspension").length,
        exclusions: s.measures.filter((m) => m.type === "exclusion" && m.state === "excluded").length,
        withdrawals: s.participants.filter((p) => p.status === "withdrawn").length,
        incidents: s.incidents.length,
        pendingApplications: pending.length,
        overdueApplications: pending.filter((a) => a.decisionDueAt && isPast(a.decisionDueAt)).length,
        credentialsValid: s.credentials.filter((c) => c.status === "valid").length,
        credentialsSuspended: s.credentials.filter((c) => c.status === "suspended").length,
      };
    });
  }

  // ── Delegation ────────────────────────────────────────────────────

  private requireDelegation(ctx: Ctx): void {
    if (!ctx.profile.delegation.enabled) fail(409, "notEnabled", "The profile does not enable delegation (P23).");
  }

  listDelegations(query?: Parameters<HubApi["listDelegations"]>[0]) {
    return this.run((ctx) => {
      const s = requireSession(ctx);
      if (!ctx.profile.delegation.enabled) return [];
      const staff = s.roles.includes("issuer") || s.roles.includes("governingAuthority");
      return ctx.state.delegations
        .filter((d) => staff || d.delegatorId === s.participantId || d.delegateId === s.participantId)
        .filter((d) => (!query?.participantId || d.delegatorId === query.participantId || d.delegateId === query.participantId) && (!query?.status || d.status === query.status))
        .sort((a, b) => b.requestedAt.localeCompare(a.requestedAt));
    });
  }

  requestDelegation(body: Parameters<HubApi["requestDelegation"]>[0]) {
    return this.write((ctx) => {
      this.requireDelegation(ctx);
      const s = requireRole(ctx, "participant");
      const delegator = findParticipant(ctx, s.participantId!);
      if (delegator.status !== "active") fail(409, "status", "Only an active participant can delegate.");
      const delegate = ctx.state.participants.find((p) => p.did === body.delegateDid && p.status === "active");
      if (!delegate) fail(422, "delegate", "The delegate must be an active participant (delegation module).");
      if (delegate.id === delegator.id) fail(422, "delegate", "A participant cannot delegate to itself.");
      if (!body.scope.actions.includes("read")) fail(422, "scope", "A delegation always includes read.");
      if (!body.scope.data.category && !body.scope.data.offerings?.length) fail(422, "scope", "Name the offerings or a data category.");
      const latest = addMonths(nowIso(), months(ctx.profile, "delegationValidity"));
      if (body.validUntil > latest || isPast(body.validUntil)) {
        fail(422, "validity", `A delegation lasts at most ${months(ctx.profile, "delegationValidity")} months.`);
      }
      if (!isJws(body.signature)) fail(422, "signature", "The request must be signed by the delegator (JWS).");
      const delegation = {
        id: nextId(ctx.state, "dg"),
        delegatorId: delegator.id,
        delegatorName: delegator.legalName,
        delegatorDid: delegator.did,
        delegateId: delegate.id,
        delegateName: delegate.legalName,
        delegateDid: delegate.did,
        onBehalfOf: body.onBehalfOf,
        scope: body.scope,
        validUntil: body.validUntil,
        requestedAt: nowIso(),
        status: "requested" as const,
      };
      ctx.state.delegations.push(delegation);
      return delegation;
    });
  }

  revokeDelegation(id: string) {
    return this.write((ctx) => {
      this.requireDelegation(ctx);
      const s = requireRole(ctx, "participant");
      const d = ctx.state.delegations.find((x) => x.id === id) ?? fail(404, "notFound", "Delegation not found.");
      if (d.delegatorId !== s.participantId) fail(403, "forbidden", "Only the delegator can revoke a delegation.");
      if (!["requested", "active"].includes(d.status)) fail(409, "status", "The delegation is no longer in effect.");
      d.status = "revoked";
      d.reason = "Revoked by the delegator.";
      const credential = d.credentialId && ctx.state.credentials.find((c) => c.id === d.credentialId);
      if (credential) setCredentialStatus(ctx, credential, "revoked", "Revoked by the delegator.");
      return d;
    });
  }

  decideDelegation(id: string, body: Parameters<HubApi["decideDelegation"]>[1]) {
    return this.write((ctx) => {
      this.requireDelegation(ctx);
      requireRole(ctx, "issuer");
      requireIssuerScope(ctx, "DelegationCredential");
      const d = ctx.state.delegations.find((x) => x.id === id) ?? fail(404, "notFound", "Delegation not found.");
      if (d.status !== "requested") fail(409, "status", "This request has already been decided.");
      if (body.outcome === "rejected") {
        if (!body.reason?.trim()) fail(422, "reasonRequired", "State why the delegation was not issued.");
        d.status = "rejected";
        d.reason = body.reason;
        return d;
      }
      if (!this.hasValidMembership(ctx, d.delegatorId) || !this.hasValidMembership(ctx, d.delegateId)) {
        fail(409, "membership", "Both the delegator and the delegate must hold a valid MembershipCredential.");
      }
      const credential = issueCredential(ctx, {
        type: "DelegationCredential",
        holder: findParticipant(ctx, d.delegateId),
        claims: {
          id: d.delegateDid,
          delegator: d.delegatorDid,
          ...(d.onBehalfOf ? { onBehalfOf: d.onBehalfOf } : {}),
          providers: d.scope.providers,
          data: d.scope.data,
          actions: d.scope.actions,
        },
        validUntil: d.validUntil,
      });
      d.status = "active";
      d.credentialId = credential.id;
      return d;
    });
  }

  // ── Communities ───────────────────────────────────────────────────

  private communityAppointment(ctx: Ctx, communityId: string) {
    return ctx.state.appointments.find((a) => a.participantId === communityId && a.role === "communityRegistration" && a.status === "active");
  }

  private requireCommunity(ctx: Ctx, communityId: string): void {
    const s = requireSession(ctx);
    const own = s.roles.includes("community") && s.communityId === communityId;
    if (!own && !s.roles.includes("governingAuthority")) fail(403, "forbidden", "Only the community itself may do this.");
  }

  private member(ctx: Ctx, app: Application): CommunityMember {
    const p = app.participantId ? ctx.state.participants.find((x) => x.id === app.participantId) : undefined;
    const membership = p
      ? ctx.state.credentials.filter((c) => c.holderId === p.id && c.type === "MembershipCredential").sort((a, b) => b.issuedAt.localeCompare(a.issuedAt))[0]
      : undefined;
    return {
      applicationId: app.id,
      participantId: p?.id,
      name: app.applicant.legalName,
      entityType: app.applicant.entityType,
      legalIdentifier: app.applicant.legalIdentifier,
      country: app.applicant.country,
      stage: app.stage,
      participantStatus: p?.status,
      credentialStatus: membership?.status,
      hosted: app.setup?.mode === "hosted",
      registeredAt: app.submittedAt,
    };
  }

  listCommunityMembers(communityId: string) {
    return this.run((ctx) => {
      this.requireCommunity(ctx, communityId);
      return ctx.state.applications
        .filter((a) => a.source.kind === "community" && a.source.communityId === communityId)
        .sort((a, b) => b.submittedAt.localeCompare(a.submittedAt))
        .map((a) => this.member(ctx, a));
    });
  }

  getCommunityInterface(communityId: string) {
    return this.run((ctx) => {
      this.requireCommunity(ctx, communityId);
      const a = this.communityAppointment(ctx, communityId) ?? fail(404, "notAppointed", "The community is not appointed to register members (3.4).");
      return {
        communityId,
        appointmentId: a.id,
        endpoint: `https://hub.ceads.pcss.example/api/v2/communities/${communityId}/registrations`,
        clientId: `community-${slug(a.organisationName)}`,
        population: a.scope.population ?? "",
        repeatedChecks: a.scope.repeatedChecks ?? ctx.profile.communityRegistration.repeatedChecks,
      };
    });
  }

  reportDeparture(communityId: string, participantId: string, body: { reason?: string }) {
    return this.write((ctx) => {
      this.requireCommunity(ctx, communityId);
      const p = findParticipant(ctx, participantId);
      if (p.memberOf?.participantId !== communityId) fail(403, "forbidden", "This participant was not registered through your community.");
      if (!["active", "suspended", "withdrawing"].includes(p.status)) fail(409, "status", "The member is no longer a participant.");
      const reason = body.reason?.trim() ? `The member left the community (3.4): ${body.reason}` : "The member left the community (3.4).";
      revokeAll(ctx, p.id, reason);
      revokeDelegationsOf(ctx, p.id);
      p.status = "withdrawn";
      p.listedSince = undefined;
      return this.member(ctx, findApplication(ctx, p.applicationId));
    });
  }

  submitCommunityRegistration(communityId: string, body: CommunityRegistration) {
    return this.write((ctx) => {
      if (!ctx.profile.communityRegistration.enabled) fail(409, "notEnabled", "The profile does not provide for community registration (P26).");
      const appointment = this.communityAppointment(ctx, communityId) ?? fail(403, "notAppointed", "The community is not appointed to register members (3.4).");
      const community = findParticipant(ctx, communityId);
      const a = body.applicant;
      if (a.entityType === "naturalPerson" && !ctx.profile.naturalPersons.admitted) fail(422, "notEligible", "This data space does not admit natural persons (P25).");
      const confirmed = new Set(body.confirmedChecks.map((c) => c.id));
      if (!["existence", "authorisation", "agreement"].every((c) => confirmed.has(c as "existence"))) {
        fail(422, "checks", "The community confirms the admission checks it performed (3.4).");
      }
      const repeated = appointment.scope.repeatedChecks ?? ctx.profile.communityRegistration.repeatedChecks;
      const at = nowIso();
      const checks = (["existence", "authorisation", "agreement", "didControl"] as const).map((id): AdmissionCheck => {
        const confirmation = body.confirmedChecks.find((c) => c.id === id);
        if (!confirmation) return { id, status: "pending", confirmedBy: null, evidence: [] };
        const isRepeated = repeated.includes(id);
        return {
          id,
          status: isRepeated ? "pending" : "passed",
          confirmedBy: "community",
          repeatedByIssuer: isRepeated || undefined,
          checkedAt: isRepeated ? undefined : confirmation.checkedAt,
          evidence: [{ kind: "communityConfirmation", summary: `${community.legalName}: ${confirmation.evidence}`, recordedAt: at }],
        };
      });
      const hosting = body.setup.mode === "hosted" ? body.setup : undefined;
      const provider = hosting ? ctx.state.appointments.find((x) => x.role === "hostingProvider" && x.status === "active" && x.participantId === hosting.hostingProviderId) : undefined;
      if (hosting && !provider) fail(422, "hostingProvider", "Choose an appointed hosting provider (9.5).");
      const app: Application = {
        id: nextId(ctx.state, "a"),
        reference: `CEADS-APP-${String(ctx.state.applications.length + 1).padStart(4, "0")}`,
        stage: "verification",
        source: { kind: "community", communityId, communityName: community.legalName },
        applicant: { ...a, requestedRoles: ["participant"], representativeDeclaration: true },
        requiredAssurance: requiredAssurance(ctx.profile, { ...a, requestedRoles: ["participant"] }),
        submittedAt: at,
        agreement: { version: body.agreement.version, acceptedAt: body.agreement.signedAt, signedBy: body.agreement.signedBy },
        checks,
        decisionDueAt: addWorkingDays(at, ctx.profile.timing.admissionDecision.value),
        setup: provider
          ? { mode: "hosted", hostingProviderId: provider.participantId, hostingProviderName: provider.organisationName, hostingAgreementAcceptedAt: at, provisioning: "requested" }
          : body.setup.mode === "own"
            ? { mode: "own", did: body.setup.did, dspEndpoint: body.setup.dspEndpoint, credentialService: body.setup.credentialService }
            : undefined,
      };
      if ((["existence", "authorisation", "agreement"] as const).every((k) => check(app, k).status === "passed")) app.stage = "decision";
      ctx.state.applications.push(app);
      return { registrationId: app.id, stage: app.stage };
    });
  }

  getCommunityRegistration(communityId: string, registrationId: string) {
    return this.run((ctx) => {
      this.requireCommunity(ctx, communityId);
      const app = findApplication(ctx, registrationId);
      if (app.source.kind !== "community" || app.source.communityId !== communityId) fail(404, "notFound", "Registration not found.");
      const p = app.participantId ? ctx.state.participants.find((x) => x.id === app.participantId) : undefined;
      return { registrationId: app.id, stage: app.stage, did: p?.did || undefined, credentialId: app.credentialId, rejectionReason: app.decision?.outcome === "rejected" ? app.decision.reason : undefined };
    });
  }

  // ── Incidents ─────────────────────────────────────────────────────

  listIncidents(query?: Parameters<HubApi["listIncidents"]>[0]) {
    return this.run((ctx) => {
      const s = requireSession(ctx);
      return ctx.state.incidents
        .filter((i) => s.roles.includes("governingAuthority") || i.participantId === s.participantId)
        .filter((i) => (!query?.participantId || i.participantId === query.participantId) && (!query?.status || i.status === query.status))
        .sort((a, b) => b.reportedAt.localeCompare(a.reportedAt));
    });
  }

  reportIncident(body: Parameters<HubApi["reportIncident"]>[0]) {
    return this.write((ctx) => {
      const s = requireRole(ctx, "participant");
      const p = findParticipant(ctx, s.participantId!);
      if (!body.description.trim()) fail(422, "invalid", "Describe the incident.");
      const incident = { id: nextId(ctx.state, "inc"), participantId: p.id, participantName: p.legalName, ...body, reportedAt: nowIso(), status: "reported" as const };
      ctx.state.incidents.push(incident);
      return incident;
    });
  }

  closeIncident(id: string, body: { report: string }) {
    return this.write((ctx) => {
      requireRole(ctx, "governingAuthority");
      const incident = ctx.state.incidents.find((i) => i.id === id) ?? fail(404, "notFound", "Incident not found.");
      if (incident.status === "closed") fail(409, "closed", "The incident is already closed.");
      if (!body.report.trim()) fail(422, "invalid", "Each incident is closed with a brief written report (5.1).");
      incident.status = "closed";
      incident.report = body.report;
      incident.closedAt = nowIso();
      return incident;
    });
  }

  /** Mock only: what a community platform would send (3.4). */
  sampleCommunityRegistration(): CommunityRegistration {
    const n = this.state.seq + 1;
    const naturalPersons = buildProfile(this.overrides).naturalPersons.admitted;
    return {
      applicant: naturalPersons
        ? {
            entityType: "naturalPerson",
            legalName: `Boerderij Hoeksveld ${n} (mixed holding)`,
            legalIdentifier: { type: "nationalRegister", value: `BE-3010${n}`, register: "Sanitel (Belgian register of agricultural holdings)" },
            country: "BE",
            contact: { name: `Boerderij Hoeksveld ${n}`, email: `farm${n}@hoeksveld.example` },
            publicAdministration: false,
          }
        : {
            entityType: "legalEntity",
            legalName: `Agro Coöperatie ${n} CV`,
            legalIdentifier: { type: "vat", value: `BE0790${String(n).padStart(6, "1")}` },
            country: "BE",
            contact: { name: "Lotte Janssens", email: `l.janssens${n}@agro-coop.example` },
            publicAdministration: false,
          },
      agreement: { version: ACCESSION_AGREEMENT.version, signedAt: nowIso(), signedBy: naturalPersons ? `Boerderij Hoeksveld ${n}` : "Lotte Janssens" },
      confirmedChecks: [
        { id: "existence", evidence: "Identifier verified against the register when the member joined.", checkedAt: nowIso() },
        { id: "authorisation", evidence: "The member signed in with its platform account and confirmed its identity.", checkedAt: nowIso() },
        { id: "agreement", evidence: "Accession agreement signed in the platform.", checkedAt: nowIso() },
      ],
      setup: { mode: "hosted", hostingProviderId: "p-pcss" },
    };
  }

  /** Mock only: the community a submission is simulated for. */
  communityForSimulation(): string | undefined {
    return this.state.appointments.find((a) => a.role === "communityRegistration" && a.status === "active")?.participantId;
  }
}
