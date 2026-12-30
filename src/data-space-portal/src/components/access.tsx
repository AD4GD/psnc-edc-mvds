import { useState } from "react";
import { useAction, useHub, usePagedQuery, type Action } from "../api/apiContext";
import type { AccessAuthorization, AccessAuthorizationStatus, AccessMechanism, AccessQuery, AccessRequest, OfferingScope } from "../api/types";
import { useProfile } from "../profile/profileContext";
import { RequestBadge } from "./badges";
import { dateInputToIso, formatDate, todayPlusDays } from "./format";
import { scopeText } from "./offeringScope";
import { ParticipantPicker, type PickerOption } from "./ParticipantPicker";
import { searchOthers } from "./searchParticipants";
import { PagedTable, type Column } from "./Table";
import { Badge, Card, ErrorText, Field, KeyValues, Modal, Radio, ReasonDialog, Timing, type Tone } from "./ui";

const AUTHORIZATION_STATUS: Record<AccessAuthorizationStatus, { label: string; tone: Tone }> = {
  pendingEffect: { label: "taking effect", tone: "warning" },
  active: { label: "in force", tone: "success" },
  withdrawn: { label: "withdrawn", tone: "neutral" },
  revoked: { label: "revoked", tone: "danger" },
  expired: { label: "expired", tone: "neutral" },
};

const CONFIRM_LABEL: Record<Exclude<AccessMechanism, "credential">, string> = {
  policy: "Confirm the offer is published",
  registry: "Confirm the registry entry",
};

const WITHDRAWAL_EFFECT: Record<AccessMechanism, string> = {
  policy: "The provider's policy management removes the offers published for the holder.",
  registry: "The provider's authorization registry records the authorization as withdrawn.",
  credential: "The issuer revokes the AccessAuthorizationCredential.",
};

export function AuthorizationBadge({ status }: { status: AccessAuthorizationStatus }) {
  return <Badge tone={AUTHORIZATION_STATUS[status].tone}>{AUTHORIZATION_STATUS[status].label}</Badge>;
}

function splitList(value: string): string[] {
  return value
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

function isEmpty(data: OfferingScope): boolean {
  return "offerings" in data && data.offerings.length === 0;
}

/** Chooses the scope of an approval or a grant within the requested or original one. */
function ScopeFields({ within, value, onChange }: { within: OfferingScope; value: OfferingScope; onChange: (data: OfferingScope) => void }) {
  const [named, setNamed] = useState("");
  if ("offerings" in within) {
    const chosen = "offerings" in value ? value.offerings : [];
    const toggle = (o: string) => onChange({ offerings: chosen.includes(o) ? chosen.filter((x) => x !== o) : [...chosen, o] });
    return (
      <Field label="Offerings" required>
        {within.offerings.map((o) => (
          <label key={o} className="ptf-check">
            <input type="checkbox" checked={chosen.includes(o)} onChange={() => toggle(o)} />
            <span>{o}</span>
          </label>
        ))}
      </Field>
    );
  }
  const all = "allOfferings" in value;
  return (
    <>
      <Radio name="narrower-scope" checked={all} onChange={() => onChange({ allOfferings: true })} label="All offerings available on request" />
      <Radio name="narrower-scope" checked={!all} onChange={() => onChange({ offerings: splitList(named) })} label="Only some offerings" />
      {!all && (
        <Field label="Offerings" required hint="Comma-separated dataset identifiers of offerings available on request.">
          <input
            value={named}
            onChange={(e) => {
              setNamed(e.target.value);
              onChange({ offerings: splitList(e.target.value) });
            }}
          />
        </Field>
      )}
    </>
  );
}

/** The consumer's request for one offering, or for all offerings of its provider that are available on request. */
export function RequestAccessDialog({
  provider,
  datasetId,
  action,
  onClose,
}: {
  provider: { name: string; did: string };
  datasetId: string;
  action: Action;
  onClose: () => void;
}) {
  const hub = useHub();
  const profile = useProfile();
  const maxDays = profile.timing.authorizationValidity.value * 30;
  const [latest] = useState(() => todayPlusDays(maxDays));
  const [all, setAll] = useState(false);
  const [purpose, setPurpose] = useState("");
  const [until, setUntil] = useState(latest);

  const submit = async () => {
    const data: OfferingScope = all ? { allOfferings: true } : { offerings: [datasetId] };
    if (await action.run(() => hub.requestAccess({ providerDid: provider.did, data, purpose: purpose.trim(), validUntil: dateInputToIso(until) }))) onClose();
  };

  return (
    <Modal
      title="Request access"
      onClose={onClose}
      actions={
        <>
          <button className="btn btn-secondary" onClick={onClose} disabled={action.busy}>
            Cancel
          </button>
          <button className="btn btn-primary" disabled={action.busy || !purpose.trim() || !until} onClick={submit}>
            {action.busy ? "Sending…" : "Send the request"}
          </button>
        </>
      }
    >
      <div className="ptf-modal-description">
        The hub forwards the request to {provider.name}, which approves or rejects it. You are informed of an approval once it has taken effect, so that your
        connector can negotiate at once.
      </div>
      <div className="ptf-stack">
        <Radio name="scope" checked={!all} onChange={() => setAll(false)} label="This offering" hint={datasetId} />
        <Radio
          name="scope"
          checked={all}
          onChange={() => setAll(true)}
          label={`All offerings of ${provider.name} available on request`}
          hint="Includes offerings the provider adds later."
        />
        <Field label="Intended purpose" required info="The provider decides on the basis of this statement and may bind you to a purpose in its approval.">
          <textarea rows={3} value={purpose} onChange={(e) => setPurpose(e.target.value)} />
        </Field>
        <Field label="Until" required hint={<>At most <Timing value={profile.timing.authorizationValidity} />.</>}>
          <input type="date" max={latest} value={until} onChange={(e) => setUntil(e.target.value)} />
        </Field>
      </div>
      <ErrorText error={action.error} />
    </Modal>
  );
}

/** The provider's approval, with the requested or a narrower scope and period. */
export function ApproveAccessDialog({ request, action, onClose }: { request: AccessRequest; action: Action; onClose: () => void }) {
  const hub = useHub();
  const profile = useProfile();
  const latest = request.validUntil.slice(0, 10);
  const [data, setData] = useState<OfferingScope>(request.data);
  const [mayPassOn, setMayPassOn] = useState(false);
  const [until, setUntil] = useState(latest);
  const [purpose, setPurpose] = useState("");

  const submit = async () => {
    const body = { outcome: "approved" as const, data, validUntil: dateInputToIso(until), purpose: purpose.trim() || undefined, mayPassOn: mayPassOn || undefined };
    if (await action.run(() => hub.decideAccessRequest(request.id, body))) onClose();
  };

  return (
    <Modal
      title={`Approve the request of ${request.consumerName}`}
      onClose={onClose}
      actions={
        <>
          <button className="btn btn-secondary" onClick={onClose} disabled={action.busy}>
            Cancel
          </button>
          <button className="btn btn-approve" disabled={action.busy || isEmpty(data) || !until} onClick={submit}>
            {action.busy ? "Approving…" : "Approve"}
          </button>
        </>
      }
    >
      <div className="ptf-modal-description">
        You may grant the requested or a narrower scope and period. The approval takes effect through the provider's mechanism, and the consumer is informed
        only then.
      </div>
      <div className="ptf-stack">
        <ScopeFields within={request.data} value={data} onChange={setData} />
        <Field label="Valid until" required hint="At most until the end of the requested period.">
          <input type="date" max={latest} value={until} onChange={(e) => setUntil(e.target.value)} />
        </Field>
        <Field
          label="Purpose of use"
          info="A purpose stated here binds the consumer as a usage term in every agreement based on the authorization (12.3). Leave it empty to state none."
          hint={
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => setPurpose(request.purpose)}>
              Use the purpose the consumer stated
            </button>
          }
        >
          <textarea rows={3} value={purpose} onChange={(e) => setPurpose(e.target.value)} />
        </Field>
        {profile.accessAuthorization.passingOn && (
          <label className="ptf-check">
            <input type="checkbox" checked={mayPassOn} onChange={(e) => setMayPassOn(e.target.checked)} />
            <span>
              <strong>The consumer may pass the authorization on</strong>
              <br />
              <span className="ptf-muted">
                It can then admit other participants without a new decision of the provider, within the same offerings, purpose and period. They cannot pass it
                on further, and the provider may withdraw each authorization at any time.
              </span>
            </span>
          </label>
        )}
      </div>
      <ErrorText error={action.error} />
    </Modal>
  );
}

/** The holder admits another participant, within the authorization it holds. */
export function PassOnDialog({ original, action, onClose }: { original: AccessAuthorization; action: Action; onClose: () => void }) {
  const hub = useHub();
  const latest = original.validUntil.slice(0, 10);
  const [recipient, setRecipient] = useState<PickerOption | null>(null);
  const [data, setData] = useState<OfferingScope>(original.data);
  const [until, setUntil] = useState(latest);
  const [purpose, setPurpose] = useState("");

  const submit = async () => {
    if (!recipient) return;
    const body = { recipientDid: recipient.value, data, validUntil: dateInputToIso(until), purpose: purpose.trim() || undefined };
    if (await action.run(() => hub.passOnAccessAuthorization(original.id, body))) onClose();
  };

  return (
    <Modal
      title="Pass the authorization on"
      onClose={onClose}
      actions={
        <>
          <button className="btn btn-secondary" onClick={onClose} disabled={action.busy}>
            Cancel
          </button>
          <button className="btn btn-primary" disabled={action.busy || !recipient || isEmpty(data) || !until} onClick={submit}>
            {action.busy ? "Granting…" : "Grant access"}
          </button>
        </>
      }
    >
      <div className="ptf-modal-description">
        The participant you admit receives an authorization of its own for the offerings of {original.providerName}, which it cannot pass on further. It ends
        together with yours. You are liable for the grant and keep it as evidence.
      </div>
      <div className="ptf-stack">
        <Field label="Participant" required>
          <ParticipantPicker value={recipient} onChange={setRecipient} search={searchOthers(original.consumerId, original.providerId)} />
        </Field>
        <ScopeFields within={original.data} value={data} onChange={setData} />
        <Field label="Valid until" required hint="At most until the end of your authorization.">
          <input type="date" max={latest} value={until} onChange={(e) => setUntil(e.target.value)} />
        </Field>
        {original.purpose ? (
          <KeyValues rows={[["Purpose of use", original.purpose]]} />
        ) : (
          <Field label="Purpose of use" info="A purpose stated here binds the admitted participant as a usage term (12.3). Leave it empty to state none.">
            <textarea rows={3} value={purpose} onChange={(e) => setPurpose(e.target.value)} />
          </Field>
        )}
      </div>
      <ErrorText error={action.error} />
    </Modal>
  );
}

export function RejectAccessDialog({ request, action, onClose }: { request: AccessRequest; action: Action; onClose: () => void }) {
  const hub = useHub();
  return (
    <ReasonDialog
      title={`Reject the request of ${request.consumerName}`}
      description="The consumer is informed of the rejection. Stating the reason is recommended."
      confirmLabel="Reject"
      tone="danger"
      optional
      busy={action.busy}
      error={action.error}
      onClose={onClose}
      onConfirm={async (reason) => {
        if (await action.run(() => hub.decideAccessRequest(request.id, { outcome: "rejected", reason: reason || undefined }))) onClose();
      }}
    />
  );
}

export function WithdrawAuthorizationDialog({ authorization, action, onClose }: { authorization: AccessAuthorization; action: Action; onClose: () => void }) {
  const hub = useHub();
  return (
    <ReasonDialog
      title={`Withdraw the authorization of ${authorization.consumerName}`}
      description={`${WITHDRAWAL_EFFECT[authorization.mechanism]} The agreements concluded on its basis end at once, and the provider's connector refuses new transfers under them and terminates those still running.${authorization.mayPassOn ? " Every authorization passed on from it ends as well." : ""}`}
      confirmLabel="Withdraw"
      tone="danger"
      optional
      busy={action.busy}
      error={action.error}
      onClose={onClose}
      onConfirm={async (reason) => {
        if (await action.run(() => hub.withdrawAccessAuthorization(authorization.id, { reason: reason || undefined }))) onClose();
      }}
    />
  );
}

type Dialog = { kind: "approve" | "reject"; request: AccessRequest } | { kind: "withdraw"; authorization: AccessAuthorization } | null;

/** The requests a provider decides and the authorizations it granted; `decide` adds the provider's actions. */
export function ProviderAccess({ filter, decide, showProvider }: { filter: AccessQuery; decide: boolean; showProvider: boolean }) {
  const hub = useHub();
  const profile = useProfile();
  const action = useAction();
  const [dialog, setDialog] = useState<Dialog>(null);
  const key = JSON.stringify(filter);
  const requests = usePagedQuery((h, range) => h.listAccessRequests({ ...filter, ...range }), [key]);
  const authorizations = usePagedQuery((h, range) => h.listAccessAuthorizations({ ...filter, ...range }), [key]);
  const close = () => {
    action.clearError();
    setDialog(null);
  };
  const provider: Column<AccessRequest | AccessAuthorization>[] = showProvider ? [{ header: "Member", cell: (x) => x.providerName }] : [];

  return (
    <>
      <ErrorText error={dialog ? null : action.error} />
      <Card title="Requests">
        <PagedTable<AccessRequest>
          query={requests}
          rowKey={(r) => r.id}
          empty="No request has been received."
          columns={[
            ...provider,
            { header: "Consumer", cell: (r) => r.consumerName },
            { header: "Offerings", cell: (r) => scopeText(r.data) },
            { header: "Intended purpose", cell: (r) => r.purpose },
            { header: "Until", cell: (r) => formatDate(r.validUntil) },
            { header: "Requested", cell: (r) => formatDate(r.requestedAt) },
            { header: "Status", cell: (r) => <RequestBadge status={r.status} /> },
            { header: "Reason", cell: (r) => r.reason ?? "—" },
            ...(decide
              ? [
                  {
                    header: "Actions",
                    cell: (r: AccessRequest) =>
                      r.status === "pending" && (
                        <span className="ptf-actions">
                          <button className="btn btn-approve btn-sm" onClick={() => setDialog({ kind: "approve", request: r })}>
                            Approve
                          </button>
                          <button className="btn btn-secondary btn-sm" onClick={() => setDialog({ kind: "reject", request: r })}>
                            Reject
                          </button>
                        </span>
                      ),
                  },
                ]
              : []),
          ]}
        />
      </Card>
      <Card title="Authorizations granted">
        <PagedTable<AccessAuthorization>
          query={authorizations}
          rowKey={(a) => a.id}
          empty="No authorization has been granted."
          columns={[
            ...provider,
            { header: "Holder", cell: (a) => a.consumerName },
            { header: "Offerings", cell: (a) => scopeText(a.data) },
            { header: "Purpose of use", cell: (a) => a.purpose ?? "—" },
            ...(profile.accessAuthorization.passingOn
              ? [
                  { header: "May pass on", cell: (a: AccessAuthorization) => (a.mayPassOn ? "Yes" : "No") },
                  { header: "Passed on by", cell: (a: AccessAuthorization) => a.passedOnBy?.name ?? "—" },
                ]
              : []),
            { header: "Valid until", cell: (a) => formatDate(a.validUntil) },
            { header: "Status", cell: (a) => <AuthorizationBadge status={a.status} /> },
            { header: "Reason", cell: (a) => a.reason ?? "—" },
            ...(decide
              ? [
                  {
                    header: "Actions",
                    cell: (a: AccessAuthorization) =>
                      (a.status === "active" || a.status === "pendingEffect") && (
                        <span className="ptf-actions">
                          {a.status === "pendingEffect" && a.mechanism !== "credential" && (
                            <button className="btn btn-approve btn-sm" disabled={action.busy} onClick={() => action.run(() => hub.confirmAccessAuthorization(a.id))}>
                              {CONFIRM_LABEL[a.mechanism]}
                            </button>
                          )}
                          <button className="btn btn-secondary btn-sm" onClick={() => setDialog({ kind: "withdraw", authorization: a })}>
                            Withdraw
                          </button>
                        </span>
                      ),
                  },
                ]
              : []),
          ]}
        />
      </Card>
      {dialog?.kind === "approve" && <ApproveAccessDialog request={dialog.request} action={action} onClose={close} />}
      {dialog?.kind === "reject" && <RejectAccessDialog request={dialog.request} action={action} onClose={close} />}
      {dialog?.kind === "withdraw" && <WithdrawAuthorizationDialog authorization={dialog.authorization} action={action} onClose={close} />}
    </>
  );
}
