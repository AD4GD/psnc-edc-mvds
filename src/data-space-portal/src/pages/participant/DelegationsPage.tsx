import { useState } from "react";
import { useAction, useHub, useQuery } from "../../api/apiContext";
import type { Delegation, DelegationAction } from "../../api/types";
import { useMock } from "../../auth/authContext";
import { dateInputToIso, formatDate, todayPlusDays } from "../../components/format";
import { Table } from "../../components/Table";
import { Badge, Card, ErrorText, Field, Mono, Notice, PageHeader, QueryView, Tabs, Timing, type Tone } from "../../components/ui";
import { useProfile } from "../../profile/profileContext";
import { useOwnParticipant } from "./useOwnParticipant";

const STATUS_TONES: Record<Delegation["status"], Tone> = {
  requested: "warning",
  active: "success",
  rejected: "danger",
  revoked: "neutral",
  expired: "neutral",
};

function scopeText(d: Delegation): string {
  const providers = d.scope.providers === "any" ? "any provider" : `${d.scope.providers.length} provider(s)`;
  const data = [d.scope.data.category && `category ${d.scope.data.category}`, d.scope.data.offerings?.length && `${d.scope.data.offerings.length} offering(s)`]
    .filter(Boolean)
    .join(", ");
  return `${d.scope.actions.join(" and ")} · ${data} · ${providers}`;
}

function RequestForm({ ownId }: { ownId: string }) {
  const hub = useHub();
  const mock = useMock();
  const profile = useProfile();
  const action = useAction();
  const directory = useQuery((h) => h.listDirectory(), []);
  const others = (directory.data?.items ?? []).filter((e) => e.participantId !== ownId);
  const maxDays = profile.timing.delegationValidity.value * 30;
  const [latest] = useState(() => todayPlusDays(maxDays));
  const [delegate, setDelegate] = useState("");
  const [onBehalfOf, setOnBehalfOf] = useState("");
  const [anyProvider, setAnyProvider] = useState(true);
  const [providers, setProviders] = useState<string[]>([]);
  const [category, setCategory] = useState(profile.delegation.categories[0] ?? "");
  const [offerings, setOfferings] = useState("");
  const [transfer, setTransfer] = useState(false);
  const [until, setUntil] = useState(latest);
  const [signature, setSignature] = useState("");

  const submit = async () => {
    const actions: DelegationAction[] = transfer ? ["read", "transfer"] : ["read"];
    const offeringList = offerings.split(",").map((s) => s.trim()).filter(Boolean);
    const ok = await action.run(() =>
      hub.requestDelegation({
        delegateDid: delegate,
        onBehalfOf: onBehalfOf.trim() || undefined,
        scope: { providers: anyProvider ? "any" : providers, data: { category: category || undefined, offerings: offeringList.length ? offeringList : undefined }, actions },
        validUntil: dateInputToIso(until),
        signature: signature.trim(),
      }),
    );
    if (ok) {
      setSignature("");
      setDelegate("");
    }
  };

  return (
    <Card title="Request a delegation">
      <p>
        The issuer verifies your signature and that both of you hold a valid MembershipCredential, then issues a DelegationCredential into the delegate's
        wallet. It does not assess whether the delegation is appropriate. A delegate cannot delegate further.
      </p>
      <div className="ptf-form-grid">
        <Field label="Delegate">
          <select value={delegate} onChange={(e) => setDelegate(e.target.value)}>
            <option value="">Select a participant…</option>
            {others.map((e) => (
              <option key={e.did} value={e.did}>
                {e.name}
              </option>
            ))}
          </select>
        </Field>
        <Field label="On behalf of (optional)" hint="A reference only you can resolve, never personal data.">
          <input value={onBehalfOf} onChange={(e) => setOnBehalfOf(e.target.value)} placeholder="member-7f3a91" />
        </Field>
        <Field label="Data category">
          <select value={category} onChange={(e) => setCategory(e.target.value)}>
            <option value="">None</option>
            {profile.delegation.categories.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Offerings (optional)" hint="Comma-separated offering identifiers.">
          <input value={offerings} onChange={(e) => setOfferings(e.target.value)} />
        </Field>
        <Field label="Valid until" hint={<>At most <Timing value={profile.timing.delegationValidity} />.</>}>
          <input type="date" max={latest} value={until} onChange={(e) => setUntil(e.target.value)} />
        </Field>
      </div>
      <div className="ptf-stack" style={{ marginTop: 12 }}>
        <label className="ptf-check">
          <input type="checkbox" checked={anyProvider} onChange={(e) => setAnyProvider(e.target.checked)} />
          <span>Any provider</span>
        </label>
        {!anyProvider && (
          <Field label="Providers">
            <select multiple size={5} value={providers} onChange={(e) => setProviders([...e.target.selectedOptions].map((o) => o.value))}>
              {others.map((e) => (
                <option key={e.did} value={e.did}>
                  {e.name}
                </option>
              ))}
            </select>
          </Field>
        )}
        <label className="ptf-check">
          <input type="checkbox" checked disabled />
          <span>Read</span>
        </label>
        <label className="ptf-check">
          <input type="checkbox" checked={transfer} onChange={(e) => setTransfer(e.target.checked)} />
          <span>Transfer</span>
        </label>
        <Field label="Signature of the request (JWS)" hint="Signed with a key from your DID document.">
          <textarea rows={3} value={signature} onChange={(e) => setSignature(e.target.value)} />
        </Field>
        {mock && (
          <div>
            <button className="btn btn-secondary btn-sm" onClick={() => setSignature("eyJhbGciOiJFZERTQSJ9.eyJkZWxlZ2F0aW9uIjoibW9jayJ9.bW9jay1zaWduYXR1cmU")}>
              Sign with a mock key
            </button>
          </div>
        )}
      </div>
      <ErrorText error={action.error} />
      <div style={{ marginTop: 12 }}>
        <button className="btn btn-primary" disabled={action.busy || !delegate || !signature.trim() || (!category && !offerings.trim())} onClick={submit}>
          Send the request to the issuer
        </button>
      </div>
    </Card>
  );
}

export function DelegationsPage() {
  const { id } = useOwnParticipant();
  const profile = useProfile();
  const hub = useHub();
  const action = useAction();
  const [tab, setTab] = useState<"granted" | "received">("granted");
  const delegations = useQuery((h) => h.listDelegations({ participantId: id }), [id]);

  if (!profile.delegation.enabled) {
    return (
      <div className="page">
        <PageHeader title="Delegations" />
        <Notice>The profile of this data space does not enable delegation.</Notice>
      </div>
    );
  }

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Delegations"
        subtitle="A delegation allows another participant to obtain data on your behalf. A provider accepts delegates only through the delegatedBy constraint in its policy."
        section="12.5, delegation module"
      />
      <Tabs
        tabs={[
          { key: "granted", label: "Granted by you" },
          { key: "received", label: "Received" },
        ]}
        active={tab}
        onChange={setTab}
      />
      <ErrorText error={action.error} />
      <Card>
        <QueryView query={delegations}>
          {(list) => {
            const rows = list.filter((d) => (tab === "granted" ? d.delegatorId === id : d.delegateId === id));
            return (
              <Table<Delegation>
                rows={rows}
                rowKey={(d) => d.id}
                empty={tab === "granted" ? "You have not granted a delegation." : "You have not received a delegation."}
                columns={[
                  {
                    header: tab === "granted" ? "Delegate" : "Delegator",
                    cell: (d) => (
                      <>
                        {tab === "granted" ? d.delegateName : d.delegatorName}
                        <span className="ptf-cell-sub">
                          <Mono>{tab === "granted" ? d.delegateDid : d.delegatorDid}</Mono>
                        </span>
                      </>
                    ),
                  },
                  { header: "Scope", cell: (d) => <>{scopeText(d)}{d.onBehalfOf && <span className="ptf-cell-sub">On behalf of {d.onBehalfOf}</span>}</> },
                  { header: "Valid until", cell: (d) => formatDate(d.validUntil) },
                  { header: "Status", cell: (d) => <><Badge tone={STATUS_TONES[d.status]}>{d.status}</Badge>{d.reason && <span className="ptf-cell-sub">{d.reason}</span>}</> },
                  {
                    header: "",
                    cell: (d) =>
                      tab === "granted" && (d.status === "active" || d.status === "requested") ? (
                        <button className="btn btn-secondary btn-sm" disabled={action.busy} onClick={() => action.run(() => hub.revokeDelegation(d.id))}>
                          Revoke
                        </button>
                      ) : null,
                  },
                ]}
              />
            );
          }}
        </QueryView>
      </Card>
      {tab === "granted" && <RequestForm ownId={id} />}
    </div>
  );
}
