import type { TimingKey } from "../../api/types";
import { CHECK_LABELS, FUNCTION_LABELS, IDENTIFIER_LABELS, roleLabel } from "../../components/format";
import { Badge, Card, KeyValues, PageHeader, Timing } from "../../components/ui";
import { useProfile } from "../../profile/profileContext";

const SUBJECT_LABELS: Record<string, string> = {
  participant: "Participants",
  naturalPerson: "Natural persons",
  publicAdministration: "Public administrations",
};

const TIMING_LABELS: Record<TimingKey, string> = {
  admissionDecision: "Admission decision (3.3)",
  changeReporting: "Reporting a change of registered data (3.5)",
  withdrawalNotice: "Withdrawal notice (3.6)",
  remedyPeriod: "Remedy period after a warning (3.7)",
  appealPeriod: "Appeal against a suspension or exclusion (3.7)",
  membershipValidity: "Validity of a MembershipCredential (10.4)",
  delegationValidity: "Validity of a delegation (delegation module)",
  statusUpdate: "Status list update after a decision (10.6)",
  emergencySuspension: "Emergency suspension (10.6)",
  appointedRoleReview: "Review of appointed roles (4.2)",
  incidentReporting: "Reporting a security incident (5.1)",
};

export function RulesPage() {
  const p = useProfile();

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Data space rules"
        subtitle={`${p.dataSpace.name} applies the PCSS Trust Framework (PTF) core ${p.coreVersion} through its profile ${p.profileVersion}. The profile sets the parameters of the core; it adds no rules of its own.`}
        section="14.1"
      />

      <div className="ptf-grid-2">
        <Card title="Governance">
          <KeyValues
            rows={[
              ["P1 Data space", `${p.dataSpace.name} (${p.dataSpace.id})`],
              ["P2 Governing authority", p.governingAuthority],
              ...(Object.entries(p.functions).map(([fn, body]) => [`P3 ${FUNCTION_LABELS[fn as keyof typeof FUNCTION_LABELS]}`, body]) as [string, string][]),
              ["P4 Representation", p.representation],
              ["P14 Superior rules", p.superiorRules ?? "None"],
            ]}
          />
        </Card>

        <Card title="Admission">
          <KeyValues
            rows={[
              ["P5 Eligibility", p.eligibility ?? "Legal entities (core 3.1)"],
              [
                "P6 Assurance level",
                <span key="p6" className="ptf-stack" style={{ gap: 4 }}>
                  {p.assuranceLevels.map((r) => (
                    <span key={r.appliesTo}>
                      {SUBJECT_LABELS[r.appliesTo] ?? roleLabel(r.appliesTo as Parameters<typeof roleLabel>[0])}:{" "}
                      <Badge tone={r.level === "substantial" ? "warning" : "neutral"}>{r.level}</Badge>
                    </span>
                  ))}
                </span>,
              ],
              [
                "P7 Legal identifiers",
                <span key="p7">
                  {p.acceptedIdentifiers.legalEntity.map((o) => o.label).join(", ")}
                  {p.acceptedIdentifiers.naturalPerson.length > 0 && (
                    <span className="ptf-cell-sub">Natural persons: {p.acceptedIdentifiers.naturalPerson.map((o) => o.label).join(", ")}</span>
                  )}
                </span>,
              ],
              [
                "P25 Natural persons",
                p.naturalPersons.admitted
                  ? `${p.naturalPersons.description ?? "Admitted"}${p.naturalPersons.onlyThroughCommunity ? " Only through a community (3.4)." : ""}`
                  : "Not admitted",
              ],
              [
                "P26 Community registration",
                p.communityRegistration.enabled
                  ? `Appointed communities register their members. The issuer repeats: ${p.communityRegistration.repeatedChecks.map((c) => CHECK_LABELS[c].title.toLowerCase()).join(", ")}.`
                  : "Not provided for",
              ],
            ]}
          />
        </Card>

        <Card title="Credentials">
          <KeyValues
            rows={[
              ["P8 Issuers", p.issuers],
              ["Core credential", "MembershipCredential (10.1), the only proof of membership"],
              [
                "P9 Accepted credentials",
                p.acceptedCredentials.length ? (
                  <span key="p9" className="ptf-stack" style={{ gap: 4 }}>
                    {p.acceptedCredentials.map((c) => (
                      <span key={c.type}>
                        <Badge>{c.type}</Badge> {c.purpose}
                      </span>
                    ))}
                  </span>
                ) : (
                  "None"
                ),
              ],
              ["P23 Delegation", p.delegation.enabled ? `Enabled. Data categories: ${p.delegation.categories.join(", ")}.` : "Not enabled"],
              ["P24 DID methods", p.didMethods.map((m) => `did:${m}`).join(", ")],
            ]}
          />
        </Card>

        <Card title="Standards (P12)">
          <KeyValues rows={p.standards.map((s) => [s.area, s.standard] as [string, string])} />
        </Card>
      </div>

      <Card title="Deadlines and periods" className="ptf-spaced">
        <p>Values marked provisional are placeholders of the core (Annex B) that the governing authority has not set yet.</p>
        <KeyValues rows={(Object.keys(TIMING_LABELS) as TimingKey[]).map((k) => [TIMING_LABELS[k], <Timing key={k} value={p.timing[k]} />])} />
      </Card>

      <p className="ptf-muted">
        Accepted identifier types: {Object.values(IDENTIFIER_LABELS).join(", ")} (core 9.1); the profile may restrict them.
      </p>
    </div>
  );
}
