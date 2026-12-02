import type { AccessionAgreement, DataSpaceProfile } from "../api/types";

/** Profile options the mock toolbar can flip to show how the portal adapts. */
export interface ProfileOverrides {
  delegation: boolean;
  naturalPersons: "notAdmitted" | "throughCommunity" | "direct";
  communityRegistration: boolean;
}

export const CEADS_DEFAULTS: ProfileOverrides = {
  delegation: false,
  naturalPersons: "throughCommunity",
  communityRegistration: true,
};

const provisional = true;

// Values follow ptf/spec/profiles/ceads.md; timings are placeholders of core Annex B.
const CEADS_PROFILE: DataSpaceProfile = {
  dataSpace: { id: "ceads", name: "Common European Agricultural Data Space" },
  profileVersion: "0.1",
  coreVersion: "0.1",
  frameworkUrl: "https://trust-framework-dcp-data-space.apps.bst2.paas.psnc.pl",
  governingAuthority: "The CEADS consortium for the duration of the project, acting through its coordinator.",
  functions: {
    steering: "General Assembly of the CEADS consortium",
    admission: "Admission function of the CEADS consortium (to be mapped to the Rulebook)",
    technical: "Technical function of the CEADS consortium (to be mapped to the Rulebook)",
  },
  representation: "The channel defined in the Rulebook. Until it is defined, participants are consulted through their data sharing initiatives.",
  eligibility: "Legal entities active in or serving the agri-food sector, including public administrations.",
  assuranceLevels: [
    { appliesTo: "participant", level: "basic" },
    { appliesTo: "naturalPerson", level: "basic" },
    { appliesTo: "communityRegistration", level: "substantial" },
    { appliesTo: "issuer", level: "substantial" },
    { appliesTo: "hostingProvider", level: "substantial" },
    { appliesTo: "sharedServiceOperator", level: "substantial" },
    { appliesTo: "publicAdministration", level: "substantial" },
  ],
  acceptedIdentifiers: {
    legalEntity: [
      { type: "vat", label: "VAT number" },
      { type: "eori", label: "EORI number" },
      { type: "lei", label: "LEI" },
      { type: "nationalRegister", label: "National business register number", register: "National business register" },
    ],
    naturalPerson: [
      {
        type: "nationalRegister",
        label: "Number in the national register of agricultural holdings",
        register: "National register of agricultural holdings",
      },
    ],
  },
  issuers:
    "PCSS operates the central CEADS issuer under appointment by the consortium and issues all credential types. A data sharing initiative appointed as an issuer may issue MembershipCredentials to its own members only.",
  acceptedCredentials: [
    {
      type: "DataSharingInitiativeCredential",
      kind: "profileDefined",
      schema: "https://w3id.org/psnc/profiles/ceads/v1/DataSharingInitiativeCredential.schema.json",
      issuers: ["Central CEADS issuer (PCSS)"],
      purpose: "Confirms that the holder is a recognised data sharing initiative.",
      maxValidityMonths: null,
    },
  ],
  naturalPersons: {
    admitted: true,
    onlyThroughCommunity: true,
    description: "Farmers and other natural persons with a registered agricultural activity.",
  },
  communityRegistration: { enabled: true, repeatedChecks: ["existence"] },
  delegation: { enabled: false, categories: ["machine-telemetry", "farm-records", "sensor-data", "certification-records"] },
  didMethods: ["web"],
  superiorRules:
    "The CEADS Rulebook and Code of Conduct. PTF forms the technical trust layer beneath them, and in case of conflict the Rulebook prevails.",
  standards: [
    { area: "Catalogue, negotiation, transfer", standard: "Dataspace Protocol 2025-1" },
    { area: "Credential presentation and issuance", standard: "Decentralized Claims Protocol 1.0" },
    { area: "Credentials", standard: "W3C Verifiable Credentials Data Model 2.0, VC-JOSE-COSE" },
    { area: "Credential status", standard: "Bitstring Status List" },
    { area: "Policies", standard: "ODRL 2.2" },
    { area: "Offering metadata", standard: "DCAT-AP" },
  ],
  timing: {
    admissionDecision: { value: 10, unit: "workingDays", provisional },
    changeReporting: { value: 30, unit: "days", provisional },
    withdrawalNotice: { value: 30, unit: "days", provisional },
    remedyPeriod: { value: 14, unit: "days", provisional },
    appealPeriod: { value: 30, unit: "days", provisional },
    membershipValidity: { value: 12, unit: "months", provisional },
    delegationValidity: { value: 6, unit: "months", provisional },
    statusUpdate: { value: 24, unit: "hours", provisional },
    emergencySuspension: { value: 4, unit: "hours", provisional },
    appointedRoleReview: { value: 24, unit: "months", provisional },
    incidentReporting: { value: 72, unit: "hours", provisional },
  },
};

export function buildProfile(overrides: ProfileOverrides): DataSpaceProfile {
  const profile: DataSpaceProfile = structuredClone(CEADS_PROFILE);
  profile.delegation.enabled = overrides.delegation;
  profile.communityRegistration.enabled = overrides.communityRegistration;
  profile.naturalPersons.admitted = overrides.naturalPersons !== "notAdmitted";
  profile.naturalPersons.onlyThroughCommunity = overrides.naturalPersons === "throughCommunity";
  if (!profile.naturalPersons.admitted) {
    profile.naturalPersons.description = null;
    profile.acceptedIdentifiers.naturalPerson = [];
  }
  return profile;
}

export const ACCESSION_AGREEMENT: AccessionAgreement = {
  version: "0.1-draft",
  title: "Accession agreement of the Common European Agricultural Data Space",
  publishedAt: "2026-11-01T00:00:00Z",
  text: [
    "This agreement is concluded between the applicant and the governing authority of the Common European Agricultural Data Space (CEADS). The template of the accession agreement is still being drafted (PTF core, Annex A); this text is a placeholder for review purposes.",
    "By accepting this agreement, the participant accepts the PCSS Trust Framework (PTF) core 0.1 and the CEADS profile 0.1. The CEADS Rulebook and Code of Conduct prevail in case of conflict.",
    "The participant undertakes to keep its registered data up to date, to keep its DID document, connector and wallet reachable and its keys protected, to honour the agreements it concludes, to retain evidence of its transactions, to report security incidents, to remain conformant with the current profile and to renew its credentials before they expire (PTF core 3.5).",
    "The participant accepts that breaches of the rules may lead to a warning, a suspension or an exclusion as set out in PTF core 3.7, and that it may appeal a suspension or an exclusion to the steering function.",
    "Governing law and liability limits are to be taken from the CEADS Rulebook or the consortium agreement.",
  ],
};
