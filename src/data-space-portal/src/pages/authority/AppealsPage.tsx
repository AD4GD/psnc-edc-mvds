import { useNavigate } from "react-router-dom";
import { useQuery } from "../../api/apiContext";
import type { Measure } from "../../api/types";
import { MeasureBadge } from "../../components/badges";
import { MEASURE_LABELS, formatDate } from "../../components/format";
import { Table } from "../../components/Table";
import { Badge, Card, PageHeader, QueryView, Timing } from "../../components/ui";
import { useProfile } from "../../profile/profileContext";

export function AppealsPage() {
  const navigate = useNavigate();
  const profile = useProfile();
  const measures = useQuery((hub) => hub.listMeasures(), []);

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Appeals"
        subtitle="A participant may appeal a suspension or an exclusion to the steering function. The steering function decides on each appeal and states its reason."
      />
      <p className="ptf-muted">
        Appeal period: <Timing value={profile.timing.appealPeriod} />.
      </p>
      <Card>
        <QueryView query={measures}>
          {(list) => {
            const rows = list.filter((m) => m.appeal).sort((a, b) => Number(Boolean(a.appeal?.outcome)) - Number(Boolean(b.appeal?.outcome)));
            return (
              <Table<Measure>
                rows={rows}
                rowKey={(m) => m.id}
                onRowClick={(m) => navigate(`/authority/participants/${m.participantId}?measure=${m.id}`)}
                empty="No appeal has been filed."
                columns={[
                  { header: "Participant", cell: (m) => m.participantName },
                  { header: "Measure", cell: (m) => MEASURE_LABELS[m.type] },
                  { header: "State", cell: (m) => <MeasureBadge measure={m} /> },
                  { header: "Grounds", cell: (m) => m.appeal?.grounds },
                  { header: "Filed", cell: (m) => formatDate(m.appeal?.filedAt) },
                  {
                    header: "Outcome",
                    cell: (m) =>
                      m.appeal?.outcome ? (
                        <Badge tone={m.appeal.outcome === "upheld" ? "success" : "neutral"}>{m.appeal.outcome}</Badge>
                      ) : (
                        <Badge tone="warning">Pending</Badge>
                      ),
                  },
                  { header: "Reason", cell: (m) => m.appeal?.reason ?? "—" },
                ]}
              />
            );
          }}
        </QueryView>
      </Card>
    </div>
  );
}
