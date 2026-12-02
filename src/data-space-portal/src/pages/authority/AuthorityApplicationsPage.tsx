import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "../../api/apiContext";
import type { Application, OnboardingStage } from "../../api/types";
import { DeadlineBadge, SourceBadge, StageBadge } from "../../components/badges";
import { formatDate } from "../../components/format";
import { Table } from "../../components/Table";
import { Badge, Card, PageHeader, QueryView, Tabs } from "../../components/ui";

type Tab = "decision" | "verification" | "incomplete" | "onboarding" | "decided" | "all";

const TAB_STAGES: Record<Tab, OnboardingStage[] | undefined> = {
  decision: ["decision"],
  verification: ["verification"],
  incomplete: ["application"],
  onboarding: ["setup", "issuance", "testing"],
  decided: ["active", "rejected", "cancelled"],
  all: undefined,
};

export function AuthorityApplicationsPage() {
  const navigate = useNavigate();
  const [tab, setTab] = useState<Tab>("decision");
  const [source, setSource] = useState<"" | "portal" | "community">("");
  const [q, setQ] = useState("");
  const apps = useQuery((hub) => hub.listApplications({ stage: TAB_STAGES[tab], source: source || undefined, q: q || undefined }), [tab, source, q]);

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Applications"
        subtitle="The admission function approves or rejects each application after the issuer's verification, and states the reason for any rejection."
        section="3.2, 3.3"
      />
      <Tabs<Tab>
        tabs={[
          { key: "decision", label: "Awaiting decision" },
          { key: "verification", label: "In verification" },
          { key: "incomplete", label: "Incomplete" },
          { key: "onboarding", label: "Approved, onboarding" },
          { key: "decided", label: "Completed" },
          { key: "all", label: "All" },
        ]}
        active={tab}
        onChange={setTab}
      />
      <div className="ptf-filters">
        <input className="ptf-input" placeholder="Search by name, reference or identifier" value={q} onChange={(e) => setQ(e.target.value)} />
        <select className="ptf-input" value={source} onChange={(e) => setSource(e.target.value as "" | "portal" | "community")}>
          <option value="">All sources</option>
          <option value="portal">Onboarding portal</option>
          <option value="community">Community registration</option>
        </select>
      </div>
      <Card>
        <QueryView query={apps}>
          {(page) => (
            <Table<Application>
              rows={page.items}
              rowKey={(a) => a.id}
              onRowClick={(a) => navigate(`/authority/applications/${a.id}`)}
              empty="No application in this view."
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
                {
                  header: "Checks",
                  cell: (a) => {
                    const relevant = a.checks.filter((c) => c.id !== "didControl");
                    const failed = relevant.filter((c) => c.status === "failed").length;
                    return failed ? <Badge tone="danger">{failed} failed</Badge> : `${relevant.filter((c) => c.status === "passed").length} of 3 passed`;
                  },
                },
                { header: "Stage", cell: (a) => <StageBadge stage={a.stage} /> },
                { header: "Submitted", cell: (a) => formatDate(a.submittedAt) },
                {
                  header: "Decision due",
                  cell: (a) => (a.decisionDueAt && !a.decision ? <DeadlineBadge due={a.decisionDueAt} /> : a.decision ? formatDate(a.decision.decidedAt) : "—"),
                },
              ]}
            />
          )}
        </QueryView>
      </Card>
    </div>
  );
}
