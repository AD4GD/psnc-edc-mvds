import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "../../api/apiContext";
import type { DirectoryEntry, EntityType } from "../../api/types";
import { ENTITY_LABELS, countryName, roleLabel } from "../../components/format";
import { Table } from "../../components/Table";
import { Card, Mono, PageHeader, QueryView } from "../../components/ui";

export function DirectoryPage() {
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const [country, setCountry] = useState("");
  const [entityType, setEntityType] = useState<"" | EntityType>("");
  const directory = useQuery((hub) => hub.listDirectory({ q, country: country || undefined, entityType: entityType || undefined }), [q, country, entityType]);
  const all = useQuery((hub) => hub.listDirectory(), []);
  const countries = [...new Set((all.data?.items ?? []).map((e) => e.country))].sort();

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Participant directory"
        subtitle="The participants of the data space with their DID, name and country. Select a participant to see its connector endpoint."
      />
      <div className="ptf-filters">
        <input className="ptf-input" placeholder="Search by name or DID" value={q} onChange={(e) => setQ(e.target.value)} />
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
        <QueryView query={directory}>
          {(page) => (
            <>
              <Table<DirectoryEntry>
                rows={page.items}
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
              <p className="ptf-muted" style={{ marginTop: 10 }}>
                {page.total} participants. For natural persons, the directory holds only the data that identifies their economic activity.
              </p>
            </>
          )}
        </QueryView>
      </Card>
    </div>
  );
}
