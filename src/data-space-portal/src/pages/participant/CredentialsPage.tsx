import { useState } from "react";
import { useInfiniteQuery, useQuery } from "../../api/apiContext";
import type { Credential } from "../../api/types";
import { CredentialCard } from "../../components/CredentialCard";
import { credentialDisplayStatus } from "../../components/format";
import { Empty, ErrorText, PageHeader, QueryView, Timing } from "../../components/ui";
import { useProfile } from "../../profile/profileContext";
import { useOwnParticipant } from "./useOwnParticipant";

const HISTORY_PAGE = 10;

export function CredentialsPage() {
  const { id } = useOwnParticipant();
  const profile = useProfile();
  const [showHistory, setShowHistory] = useState(false);
  const held = useQuery((h) => h.listCredentials({ holderId: id, status: ["valid", "suspended"], limit: 100 }), [id]);
  const ended = useInfiniteQuery((h, range) => h.listCredentials({ holderId: id, status: ["revoked", "expired"], ...range }), [id], HISTORY_PAGE);
  const renewedByIssuer = (c: Credential) => c.type !== "DelegationCredential" && c.type !== "AccessAuthorizationCredential";

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Credentials"
        subtitle="The credentials issued to your wallet and their status as published in the issuers' status lists. A credential is never modified: a change of registered data or a renewal produces a new one."
      />
      <p className="ptf-muted">
        A MembershipCredential is valid for at most <Timing value={profile.timing.membershipValidity} />. The issuer renews it before it expires, with no
        request from you: it verifies again that the organisation exists and that its registered data is unchanged, and it repeats the conformance test of
        your connector. Delegations and access authorizations end with the period their grantor approved.
      </p>

      <QueryView query={held}>
        {(page) => {
          const current = page.items.filter((c) => !c.replacedBy);
          // A renewed credential stays valid until it expires, so the replaced ones come with the valid ones.
          const replaced = page.items.filter((c) => c.replacedBy);
          const historyCount = replaced.length + (ended.total ?? 0);
          return (
            <>
              {current.length === 0 && <Empty>You hold no valid credential.</Empty>}
              {current.map((c) => (
                <CredentialCard
                  key={c.id}
                  credential={c}
                  footer={
                    c.status === "valid" &&
                    credentialDisplayStatus(c) === "expiring" &&
                    renewedByIssuer(c) && <span className="ptf-muted">The issuer renews this credential before it expires.</span>
                  }
                />
              ))}
              {historyCount > 0 && (
                <div className="ptf-actions" style={{ marginBottom: 12 }}>
                  <button className="btn btn-secondary btn-sm" onClick={() => setShowHistory((v) => !v)}>
                    {showHistory ? "Hide" : "Show"} revoked, expired and replaced credentials ({historyCount})
                  </button>
                </div>
              )}
              {showHistory && (
                <>
                  {[...replaced, ...ended.items].map((c) => (
                    <CredentialCard key={c.id} credential={c} />
                  ))}
                  <ErrorText error={ended.error} />
                  {(ended.error || (ended.hasMore && ended.items.length > 0)) && (
                    <div className="ptf-actions" style={{ marginBottom: 12 }}>
                      <button className="btn btn-secondary btn-sm" disabled={ended.loading} onClick={ended.error ? ended.retry : ended.loadMore}>
                        {ended.error ? "Try again" : ended.loading ? "Loading…" : "Show more"}
                      </button>
                    </div>
                  )}
                </>
              )}
            </>
          );
        }}
      </QueryView>

    </div>
  );
}
