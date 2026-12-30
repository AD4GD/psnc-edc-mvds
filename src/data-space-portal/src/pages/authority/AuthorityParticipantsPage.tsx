import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { usePagedQuery } from "../../api/apiContext";
import type { Participant, ParticipantStatus } from "../../api/types";
import { ParticipantStatusBadge } from "../../components/badges";
import { ENTITY_LABELS, PARTICIPANT_STATUS_LABELS, countryName, formatDate, roleLabel } from "../../components/format";
import { PagedTable } from "../../components/Table";
import { useDebounced } from "../../components/useDebounced";
import { Card, Mono, PageHeader } from "../../components/ui";

const STATUSES = Object.keys(PARTICIPANT_STATUS_LABELS) as ParticipantStatus[];

export function AuthorityParticipantsPage() {
  const navigate = useNavigate();
  const [text, setText] = useState("");
  const q = useDebounced(text.trim());
  const [status, setStatus] = useState<"" | ParticipantStatus>("");
  const participants = usePagedQuery((hub, range) => hub.listParticipants({ q: q || undefined, status: status ? [status] : undefined, ...range }), [q, status]);

  return (
    <div className="page ptf-wide">
      <PageHeader title="Participants" subtitle="Admitted participants, their status and the measures applied to them." />
      <div className="ptf-filters">
        <input className="ptf-input" placeholder="Search by name, DID or identifier" value={text} onChange={(e) => setText(e.target.value)} />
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
        <PagedTable<Participant>
          query={participants}
          rowKey={(p) => p.id}
          onRowClick={(p) => navigate(`/authority/participants/${p.id}`)}
          empty="No participant matches the filter."
          columns={[
            { header: "Participant", cell: (p) => p.legalName },
            { header: "DID", cell: (p) => (p.did ? <Mono>{p.did}</Mono> : "—") },
            { header: "Country", cell: (p) => countryName(p.country) },
            { header: "Type", cell: (p) => ENTITY_LABELS[p.entityType] },
            {
              header: "Appointed roles",
              cell: (p) => p.appointments.filter((a) => a.status === "active").map((a) => roleLabel(a.role)).join(", ") || "—",
            },
            { header: "Community", cell: (p) => p.memberOf?.name ?? "—" },
            { header: "Assurance", cell: (p) => p.assuranceLevel },
            { header: "Status", cell: (p) => <ParticipantStatusBadge status={p.status} /> },
            { header: "Admitted", cell: (p) => formatDate(p.admittedAt) },
          ]}
        />
      </Card>
    </div>
  );
}
