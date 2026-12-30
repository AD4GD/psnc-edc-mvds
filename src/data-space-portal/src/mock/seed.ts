import type {
  AccessAuthorization,
  AccessRequest,
  AdmissionCheck,
  Application,
  ApplicantData,
  Appointment,
  AssuranceLevel,
  Credential,
  CredentialStatus,
  Delegation,
  Evidence,
  Incident,
  Measure,
  RecognisedDataSpace,
} from "../api/types";
import { ACCESSION_AGREEMENT } from "./profile";
import { ACCESS_REQUEST_SERVICE, GOVERNANCE, HOSTING_DID_PREFIX, authorizationClaims, membershipClaims, type MockState, type StoredParticipant } from "./store";
import { addMonths, addWorkingDays, daysFromNow } from "./time";

// A CEADS-like data space. Every organisation, person, identifier and domain is fictional,
// except PCSS, which operates the central issuer under the CEADS profile.

const AGREEMENT = ACCESSION_AGREEMENT.version;
const HOSTING = { providerId: "p-pcss", providerName: "Poznańskie Centrum Superkomputerowo-Sieciowe (PCSS)" };

interface Org {
  id: string;
  appId: string;
  did: string;
  applicant: ApplicantData;
  assurance: AssuranceLevel;
  admittedDaysAgo: number;
  connector: { dspEndpoint: string; credentialService: string } | null;
  hosted?: boolean;
  memberOf?: "p-agrilink";
}

function legal(
  legalName: string,
  country: string,
  identifier: ApplicantData["legalIdentifier"],
  contact: ApplicantData["contact"],
  extra: Partial<ApplicantData> = {},
): ApplicantData {
  return {
    entityType: "legalEntity",
    legalName,
    legalIdentifier: identifier,
    country,
    contact,
    requestedRoles: ["participant"],
    publicAdministration: false,
    representativeDeclaration: true,
    ...extra,
  };
}

function farmer(legalName: string, country: string, register: string, value: string, contactName: string, email: string): ApplicantData {
  return {
    entityType: "naturalPerson",
    legalName,
    legalIdentifier: { type: "nationalRegister", value, register },
    country,
    contact: { name: contactName, email },
    requestedRoles: ["participant"],
    publicAdministration: false,
    representativeDeclaration: true,
  };
}

function endpoints(host: string) {
  return { dspEndpoint: `https://${host}/api/dsp`, credentialService: `https://${host}/api/credentials/v1/participants` };
}

function hostedEndpoints(name: string) {
  return endpoints(`hosting.ceads.pcss.example/${name}`);
}

const ORGS: Org[] = [
  {
    id: "p-pcss",
    appId: "a-pcss",
    did: "did:web:ceads.pcss.example",
    applicant: legal(
      "Poznańskie Centrum Superkomputerowo-Sieciowe (PCSS)",
      "PL",
      { type: "vat", value: "PL7770001122" },
      { name: "Anna Kowalczyk", email: "a.kowalczyk@pcss.example", position: "Head of the issuer service" },
      { requestedRoles: ["participant", "issuer", "hostingProvider", "sharedServiceOperator"], website: "https://pcss.example" },
    ),
    assurance: "substantial",
    admittedDaysAgo: 320,
    connector: endpoints("ceads.pcss.example"),
  },
  {
    id: "p-agrilink",
    appId: "a-agrilink",
    did: "did:web:agrilink.example",
    applicant: legal(
      "AgriLink Cooperative Network CV",
      "BE",
      { type: "vat", value: "BE0412345678" },
      { name: "Pieter Claes", email: "p.claes@agrilink.example", position: "Platform manager" },
      { requestedRoles: ["participant", "communityRegistration"], website: "https://agrilink.example" },
    ),
    assurance: "substantial",
    admittedDaysAgo: 250,
    connector: endpoints("connector.agrilink.example"),
  },
  {
    id: "p-ebro",
    appId: "a-ebro",
    did: "did:web:connector.iae-ebro.example",
    applicant: legal(
      "Instituto Agroalimentario del Ebro",
      "ES",
      { type: "vat", value: "ESQ5012345J" },
      { name: "Lucía Martín", email: "l.martin@iae-ebro.example", position: "Data steward" },
      { website: "https://iae-ebro.example" },
    ),
    assurance: "basic",
    admittedDaysAgo: 350,
    connector: endpoints("connector.iae-ebro.example"),
  },
  {
    id: "p-terra",
    appId: "a-terra",
    did: "did:web:dataspace.terramachina.example",
    applicant: legal(
      "Terra Machina S.p.A.",
      "IT",
      { type: "vat", value: "IT01234567890" },
      { name: "Marco Bellini", email: "m.bellini@terramachina.example", position: "Head of digital services" },
      { website: "https://terramachina.example" },
    ),
    assurance: "basic",
    admittedDaysAgo: 200,
    connector: endpoints("dataspace.terramachina.example"),
  },
  {
    id: "p-agrosure",
    appId: "a-agrosure",
    did: "did:web:edc.agrosure.example",
    applicant: legal(
      "AgroSure Versicherung AG",
      "DE",
      { type: "lei", value: "529900AGROSURE000017" },
      { name: "Jonas Weber", email: "j.weber@agrosure.example", position: "Chief information security officer" },
      { website: "https://agrosure.example" },
    ),
    assurance: "basic",
    admittedDaysAgo: 180,
    connector: endpoints("edc.agrosure.example"),
  },
  {
    id: "p-kadr",
    appId: "a-kadr",
    did: "did:web:dane.kadr.gov.example",
    applicant: legal(
      "Krajowa Agencja Danych Rolniczych",
      "PL",
      { type: "nationalRegister", value: "REGON 012345678", register: "National business register" },
      { name: "Tomasz Nowak", email: "t.nowak@kadr.gov.example", position: "Director of data services" },
      { publicAdministration: true, website: "https://kadr.gov.example" },
    ),
    assurance: "substantial",
    admittedDaysAgo: 140,
    connector: endpoints("dane.kadr.gov.example"),
  },
  {
    id: "p-soilsense",
    appId: "a-soilsense",
    did: "did:web:soilsense.example",
    applicant: legal(
      "SoilSense B.V.",
      "NL",
      { type: "vat", value: "NL859012345B01" },
      { name: "Eva de Vries", email: "eva@soilsense.example", position: "CTO" },
      { website: "https://soilsense.example" },
    ),
    assurance: "basic",
    admittedDaysAgo: 120,
    connector: endpoints("soilsense.example"),
  },
  {
    id: "p-noordveld",
    appId: "a-noordveld",
    did: `${HOSTING_DID_PREFIX}:noordveld`,
    applicant: legal(
      "Coöperatie Noordveld U.A.",
      "NL",
      { type: "vat", value: "NL812345678B01" },
      { name: "Henk Bakker", email: "h.bakker@noordveld.example" },
    ),
    assurance: "basic",
    admittedDaysAgo: 340,
    connector: hostedEndpoints("noordveld"),
    hosted: true,
    memberOf: "p-agrilink",
  },
  {
    id: "p-linde",
    appId: "a-linde",
    did: `${HOSTING_DID_PREFIX}:hoeve-de-linde`,
    applicant: farmer("Hoeve De Linde (dairy holding)", "BE", "Sanitel (Belgian register of agricultural holdings)", "BE-30012345", "Hoeve De Linde", "contact@hoevedelinde.example"),
    assurance: "basic",
    admittedDaysAgo: 90,
    connector: hostedEndpoints("hoeve-de-linde"),
    hosted: true,
    memberOf: "p-agrilink",
  },
  {
    id: "p-vandamme",
    appId: "a-vandamme",
    did: `${HOSTING_DID_PREFIX}:akkerbouw-van-damme`,
    applicant: farmer("Akkerbouwbedrijf Van Damme (arable holding)", "BE", "Sanitel (Belgian register of agricultural holdings)", "BE-30023456", "Akkerbouwbedrijf Van Damme", "info@akkerbouw-vandamme.example"),
    assurance: "basic",
    admittedDaysAgo: 75,
    connector: hostedEndpoints("akkerbouw-van-damme"),
    hosted: true,
    memberOf: "p-agrilink",
  },
  {
    id: "p-hofstede",
    appId: "a-hofstede",
    did: `${HOSTING_DID_PREFIX}:melkveebedrijf-hofstede`,
    applicant: farmer("Melkveebedrijf Hofstede (dairy holding)", "NL", "RVO register of agricultural holdings", "NL-UBN-2234567", "Melkveebedrijf Hofstede", "post@hofstede-melk.example"),
    assurance: "basic",
    admittedDaysAgo: 60,
    connector: hostedEndpoints("melkveebedrijf-hofstede"),
    hosted: true,
    memberOf: "p-agrilink",
  },
];

const COMMUNITY_SOURCE = { kind: "community" as const, communityId: "p-agrilink", communityName: "AgriLink Cooperative Network CV" };

function domainOf(email: string): string {
  return email.split("@")[1] ?? "";
}

function checksFor(app: { applicant: ApplicantData; did?: string }, at: string, source: "portal" | "community", level: AssuranceLevel): AdmissionCheck[] {
  const a = app.applicant;
  const register = a.legalIdentifier.register ?? "National business register";
  if (source === "community") {
    return [
      {
        id: "existence",
        status: "passed",
        confirmedBy: "issuer",
        repeatedByIssuer: true,
        checkedAt: at,
        checkedBy: "PCSS issuer service",
        evidence: [
          { kind: "communityConfirmation", summary: `Confirmed by AgriLink Cooperative Network CV.`, recordedAt: at },
          { kind: "registerEntry", summary: `Register lookup repeated by the issuer (P26): found in ${register}.`, recordedAt: at },
        ],
      },
      {
        id: "authorisation",
        status: "passed",
        confirmedBy: "community",
        checkedAt: at,
        evidence: [
          a.entityType === "naturalPerson"
            ? { kind: "emailConfirmation", summary: `Email address ${a.contact.email} confirmed in the AgriLink platform (3.2).`, recordedAt: at }
            : { kind: "communityConfirmation", summary: "The member applied in person in the AgriLink platform.", recordedAt: at },
        ],
      },
      {
        id: "agreement",
        status: "passed",
        confirmedBy: "community",
        checkedAt: at,
        evidence: [{ kind: "signedAgreement", summary: `Accession agreement ${AGREEMENT} accepted explicitly in the AgriLink platform, as recorded by the community.`, recordedAt: at }],
      },
      {
        id: "didControl",
        status: "passed",
        confirmedBy: "issuer",
        checkedAt: at,
        evidence: [{ kind: "didProof", summary: "DID created by the hosting provider on the member's instruction (9.5).", recordedAt: at }],
      },
    ];
  }
  const agreementEvidence: Evidence[] = [{ kind: "signedAgreement", summary: `Accession agreement ${AGREEMENT} accepted by ${a.contact.name}.`, recordedAt: at }];
  if (level === "substantial") {
    agreementEvidence.push({ kind: "qualifiedSignature", summary: "Qualified electronic signature on the agreement verified.", recordedAt: at });
  }
  return [
    {
      id: "existence",
      status: "passed",
      confirmedBy: "issuer",
      checkedAt: at,
      checkedBy: "PCSS issuer service",
      evidence: [{ kind: "registerEntry", summary: `Found in ${register} as "${a.legalName}", status active.`, recordedAt: at }],
    },
    {
      id: "authorisation",
      status: "passed",
      confirmedBy: "issuer",
      checkedAt: at,
      checkedBy: "PCSS issuer service",
      evidence: [
        { kind: "representativeDeclaration", summary: `${a.contact.name} declared to be an authorised representative.`, recordedAt: at },
        { kind: "emailDomain", summary: `Email domain ${domainOf(a.contact.email)} belongs to the applicant.`, recordedAt: at },
      ],
    },
    { id: "agreement", status: "passed", confirmedBy: "issuer", checkedAt: at, checkedBy: "PCSS issuer service", substantialEvidence: level === "substantial" ? "qualifiedSignature" : undefined, evidence: agreementEvidence },
    {
      id: "didControl",
      status: "passed",
      confirmedBy: "issuer",
      checkedAt: at,
      evidence: [{ kind: "didProof", summary: app.did ? `Challenge signed with ${app.did}#key-1.` : "Challenge signed.", recordedAt: at }],
    },
  ];
}

function pendingChecks(): AdmissionCheck[] {
  return (["existence", "authorisation", "agreement", "didControl"] as const).map((id) => ({
    id,
    status: "pending",
    confirmedBy: null,
    evidence: [],
  }));
}

function passedConformance(at: string) {
  return {
    ranAt: at,
    passed: true,
    checks: [
      { id: "didResolves" as const, passed: true, detail: "DID document resolved over HTTPS." },
      { id: "walletPresents" as const, passed: true, detail: "Wallet presented a valid MembershipCredential." },
      { id: "catalogueAnswers" as const, passed: true, detail: "Connector answered an authenticated catalogue request." },
      { id: "unauthenticatedRejected" as const, passed: true, detail: "Connector rejected an unauthenticated catalogue request." },
    ],
  };
}

let statusIndex = 4200;

function credential(
  id: string,
  type: string,
  holder: { id: string; did: string; name: string },
  issuer: { id: string; did: string; name: string },
  issuedAt: string,
  claims: Record<string, unknown>,
  extra: Partial<Credential> = {},
): Credential {
  statusIndex += 1;
  return {
    id,
    type,
    holderId: holder.id,
    holderDid: holder.did,
    holderName: holder.name,
    issuerId: issuer.id,
    issuerDid: issuer.did,
    issuerName: issuer.name,
    issuedAt,
    validFrom: issuedAt,
    validUntil: addMonths(issuedAt, 12),
    status: "valid" as CredentialStatus,
    claims,
    delivery: "delivered",
    statusEntries: [
      { purpose: "revocation", statusListId: "sl-revocation-1", statusListCredential: "https://ceads.pcss.example/status/1", index: statusIndex },
      { purpose: "suspension", statusListId: "sl-suspension-1", statusListCredential: "https://ceads.pcss.example/status/2", index: statusIndex },
    ],
    ...extra,
  };
}

const PCSS_ISSUER = { id: "p-pcss", did: "did:web:ceads.pcss.example", name: "Poznańskie Centrum Superkomputerowo-Sieciowe (PCSS)" };

function appointment(
  id: string,
  role: Appointment["role"],
  scope: Appointment["scope"],
  appointedDaysAgo: number,
  org: { id: string; name: string; did: string },
): Appointment {
  const appointedAt = daysFromNow(-appointedDaysAgo);
  return {
    id,
    participantId: org.id,
    organisationName: org.name,
    did: org.did,
    role,
    scope,
    appointedAt,
    validUntil: addMonths(appointedAt, 36),
    nextReviewAt: addMonths(appointedAt, 24),
    baselineVerified: true,
    roleRequirementsVerified: true,
    status: "active",
  };
}

export function buildSeed(): MockState {
  statusIndex = 4200;
  const applications: Application[] = [];
  const participants: StoredParticipant[] = [];
  const credentials: Credential[] = [];

  const agrilink = ORGS.find((o) => o.id === "p-agrilink")!;

  for (const org of ORGS) {
    const submitted = daysFromNow(-(org.admittedDaysAgo + 12));
    const decided = daysFromNow(-(org.admittedDaysAgo + 4));
    const activated = daysFromNow(-org.admittedDaysAgo);
    const source = org.memberOf ? COMMUNITY_SOURCE : ({ kind: "portal" } as const);
    const participant: StoredParticipant = {
      id: org.id,
      did: org.did,
      entityType: org.applicant.entityType,
      legalName: org.applicant.legalName,
      legalIdentifier: org.applicant.legalIdentifier,
      country: org.applicant.country,
      contact: org.applicant.contact,
      assuranceLevel: org.assurance,
      publicAdministration: org.applicant.publicAdministration,
      status: "active",
      memberOf: org.memberOf ? { participantId: agrilink.id, name: agrilink.applicant.legalName, did: agrilink.did } : undefined,
      connector: org.connector,
      hosting: org.hosted ? HOSTING : undefined,
      applicationId: org.appId,
      admittedAt: decided,
      listedSince: activated,
      lastConformance: passedConformance(activated),
    };
    participants.push(participant);

    const credentialId = `c-${org.id.slice(2)}-membership`;
    applications.push({
      id: org.appId,
      reference: `CEADS-APP-${String(applications.length + 1).padStart(4, "0")}`,
      stage: "active",
      source,
      applicant: org.applicant,
      requiredAssurance: org.assurance,
      submittedAt: submitted,
      emailConfirmedAt: source.kind === "portal" ? submitted : undefined,
      agreement: { version: AGREEMENT, acceptedAt: submitted, signedBy: org.applicant.contact.name, qualifiedSignatureFile: org.assurance === "substantial" ? "accession-agreement-signed.pdf" : undefined },
      checks: checksFor({ applicant: org.applicant, did: org.did }, decided, source.kind, org.assurance),
      decisionDueAt: addWorkingDays(submitted, 10),
      decision: { outcome: "approved", decidedAt: decided, decidedBy: "Admission function" },
      setup: org.hosted
        ? { mode: "hosted", hostingProviderId: "p-pcss", hostingProviderName: HOSTING.providerName, hostingAgreementAcceptedAt: decided, provisioning: "ready", did: org.did }
        : { mode: "own", did: org.did, ...org.connector! },
      didVerifiedAt: decided,
      credentialId,
      conformance: passedConformance(activated),
      participantId: org.id,
      activatedAt: activated,
    });

    // An issuer cannot issue its own MembershipCredential (1.2): PCSS holds one from the governing authority.
    const issuer = org.id === "p-pcss" ? GOVERNANCE : PCSS_ISSUER;
    credentials.push(
      credential(credentialId, "MembershipCredential", { id: org.id, did: org.did, name: org.applicant.legalName }, issuer, daysFromNow(-org.admittedDaysAgo), membershipClaims(participant)),
    );
  }

  const byId = (id: string) => credentials.find((c) => c.id === id)!;
  const participant = (id: string) => participants.find((p) => p.id === id)!;

  // Expiring soon: renewal is due.
  byId("c-ebro-membership").validUntil = daysFromNow(18);
  byId("c-noordveld-membership").validUntil = daysFromNow(25);

  // Terra Machina changed its legal form: the old credential was revoked on reissue (10.4).
  const terraOld = credential(
    "c-terra-membership-old",
    "MembershipCredential",
    { id: "p-terra", did: participant("p-terra").did, name: "Terra Machina S.r.l." },
    PCSS_ISSUER,
    daysFromNow(-200),
    { ...membershipClaims(participant("p-terra")), legalName: "Terra Machina S.r.l." },
    { status: "revoked", statusReason: "Replaced after a change of registered data (10.4).", statusChangedAt: daysFromNow(-60), replacedBy: "c-terra-membership" },
  );
  const terraNew = byId("c-terra-membership");
  terraNew.issuedAt = terraNew.validFrom = daysFromNow(-60);
  terraNew.validUntil = addMonths(terraNew.issuedAt, 12);
  terraNew.replaces = terraOld.id;
  credentials.push(terraOld);

  const agrosure = byId("c-agrosure-membership");
  agrosure.status = "suspended";
  agrosure.statusReason = "Suspension of the participant (3.7): unremedied breach.";
  agrosure.statusChangedAt = daysFromNow(-6);
  participant("p-agrosure").status = "suspended";

  credentials.push(
    credential(
      "c-pcss-catalogue",
      "FederatedCatalogCredential",
      { id: "p-pcss", did: "did:web:catalogue.ceads.pcss.example", name: "CEADS catalogue service (PCSS)" },
      GOVERNANCE,
      daysFromNow(-300),
      { ...membershipClaims(participant("p-pcss")), id: "did:web:catalogue.ceads.pcss.example" },
    ),
    credential(
      "c-agrilink-dsi",
      "DataSharingInitiativeCredential",
      { id: "p-agrilink", did: agrilink.did, name: agrilink.applicant.legalName },
      PCSS_ISSUER,
      daysFromNow(-245),
      { id: agrilink.did, initiativeName: "AgriLink", scope: "international", countries: ["BE", "NL"], mayIssueMembership: false },
    ),
  );

  // ── Pending applications ─────────────────────────────────────────
  const danube = legal(
    "Danube Agro Analytics SRL",
    "RO",
    { type: "vat", value: "RO31234567" },
    { name: "Andrei Popescu", email: "andrei.popescu@danube-agro.example", position: "Managing director" },
    { website: "https://danube-agro.example" },
  );
  const danubeComplete = daysFromNow(-8);
  const danubeChecks = pendingChecks();
  danubeChecks[0] = {
    id: "existence",
    status: "passed",
    confirmedBy: "issuer",
    checkedAt: daysFromNow(-5),
    checkedBy: "PCSS issuer service",
    evidence: [{ kind: "registerEntry", summary: 'Found in the Romanian trade register as "Danube Agro Analytics SRL", status active.', recordedAt: daysFromNow(-5) }],
  };
  danubeChecks[2] = {
    id: "agreement",
    status: "passed",
    confirmedBy: "issuer",
    checkedAt: daysFromNow(-5),
    checkedBy: "PCSS issuer service",
    evidence: [{ kind: "signedAgreement", summary: `Accession agreement ${AGREEMENT} accepted by Andrei Popescu.`, recordedAt: danubeComplete }],
  };
  applications.push({
    id: "a-danube",
    reference: "CEADS-APP-0012",
    stage: "verification",
    source: { kind: "portal" },
    applicant: danube,
    requiredAssurance: "basic",
    submittedAt: daysFromNow(-9),
    emailConfirmedAt: daysFromNow(-9),
    agreement: { version: AGREEMENT, acceptedAt: danubeComplete, signedBy: "Andrei Popescu" },
    checks: danubeChecks,
    decisionDueAt: addWorkingDays(danubeComplete, 10),
  });

  const nordic = legal(
    "Nordic Grain Data AB",
    "SE",
    { type: "vat", value: "SE556123456701" },
    { name: "Karin Lindqvist", email: "karin.lindqvist@nordicgrain.example", position: "CEO" },
    { requestedRoles: ["participant", "hostingProvider"], website: "https://nordicgrain.example" },
  );
  const nordicComplete = daysFromNow(-4);
  const nordicChecks = checksFor({ applicant: nordic }, daysFromNow(-2), "portal", "substantial");
  nordicChecks[3] = { id: "didControl", status: "pending", confirmedBy: null, evidence: [] };
  applications.push({
    id: "a-nordic",
    reference: "CEADS-APP-0013",
    stage: "decision",
    source: { kind: "portal" },
    applicant: nordic,
    requiredAssurance: "substantial",
    submittedAt: daysFromNow(-5),
    emailConfirmedAt: daysFromNow(-5),
    agreement: { version: AGREEMENT, acceptedAt: nordicComplete, signedBy: "Karin Lindqvist", qualifiedSignatureFile: "accession-agreement-nordic-grain.pdf" },
    checks: nordicChecks,
    decisionDueAt: addWorkingDays(nordicComplete, 10),
  });

  const ferme = legal(
    "Ferme Numérique SAS",
    "FR",
    { type: "vat", value: "FR40123456789" },
    { name: "Camille Durand", email: "camille.durand@ferme-numerique.example", position: "Co-founder" },
    { website: "https://ferme-numerique.example" },
  );
  const fermeChecks = checksFor({ applicant: ferme }, daysFromNow(-4), "portal", "basic");
  fermeChecks[3] = { id: "didControl", status: "pending", confirmedBy: null, evidence: [] };
  applications.push({
    id: "a-ferme",
    reference: "CEADS-APP-0011",
    stage: "setup",
    source: { kind: "portal" },
    applicant: ferme,
    requiredAssurance: "basic",
    submittedAt: daysFromNow(-12),
    emailConfirmedAt: daysFromNow(-12),
    agreement: { version: AGREEMENT, acceptedAt: daysFromNow(-11), signedBy: "Camille Durand" },
    checks: fermeChecks,
    decisionDueAt: addWorkingDays(daysFromNow(-11), 10),
    decision: { outcome: "approved", decidedAt: daysFromNow(-3), decidedBy: "Admission function" },
    participantId: "p-ferme",
  });
  participants.push({
    id: "p-ferme",
    did: "",
    entityType: "legalEntity",
    legalName: ferme.legalName,
    legalIdentifier: ferme.legalIdentifier,
    country: ferme.country,
    contact: ferme.contact,
    assuranceLevel: "basic",
    publicAdministration: false,
    status: "onboarding",
    connector: null,
    applicationId: "a-ferme",
    admittedAt: daysFromNow(-3),
  });

  const quick = legal(
    "QuickHarvest Ltd",
    "IE",
    { type: "vat", value: "IE0000000W" },
    { name: "Sean Murphy", email: "sean@quickharvest-mail.example" },
  );
  const quickChecks = pendingChecks();
  quickChecks[0] = {
    id: "existence",
    status: "failed",
    confirmedBy: "issuer",
    checkedAt: daysFromNow(-20),
    checkedBy: "PCSS issuer service",
    note: "No entry for IE0000000W in the Companies Registration Office register.",
    evidence: [{ kind: "registerEntry", summary: "Register lookup returned no entry.", recordedAt: daysFromNow(-20) }],
  };
  quickChecks[1] = {
    id: "authorisation",
    status: "failed",
    confirmedBy: "issuer",
    checkedAt: daysFromNow(-20),
    checkedBy: "PCSS issuer service",
    note: "The contact email uses a free mail domain that is not the applicant's.",
    evidence: [],
  };
  applications.push({
    id: "a-quick",
    reference: "CEADS-APP-0009",
    stage: "rejected",
    source: { kind: "portal" },
    applicant: quick,
    requiredAssurance: "basic",
    submittedAt: daysFromNow(-26),
    emailConfirmedAt: daysFromNow(-26),
    agreement: { version: AGREEMENT, acceptedAt: daysFromNow(-25), signedBy: "Sean Murphy" },
    checks: quickChecks,
    decisionDueAt: addWorkingDays(daysFromNow(-25), 10),
    decision: {
      outcome: "rejected",
      reason: "The legal identifier could not be found in the official register, and the contact email is not in the applicant's domain (3.2).",
      decidedAt: daysFromNow(-19),
      decidedBy: "Admission function",
    },
  });

  applications.push({
    id: "a-baltic",
    reference: "CEADS-APP-0014",
    stage: "application",
    source: { kind: "portal" },
    applicant: legal(
      "Baltic Fields OÜ",
      "EE",
      { type: "nationalRegister", value: "14123456", register: "National business register" },
      { name: "Mart Tamm", email: "mart.tamm@balticfields.example" },
    ),
    requiredAssurance: "basic",
    submittedAt: daysFromNow(-1),
    checks: pendingChecks(),
  });

  const peeters = farmer("Fruitbedrijf Peeters (fruit holding)", "BE", "Sanitel (Belgian register of agricultural holdings)", "BE-30034567", "Fruitbedrijf Peeters", "fruit@peeters-fruit.example");
  const peetersAt = daysFromNow(-2);
  const peetersChecks = checksFor({ applicant: peeters }, peetersAt, "community", "basic");
  peetersChecks[0] = {
    id: "existence",
    status: "pending",
    confirmedBy: "community",
    repeatedByIssuer: true,
    evidence: [{ kind: "communityConfirmation", summary: "Confirmed by AgriLink Cooperative Network CV.", recordedAt: peetersAt }],
  };
  peetersChecks[3] = { id: "didControl", status: "pending", confirmedBy: null, evidence: [] };
  applications.push({
    id: "a-peeters",
    reference: "CEADS-APP-0015",
    stage: "verification",
    source: COMMUNITY_SOURCE,
    applicant: peeters,
    requiredAssurance: "basic",
    submittedAt: peetersAt,
    agreement: { version: AGREEMENT, acceptedAt: peetersAt, signedBy: "Fruitbedrijf Peeters" },
    checks: peetersChecks,
    decisionDueAt: addWorkingDays(peetersAt, 10),
    setup: { mode: "hosted", hostingProviderId: "p-pcss", hostingProviderName: HOSTING.providerName, hostingAgreementAcceptedAt: peetersAt, provisioning: "requested" },
  });

  // ── Appointments ─────────────────────────────────────────────────
  const pcss = { id: "p-pcss", name: PCSS_ISSUER.name, did: PCSS_ISSUER.did };
  const appointments: Appointment[] = [
    appointment(
      "ap-pcss-issuer",
      "issuer",
      {
        credentialTypes: ["MembershipCredential", "FederatedCatalogCredential", "DataSharingInitiativeCredential", "DelegationCredential", "AccessAuthorizationCredential"],
        population: "Participants of CEADS",
      },
      330,
      pcss,
    ),
    appointment("ap-pcss-portal", "sharedServiceOperator", { service: "Onboarding portal, participant directory and trusted issuer list" }, 330, pcss),
    appointment("ap-pcss-catalogue", "sharedServiceOperator", { service: "Catalogue" }, 300, pcss),
    appointment("ap-pcss-access", "sharedServiceOperator", { service: ACCESS_REQUEST_SERVICE }, 40, pcss),
    appointment("ap-pcss-hosting", "hostingProvider", { population: "Participants without their own infrastructure" }, 330, pcss),
    appointment(
      "ap-agrilink-registration",
      "communityRegistration",
      { population: "Members of AgriLink Cooperative Network CV", repeatedChecks: ["existence"] },
      245,
      { id: "p-agrilink", name: agrilink.applicant.legalName, did: agrilink.did },
    ),
  ];

  // ── Measures (3.7) ───────────────────────────────────────────────
  const measures: Measure[] = [
    {
      id: "m-terra-warning",
      participantId: "p-terra",
      participantName: "Terra Machina S.p.A.",
      type: "warning",
      state: "open",
      breach: "The connector did not answer authenticated catalogue requests in the periodic conformance test (4.2) on three consecutive days.",
      createdAt: daysFromNow(-4),
      createdBy: "Admission function",
      decidedBy: "admission",
      remedyUntil: daysFromNow(10),
      statements: [],
    },
    {
      id: "m-agrosure-warning",
      participantId: "p-agrosure",
      participantName: "AgroSure Versicherung AG",
      type: "warning",
      state: "escalated",
      breach: "A compromised signing key was reported after the incident reporting time (5.1) and is still listed in the DID document (9.4).",
      createdAt: daysFromNow(-25),
      createdBy: "Admission function",
      decidedBy: "admission",
      remedyUntil: daysFromNow(-11),
      statements: [{ by: "participant", author: "Jonas Weber", text: "Key rotation is planned for the next maintenance window.", at: daysFromNow(-20) }],
      closedAt: daysFromNow(-7),
      outcome: "Not remedied within the remedy period; escalated to a suspension.",
    },
    {
      id: "m-agrosure-suspension",
      participantId: "p-agrosure",
      participantName: "AgroSure Versicherung AG",
      type: "suspension",
      state: "open",
      breach: "Unremedied breach: the compromised signing key is still listed in the DID document (9.4).",
      createdAt: daysFromNow(-6),
      createdBy: "Admission function",
      decidedBy: "admission",
      emergency: false,
      appealDueBy: daysFromNow(24),
      statements: [
        { by: "participant", author: "Jonas Weber", text: "The compromised key was removed from the DID document and all connectors use the new key.", at: daysFromNow(-3) },
      ],
      appeal: {
        grounds: "The breach has been remedied: the key was rotated and removed from the DID document. We ask the steering function to lift the suspension.",
        filedAt: daysFromNow(-2),
      },
    },
    {
      id: "m-soilsense-warning",
      participantId: "p-soilsense",
      participantName: "SoilSense B.V.",
      type: "warning",
      state: "remedied",
      breach: "The operational contact was not reachable (5.4).",
      createdAt: daysFromNow(-80),
      createdBy: "Admission function",
      decidedBy: "admission",
      remedyUntil: daysFromNow(-66),
      statements: [{ by: "participant", author: "Eva de Vries", text: "A shared operations mailbox now serves as the operational contact.", at: daysFromNow(-75) }],
      closedAt: daysFromNow(-72),
      outcome: "Remedied.",
    },
  ];

  // ── Delegations (shown only while P23 is enabled) ────────────────
  const delegations: Delegation[] = [
    {
      id: "dg-1",
      delegatorId: "p-agrilink",
      delegatorName: agrilink.applicant.legalName,
      delegatorDid: agrilink.did,
      delegateId: "p-ebro",
      delegateName: "Instituto Agroalimentario del Ebro",
      delegateDid: "did:web:connector.iae-ebro.example",
      onBehalfOf: "member-7f3a91",
      scope: { providers: ["did:web:dataspace.terramachina.example"], data: { offerings: ["fleet-telemetry"] }, actions: ["read", "transfer"] },
      validUntil: daysFromNow(120),
      requestedAt: daysFromNow(-30),
      status: "active",
      credentialId: "c-ebro-delegation",
    },
    {
      id: "dg-2",
      delegatorId: "p-noordveld",
      delegatorName: "Coöperatie Noordveld U.A.",
      delegatorDid: `${HOSTING_DID_PREFIX}:noordveld`,
      delegateId: "p-soilsense",
      delegateName: "SoilSense B.V.",
      delegateDid: "did:web:soilsense.example",
      scope: { providers: "any", data: { allOfferings: true }, actions: ["read"] },
      validUntil: daysFromNow(90),
      requestedAt: daysFromNow(-1),
      status: "requested",
    },
  ];
  credentials.push(
    credential(
      "c-ebro-delegation",
      "DelegationCredential",
      { id: "p-ebro", did: "did:web:connector.iae-ebro.example", name: "Instituto Agroalimentario del Ebro" },
      PCSS_ISSUER,
      daysFromNow(-30),
      {
        id: "did:web:connector.iae-ebro.example",
        delegator: agrilink.did,
        onBehalfOf: "member-7f3a91",
        providers: ["did:web:dataspace.terramachina.example"],
        data: { offerings: ["fleet-telemetry"] },
        actions: ["read", "transfer"],
      },
      { validUntil: daysFromNow(120) },
    ),
  );

  // ── Access requests (shown only while P28 is enabled) ────────────
  const party = (id: string) => {
    const p = participant(id);
    return { id: p.id, name: p.legalName, did: p.did };
  };
  const parties = (consumerId: string, providerId: string) => {
    const consumer = party(consumerId);
    const provider = party(providerId);
    return {
      consumerId: consumer.id,
      consumerName: consumer.name,
      consumerDid: consumer.did,
      providerId: provider.id,
      providerName: provider.name,
      providerDid: provider.did,
    };
  };
  participant("p-soilsense").accessMechanism = "credential";
  participant("p-terra").accessMechanism = "policy";
  participant("p-hofstede").accessMechanism = "registry";
  const accessRequests: AccessRequest[] = [
    {
      id: "ar-1",
      ...parties("p-pcss", "p-soilsense"),
      data: { offerings: ["soil-nutrient-maps"] },
      purpose: "Validation of the soil layer of the CEADS demonstrator",
      validUntil: daysFromNow(180),
      requestedAt: daysFromNow(-2),
      decidedIn: "portal",
      status: "pending",
    },
    {
      id: "ar-2",
      ...parties("p-ebro", "p-soilsense"),
      data: { allOfferings: true },
      purpose: "Irrigation scheduling research in the Ebro basin",
      validUntil: daysFromNow(200),
      requestedAt: daysFromNow(-45),
      decidedIn: "portal",
      status: "approved",
      decidedAt: daysFromNow(-43),
      authorizationId: "c-ebro-authorization",
    },
    {
      id: "ar-3",
      ...parties("p-terra", "p-soilsense"),
      data: { offerings: ["soil-nutrient-maps"] },
      purpose: "Variable-rate fertiliser application by Terra Machina tractors",
      validUntil: daysFromNow(330),
      requestedAt: daysFromNow(-25),
      decidedIn: "portal",
      status: "rejected",
      decidedAt: daysFromNow(-21),
      reason: "The maps are not licensed for use in commercial machinery products.",
    },
    {
      id: "ar-4",
      ...parties("p-soilsense", "p-hofstede"),
      data: { offerings: ["farm-records-hofstede"] },
      purpose: "Soil sampling plan for the parcels of the holding",
      validUntil: daysFromNow(90),
      requestedAt: daysFromNow(-1),
      decidedIn: "communityPlatform",
      status: "pending",
    },
    {
      id: "ar-5",
      ...parties("p-pcss", "p-hofstede"),
      data: { allOfferings: true },
      purpose: "Test of the CEADS demonstrator with the data of a dairy holding",
      validUntil: daysFromNow(100),
      requestedAt: daysFromNow(-70),
      decidedIn: "communityPlatform",
      status: "approved",
      decidedAt: daysFromNow(-68),
      authorizationId: "aa-2",
    },
    {
      id: "ar-6",
      ...parties("p-ebro", "p-terra"),
      data: { offerings: ["fleet-telemetry"] },
      purpose: "Comparison of tractor telemetry with field trial records",
      validUntil: daysFromNow(120),
      requestedAt: daysFromNow(-3),
      decidedIn: "portal",
      status: "pending",
    },
    {
      id: "ar-7",
      ...parties("p-soilsense", "p-terra"),
      data: { offerings: ["fleet-telemetry"] },
      purpose: "Calibration of soil compaction models",
      validUntil: daysFromNow(150),
      requestedAt: daysFromNow(-6),
      decidedIn: "portal",
      status: "approved",
      decidedAt: daysFromNow(-1),
      authorizationId: "aa-3",
    },
  ];
  const authorizations: AccessAuthorization[] = [
    {
      id: "c-ebro-authorization",
      mechanism: "credential",
      requestId: "ar-2",
      ...parties("p-ebro", "p-soilsense"),
      data: { offerings: ["soil-nutrient-maps"] },
      purpose: "Irrigation scheduling research in the Ebro basin",
      mayPassOn: true,
      grantedAt: daysFromNow(-43),
      validFrom: daysFromNow(-43),
      validUntil: daysFromNow(150),
      status: "active",
    },
    {
      id: "c-kadr-authorization",
      mechanism: "credential",
      ...parties("p-kadr", "p-soilsense"),
      data: { offerings: ["soil-nutrient-maps"] },
      purpose: "Irrigation scheduling research in the Ebro basin",
      mayPassOn: false,
      passedOnBy: { participantId: "p-ebro", name: participant("p-ebro").legalName, did: participant("p-ebro").did },
      passedOnFrom: "c-ebro-authorization",
      grantedAt: daysFromNow(-20),
      validFrom: daysFromNow(-20),
      validUntil: daysFromNow(60),
      status: "active",
    },
    {
      id: "aa-2",
      mechanism: "registry",
      requestId: "ar-5",
      ...parties("p-pcss", "p-hofstede"),
      data: { allOfferings: true },
      mayPassOn: false,
      grantedAt: daysFromNow(-68),
      validFrom: daysFromNow(-68),
      validUntil: daysFromNow(100),
      status: "withdrawn",
      endedAt: daysFromNow(-10),
      reason: "Withdrawn by the member: the test has ended.",
    },
    {
      id: "aa-3",
      mechanism: "policy",
      requestId: "ar-7",
      ...parties("p-soilsense", "p-terra"),
      data: { offerings: ["fleet-telemetry"] },
      mayPassOn: false,
      grantedAt: daysFromNow(-1),
      validUntil: daysFromNow(150),
      status: "pendingEffect",
    },
  ];
  for (const a of authorizations.filter((x) => x.mechanism === "credential")) {
    credentials.push(
      credential(a.id, "AccessAuthorizationCredential", { id: a.consumerId, did: a.consumerDid, name: a.consumerName }, PCSS_ISSUER, a.validFrom!, authorizationClaims(a), {
        validUntil: a.validUntil,
      }),
    );
  }

  const recognitions: RecognisedDataSpace[] = [
    {
      id: "rds-iberagri",
      name: "Iberian Agri-food Data Space",
      dataSpaceId: "iberagri",
      governingAuthority: "IberAgri Association",
      issuers: [{ did: "did:web:issuer.iberagri.example", name: "IberAgri issuer", population: "Participants of IberAgri" }],
      mutual: true,
      noticeHours: 24,
      prerequisites: { checksEquivalent: true, standardVersions: true, didMethods: true },
      validUntil: daysFromNow(730),
      status: "inPreparation",
    },
  ];

  const incidents: Incident[] = [
    {
      id: "inc-1",
      participantId: "p-agrosure",
      participantName: "AgroSure Versicherung AG",
      category: "keyCompromise",
      description: "A signing key of the connector was published in a public source code repository.",
      awareSince: daysFromNow(-31),
      reportedAt: daysFromNow(-26),
      affectsOthers: true,
      status: "reported",
    },
  ];

  const publishedAt = daysFromNow(-40);
  return {
    seq: 100,
    applications,
    participants,
    appointments,
    credentials,
    changes: [
      {
        id: "ch-soilsense",
        participantId: "p-soilsense",
        participantName: "SoilSense B.V.",
        changes: { legalName: "SoilSense Europe B.V." },
        previous: { legalName: "SoilSense B.V." },
        requestedAt: daysFromNow(-3),
        status: "pending",
      },
      {
        id: "ch-terra",
        participantId: "p-terra",
        participantName: "Terra Machina S.p.A.",
        changes: { legalName: "Terra Machina S.p.A." },
        previous: { legalName: "Terra Machina S.r.l." },
        requestedAt: daysFromNow(-64),
        status: "approved",
        decidedAt: daysFromNow(-60),
        newCredentialId: "c-terra-membership",
      },
    ],
    measures,
    externalIssuers: [],
    blockList: [],
    published: {
      version: 3,
      publishedAt,
      signedBy: GOVERNANCE.did,
      issuers: [],
      blockList: [],
    },
    recognitions,
    delegations,
    accessRequests,
    authorizations,
    incidents,
    statusLists: [
      { id: "sl-revocation-1", url: "https://ceads.pcss.example/status/1", purpose: "revocation", size: 131072, updatedAt: daysFromNow(-6) },
      { id: "sl-suspension-1", url: "https://ceads.pcss.example/status/2", purpose: "suspension", size: 131072, updatedAt: daysFromNow(-6) },
    ],
    emailTokens: { "demo-baltic": "a-baltic" },
    didChallenges: {},
  };
}
