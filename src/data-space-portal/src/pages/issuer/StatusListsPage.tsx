import { useQuery } from "../../api/apiContext";
import type { StatusList } from "../../api/types";
import { formatDateTime } from "../../components/format";
import { Table } from "../../components/Table";
import { Card, Mono, PageHeader, QueryView, Timing } from "../../components/ui";
import { useProfile } from "../../profile/profileContext";

export function StatusListsPage() {
  const profile = useProfile();
  const lists = useQuery((hub) => hub.listStatusLists(), []);

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Status lists"
        subtitle="Each credential references a status list published by its issuer, using the Bitstring Status List mechanism. Verifiers may cache a list only for a limited time."
        section="10.6"
      />
      <Card>
        <QueryView query={lists}>
          {(rows) => (
            <Table<StatusList>
              rows={rows}
              rowKey={(l) => l.id}
              columns={[
                { header: "List", cell: (l) => <Mono>{l.url}</Mono> },
                { header: "Purpose", cell: (l) => l.purpose },
                { header: "Entries in use", cell: (l) => `${l.used} of ${l.size.toLocaleString("en-GB")}` },
                { header: "Bits set", cell: (l) => l.set },
                { header: "Last update", cell: (l) => formatDateTime(l.updatedAt) },
              ]}
            />
          )}
        </QueryView>
        <p className="ptf-muted" style={{ marginTop: 12 }}>
          The issuer updates its lists within <Timing value={profile.timing.statusUpdate} /> of a withdrawal, suspension or exclusion. Each credential carries
          one entry for revocation and one for suspension.
        </p>
      </Card>
    </div>
  );
}
