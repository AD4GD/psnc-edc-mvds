import { useState } from "react";
import { useAction, useHub, useQuery } from "../../api/apiContext";
import type { ChangeRequest, LegalIdentifierType, Participant, RegisteredDataChange } from "../../api/types";
import { RequestBadge } from "../../components/badges";
import { EU_COUNTRIES, IDENTIFIER_LABELS, countryName, formatDate, identifierText } from "../../components/format";
import { Table } from "../../components/Table";
import { Card, ErrorText, Field, Notice, PageHeader, QueryView, Timing } from "../../components/ui";
import { useProfile } from "../../profile/profileContext";
import { useOwnParticipant } from "./useOwnParticipant";

function describe(change: RegisteredDataChange): string {
  const parts: string[] = [];
  if (change.legalName) parts.push(`name: ${change.legalName}`);
  if (change.legalIdentifier) parts.push(`identifier: ${identifierText(change.legalIdentifier)}`);
  if (change.country) parts.push(`country: ${countryName(change.country)}`);
  if (change.did) parts.push(`DID: ${change.did}`);
  return parts.join("; ");
}

function ContactForm({ p }: { p: Participant }) {
  const hub = useHub();
  const action = useAction();
  const [contact, setContact] = useState(p.contact);
  const [saved, setSaved] = useState(false);
  const set = (key: keyof typeof contact) => (e: { target: { value: string } }) => {
    setSaved(false);
    setContact((c) => ({ ...c, [key]: e.target.value }));
  };

  return (
    <Card title="Contact person">
      <p>The contact details are not part of any credential, so changes apply at once. Keep an operational contact up to date.</p>
      <div className="ptf-form-grid">
        <Field label="Name">
          <input value={contact.name} onChange={set("name")} />
        </Field>
        <Field label="Position">
          <input value={contact.position ?? ""} onChange={set("position")} />
        </Field>
        <Field label="Email">
          <input type="email" value={contact.email} onChange={set("email")} />
        </Field>
        <Field label="Phone">
          <input value={contact.phone ?? ""} onChange={set("phone")} />
        </Field>
      </div>
      <ErrorText error={action.error} />
      <div className="ptf-actions" style={{ marginTop: 12 }}>
        <button
          className="btn btn-primary"
          disabled={action.busy}
          onClick={async () => setSaved(await action.run(() => hub.updateContact(p.id, contact)))}
        >
          Save the contact
        </button>
        {saved && <span className="ptf-muted">Saved.</span>}
      </div>
    </Card>
  );
}

function ChangeForm({ p, pending }: { p: Participant; pending: boolean }) {
  const hub = useHub();
  const profile = useProfile();
  const action = useAction();
  const options = p.entityType === "naturalPerson" ? profile.acceptedIdentifiers.naturalPerson : profile.acceptedIdentifiers.legalEntity;
  const [legalName, setLegalName] = useState(p.legalName);
  const [idType, setIdType] = useState<LegalIdentifierType>(p.legalIdentifier.type);
  const [idValue, setIdValue] = useState(p.legalIdentifier.value);
  const [country, setCountry] = useState(p.country);
  const [did, setDid] = useState(p.did);

  const submit = () => {
    const change: RegisteredDataChange = {};
    if (legalName.trim() !== p.legalName) change.legalName = legalName.trim();
    if (idType !== p.legalIdentifier.type || idValue.trim() !== p.legalIdentifier.value) {
      change.legalIdentifier = { type: idType, value: idValue.trim(), register: options.find((o) => o.type === idType)?.register };
    }
    if (country !== p.country) change.country = country;
    if (did.trim() !== p.did) change.did = did.trim();
    void action.run(() => hub.requestChange(p.id, change));
  };

  return (
    <Card title="Data in the MembershipCredential">
      <p>
        These values are claims of your MembershipCredential. Report a change within <Timing value={profile.timing.changeReporting} />. The
        issuer verifies it, issues a new credential and revokes the previous one.
      </p>
      {pending && <Notice>A change is being verified. You can submit another one after the issuer has decided.</Notice>}
      <div className="ptf-form-grid">
        <Field label="Registered name">
          <input value={legalName} onChange={(e) => setLegalName(e.target.value)} disabled={pending} />
        </Field>
        <Field label="Country">
          <select value={country} onChange={(e) => setCountry(e.target.value)} disabled={pending}>
            {EU_COUNTRIES.map((c) => (
              <option key={c} value={c}>
                {countryName(c)}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Identifier type">
          <select value={idType} onChange={(e) => setIdType(e.target.value as LegalIdentifierType)} disabled={pending}>
            {options.map((o) => (
              <option key={o.type} value={o.type}>
                {IDENTIFIER_LABELS[o.type]}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Identifier value">
          <input value={idValue} onChange={(e) => setIdValue(e.target.value)} disabled={pending} />
        </Field>
        <Field label="DID" hint={p.hosting ? "Managed by your hosting provider; a new DID comes with a change of provider." : "A change of DID requires a new credential."}>
          <input value={did} onChange={(e) => setDid(e.target.value)} disabled={pending || Boolean(p.hosting)} />
        </Field>
      </div>
      <ErrorText error={action.error} />
      <div style={{ marginTop: 12 }}>
        <button className="btn btn-primary" disabled={pending || action.busy} onClick={submit}>
          Submit the change for verification
        </button>
      </div>
    </Card>
  );
}

export function RegisteredDataPage() {
  const { id, participant } = useOwnParticipant();
  const changes = useQuery((hub) => hub.listChangeRequests({ participantId: id }), [id]);
  const pending = (changes.data ?? []).some((c) => c.status === "pending");

  return (
    <div className="page ptf-wide">
      <PageHeader title="Registered data" subtitle="Keep the data the data space holds about you up to date." section="3.5, 10.4" />
      <QueryView query={participant}>
        {(p) => (
          <div className="ptf-grid-2">
            <ChangeForm key={`${p.legalName}|${p.did}|${p.country}`} p={p} pending={pending} />
            <ContactForm p={p} />
          </div>
        )}
      </QueryView>
      <Card title="Changes" className="ptf-spaced">
        <QueryView query={changes}>
          {(list) => (
            <Table<ChangeRequest>
              rows={list}
              rowKey={(c) => c.id}
              empty="No change has been reported."
              columns={[
                { header: "Requested", cell: (c) => formatDate(c.requestedAt) },
                { header: "Change", cell: (c) => <>{describe(c.changes)}<span className="ptf-cell-sub">Before: {describe(c.previous)}</span></> },
                { header: "Status", cell: (c) => <RequestBadge status={c.status} /> },
                { header: "Outcome", cell: (c) => c.reason ?? (c.newCredentialId ? "New MembershipCredential issued" : "—") },
              ]}
            />
          )}
        </QueryView>
      </Card>
    </div>
  );
}
