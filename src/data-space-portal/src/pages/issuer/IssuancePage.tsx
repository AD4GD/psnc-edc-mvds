import { Link } from "react-router-dom";
import { useAction, useHub, useQuery } from "../../api/apiContext";
import type { Application } from "../../api/types";
import { SourceBadge, StageBadge } from "../../components/badges";
import { countryName, formatDate, formatDateTime } from "../../components/format";
import { Table } from "../../components/Table";
import { Card, Empty, ErrorText, KeyValues, Mono, PageHeader, QueryView } from "../../components/ui";
import { useProfile } from "../../profile/profileContext";

function ClaimsPreview({ app }: { app: Application }) {
  const profile = useProfile();
  const setup = app.setup;
  const did = setup?.mode === "own" ? setup.did : setup?.did;
  const claims = {
    id: did,
    legalName: app.applicant.legalName,
    legalIdentifier: { type: app.applicant.legalIdentifier.type, value: app.applicant.legalIdentifier.value },
    country: app.applicant.country,
    dataSpace: profile.dataSpace.id,
    profileVersion: profile.profileVersion,
    assuranceLevel: app.requiredAssurance,
    ...(app.source.kind === "community" ? { memberOf: `DID of ${app.source.communityName}` } : {}),
  };
  return <pre className="ptf-code">{JSON.stringify(claims, null, 2)}</pre>;
}

function ReadyCard({ app }: { app: Application }) {
  const hub = useHub();
  const action = useAction();
  return (
    <Card title={app.applicant.legalName} actions={<SourceBadge app={app} />}>
      <KeyValues
        rows={[
          ["Application", <Link key="l" to={`/issuer/verification/${app.id}`}>{app.reference}</Link>],
          ["Admission decision", app.decision ? `${app.decision.outcome}, ${app.decision.decidedBy}, ${formatDateTime(app.decision.decidedAt)}` : "None"],
          ["DID control", `Proven ${formatDateTime(app.didVerifiedAt)}`],
          ["Wallet", app.setup?.mode === "hosted" ? `Hosted by ${app.setup.hostingProviderName}` : <Mono key="cs">{app.setup?.mode === "own" ? app.setup.credentialService : ""}</Mono>],
          ["Country", countryName(app.applicant.country)],
        ]}
      />
      <p style={{ marginTop: 12 }}>Claims of the MembershipCredential, all verified in the admission checks:</p>
      <ClaimsPreview app={app} />
      <ErrorText error={action.error} />
      <div style={{ marginTop: 12 }}>
        <button className="btn btn-primary" disabled={action.busy || app.decision?.outcome !== "approved"} onClick={() => action.run(() => hub.issueMembership(app.id))}>
          {action.busy ? "Issuing…" : "Issue the MembershipCredential"}
        </button>
      </div>
    </Card>
  );
}

export function IssuancePage() {
  const ready = useQuery((hub) => hub.listApplications({ stage: ["issuance"] }), []);
  const waiting = useQuery((hub) => hub.listApplications({ stage: ["setup", "testing"] }), []);

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Issuance"
        subtitle="Issue the MembershipCredential into the wallet of each admitted applicant that has proven control of its DID. The issuer service cannot issue without a recorded admission decision."
        section="3.3 step 5, 10.4, 11.2"
      />
      <QueryView query={ready}>
        {(page) => (page.items.length === 0 ? <Card><Empty>No applicant is ready for issuance.</Empty></Card> : page.items.map((a) => <ReadyCard key={a.id} app={a} />))}
      </QueryView>
      <Card title="Before and after issuance">
        <QueryView query={waiting}>
          {(page) => (
            <Table<Application>
              rows={page.items}
              rowKey={(a) => a.id}
              empty="None."
              columns={[
                { header: "Applicant", cell: (a) => a.applicant.legalName },
                { header: "Stage", cell: (a) => <StageBadge stage={a.stage} /> },
                { header: "Waiting for", cell: (a) => (a.stage === "setup" ? "Set-up and proof of DID control by the applicant" : "The conformance test by the applicant") },
                { header: "Approved", cell: (a) => formatDate(a.decision?.decidedAt) },
              ]}
            />
          )}
        </QueryView>
      </Card>
    </div>
  );
}
