import { useState } from "react";
import { useAction, useHub, usePagedQuery } from "../../api/apiContext";
import type { Delegation, NewDelegation } from "../../api/types";
import { useMock } from "../../auth/authContext";
import { delegationScopeColumns } from "../../components/delegationColumns";
import { dateInputToIso, formatDate, todayPlusDays } from "../../components/format";
import { ParticipantPicker, type PickerOption } from "../../components/ParticipantPicker";
import { searchOthers } from "../../components/searchParticipants";
import { PagedTable } from "../../components/Table";
import { Badge, Card, ErrorText, Field, Icon, Mono, Notice, PageHeader, Tabs, Timing, type Tone } from "../../components/ui";
import { useProfile } from "../../profile/profileContext";
import { useOwnParticipant } from "./useOwnParticipant";

const STATUS_TONES: Record<Delegation["status"], Tone> = {
  requested: "warning",
  active: "success",
  rejected: "danger",
  revoked: "neutral",
  expired: "neutral",
};

function RequestForm({ ownId, ownDid }: { ownId: string; ownDid: string }) {
  const hub = useHub();
  const mock = useMock();
  const profile = useProfile();
  const action = useAction();
  const search = searchOthers(ownId);
  const maxDays = profile.timing.delegationValidity.value * 30;
  const [latest] = useState(() => todayPlusDays(maxDays));
  const [delegate, setDelegate] = useState<PickerOption | null>(null);
  const [onBehalfOf, setOnBehalfOf] = useState("");
  const [anyProvider, setAnyProvider] = useState(true);
  const [providers, setProviders] = useState<PickerOption[]>([]);
  const [allOfferings, setAllOfferings] = useState(true);
  const [offerings, setOfferings] = useState("");
  const [transfer, setTransfer] = useState(false);
  const [until, setUntil] = useState(latest);
  const [signature, setSignature] = useState("");

  const addProvider = (option: PickerOption | null) => {
    if (option) setProviders((list) => (list.some((p) => p.value === option.value) ? list : [...list, option]));
  };

  const offeringList = offerings.split(",").map((s) => s.trim()).filter(Boolean);
  const terms: Omit<NewDelegation, "signature"> | null = delegate && {
    delegateDid: delegate.value,
    onBehalfOf: onBehalfOf.trim() || undefined,
    scope: {
      providers: anyProvider ? "any" : providers.map((p) => p.value),
      data: allOfferings ? { allOfferings: true } : { offerings: offeringList },
      actions: transfer ? ["read", "transfer"] : ["read"],
    },
    validUntil: dateInputToIso(until || latest),
  };
  const complete = terms && until && (anyProvider || providers.length) && (allOfferings || offeringList.length);

  const submit = async () => {
    if (!terms) return;
    const ok = await action.run(() => hub.requestDelegation({ ...terms, signature: signature.trim() }));
    if (ok) {
      setSignature("");
      setDelegate(null);
    }
  };

  return (
    <Card title="Request a delegation">
      <p>
        The issuer verifies your signature and that both of you hold a valid MembershipCredential, then issues a DelegationCredential into the delegate's
        wallet. It does not assess whether the delegation is appropriate. A delegate cannot delegate further.
      </p>
      <div className="ptf-form-grid ptf-form-grid-2">
        <Field label="Delegate" required info="The participant that may access data on your behalf, for example a service provider that processes it for you.">
          <ParticipantPicker value={delegate} onChange={setDelegate} search={search} />
        </Field>
        <Field label="Valid until" required hint={<>At most <Timing value={profile.timing.delegationValidity} />.</>}>
          <input type="date" max={latest} value={until} onChange={(e) => setUntil(e.target.value)} />
        </Field>
        <Field label="Data" required info="All offerings of the providers below, or only the offerings you name.">
          <select value={allOfferings ? "all" : "named"} onChange={(e) => setAllOfferings(e.target.value === "all")}>
            <option value="all">All offerings of the providers</option>
            <option value="named">Only the offerings named</option>
          </select>
        </Field>
        {!allOfferings && (
          <Field label="Offerings" required hint="Comma-separated dataset identifiers in the providers' catalogues.">
            <input value={offerings} onChange={(e) => setOfferings(e.target.value)} />
          </Field>
        )}
      </div>
      <div className="ptf-form-grid ptf-form-grid-2">
        <Field label="On behalf of" hint="A reference only you can resolve, never personal data.">
          <input value={onBehalfOf} onChange={(e) => setOnBehalfOf(e.target.value)} placeholder="member-7f3a91" />
        </Field>
      </div>
      <div className="ptf-stack" style={{ marginTop: 12 }}>
        <label className="ptf-check">
          <input type="checkbox" checked={anyProvider} onChange={(e) => setAnyProvider(e.target.checked)} />
          <span>Any provider</span>
        </label>
        {!anyProvider && (
          <Field label="Providers">
            <ParticipantPicker value={null} onChange={addProvider} search={search} />
            {providers.length > 0 && (
              <ul className="ptf-picked-list">
                {providers.map((p) => (
                  <li key={p.value}>
                    {p.label}
                    <button
                      type="button"
                      className="ptf-picker-clear"
                      aria-label={`Remove ${p.label}`}
                      onClick={() => setProviders((list) => list.filter((o) => o.value !== p.value))}
                    >
                      <Icon name="close" />
                    </button>
                  </li>
                ))}
              </ul>
            )}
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
        {complete && (
          <Field label="Request to sign" hint="Sign exactly this payload. A later change to the form requires a new signature.">
            <pre className="ptf-code">{JSON.stringify({ iss: ownDid, ...terms }, null, 2)}</pre>
          </Field>
        )}
        <Field
          label="Signature of the request (JWS)"
          required
          info="The issuer checks this signature before it issues the DelegationCredential, so the request must be signed by your organisation."
          hint="Signed with a key from your DID document, as a compact JWS (header.payload.signature).">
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
        <button className="btn btn-primary" disabled={action.busy || !complete || !signature.trim()} onClick={submit}>
          Send the request to the issuer
        </button>
      </div>
    </Card>
  );
}

export function DelegationsPage() {
  const { id, participant } = useOwnParticipant();
  const profile = useProfile();
  const hub = useHub();
  const action = useAction();
  const [tab, setTab] = useState<"granted" | "received">("granted");
  const granted = tab === "granted";
  const delegations = usePagedQuery((h, range) => h.listDelegations({ participantId: id, side: granted ? "delegator" : "delegate", ...range }), [id, granted]);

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
        <PagedTable<Delegation>
          query={delegations}
          rowKey={(d) => d.id}
          empty={granted ? "You have not granted a delegation." : "You have not received a delegation."}
          columns={[
            { header: granted ? "Delegate" : "Delegator", cell: (d) => (granted ? d.delegateName : d.delegatorName) },
            { header: "DID", cell: (d) => <Mono>{granted ? d.delegateDid : d.delegatorDid}</Mono> },
            ...delegationScopeColumns,
            { header: "Valid until", cell: (d) => formatDate(d.validUntil) },
            { header: "Status", cell: (d) => <Badge tone={STATUS_TONES[d.status]}>{d.status}</Badge> },
            { header: "Reason", cell: (d) => d.reason ?? "—" },
            {
              header: "",
              cell: (d) =>
                granted && (d.status === "active" || d.status === "requested") ? (
                  <button className="btn btn-secondary btn-sm" disabled={action.busy} onClick={() => action.run(() => hub.revokeDelegation(d.id))}>
                    Revoke
                  </button>
                ) : null,
            },
          ]}
        />
      </Card>
      {granted && participant.data && <RequestForm ownId={id} ownDid={participant.data.did} />}
    </div>
  );
}
