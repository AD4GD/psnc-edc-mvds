import { useState } from "react";
import { useAction, useHub, useQuery } from "../../api/apiContext";
import type { Credential } from "../../api/types";
import { RequestBadge } from "../../components/badges";
import { CredentialCard } from "../../components/CredentialCard";
import { credentialDisplayStatus, formatDate } from "../../components/format";
import { Table } from "../../components/Table";
import { Card, Empty, ErrorText, PageHeader, QueryView, Timing } from "../../components/ui";
import { useProfile } from "../../profile/profileContext";
import { useOwnParticipant } from "./useOwnParticipant";

export function CredentialsPage() {
  const { id } = useOwnParticipant();
  const profile = useProfile();
  const hub = useHub();
  const action = useAction();
  const [showHistory, setShowHistory] = useState(false);
  const credentials = useQuery((h) => h.listCredentials({ holderId: id }), [id]);
  const renewals = useQuery((h) => h.listRenewalRequests({ participantId: id }), [id]);
  const pendingRenewal = (c: Credential) => (renewals.data ?? []).some((r) => r.credentialId === c.id && r.status === "pending");

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Credentials"
        subtitle="The credentials issued to your wallet and their status as published in the issuers' status lists. A credential is never modified: a change of registered data or a renewal produces a new one."
        section="10.1, 10.4, 10.6"
      />
      <p className="ptf-muted">
        A MembershipCredential is valid for at most <Timing value={profile.timing.membershipValidity} />. On renewal, the issuer verifies again that the
        organisation exists and that its registered data is unchanged.
      </p>
      <ErrorText error={action.error} />

      <QueryView query={credentials}>
        {(page) => {
          const current = page.items.filter((c) => !c.replacedBy && (c.status === "valid" || c.status === "suspended"));
          const history = page.items.filter((c) => !current.includes(c));
          return (
            <>
              {current.length === 0 && <Empty>You hold no valid credential.</Empty>}
              {current.map((c) => (
                <CredentialCard
                  key={c.id}
                  credential={c}
                  footer={
                    c.status === "valid" &&
                    (pendingRenewal(c) ? (
                      <span className="ptf-muted">Renewal requested</span>
                    ) : (
                      <button
                        className={`btn btn-sm ${credentialDisplayStatus(c) === "expiring" ? "btn-primary" : "btn-secondary"}`}
                        disabled={action.busy}
                        onClick={() => action.run(() => hub.requestRenewal(c.id))}
                      >
                        Request renewal
                      </button>
                    ))
                  }
                />
              ))}
              {history.length > 0 && (
                <div className="ptf-actions" style={{ marginBottom: 12 }}>
                  <button className="btn btn-secondary btn-sm" onClick={() => setShowHistory((v) => !v)}>
                    {showHistory ? "Hide" : "Show"} revoked, expired and replaced credentials ({history.length})
                  </button>
                </div>
              )}
              {showHistory && history.map((c) => <CredentialCard key={c.id} credential={c} />)}
            </>
          );
        }}
      </QueryView>

      <Card title="Renewal requests">
        <QueryView query={renewals}>
          {(list) => (
            <Table
              rows={list}
              rowKey={(r) => r.id}
              empty="No renewal has been requested."
              columns={[
                { header: "Credential", cell: (r) => r.credentialType },
                { header: "Requested", cell: (r) => formatDate(r.requestedAt) },
                { header: "Status", cell: (r) => <RequestBadge status={r.status} /> },
                { header: "Note", cell: (r) => r.reason ?? (r.newCredentialId ? `New credential ${r.newCredentialId}` : "—") },
              ]}
            />
          )}
        </QueryView>
      </Card>
    </div>
  );
}
