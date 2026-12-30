import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "../../api/apiContext";
import type { WorklistKind } from "../../api/types";
import { useSession } from "../../auth/authContext";
import { DeadlineBadge } from "../../components/badges";
import { FUNCTION_LABELS, formatDate, formatDateTime } from "../../components/format";
import { Card, Empty, Figures, PageHeader, QueryView } from "../../components/ui";

interface WorkRow {
  item: string;
  decidedBy: string;
  to: string;
  next?: (date: string) => ReactNode;
}

const WORK: Record<WorklistKind, WorkRow> = {
  applicationsAwaitingDecision: {
    item: "Applications awaiting a decision",
    decidedBy: "Admission",
    to: "/authority/applications",
    next: (d) => <DeadlineBadge due={d} />,
  },
  applicationsInVerification: {
    item: "Applications in verification by the issuer",
    decidedBy: "Admission",
    to: "/authority/applications",
    next: (d) => <DeadlineBadge due={d} />,
  },
  openWarnings: {
    item: "Warnings with an open remedy period",
    decidedBy: "Admission",
    to: "/authority/participants",
    next: (d) => <DeadlineBadge due={d} label="Remedy" />,
  },
  suspensions: { item: "Suspensions in effect", decidedBy: "Admission", to: "/authority/participants" },
  exclusionHearings: { item: "Exclusion hearings", decidedBy: "Steering", to: "/authority/participants" },
  pendingAppeals: { item: "Appeals pending", decidedBy: "Steering", to: "/authority/appeals", next: (d) => `Filed ${formatDate(d)}` },
  openIncidents: { item: "Security incidents not closed", decidedBy: "Governing authority", to: "/authority/incidents" },
  appointmentReviews: { item: "Appointed roles due for review", decidedBy: "Steering", to: "/authority/appointments", next: (d) => formatDate(d) },
};

/** The rows follow this order, not the hub's. */
const KINDS = Object.keys(WORK) as WorklistKind[];

export function AuthorityOverviewPage() {
  const session = useSession();
  const report = useQuery((hub) => hub.getReport(), []);
  const worklist = useQuery((hub) => hub.getWorklist(), []);
  const functions = session?.functions.map((f) => FUNCTION_LABELS[f].toLowerCase()).join(" and ");

  return (
    <div className="page ptf-wide">
      <PageHeader title="Governing authority" subtitle={`You act for the ${functions}.`} />
      <QueryView query={report}>
        {(r) => (
          <Figures
            items={[
              { label: "participants", icon: "domain", value: r.participants, to: "/authority/participants" },
              { label: "applications pending", icon: "pending_actions", value: r.pendingApplications, to: "/authority/applications" },
              { label: "decisions overdue", icon: "event_busy", value: r.overdueApplications, danger: r.overdueApplications > 0, to: "/authority/applications" },
              { label: "suspended credentials", icon: "pause_circle_outline", value: r.credentialsSuspended, danger: r.credentialsSuspended > 0 },
              { label: "incidents reported", icon: "report", value: r.incidents, to: "/authority/incidents" },
            ]}
          />
        )}
      </QueryView>

      <Card title="Requires action">
        <QueryView query={worklist}>
          {(items) => {
            const rows = KINDS.flatMap((kind) => items.filter((i) => i.kind === kind && i.count > 0));
            return rows.length === 0 ? (
              <Empty>Nothing requires action.</Empty>
            ) : (
              <table className="ptf-table">
                <thead>
                  <tr>
                    <th>Item</th>
                    <th>Decided by</th>
                    <th className="num">Count</th>
                    <th>Next date</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r) => {
                    const work = WORK[r.kind];
                    return (
                      <tr key={r.kind}>
                        <td>
                          <Link to={work.to}>{work.item}</Link>
                        </td>
                        <td>{work.decidedBy}</td>
                        <td className="num">{r.count}</td>
                        <td>{r.next && work.next ? work.next(r.next) : <span className="ptf-muted">—</span>}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            );
          }}
        </QueryView>
      </Card>

      <Card title="Report to participants">
      <QueryView query={report}>
        {(r) => (
          <>
            <p style={{ maxWidth: "82ch" }}>
              The governing authority publishes these figures at regular intervals, together with the availability of the shared services, the incidents and the
              changes made to the framework. Figures as of {formatDateTime(r.generatedAt)}.
            </p>
            <table className="ptf-table" style={{ maxWidth: 560 }}>
              <tbody>
                {(
                  [
                    ["Participants", r.participants],
                    ["of which natural persons", r.naturalPersons],
                    ["Admissions", r.admissions],
                    ["Rejections", r.rejections],
                    ["Suspensions", r.suspensions],
                    ["Exclusions", r.exclusions],
                    ["Withdrawals", r.withdrawals],
                    ["Security incidents", r.incidents],
                    ["Valid credentials", r.credentialsValid],
                    ["Suspended credentials", r.credentialsSuspended],
                  ] as [string, number][]
                ).map(([label, value]) => (
                  <tr key={label}>
                    <td>{label}</td>
                    <td className="num">{value}</td>
                  </tr>
                ))}
                <tr>
                  <td>Applications pending</td>
                  <td className="num">{r.pendingApplications}</td>
                </tr>
                <tr>
                  <td>Decisions overdue</td>
                  <td className="num" style={r.overdueApplications ? { color: "var(--color-danger)", fontWeight: 600 } : undefined}>
                    {r.overdueApplications}
                  </td>
                </tr>
              </tbody>
            </table>
          </>
        )}
      </QueryView>
      </Card>
    </div>
  );
}
