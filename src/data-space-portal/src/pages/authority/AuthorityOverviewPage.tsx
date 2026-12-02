import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "../../api/apiContext";
import { useSession } from "../../auth/authContext";
import { DeadlineBadge } from "../../components/badges";
import { FUNCTION_LABELS, daysUntil, formatDate, formatDateTime } from "../../components/format";
import { Card, Empty, Figures, PageHeader, QueryView } from "../../components/ui";

interface ActionRow {
  item: string;
  decidedBy: string;
  count: number;
  next?: ReactNode;
  to: string;
}

function earliest(dates: (string | undefined)[]): string | undefined {
  return dates.filter((d): d is string => Boolean(d)).sort()[0];
}

export function AuthorityOverviewPage() {
  const session = useSession();
  const report = useQuery((hub) => hub.getReport(), []);
  const applications = useQuery((hub) => hub.listApplications({ stage: ["verification", "decision"] }), []);
  const measures = useQuery((hub) => hub.listMeasures(), []);
  const incidents = useQuery((hub) => hub.listIncidents({ status: "reported" }), []);
  const appointments = useQuery((hub) => hub.listAppointments({ status: "active" }), []);
  const functions = session?.functions.map((f) => FUNCTION_LABELS[f].toLowerCase()).join(" and ");

  const apps = applications.data?.items ?? [];
  const deciding = apps.filter((a) => a.stage === "decision");
  const verifying = apps.filter((a) => a.stage === "verification");
  const list = measures.data ?? [];
  const warnings = list.filter((m) => m.type === "warning" && m.state === "open");
  const suspensions = list.filter((m) => m.type === "suspension" && m.state === "open");
  const hearings = list.filter((m) => m.type === "exclusion" && m.state === "hearing");
  const appeals = list.filter((m) => m.appeal && !m.appeal.outcome);
  const reviews = (appointments.data ?? []).filter((a) => daysUntil(a.nextReviewAt) <= 60);

  const rows: ActionRow[] = [
    { item: "Applications awaiting a decision", decidedBy: "Admission", count: deciding.length, next: <DeadlineBadge due={earliest(deciding.map((a) => a.decisionDueAt))} />, to: "/authority/applications" },
    { item: "Applications in verification by the issuer", decidedBy: "Admission", count: verifying.length, next: <DeadlineBadge due={earliest(verifying.map((a) => a.decisionDueAt))} />, to: "/authority/applications" },
    { item: "Warnings with an open remedy period", decidedBy: "Admission", count: warnings.length, next: <DeadlineBadge due={earliest(warnings.map((m) => m.remedyUntil))} label="Remedy" />, to: "/authority/participants" },
    { item: "Suspensions in effect", decidedBy: "Admission", count: suspensions.length, to: "/authority/participants" },
    { item: "Exclusion hearings", decidedBy: "Steering", count: hearings.length, to: "/authority/participants" },
    { item: "Appeals pending", decidedBy: "Steering", count: appeals.length, next: appeals.length ? `Filed ${formatDate(earliest(appeals.map((m) => m.appeal?.filedAt)))}` : undefined, to: "/authority/appeals" },
    { item: "Security incidents not closed", decidedBy: "Governing authority", count: incidents.data?.length ?? 0, to: "/authority/incidents" },
    { item: "Appointed roles due for review", decidedBy: "Steering", count: reviews.length, next: reviews.length ? formatDate(earliest(reviews.map((a) => a.nextReviewAt))) : undefined, to: "/authority/appointments" },
  ].filter((r) => r.count > 0);

  return (
    <div className="page ptf-wide">
      <PageHeader title="Governing authority" subtitle={`You act for the ${functions}.`} section="2.2, 3.7, 5.3" />
      <QueryView query={report}>
        {(r) => (
          <Figures
            items={[
              { label: "participants", value: r.participants, icon: "groups", to: "/authority/participants" },
              { label: "applications pending", value: r.pendingApplications, icon: "assignment", to: "/authority/applications" },
              { label: "decisions overdue", value: r.overdueApplications, icon: "schedule", danger: r.overdueApplications > 0, to: "/authority/applications" },
              { label: "suspended credentials", value: r.credentialsSuspended, icon: "block", danger: r.credentialsSuspended > 0 },
              { label: "incidents reported", value: r.incidents, icon: "report", to: "/authority/incidents" },
            ]}
          />
        )}
      </QueryView>

      <Card title="Requires action">
      {rows.length === 0 ? (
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
            {rows.map((r) => (
              <tr key={r.item}>
                <td>
                  <Link to={r.to}>{r.item}</Link>
                </td>
                <td>{r.decidedBy}</td>
                <td className="num">{r.count}</td>
                <td>{r.next ?? <span className="ptf-muted">—</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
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
