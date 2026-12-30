import { useQuery } from "../../api/apiContext";
import { formatDateTime } from "../../components/format";
import { BlockTable, IssuerTable } from "../../components/TrustTables";
import { Card, KeyValues, Mono, PageHeader, QueryView, Timing } from "../../components/ui";
import { useProfile } from "../../profile/profileContext";

export function TrustedIssuersPage() {
  const list = useQuery((hub) => hub.getTrustedIssuerList(), []);
  const profile = useProfile();

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Trusted issuer list"
        subtitle="A verifier accepts a credential only if its issuer is on this list for that credential type at the time of verification. The governing authority signs the list and publishes it at a stable public URL."
      />
      <QueryView query={list}>
        {(til) => (
          <>
            <Card title="Published list">
              <KeyValues
                rows={[
                  ["Version", til.version],
                  ["Published", formatDateTime(til.publishedAt)],
                  ["Signed by", <Mono key="s">{til.signedBy}</Mono>],
                  ["Data space", profile.dataSpace.name],
                  ["Data space ID", profile.dataSpace.id],
                ]}
              />
            </Card>
            <Card title="Issuers">
              <IssuerTable issuers={til.issuers} />
            </Card>
            <Card title="Block list">
              <p>Verifiers reject the credentials of a DID on the block list. It names members of recognised data spaces only.</p>
              <BlockTable entries={til.blockList} />
            </Card>
            <p className="ptf-muted">
              The list is published as a credential issued by the governing authority, and connectors load it from its URL and refresh it automatically.
              Issuers update their status lists within <Timing value={profile.timing.statusUpdate} /> of a decision.
            </p>
          </>
        )}
      </QueryView>
    </div>
  );
}
