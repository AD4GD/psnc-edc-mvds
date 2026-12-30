import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { usePagedQuery, useQuery } from "../../api/apiContext";
import type { DirectoryEntry, EntityType } from "../../api/types";
import { ENTITY_LABELS, countryName, roleLabel } from "../../components/format";
import { PagedTable } from "../../components/Table";
import { useDebounced } from "../../components/useDebounced";
import { Card, Mono, PageHeader } from "../../components/ui";

export function DirectoryPage() {
  const navigate = useNavigate();
  const [text, setText] = useState("");
  const q = useDebounced(text.trim());
  const [country, setCountry] = useState("");
  const [entityType, setEntityType] = useState<"" | EntityType>("");
  const directory = usePagedQuery(
    (hub, range) => hub.listDirectory({ q: q || undefined, country: country || undefined, entityType: entityType || undefined, ...range }),
    [q, country, entityType],
  );
  const summary = useQuery((hub) => hub.getDirectorySummary(), []);
  const countries = [...(summary.data?.countries ?? [])].sort();
  const total = directory.data?.total;

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Participant directory"
        subtitle="The participants of the data space with their DID, name and country. Select a participant to see its connector endpoint."
      />
      <div className="ptf-filters">
        <input className="ptf-input" placeholder="Search by name or DID" value={text} onChange={(e) => setText(e.target.value)} />
        <select className="ptf-input" value={country} onChange={(e) => setCountry(e.target.value)}>
          <option value="">All countries</option>
          {countries.map((c) => (
            <option key={c} value={c}>
              {countryName(c)}
            </option>
          ))}
        </select>
        <select className="ptf-input" value={entityType} onChange={(e) => setEntityType(e.target.value as "" | EntityType)}>
          <option value="">Legal entities and natural persons</option>
          <option value="legalEntity">Legal entities</option>
          <option value="naturalPerson">Natural persons</option>
        </select>
      </div>
      <Card>
        <PagedTable<DirectoryEntry>
          query={directory}
          rowKey={(e) => e.participantId}
          onRowClick={(e) => navigate(`/directory/${e.participantId}`)}
          empty="No participant matches the filter."
          columns={[
            { header: "Participant", cell: (e) => e.name },
            { header: "DID", cell: (e) => <Mono>{e.did}</Mono> },
            { header: "Country", cell: (e) => countryName(e.country) },
            { header: "Type", cell: (e) => ENTITY_LABELS[e.entityType] },
            { header: "Roles", cell: (e) => e.roles.map(roleLabel).join(", ") || "—" },
            { header: "Community", cell: (e) => e.memberOf?.name ?? "—" },
          ]}
        />
        {total !== undefined && (
          <p className="ptf-muted" style={{ marginTop: 10 }}>
            {total === 1 ? "1 participant" : `${total} participants`}. For natural persons, the directory holds only the data that identifies their economic
            activity.
          </p>
        )}
      </Card>
    </div>
  );
}
