import { useState } from "react";
import { Link } from "react-router-dom";
import { useAction, usePagedQuery } from "../../api/apiContext";
import type { AccessAuthorization, AccessRequest } from "../../api/types";
import { AccessMechanismCard } from "../../components/AccessMechanismCard";
import { AuthorizationBadge, PassOnDialog, ProviderAccess, WithdrawAuthorizationDialog } from "../../components/access";
import { RequestBadge } from "../../components/badges";
import { formatDate } from "../../components/format";
import { scopeText } from "../../components/offeringScope";
import { PagedTable } from "../../components/Table";
import { Card, Mono, Notice, PageHeader, QueryView, Tabs, Timing } from "../../components/ui";
import { useProfile } from "../../profile/profileContext";
import { useOwnParticipant } from "./useOwnParticipant";

const DECIDED_IN = { portal: "By the provider", communityPlatform: "In the provider's community platform" };

type Dialog = { kind: "passOn" | "withdraw"; authorization: AccessAuthorization } | null;

function ConsumerAccess({ id }: { id: string }) {
  const profile = useProfile();
  const action = useAction();
  const [dialog, setDialog] = useState<Dialog>(null);
  const { passingOn } = profile.accessAuthorization;
  const filter = { participantId: id, side: "consumer" as const };
  const requests = usePagedQuery((h, range) => h.listAccessRequests({ ...filter, ...range }), [id]);
  const authorizations = usePagedQuery((h, range) => h.listAccessAuthorizations({ ...filter, ...range }), [id]);
  const passedOn = usePagedQuery((h, range) => h.listAccessAuthorizations({ participantId: id, side: "passer", ...range }), [id]);
  const close = () => {
    action.clearError();
    setDialog(null);
  };
  return (
    <>
      <p>
        Request access from the page of an offering in the <Link to="/catalogue">catalogue</Link>. You are informed of an approval once
        your connector can negotiate on it, and you keep your authorizations, including the ones that have ended, as evidence.
      </p>
      <Card title="Requests sent">
        <PagedTable<AccessRequest>
          query={requests}
          rowKey={(r) => r.id}
          empty="You have not requested access."
          columns={[
            { header: "Provider", cell: (r) => r.providerName },
            { header: "Offerings", cell: (r) => scopeText(r.data) },
            { header: "Intended purpose", cell: (r) => r.purpose },
            { header: "Until", cell: (r) => formatDate(r.validUntil) },
            { header: "Requested", cell: (r) => formatDate(r.requestedAt) },
            { header: "Decided", cell: (r) => DECIDED_IN[r.decidedIn] },
            { header: "Status", cell: (r) => <RequestBadge status={r.status} /> },
            { header: "Reason", cell: (r) => r.reason ?? "—" },
          ]}
        />
      </Card>
      <Card title="Authorizations held">
        <PagedTable<AccessAuthorization>
          query={authorizations}
          rowKey={(a) => a.id}
          empty="You hold no access authorization."
          columns={[
            { header: "Provider", cell: (a) => a.providerName },
            { header: "Offerings", cell: (a) => scopeText(a.data) },
            { header: "Purpose of use", cell: (a) => a.purpose ?? "—" },
            ...(passingOn ? [{ header: "Passed on by", cell: (a: AccessAuthorization) => a.passedOnBy?.name ?? "—" }] : []),
            { header: "Valid until", cell: (a) => formatDate(a.validUntil) },
            { header: "Status", cell: (a) => <AuthorizationBadge status={a.status} /> },
            { header: "Identifier", cell: (a) => <Mono>{a.id}</Mono> },
            { header: "Reason", cell: (a) => a.reason ?? "—" },
            ...(passingOn
              ? [
                  {
                    header: "Actions",
                    cell: (a: AccessAuthorization) =>
                      a.status === "active" &&
                      a.mayPassOn && (
                        <button className="btn btn-secondary btn-sm" onClick={() => setDialog({ kind: "passOn", authorization: a })}>
                          Pass on
                        </button>
                      ),
                  },
                ]
              : []),
          ]}
        />
      </Card>
      {passingOn && (
        <Card title="Passed on by you">
          <PagedTable<AccessAuthorization>
            query={passedOn}
            rowKey={(a) => a.id}
            empty="You have not passed an authorization on."
            columns={[
              { header: "Holder", cell: (a) => a.consumerName },
              { header: "Provider", cell: (a) => a.providerName },
              { header: "Offerings", cell: (a) => scopeText(a.data) },
              { header: "Purpose of use", cell: (a) => a.purpose ?? "—" },
              { header: "Valid until", cell: (a) => formatDate(a.validUntil) },
              { header: "Status", cell: (a) => <AuthorizationBadge status={a.status} /> },
              { header: "Reason", cell: (a) => a.reason ?? "—" },
              {
                header: "Actions",
                cell: (a) =>
                  (a.status === "active" || a.status === "pendingEffect") && (
                    <button className="btn btn-secondary btn-sm" onClick={() => setDialog({ kind: "withdraw", authorization: a })}>
                      Withdraw
                    </button>
                  ),
              },
            ]}
          />
        </Card>
      )}
      {dialog?.kind === "passOn" && <PassOnDialog original={dialog.authorization} action={action} onClose={close} />}
      {dialog?.kind === "withdraw" && <WithdrawAuthorizationDialog authorization={dialog.authorization} action={action} onClose={close} />}
    </>
  );
}

export function AccessPage() {
  const { id, participant } = useOwnParticipant();
  const profile = useProfile();
  const [tab, setTab] = useState<"received" | "sent">("received");

  if (!profile.accessAuthorization.enabled) {
    return (
      <div className="page">
        <PageHeader title="Access requests" />
        <Notice>The profile of this data space does not enable access authorization.</Notice>
      </div>
    );
  }

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Access requests"
        subtitle="An offering whose contract policy contains the authorization constraint is available on request: its provider decides on each request, and an approval takes effect through the mechanism the provider has chosen."
      />
      <Tabs
        tabs={[
          { key: "received", label: "For your offerings" },
          { key: "sent", label: "Sent by you" },
        ]}
        active={tab}
        onChange={setTab}
      />
      {tab === "received" ? (
        <>
          <p>
            An authorization lasts at most <Timing value={profile.timing.authorizationValidity} />
            {profile.accessAuthorization.passingOn ? " and can be passed on once, where your approval allows it" : " and cannot be passed on"}. When you withdraw it, the
            agreements concluded on its basis end at once, and your connector must terminate the transfers still running under them. You are liable for
            your decisions and keep them as evidence.
          </p>
          <QueryView query={participant}>{(p) => <AccessMechanismCard participant={p} />}</QueryView>
          <ProviderAccess filter={{ participantId: id, side: "provider" }} decide showProvider={false} />
        </>
      ) : (
        <ConsumerAccess id={id} />
      )}
    </div>
  );
}
