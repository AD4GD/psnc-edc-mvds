import { useParams } from "react-router-dom";
import { useQuery } from "../../api/apiContext";
import { ENTITY_LABELS, countryName, formatDate, roleLabel } from "../../components/format";
import { Badge, Card, KeyValues, Mono, PageHeader, QueryView } from "../../components/ui";

export function DirectoryEntryPage() {
  const { participantId = "" } = useParams();
  const entry = useQuery((hub) => hub.getDirectoryEntry(participantId), [participantId]);

  return (
    <div className="page">
      <QueryView query={entry}>
        {(e) => (
          <>
            <PageHeader title={e.name} back={{ to: "/directory", label: "Participant directory" }} section="11.1" />
            <Card title="Directory entry">
              <KeyValues
                rows={[
                  ["DID", <Mono key="did">{e.did}</Mono>],
                  ["Type", ENTITY_LABELS[e.entityType]],
                  ["Country", countryName(e.country)],
                  ["Connector endpoint", e.connectorEndpoint ? <Mono key="ep">{e.connectorEndpoint}</Mono> : "—"],
                  ["Community", e.memberOf?.name ?? "—"],
                  ["Appointed roles", e.roles.length ? <span key="r" className="ptf-badges">{e.roles.map((r) => <Badge key={r} tone="info">{roleLabel(r)}</Badge>)}</span> : "—"],
                  ["Listed since", formatDate(e.listedSince)],
                ]}
              />
            </Card>
            <p className="ptf-muted">
              A connector verifies the counterparty's MembershipCredential directly on every request; the directory is not part of
              that verification.
            </p>
          </>
        )}
      </QueryView>
    </div>
  );
}
