import { useState } from "react";
import { useAction, useHub, useQuery } from "../../api/apiContext";
import type { ChangeRequest, Delegation, RegisteredDataChange, RenewalRequest } from "../../api/types";
import { RequestBadge } from "../../components/badges";
import { countryName, formatDate, identifierText } from "../../components/format";
import { Table } from "../../components/Table";
import { Badge, Card, ErrorText, Mono, Notice, PageHeader, QueryView, ReasonDialog, Tabs } from "../../components/ui";
import { useProfile } from "../../profile/profileContext";

type Tab = "renewals" | "changes" | "delegations";
type Rejecting = { kind: Tab; id: string } | null;

function describe(change: RegisteredDataChange): string {
  return [
    change.legalName && `name "${change.legalName}"`,
    change.legalIdentifier && identifierText(change.legalIdentifier),
    change.country && countryName(change.country),
    change.did && `DID ${change.did}`,
  ]
    .filter(Boolean)
    .join("; ");
}

export function IssuerRequestsPage() {
  const profile = useProfile();
  const hub = useHub();
  const action = useAction();
  const [tab, setTab] = useState<Tab>("renewals");
  const [pendingOnly, setPendingOnly] = useState(true);
  const [rejecting, setRejecting] = useState<Rejecting>(null);
  const status = pendingOnly ? ("pending" as const) : undefined;
  const renewals = useQuery((h) => h.listRenewalRequests({ status }), [status]);
  const changes = useQuery((h) => h.listChangeRequests({ status }), [status]);
  const delegations = useQuery((h) => h.listDelegations(pendingOnly ? { status: "requested" } : {}), [pendingOnly]);

  const count = (n?: number) => (n ? ` (${n})` : "");
  const approve = (fn: () => Promise<unknown>) => action.run(fn);

  return (
    <div className="page ptf-wide">
      <PageHeader title="Requests" subtitle="Renewals, changes of registered data and delegation requests waiting for the issuer." section="10.4, delegation module" />
      <Tabs<Tab>
        tabs={[
          { key: "renewals", label: `Renewals${count(renewals.data?.filter((r) => r.status === "pending").length)}` },
          { key: "changes", label: `Registered data${count(changes.data?.filter((c) => c.status === "pending").length)}` },
          ...(profile.delegation.enabled ? [{ key: "delegations" as const, label: `Delegations${count(delegations.data?.filter((d) => d.status === "requested").length)}` }] : []),
        ]}
        active={tab}
        onChange={setTab}
      />
      <label className="ptf-check" style={{ marginBottom: 12 }}>
        <input type="checkbox" checked={pendingOnly} onChange={(e) => setPendingOnly(e.target.checked)} />
        <span>Show pending requests only</span>
      </label>
      <ErrorText error={rejecting ? null : action.error} />

      {tab === "renewals" && (
        <Card>
          <p>On renewal, verify again that the organisation still exists and that its registered data is unchanged.</p>
          <QueryView query={renewals}>
            {(list) => (
              <Table<RenewalRequest>
                rows={list}
                rowKey={(r) => r.id}
                empty="No renewal is waiting."
                columns={[
                  { header: "Participant", cell: (r) => r.participantName },
                  { header: "Credential", cell: (r) => <>{r.credentialType}<span className="ptf-cell-sub"><Mono>{r.credentialId}</Mono></span></> },
                  { header: "Requested", cell: (r) => formatDate(r.requestedAt) },
                  { header: "Status", cell: (r) => <RequestBadge status={r.status} /> },
                  {
                    header: "Actions",
                    cell: (r) =>
                      r.status === "pending" ? (
                        <span className="ptf-actions">
                          <button className="btn btn-approve btn-sm" disabled={action.busy} onClick={() => approve(() => hub.decideRenewal(r.id, { outcome: "approved" }))}>
                            Renew
                          </button>
                          <button className="btn btn-secondary btn-sm" onClick={() => setRejecting({ kind: "renewals", id: r.id })}>
                            Refuse
                          </button>
                        </span>
                      ) : (
                        r.reason ?? (r.newCredentialId ? <Mono>{r.newCredentialId}</Mono> : "—")
                      ),
                  },
                ]}
              />
            )}
          </QueryView>
        </Card>
      )}

      {tab === "changes" && (
        <Card>
          <p>Verify the change against the register. Approving it issues a new MembershipCredential with the updated claims and revokes the previous one.</p>
          <QueryView query={changes}>
            {(list) => (
              <Table<ChangeRequest>
                rows={list}
                rowKey={(c) => c.id}
                empty="No change is waiting."
                columns={[
                  { header: "Participant", cell: (c) => c.participantName },
                  { header: "New value", cell: (c) => describe(c.changes) },
                  { header: "Registered value", cell: (c) => describe(c.previous) },
                  { header: "Requested", cell: (c) => formatDate(c.requestedAt) },
                  { header: "Status", cell: (c) => <RequestBadge status={c.status} /> },
                  {
                    header: "Actions",
                    cell: (c) =>
                      c.status === "pending" ? (
                        <span className="ptf-actions">
                          <button className="btn btn-approve btn-sm" disabled={action.busy} onClick={() => approve(() => hub.decideChange(c.id, { outcome: "approved" }))}>
                            Verify and reissue
                          </button>
                          <button className="btn btn-secondary btn-sm" onClick={() => setRejecting({ kind: "changes", id: c.id })}>
                            Reject
                          </button>
                        </span>
                      ) : (
                        c.reason ?? "—"
                      ),
                  },
                ]}
              />
            )}
          </QueryView>
        </Card>
      )}

      {tab === "delegations" && (
        <Card>
          <Notice>
            Verify the delegator's signature and that both parties hold a valid MembershipCredential. The issuer does not assess whether the delegation is
            appropriate (delegation module).
          </Notice>
          <QueryView query={delegations}>
            {(list) => (
              <Table<Delegation>
                rows={list}
                rowKey={(d) => d.id}
                empty="No delegation request is waiting."
                columns={[
                  { header: "Delegator", cell: (d) => d.delegatorName },
                  { header: "Delegate", cell: (d) => d.delegateName },
                  {
                    header: "Scope",
                    cell: (d) =>
                      `${d.scope.actions.join(", ")} · ${d.scope.data.category ?? ""}${d.scope.data.offerings ? ` ${d.scope.data.offerings.join(", ")}` : ""} · ${d.scope.providers === "any" ? "any provider" : `${d.scope.providers.length} provider(s)`}`,
                  },
                  { header: "Until", cell: (d) => formatDate(d.validUntil) },
                  { header: "Status", cell: (d) => <Badge tone={d.status === "requested" ? "warning" : d.status === "active" ? "success" : "neutral"}>{d.status}</Badge> },
                  {
                    header: "Actions",
                    cell: (d) =>
                      d.status === "requested" ? (
                        <span className="ptf-actions">
                          <button className="btn btn-approve btn-sm" disabled={action.busy} onClick={() => approve(() => hub.decideDelegation(d.id, { outcome: "approved" }))}>
                            Issue
                          </button>
                          <button className="btn btn-secondary btn-sm" onClick={() => setRejecting({ kind: "delegations", id: d.id })}>
                            Reject
                          </button>
                        </span>
                      ) : (
                        d.reason ?? "—"
                      ),
                  },
                ]}
              />
            )}
          </QueryView>
        </Card>
      )}

      {rejecting && (
        <ReasonDialog
          title="Refuse the request"
          confirmLabel="Refuse"
          tone="danger"
          busy={action.busy}
          error={action.error}
          onClose={() => {
            action.clearError();
            setRejecting(null);
          }}
          onConfirm={async (reason) => {
            const decision = { outcome: "rejected" as const, reason };
            const fn =
              rejecting.kind === "renewals"
                ? () => hub.decideRenewal(rejecting.id, decision)
                : rejecting.kind === "changes"
                  ? () => hub.decideChange(rejecting.id, decision)
                  : () => hub.decideDelegation(rejecting.id, decision);
            if (await action.run(fn)) setRejecting(null);
          }}
        />
      )}
    </div>
  );
}
