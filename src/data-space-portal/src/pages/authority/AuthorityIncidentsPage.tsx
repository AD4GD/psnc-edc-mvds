import { useState } from "react";
import { Link } from "react-router-dom";
import { useAction, useHub, useQuery } from "../../api/apiContext";
import type { Incident } from "../../api/types";
import { INCIDENT_LABELS, formatDateTime } from "../../components/format";
import { Table } from "../../components/Table";
import { Badge, Card, PageHeader, QueryView, ReasonDialog, Timing } from "../../components/ui";
import { useProfile } from "../../profile/profileContext";

function late(i: Incident, hours: number): boolean {
  return new Date(i.reportedAt).getTime() - new Date(i.awareSince).getTime() > hours * 60 * 60 * 1000;
}

export function AuthorityIncidentsPage() {
  const profile = useProfile();
  const hub = useHub();
  const action = useAction();
  const incidents = useQuery((h) => h.listIncidents(), []);
  const [closing, setClosing] = useState<Incident | null>(null);

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Security incidents"
        subtitle={
          <>
            Participants report an incident within <Timing value={profile.timing.incidentReporting} /> of becoming aware of it. The governing authority informs
            the affected participants, decides on any suspension and closes each incident with a brief written report.
          </>
        }
      />
      <Card>
        <QueryView query={incidents}>
          {(list) => (
            <Table<Incident>
              rows={list}
              rowKey={(i) => i.id}
              empty="No incident has been reported."
              columns={[
                { header: "Participant", cell: (i) => <Link to={`/authority/participants/${i.participantId}`}>{i.participantName}</Link> },
                { header: "Category", cell: (i) => INCIDENT_LABELS[i.category] },
                { header: "Description", cell: (i) => i.description },
                { header: "Affects others", cell: (i) => (i.affectsOthers ? "Yes" : "No") },
                { header: "Reported", cell: (i) => formatDateTime(i.reportedAt) },
                {
                  header: "Reported in time",
                  cell: (i) => (late(i, profile.timing.incidentReporting.value) ? <Badge tone="danger">No</Badge> : "Yes"),
                },
                { header: "Status", cell: (i) => (i.status === "closed" ? <Badge>Closed</Badge> : <Badge tone="warning">Reported</Badge>) },
                { header: "Report", cell: (i) => i.report ?? "—" },
                {
                  header: "Actions",
                  cell: (i) =>
                    i.status !== "closed" && (
                      <button className="btn btn-secondary btn-sm" onClick={() => setClosing(i)}>
                        Close with a report
                      </button>
                    ),
                },
              ]}
            />
          )}
        </QueryView>
      </Card>
      {closing && (
        <ReasonDialog
          title={`Close the incident of ${closing.participantName}`}
          label="Report"
          confirmLabel="Close the incident"
          busy={action.busy}
          error={action.error}
          onClose={() => {
            action.clearError();
            setClosing(null);
          }}
          onConfirm={async (report) => {
            if (await action.run(() => hub.closeIncident(closing.id, { report }))) setClosing(null);
          }}
        />
      )}
    </div>
  );
}
