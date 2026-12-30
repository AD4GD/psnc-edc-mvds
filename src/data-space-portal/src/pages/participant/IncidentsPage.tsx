import { useState } from "react";
import { useAction, useHub, usePagedQuery } from "../../api/apiContext";
import type { IncidentCategory } from "../../api/types";
import { INCIDENT_LABELS, formatDateTime } from "../../components/format";
import { PagedTable } from "../../components/Table";
import { Badge, Card, ErrorText, Field, PageHeader, Timing } from "../../components/ui";
import { useProfile } from "../../profile/profileContext";
import { useOwnParticipant } from "./useOwnParticipant";

function localNow(): string {
  const d = new Date();
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 16);
}

export function IncidentsPage() {
  const { id } = useOwnParticipant();
  const profile = useProfile();
  const hub = useHub();
  const action = useAction();
  const incidents = usePagedQuery((h, range) => h.listIncidents({ participantId: id, ...range }), [id]);
  const [category, setCategory] = useState<IncidentCategory>("keyCompromise");
  const [description, setDescription] = useState("");
  const [awareSince, setAwareSince] = useState(localNow);
  const [affectsOthers, setAffectsOthers] = useState(true);

  const submit = async () => {
    const ok = await action.run(() => hub.reportIncident({ category, description: description.trim(), awareSince: new Date(awareSince).toISOString(), affectsOthers }));
    if (ok) setDescription("");
  };

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Security incidents"
        subtitle="Report any security incident that can affect others, such as a compromised key or a breached connector or wallet."
      />
      <Card title="Report an incident">
        <p>
          Report within <Timing value={profile.timing.incidentReporting} /> of becoming aware of it. The governing authority informs the affected participants
          and decides on any suspension. After a suspected key compromise, rotate the key immediately.
        </p>
        <div className="ptf-form-grid">
          <Field label="Category" required>
            <select value={category} onChange={(e) => setCategory(e.target.value as IncidentCategory)}>
              {(Object.keys(INCIDENT_LABELS) as IncidentCategory[]).map((c) => (
                <option key={c} value={c}>
                  {INCIDENT_LABELS[c]}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Aware since" required info="When your organisation first became aware of the incident. The reporting period counts from this moment.">
            <input type="datetime-local" value={awareSince} onChange={(e) => setAwareSince(e.target.value)} />
          </Field>
        </div>
        <Field label="Description" required>
          <textarea rows={4} value={description} onChange={(e) => setDescription(e.target.value)} />
        </Field>
        <label className="ptf-check" style={{ marginTop: 10 }}>
          <input type="checkbox" checked={affectsOthers} onChange={(e) => setAffectsOthers(e.target.checked)} />
          <span>The incident can affect other participants.</span>
        </label>
        <ErrorText error={action.error} />
        <div style={{ marginTop: 12 }}>
          <button className="btn btn-primary" disabled={action.busy || !description.trim()} onClick={submit}>
            Report the incident
          </button>
        </div>
      </Card>
      <Card title="Reported incidents">
        <PagedTable
          query={incidents}
          rowKey={(i) => i.id}
          empty="No incident has been reported."
          columns={[
            { header: "Reported", cell: (i) => formatDateTime(i.reportedAt) },
            { header: "Category", cell: (i) => INCIDENT_LABELS[i.category] },
            { header: "Description", cell: (i) => i.description },
            { header: "Status", cell: (i) => (i.status === "closed" ? <Badge>Closed</Badge> : <Badge tone="warning">Reported</Badge>) },
            { header: "Report", cell: (i) => i.report ?? "—" },
          ]}
        />
      </Card>
    </div>
  );
}
