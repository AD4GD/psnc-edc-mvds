import { useState } from "react";
import { useAction, useHub, useQuery } from "../../api/apiContext";
import type { Credential, CredentialStatus } from "../../api/types";
import { useSession } from "../../auth/authContext";
import { CredentialStatusBadge } from "../../components/badges";
import { CredentialCard } from "../../components/CredentialCard";
import { formatDate } from "../../components/format";
import { Table } from "../../components/Table";
import { Card, ErrorText, Modal, Mono, PageHeader, QueryView, ReasonDialog, Timing } from "../../components/ui";
import { useProfile } from "../../profile/profileContext";

type Dialog = { kind: "revoke" | "suspend" | "emergency" | "reinstate"; credential: Credential } | null;

export function IssuedCredentialsPage() {
  const session = useSession();
  const profile = useProfile();
  const hub = useHub();
  const action = useAction();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState<"" | CredentialStatus>("");
  const [type, setType] = useState("");
  const [dialog, setDialog] = useState<Dialog>(null);
  const [viewing, setViewing] = useState<Credential | null>(null);
  const issuerId = session?.issuerId ?? "";
  const credentials = useQuery(
    (h) => h.listCredentials({ issuerId, q: q || undefined, status: status ? [status] : undefined, type: type || undefined }),
    [issuerId, q, status, type],
  );

  const close = () => {
    action.clearError();
    setDialog(null);
  };

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Issued credentials"
        subtitle="Credentials issued by your issuer service, with their entries in the status lists. Revocation is permanent; a suspension can be lifted."
        section="10.6"
      />
      <p className="ptf-muted">
        Update the status list within <Timing value={profile.timing.statusUpdate} /> of a decision, and within <Timing value={profile.timing.emergencySuspension} /> of an
        emergency suspension. Suspending a participant as a measure is done by the admission function and suspends all its credentials.
      </p>
      <div className="ptf-filters">
        <input className="ptf-input" placeholder="Search by holder or DID" value={q} onChange={(e) => setQ(e.target.value)} />
        <select className="ptf-input" value={status} onChange={(e) => setStatus(e.target.value as "" | CredentialStatus)}>
          <option value="">All statuses</option>
          <option value="valid">Valid</option>
          <option value="suspended">Suspended</option>
          <option value="revoked">Revoked</option>
          <option value="expired">Expired</option>
        </select>
        <select className="ptf-input" value={type} onChange={(e) => setType(e.target.value)}>
          <option value="">All types</option>
          <option value="MembershipCredential">MembershipCredential</option>
          <option value="FederatedCatalogCredential">FederatedCatalogCredential</option>
          {profile.acceptedCredentials.map((c) => (
            <option key={c.type} value={c.type}>
              {c.type}
            </option>
          ))}
          {profile.delegation.enabled && <option value="DelegationCredential">DelegationCredential</option>}
        </select>
      </div>
      <ErrorText error={dialog ? null : action.error} />
      <Card>
        <QueryView query={credentials}>
          {(page) => (
            <Table<Credential>
              rows={page.items}
              rowKey={(c) => c.id}
              onRowClick={setViewing}
              empty="No credential matches the filter."
              columns={[
                {
                  header: "Holder",
                  cell: (c) => (
                    <>
                      {c.holderName}
                      <span className="ptf-cell-sub">
                        <Mono>{c.holderDid}</Mono>
                      </span>
                    </>
                  ),
                },
                { header: "Type", cell: (c) => c.type },
                { header: "Valid", cell: (c) => `${formatDate(c.validFrom)} – ${formatDate(c.validUntil)}` },
                { header: "Status", cell: (c) => <><CredentialStatusBadge credential={c} />{c.statusReason && <span className="ptf-cell-sub">{c.statusReason}</span>}</> },
                { header: "Index", cell: (c) => c.statusEntries[0]?.index ?? "—" },
                {
                  header: "Actions",
                  cell: (c) => (
                    <span className="ptf-actions" onClick={(e) => e.stopPropagation()}>
                      {c.status === "valid" && (
                        <>
                          <button className="btn btn-secondary btn-sm" onClick={() => setDialog({ kind: "suspend", credential: c })}>
                            Suspend
                          </button>
                          <button className="btn btn-secondary btn-sm" onClick={() => setDialog({ kind: "emergency", credential: c })}>
                            Emergency suspension
                          </button>
                        </>
                      )}
                      {c.status === "suspended" && (
                        <button className="btn btn-secondary btn-sm" onClick={() => setDialog({ kind: "reinstate", credential: c })}>
                          Reinstate
                        </button>
                      )}
                      {(c.status === "valid" || c.status === "suspended") && (
                        <button className="btn btn-danger btn-sm" onClick={() => setDialog({ kind: "revoke", credential: c })}>
                          Revoke
                        </button>
                      )}
                    </span>
                  ),
                },
              ]}
            />
          )}
        </QueryView>
      </Card>

      {dialog && (
        <ReasonDialog
          title={
            dialog.kind === "revoke"
              ? `Revoke the ${dialog.credential.type} of ${dialog.credential.holderName}`
              : dialog.kind === "reinstate"
                ? `Reinstate the ${dialog.credential.type} of ${dialog.credential.holderName}`
                : `Suspend the ${dialog.credential.type} of ${dialog.credential.holderName}`
          }
          description={
            dialog.kind === "revoke"
              ? "Revocation is permanent. Verifiers reject the credential once they read the status list."
              : dialog.kind === "emergency"
                ? "Use an emergency suspension after a key compromise or an incident that endangers others."
                : undefined
          }
          confirmLabel={dialog.kind === "revoke" ? "Revoke" : dialog.kind === "reinstate" ? "Reinstate" : "Suspend"}
          tone={dialog.kind === "reinstate" ? "primary" : "danger"}
          optional={dialog.kind === "reinstate"}
          busy={action.busy}
          error={action.error}
          onClose={close}
          onConfirm={async (reason) => {
            const id = dialog.credential.id;
            const fn =
              dialog.kind === "revoke"
                ? () => hub.revokeCredential(id, { reason })
                : dialog.kind === "reinstate"
                  ? () => hub.reinstateCredential(id, { reason })
                  : () => hub.suspendCredential(id, { reason, emergency: dialog.kind === "emergency" });
            if (await action.run(fn)) setDialog(null);
          }}
        />
      )}
      {viewing && (
        <Modal title="Credential" wide onClose={() => setViewing(null)}>
          <CredentialCard credential={viewing} />
        </Modal>
      )}
    </div>
  );
}
