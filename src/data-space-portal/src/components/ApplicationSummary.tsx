import type { Application } from "../api/types";
import { DeadlineBadge, StageBadge } from "./badges";
import { CONFORMANCE_LABELS, ENTITY_LABELS, countryName, formatDate, formatDateTime, identifierText, roleLabel } from "./format";
import { Badge, Card, KeyValues, Mono } from "./ui";

export function ApplicantCard({ app }: { app: Application }) {
  const a = app.applicant;
  return (
    <Card title="Applicant" actions={<StageBadge stage={app.stage} />}>
      <KeyValues
        rows={[
          ["Reference", <Mono key="r">{app.reference}</Mono>],
          ["Name", a.legalName],
          ["Type", ENTITY_LABELS[a.entityType] + (a.publicAdministration ? ", public administration" : "")],
          ["Legal identifier", identifierText(a.legalIdentifier) + (a.legalIdentifier.register ? ` (${a.legalIdentifier.register})` : "")],
          ["Country", countryName(a.country)],
          ["Contact person", `${a.contact.name}${a.contact.position ? `, ${a.contact.position}` : ""} · ${a.contact.email}`],
          ["Requested roles", <span key="roles" className="ptf-badges">{a.requestedRoles.map((r) => <Badge key={r}>{roleLabel(r)}</Badge>)}</span>],
          ["Required assurance", app.requiredAssurance],
          [
            "Source",
            app.source.kind === "community" ? `Registered through ${app.source.communityName}` : "Onboarding portal",
          ],
          ["Submitted", formatDateTime(app.submittedAt)],
          ["Email confirmed", app.source.kind === "community" ? "Not applicable" : formatDateTime(app.emailConfirmedAt)],
          [
            "Accession agreement",
            app.agreement
              ? `Version ${app.agreement.version}, accepted by ${app.agreement.signedBy} on ${formatDate(app.agreement.acceptedAt)}${app.agreement.qualifiedSignatureFile ? `, signed copy ${app.agreement.qualifiedSignatureFile}` : ""}`
              : "Not accepted yet",
          ],
        ]}
      />
    </Card>
  );
}

export function DecisionCard({ app }: { app: Application }) {
  return (
    <Card title="Decision" tone={app.decision?.outcome === "rejected" ? "danger" : app.decision ? "success" : undefined}>
      {app.decision ? (
        <KeyValues
          rows={[
            ["Outcome", app.decision.outcome === "approved" ? "Approved" : "Rejected"],
            ["Reason", app.decision.reason ?? "—"],
            ["Decided by", `${app.decision.decidedBy}, ${formatDateTime(app.decision.decidedAt)}`],
          ]}
        />
      ) : (
        <KeyValues
          rows={[
            ["Outcome", "Pending"],
            ["Decision due", app.decisionDueAt ? <span key="d">{formatDate(app.decisionDueAt)} <DeadlineBadge due={app.decisionDueAt} /></span> : "When the application is complete"],
          ]}
        />
      )}
    </Card>
  );
}

export function SetupCard({ app }: { app: Application }) {
  if (!app.setup && !app.conformance) return null;
  const s = app.setup;
  return (
    <Card title="Set-up and testing">
      <KeyValues
        rows={[
          ["Infrastructure", s ? (s.mode === "own" ? "Own connector and wallet" : `Hosted by ${s.hostingProviderName}`) : "Not chosen"],
          ["DID", s?.mode === "own" ? <Mono key="did">{s.did}</Mono> : s?.did ? <Mono key="did">{s.did}</Mono> : "—"],
          ["DSP endpoint", s?.mode === "own" ? <Mono key="dsp">{s.dspEndpoint}</Mono> : "—"],
          ["DID control proven", formatDateTime(app.didVerifiedAt)],
          [
            "Conformance test",
            app.conformance ? (
              <span key="c">
                {app.conformance.passed ? "Passed" : "Failed"} on {formatDateTime(app.conformance.ranAt)}
                <br />
                {app.conformance.checks.map((c) => (
                  <span key={c.id} className="ptf-cell-sub">
                    {c.passed ? "✓" : "✕"} {CONFORMANCE_LABELS[c.id]}: {c.detail}
                  </span>
                ))}
              </span>
            ) : (
              "Not run"
            ),
          ],
        ]}
      />
    </Card>
  );
}
