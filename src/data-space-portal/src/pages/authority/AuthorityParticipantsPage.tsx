import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "../../api/apiContext";
import type { Participant, ParticipantStatus } from "../../api/types";
import { ParticipantStatusBadge } from "../../components/badges";
import { ENTITY_LABELS, PARTICIPANT_STATUS_LABELS, countryName, formatDate, roleLabel } from "../../components/format";
import { Table } from "../../components/Table";
import { Card, Mono, PageHeader, QueryView } from "../../components/ui";

const STATUSES = Object.keys(PARTICIPANT_STATUS_LABELS) as ParticipantStatus[];

export function AuthorityParticipantsPage() {
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState<"" | ParticipantStatus>("");
  const participants = useQuery((hub) => hub.listParticipants({ q: q || undefined, status: status ? [status] : undefined }), [q, status]);

  return (
    <div className="page ptf-wide">
      <PageHeader title="Participants" subtitle="Admitted participants, their status and the measures applied to them." section="3.5, 3.7" />
      <div className="ptf-filters">
        <input className="ptf-input" placeholder="Search by name, DID or identifier" value={q} onChange={(e) => setQ(e.target.value)} />
        <select className="ptf-input" value={status} onChange={(e) => setStatus(e.target.value as "" | ParticipantStatus)}>
          <option value="">All statuses</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {PARTICIPANT_STATUS_LABELS[s]}
            </option>
          ))}
        </select>
      </div>
      <Card>
        <QueryView query={participants}>
          {(page) => (
            <Table<Participant>
              rows={page.items}
              rowKey={(p) => p.id}
              onRowClick={(p) => navigate(`/authority/participants/${p.id}`)}
              empty="No participant matches the filter."
              columns={[
                {
                  header: "Participant",
                  cell: (p) => (
                    <>
                      {p.legalName}
                      <span className="ptf-cell-sub">{p.did ? <Mono>{p.did}</Mono> : "No DID yet"}</span>
                    </>
                  ),
                },
                { header: "Country", cell: (p) => countryName(p.country) },
                {
                  header: "Type",
                  cell: (p) => {
                    const roles = p.appointments.filter((a) => a.status === "active").map((a) => roleLabel(a.role));
                    return (
                      <>
                        {ENTITY_LABELS[p.entityType]}
                        {roles.length > 0 && <span className="ptf-cell-sub">{roles.join(", ")}</span>}
                      </>
                    );
                  },
                },
                { header: "Community", cell: (p) => p.memberOf?.name ?? "—" },
                { header: "Assurance", cell: (p) => p.assuranceLevel },
                { header: "Status", cell: (p) => <ParticipantStatusBadge status={p.status} /> },
                { header: "Admitted", cell: (p) => formatDate(p.admittedAt) },
              ]}
            />
          )}
        </QueryView>
      </Card>
    </div>
  );
}
