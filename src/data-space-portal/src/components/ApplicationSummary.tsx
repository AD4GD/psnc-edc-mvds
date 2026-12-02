import type { ReactNode } from "react";
import type { Application } from "../api/types";
import { DeadlineBadge, StageBadge } from "./badges";
import { ConformanceChecks, ConformanceStatus } from "./Conformance";
import { ENTITY_LABELS, countryName, formatDate, formatDateTime, identifierText, roleLabel } from "./format";
import { Badge, Card, KeyValues, Mono } from "./ui";

export function ApplicantCard({ app }: { app: Application }) {
  const a = app.applicant;
  return (
    <Card title="Applicant" actions={<StageBadge stage={app.stage} />}>
      <KeyValues
        rows={[
          ["Reference", <Mono key="r">{app.reference}</Mono>],
          ["Name", a.legalName],
          ["Type", ENTITY_LABELS[a.entityType]],
          ["Public administration", a.publicAdministration ? "Yes" : "No"],
          ["Legal identifier", identifierText(a.legalIdentifier)],
          ["Register", a.legalIdentifier.register ?? "—"],
          ["Country", countryName(a.country)],
          ["Contact person", a.contact.name],
          ["Position", a.contact.position ?? "—"],
          ["Contact email", a.contact.email],
          ["Requested roles", <span key="roles" className="ptf-badges">{a.requestedRoles.map((r) => <Badge key={r}>{roleLabel(r)}</Badge>)}</span>],
          ["Required assurance", app.requiredAssurance],
          ["Source", app.source.kind === "community" ? app.source.communityName : "Onboarding portal"],
          ["Submitted", formatDateTime(app.submittedAt)],
          ["Email confirmed", app.source.kind === "community" ? "Not applicable" : formatDateTime(app.emailConfirmedAt)],
          ...(app.agreement
            ? ([
                ["Accession agreement", `Version ${app.agreement.version}`],
                ["Agreement accepted by", app.agreement.signedBy],
                ["Agreement accepted on", formatDate(app.agreement.acceptedAt)],
                ["Signed copy", app.agreement.qualifiedSignatureFile ?? "—"],
              ] as [string, string][])
            : [["Accession agreement", "Not accepted yet"] as [string, string]]),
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
            ["Decided by", app.decision.decidedBy],
            ["Decided on", formatDateTime(app.decision.decidedAt)],
          ]}
        />
      ) : (
        <KeyValues
          rows={[
            ["Outcome", "Pending"],
            ["Decision due", app.decisionDueAt ? formatDate(app.decisionDueAt) : "When the application is complete"],
            ...(app.decisionDueAt ? [["Time left", <DeadlineBadge key="d" due={app.decisionDueAt} />] as [string, ReactNode]] : []),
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
          ["Infrastructure", s ? (s.mode === "own" ? "Own connector and wallet" : "Hosting provider") : "Not chosen"],
          ...(s?.mode === "hosted" ? [["Hosting provider", s.hostingProviderName] as [string, string]] : []),
          ["DID", s?.mode === "own" ? <Mono key="did">{s.did}</Mono> : s?.did ? <Mono key="did">{s.did}</Mono> : "—"],
          ["DSP endpoint", s?.mode === "own" ? <Mono key="dsp">{s.dspEndpoint}</Mono> : "—"],
          ["DID control proven", formatDateTime(app.didVerifiedAt)],
          ...(app.conformance ? [] : [["Conformance test", <ConformanceStatus key="c" />] as [string, ReactNode]]),
        ]}
      />
      {app.conformance && (
        <>
          <h3 className="ptf-subhead">Conformance test</h3>
          <ConformanceChecks result={app.conformance} />
        </>
      )}
    </Card>
  );
}
