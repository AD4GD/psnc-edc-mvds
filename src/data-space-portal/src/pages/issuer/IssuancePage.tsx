import { Link } from "react-router-dom";
import { usePagedQuery } from "../../api/apiContext";
import type { Application } from "../../api/types";
import { SourceBadge, StageBadge } from "../../components/badges";
import { formatDate, formatDateTime } from "../../components/format";
import { PagedTable } from "../../components/Table";
import { Card, Mono, PageHeader } from "../../components/ui";

const WAITING_FOR: Partial<Record<Application["stage"], string>> = {
  setup: "Set-up and proof of DID control by the applicant",
  issuance: "Delivery of the MembershipCredential to the wallet",
  testing: "The conformance test by the applicant",
};

export function IssuancePage() {
  const onboarding = usePagedQuery((hub, range) => hub.listApplications({ stage: ["setup", "issuance", "testing"], ...range }), []);

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Issuance"
        subtitle="The issuer service issues the MembershipCredential into the wallet of an admitted applicant as soon as the applicant has proven control of its DID. It cannot issue without a recorded admission decision, and no manual step is involved."
      />
      <Card title="Admitted applicants being onboarded">
        <PagedTable<Application>
          query={onboarding}
          rowKey={(a) => a.id}
          empty="None."
          columns={[
            { header: "Applicant", cell: (a) => <Link to={`/issuer/verification/${a.id}`}>{a.applicant.legalName}</Link> },
            { header: "Source", cell: (a) => <SourceBadge app={a} /> },
            { header: "Stage", cell: (a) => <StageBadge stage={a.stage} /> },
            { header: "Waiting for", cell: (a) => WAITING_FOR[a.stage] ?? "—" },
            { header: "Approved", cell: (a) => formatDate(a.decision?.decidedAt) },
            { header: "DID control proven", cell: (a) => (a.didVerifiedAt ? formatDateTime(a.didVerifiedAt) : "—") },
            { header: "Credential", cell: (a) => (a.credentialId ? <Mono>{a.credentialId}</Mono> : "—") },
          ]}
        />
      </Card>
    </div>
  );
}
