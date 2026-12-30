import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useAction, useQuery } from "../../api/apiContext";
import type { AccessMechanism, Bbox, CatalogueOffering } from "../../api/types";
import { useSession } from "../../auth/authContext";
import { RequestAccessDialog } from "../../components/access";
import { countryName, formatDate, formatDateTime, mediaTypeLabel } from "../../components/format";
import { LazyAreaMap } from "../../components/map/LazyAreaMap";
import { covers, onRequest } from "../../components/offeringScope";
import { Table } from "../../components/Table";
import { Card, ErrorText, KeyValues, Mono, PageHeader, QueryView } from "../../components/ui";
import { useProfile } from "../../profile/profileContext";
import { CatalogueGate } from "./CatalogueGate";
import { OfferingBadges } from "./CataloguePage";

function ExternalLink({ href }: { href?: string }) {
  return href ? (
    <a href={href} target="_blank" rel="noopener noreferrer">
      {href}
    </a>
  ) : (
    "—"
  );
}

function Conditions({ conditions }: { conditions: string[] }) {
  if (!conditions.length) return <>—</>;
  return (
    <ul className="ptf-conditions">
      {conditions.map((c) => (
        <li key={c}>{c}</li>
      ))}
    </ul>
  );
}

function OfferingArea({ bbox, name }: { bbox: Bbox; name?: string }) {
  const area = useMemo(() => ({ kind: "box" as const, bbox }), [bbox]);
  return (
    <Card title="Area">
      <LazyAreaMap label={name ? `Map of the area: ${name}` : "Map of the area"} area={area} className="ptf-map-compact" />
    </Card>
  );
}

const HOW_TO_USE: Record<AccessMechanism, string> = {
  policy: "The provider's own catalogue contains an additional offer that only you can see. Negotiate that offer instead of the one above that requires an authorization.",
  registry: "The provider's connector checks it in the provider's authorization registry when you negotiate an offer that requires one.",
  credential: "Your connector presents it when it negotiates an offer that requires one.",
};

/** The viewer's authorization from the provider, a pending request, or the way to ask for one (12.7). */
function AccessStatus({ o, participantId }: { o: CatalogueOffering; participantId: string }) {
  const action = useAction();
  const [requesting, setRequesting] = useState(false);
  const scope = { participantId, side: "consumer" as const, providerId: o.provider.participantId };
  const held = useQuery((h) => h.listAccessAuthorizations({ ...scope, status: ["active"], limit: 100 }), [participantId, o.provider.participantId]);
  const pending = useQuery((h) => h.listAccessRequests({ ...scope, status: "pending", limit: 1 }), [participantId, o.provider.participantId]);
  if (!held.data || !pending.data) return <ErrorText error={held.error ?? pending.error} />;
  const authorization = held.data.items.find((a) => covers(a.data, o.datasetId));
  const request = pending.data.items[0];

  if (authorization) {
    return (
      <>
        <p>
          You hold an access authorization from {o.provider.name} for this offering, valid until {formatDate(authorization.validUntil)}.{" "}
          {HOW_TO_USE[authorization.mechanism]}
        </p>
        {authorization.purpose && <KeyValues rows={[["Purpose of use", authorization.purpose]]} />}
      </>
    );
  }
  if (request) {
    return (
      <p>
        Your request to {o.provider.name}, sent on {formatDate(request.requestedAt)}, is being processed. <Link to="/participant/access">Access requests</Link>
      </p>
    );
  }
  return (
    <>
      <p>An offer above requires an access authorization: {o.provider.name} decides on each request.</p>
      <div className="ptf-actions">
        <button className="btn btn-primary" onClick={() => setRequesting(true)}>
          Request access
        </button>
      </div>
      {requesting && (
        <RequestAccessDialog
          provider={{ name: o.provider.name, did: o.provider.did }}
          datasetId={o.datasetId}
          action={action}
          onClose={() => {
            action.clearError();
            setRequesting(false);
          }}
        />
      )}
    </>
  );
}

function Requesting({ o }: { o: CatalogueOffering }) {
  const session = useSession();
  const profile = useProfile();
  if (!session) {
    return (
      <Card title="Requesting the data">
        <p>Only participants of the data space can conclude an agreement for an offering.</p>
        <Link className="btn btn-primary" to="/apply">
          Apply to join
        </Link>
      </Card>
    );
  }
  return (
    <Card title="Requesting the data">
      <p>
        Request the provider's catalogue with your connector and negotiate one of the offers above. The catalogue service only helps to find the
        offering: the agreement is concluded with the provider, and its connector evaluates the policies again.
      </p>
      <KeyValues
        rows={[
          ["Provider DSP endpoint", <Mono key="e">{o.dspEndpoint}</Mono>],
          ["Dataset ID", <Mono key="d">{o.datasetId}</Mono>],
        ]}
      />
      {profile.accessAuthorization.enabled && onRequest(o) && session.participantId && session.participantId !== o.provider.participantId && (
        <div style={{ marginTop: 16 }}>
          <AccessStatus o={o} participantId={session.participantId} />
        </div>
      )}
    </Card>
  );
}

function OfferingDetail({ id }: { id: string }) {
  const offering = useQuery((hub) => hub.getCatalogueOffering(id), [id]);

  return (
    <div className="page">
      <QueryView query={offering}>
        {(o) => (
          <>
            <PageHeader title={o.title} subtitle={o.description} status={<OfferingBadges offering={o} />} back={{ to: "/catalogue", label: "Catalogue" }} />
            {o.image && <img className="ptf-offering-banner" src={o.image} alt="" />}
            <div className="ptf-stack">
              <Card title="Offering">
                <KeyValues
                  rows={[
                    ["Provider", <Link key="p" to={`/directory/${o.provider.participantId}`}>{o.provider.name}</Link>],
                    ["Provider DID", <Mono key="did">{o.provider.did}</Mono>],
                    ["Provider country", countryName(o.provider.country)],
                    ["Keywords", o.keywords.join(", ")],
                    ["Formats", o.mediaTypes.map(mediaTypeLabel).join(", ")],
                    ["Spatial coverage", o.spatial ?? "—"],
                    ["Covered from", o.temporal ? formatDate(o.temporal.start) : "—"],
                    ["Covered until", o.temporal ? (o.temporal.end ? formatDate(o.temporal.end) : "Ongoing") : "—"],
                    ["Licence", o.license ?? "—"],
                    ["Conforms to", <ExternalLink key="c" href={o.conformsTo} />],
                    ["Landing page", <ExternalLink key="l" href={o.landingPage} />],
                    ["Modified", formatDate(o.modified)],
                    ["Collected by the catalogue service", formatDateTime(o.indexedAt)],
                  ]}
                />
              </Card>
              {o.bbox && <OfferingArea bbox={o.bbox} name={o.spatial} />}
              <Card title="Who can see it">
                <p>
                  {o.visibility.openToAllMembers
                    ? "The offering is open to all participants of the data space."
                    : "The provider restricts the offering. The catalogue lists it only for the participants its visibility policy admits."}
                </p>
                <Conditions conditions={o.visibility.conditions} />
              </Card>
              <Card title="Contract offers">
                <p>
                  Each offer states the conditions that the provider's connector checks before it concludes an agreement. Usage terms bind the consumer as
                  contract terms, and no connector evaluates them.
                </p>
                <Table
                  rows={o.offers}
                  rowKey={(offer) => offer.id}
                  columns={[
                    { header: "Offer ID", cell: (offer) => <Mono>{offer.id}</Mono> },
                    { header: "Conditions", cell: (offer) => <Conditions conditions={offer.conditions} /> },
                    { header: "Usage terms", cell: (offer) => <Conditions conditions={offer.usageTerms} /> },
                  ]}
                />
              </Card>
              <Requesting o={o} />
            </div>
          </>
        )}
      </QueryView>
    </div>
  );
}

export function CatalogueOfferingPage() {
  const { offeringId = "" } = useParams();
  return (
    <CatalogueGate>
      <OfferingDetail id={offeringId} />
    </CatalogueGate>
  );
}
