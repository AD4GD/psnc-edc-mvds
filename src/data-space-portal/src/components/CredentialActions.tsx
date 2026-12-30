import { useState } from "react";
import { useAction, useHub } from "../api/apiContext";
import type { Credential } from "../api/types";
import { RenewDialog } from "./RenewDialog";
import { ReasonDialog } from "./ui";
import { daysUntil } from "./format";

type Kind = "renew" | "suspend" | "reinstate" | "revoke";

const LABELS: Record<Kind, string> = { renew: "Renew", suspend: "Suspend", reinstate: "Reinstate", revoke: "Revoke" };
const RENEWAL_DAYS = 30;

/** What the admission function may do with a credential that the governing authority issued (1.2). */
export function CredentialActions({ credential }: { credential: Credential }) {
  const hub = useHub();
  const action = useAction();
  const [open, setOpen] = useState<Kind | null>(null);
  const kinds: Kind[] =
    credential.status === "valid"
      ? [...(daysUntil(credential.validUntil) <= RENEWAL_DAYS ? (["renew"] as const) : []), "suspend", "revoke"]
      : credential.status === "suspended"
        ? ["reinstate", "revoke"]
        : [];

  const apply = (kind: Exclude<Kind, "renew">, reason: string) =>
    kind === "suspend"
      ? hub.suspendCredential(credential.id, { reason })
      : kind === "reinstate"
        ? hub.reinstateCredential(credential.id, { reason })
        : hub.revokeCredential(credential.id, { reason });

  return (
    <>
      <span className="ptf-actions">
        {kinds.map((kind) => (
          <button key={kind} className={`btn btn-sm ${kind === "revoke" ? "btn-danger" : "btn-secondary"}`} onClick={() => setOpen(kind)}>
            {LABELS[kind]}
          </button>
        ))}
      </span>
      {open === "renew" && <RenewDialog credential={credential} action={action} onClose={() => setOpen(null)} />}
      {open && open !== "renew" && (
        <ReasonDialog
          title={`${LABELS[open]} the ${credential.type} of ${credential.holderName}`}
          description={open === "revoke" ? "Revocation is permanent. Verifiers reject the credential once they read the status list." : undefined}
          confirmLabel={LABELS[open]}
          tone={open === "reinstate" ? "primary" : "danger"}
          optional={open === "reinstate"}
          busy={action.busy}
          error={action.error}
          onClose={() => {
            action.clearError();
            setOpen(null);
          }}
          onConfirm={async (reason) => {
            if (await action.run(() => apply(open, reason))) setOpen(null);
          }}
        />
      )}
    </>
  );
}
