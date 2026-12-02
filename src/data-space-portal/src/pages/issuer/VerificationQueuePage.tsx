import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "../../api/apiContext";
import type { Application } from "../../api/types";
import { DeadlineBadge, SourceBadge, StageBadge } from "../../components/badges";
import { formatDate } from "../../components/format";
import { Table } from "../../components/Table";
import { Badge, Card, PageHeader, QueryView, Tabs } from "../../components/ui";

function progress(a: Application): string {
  const relevant = a.checks.filter((c) => c.id !== "didControl");
  return `${relevant.filter((c) => c.status === "passed").length} of ${relevant.length} passed`;
}

export function VerificationQueuePage() {
  const navigate = useNavigate();
  const [tab, setTab] = useState<"open" | "incomplete" | "all">("open");
  const stages: Application["stage"][] | undefined = tab === "open" ? ["verification", "decision"] : tab === "incomplete" ? ["application"] : undefined;
  const apps = useQuery((hub) => hub.listApplications({ stage: stages }), [tab]);

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Verification"
        subtitle="Verify that the applicant exists, that the person applying may act for it and that it accepted the rules. The fourth check, control of the DID, follows in the set-up step."
        section="3.2, 3.3 step 2"
      />
      <Tabs
        tabs={[
          { key: "open", label: "To verify" },
          { key: "incomplete", label: "Waiting for the applicant" },
          { key: "all", label: "All applications" },
        ]}
        active={tab}
        onChange={setTab}
      />
      <Card>
        <QueryView query={apps}>
          {(page) => (
            <Table<Application>
              rows={page.items}
              rowKey={(a) => a.id}
              onRowClick={(a) => navigate(`/issuer/verification/${a.id}`)}
              empty="No application is waiting."
              columns={[
                {
                  header: "Applicant",
                  cell: (a) => (
                    <>
                      {a.applicant.legalName}
                      <span className="ptf-cell-sub">{a.reference}</span>
                    </>
                  ),
                },
                { header: "Source", cell: (a) => <SourceBadge app={a} /> },
                { header: "Assurance", cell: (a) => <Badge tone={a.requiredAssurance === "substantial" ? "warning" : "neutral"}>{a.requiredAssurance}</Badge> },
                { header: "Checks", cell: progress },
                { header: "Stage", cell: (a) => <StageBadge stage={a.stage} /> },
                {
                  header: "Decision due",
                  cell: (a) =>
                    a.decisionDueAt && ["verification", "decision"].includes(a.stage) ? (
                      <>
                        {formatDate(a.decisionDueAt)} <DeadlineBadge due={a.decisionDueAt} />
                      </>
                    ) : (
                      "—"
                    ),
                },
              ]}
            />
          )}
        </QueryView>
      </Card>
    </div>
  );
}
