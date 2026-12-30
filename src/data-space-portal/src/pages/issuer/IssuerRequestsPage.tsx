import { useState } from "react";
import { useAction, useHub, usePagedQuery, useQuery, type Action } from "../../api/apiContext";
import type { ChangeRequest, Credential, Delegation } from "../../api/types";
import { RequestBadge } from "../../components/badges";
import { delegationScopeColumns } from "../../components/delegationColumns";
import { changeRows, formatDate, relativeDays, type ChangeRow } from "../../components/format";
import { Pager } from "../../components/Pager";
import { RenewDialog } from "../../components/RenewDialog";
import { PagedTable, Table } from "../../components/Table";
import { Badge, Card, ErrorText, Mono, Notice, PageHeader, QueryView, ReasonDialog, Tabs } from "../../components/ui";
import { useProfile } from "../../profile/profileContext";

type Tab = "renewals" | "changes" | "delegations";
type Rejecting = { kind: Exclude<Tab, "renewals">; id: string } | null;

interface RequestListProps {
  pendingOnly: boolean;
  action: Action;
  onReject: (id: string) => void;
}

function Renewals({ action }: { action: Action }) {
  const [renewing, setRenewing] = useState<Credential | null>(null);
  const due = usePagedQuery((h, range) => h.listCredentials({ renewalDue: true, ...range }), []);
  return (
    <Card>
      <p>
        Renew each credential before it expires; the participant takes no step (10.4). Before a renewal, consult the register again to confirm that the
        organisation exists and that its registered data is unchanged. The renewal repeats the conformance test of its connector (4.2). A credential is renewed only when both succeed.
      </p>
      <PagedTable<Credential>
        query={due}
        rowKey={(c) => c.id}
        empty="No credential is due for renewal."
        columns={[
          { header: "Participant", cell: (c) => c.holderName },
          { header: "Credential", cell: (c) => c.type },
          { header: "Credential ID", cell: (c) => <Mono>{c.id}</Mono> },
          { header: "Expires", cell: (c) => formatDate(c.validUntil) },
          { header: "In", cell: (c) => relativeDays(c.validUntil) },
          {
            header: "Actions",
            cell: (c) => (
              <button className="btn btn-approve btn-sm" disabled={action.busy} onClick={() => setRenewing(c)}>
                Renew
              </button>
            ),
          },
        ]}
      />
      {renewing && <RenewDialog credential={renewing} action={action} onClose={() => setRenewing(null)} />}
    </Card>
  );
}

function Changes({ pendingOnly, action, onReject }: RequestListProps) {
  const hub = useHub();
  const changes = usePagedQuery((h, range) => h.listChangeRequests({ status: pendingOnly ? "pending" : undefined, ...range }), [pendingOnly]);
  return (
    <Card>
      <p>Verify the change against the register. Approving it issues a new MembershipCredential with the updated claims and revokes the previous one.</p>
      <QueryView query={changes}>
        {(page) => {
          // A request takes one row per changed field, so the rows of a page of requests are shown together.
          const rows = changeRows(page.items);
          return (
            <>
              <Table<ChangeRow<ChangeRequest>>
                rows={rows}
                pageSize={rows.length}
                busy={changes.loading}
                rowKey={(row) => row.key}
                empty="No change is waiting."
                columns={[
                  { header: "Participant", cell: ({ request }) => request.participantName },
                  { header: "Field", cell: (row) => row.field },
                  { header: "New value", cell: (row) => row.value },
                  { header: "Registered value", cell: (row) => row.previous },
                  { header: "Requested", cell: ({ request }) => formatDate(request.requestedAt) },
                  { header: "Status", cell: ({ request }) => <RequestBadge status={request.status} /> },
                  { header: "Reason", cell: ({ request }) => request.reason ?? "—" },
                  {
                    header: "Actions",
                    cell: ({ request, first }) =>
                      first &&
                      request.status === "pending" && (
                        <span className="ptf-actions">
                          <button
                            className="btn btn-approve btn-sm"
                            disabled={action.busy}
                            onClick={() => action.run(() => hub.decideChange(request.id, { outcome: "approved" }))}
                          >
                            Verify and reissue
                          </button>
                          <button className="btn btn-secondary btn-sm" onClick={() => onReject(request.id)}>
                            Reject
                          </button>
                        </span>
                      ),
                  },
                ]}
              />
              <Pager offset={changes.offset} limit={changes.limit} total={page.total} onChange={changes.setOffset} />
            </>
          );
        }}
      </QueryView>
    </Card>
  );
}

function Delegations({ pendingOnly, action, onReject }: RequestListProps) {
  const hub = useHub();
  const delegations = usePagedQuery((h, range) => h.listDelegations({ status: pendingOnly ? "requested" : undefined, ...range }), [pendingOnly]);
  return (
    <Card>
      <Notice>
        Verify the delegator's signature and that both parties hold a valid MembershipCredential. The issuer does not assess whether the delegation is
        appropriate (delegation module).
      </Notice>
      <PagedTable<Delegation>
        query={delegations}
        rowKey={(d) => d.id}
        empty="No delegation request is waiting."
        columns={[
          { header: "Delegator", cell: (d) => d.delegatorName },
          { header: "Delegate", cell: (d) => d.delegateName },
          ...delegationScopeColumns,
          { header: "Until", cell: (d) => formatDate(d.validUntil) },
          { header: "Status", cell: (d) => <Badge tone={d.status === "requested" ? "warning" : d.status === "active" ? "success" : "neutral"}>{d.status}</Badge> },
          { header: "Reason", cell: (d) => d.reason ?? "—" },
          {
            header: "Actions",
            cell: (d) =>
              d.status === "requested" && (
                <span className="ptf-actions">
                  <button
                    className="btn btn-approve btn-sm"
                    disabled={action.busy}
                    onClick={() => action.run(() => hub.decideDelegation(d.id, { outcome: "approved" }))}
                  >
                    Issue
                  </button>
                  <button className="btn btn-secondary btn-sm" onClick={() => onReject(d.id)}>
                    Reject
                  </button>
                </span>
              ),
          },
        ]}
      />
    </Card>
  );
}

export function IssuerRequestsPage() {
  const profile = useProfile();
  const hub = useHub();
  const action = useAction();
  const [tab, setTab] = useState<Tab>("renewals");
  const [pendingOnly, setPendingOnly] = useState(true);
  const [rejecting, setRejecting] = useState<Rejecting>(null);
  const renewalsDue = useQuery((h) => h.listCredentials({ renewalDue: true, limit: 1 }), []);
  const pendingChanges = useQuery((h) => h.listChangeRequests({ status: "pending", limit: 1 }), []);
  const requestedDelegations = useQuery((h) => h.listDelegations({ status: "requested", limit: 1 }), []);

  const count = (n?: number) => (n ? ` (${n})` : "");

  return (
    <div className="page ptf-wide">
      <PageHeader title="Requests" subtitle="Renewals due, changes of registered data and delegation requests waiting for the issuer." />
      <Tabs<Tab>
        tabs={[
          { key: "renewals", label: `Renewals due${count(renewalsDue.data?.total)}` },
          { key: "changes", label: `Registered data${count(pendingChanges.data?.total)}` },
          ...(profile.delegation.enabled ? [{ key: "delegations" as const, label: `Delegations${count(requestedDelegations.data?.total)}` }] : []),
        ]}
        active={tab}
        onChange={setTab}
      />
      {tab !== "renewals" && (
        <label className="ptf-check" style={{ marginBottom: 12 }}>
          <input type="checkbox" checked={pendingOnly} onChange={(e) => setPendingOnly(e.target.checked)} />
          <span>Show pending requests only</span>
        </label>
      )}
      <ErrorText error={rejecting || tab === "renewals" ? null : action.error} />

      {tab === "renewals" && <Renewals action={action} />}
      {tab === "changes" && <Changes pendingOnly={pendingOnly} action={action} onReject={(id) => setRejecting({ kind: "changes", id })} />}
      {tab === "delegations" && <Delegations pendingOnly={pendingOnly} action={action} onReject={(id) => setRejecting({ kind: "delegations", id })} />}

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
            const fn = rejecting.kind === "changes" ? () => hub.decideChange(rejecting.id, decision) : () => hub.decideDelegation(rejecting.id, decision);
            if (await action.run(fn)) setRejecting(null);
          }}
        />
      )}
    </div>
  );
}
