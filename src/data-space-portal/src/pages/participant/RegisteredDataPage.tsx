import { useState } from "react";
import { useAction, useHub, usePagedQuery, useQuery } from "../../api/apiContext";
import type { ChangeRequest, Contact, CountryCode, LegalIdentifierType, Participant, RegisteredDataChange } from "../../api/types";
import { RequestBadge } from "../../components/badges";
import { EU_COUNTRIES, FIELD_INFO, IDENTIFIER_LABELS, changeRows, countryName, formatDate, type ChangeRow } from "../../components/format";
import { Pager } from "../../components/Pager";
import { SignedChallenge } from "../../components/SignedChallenge";
import { Table } from "../../components/Table";
import { Card, ErrorText, Field, Modal, Notice, PageHeader, QueryView, SuccessMark, Timing } from "../../components/ui";
import { useProfile } from "../../profile/profileContext";
import { useOwnParticipant } from "./useOwnParticipant";

const CONTACT_FIELDS: (keyof Contact)[] = ["name", "position", "email", "phone"];

function ContactForm({ p }: { p: Participant }) {
  const hub = useHub();
  const action = useAction();
  const [contact, setContact] = useState(p.contact);
  const [saved, setSaved] = useState(false);
  const set = (key: keyof Contact) => (e: { target: { value: string } }) => {
    setSaved(false);
    setContact((c) => ({ ...c, [key]: e.target.value }));
  };
  const changed = CONTACT_FIELDS.some((key) => (contact[key] ?? "").trim() !== (p.contact[key] ?? "").trim());

  return (
    <Card title="Contact person">
      <p>The contact details are not part of any credential, so changes apply at once. Keep an operational contact up to date.</p>
      <div className="ptf-form-grid ptf-form-grid-2">
        <Field label="Name" required info={FIELD_INFO.contactName}>
          <input value={contact.name} onChange={set("name")} />
        </Field>
        <Field label="Email" required info="The governing authority and the issuer send notices about the membership to this address.">
          <input type="email" value={contact.email} onChange={set("email")} />
        </Field>
        <Field label="Position" info={FIELD_INFO.contactPosition}>
          <input value={contact.position ?? ""} onChange={set("position")} />
        </Field>
        <Field label="Phone" info={FIELD_INFO.contactPhone}>
          <input value={contact.phone ?? ""} onChange={set("phone")} />
        </Field>
      </div>
      <ErrorText error={action.error} />
      <div className="ptf-actions" style={{ marginTop: 12 }}>
        <button
          className="btn btn-primary"
          disabled={!changed || action.busy}
          onClick={async () => setSaved(await action.run(() => hub.updateContact(p.id, contact)))}
        >
          Save the contact
        </button>
        {saved && <SuccessMark>Contact saved</SuccessMark>}
      </div>
    </Card>
  );
}

interface RegisteredValues {
  legalName: string;
  idType: LegalIdentifierType;
  idValue: string;
  country: CountryCode;
  did: string;
}

/** The registered data, with the values of a pending request applied over it. */
function valuesOf(p: Participant, request?: ChangeRequest): RegisteredValues {
  const data = { ...p, ...request?.changes };
  return { legalName: data.legalName, idType: data.legalIdentifier.type, idValue: data.legalIdentifier.value, country: data.country, did: data.did };
}

function sameValues(a: RegisteredValues, b: RegisteredValues): boolean {
  return a.legalName.trim() === b.legalName.trim() && a.idType === b.idType && a.idValue.trim() === b.idValue.trim() && a.country === b.country && a.did.trim() === b.did.trim();
}

function registeredHint(differs: boolean, registered: string, otherwise?: string) {
  return differs ? `Currently registered: ${registered}` : otherwise;
}

function ChangeForm({ p, request, onWithdrawn }: { p: Participant; request?: ChangeRequest; onWithdrawn: () => void }) {
  const hub = useHub();
  const profile = useProfile();
  const action = useAction();
  const options = p.entityType === "naturalPerson" ? profile.acceptedIdentifiers.naturalPerson : profile.acceptedIdentifiers.legalEntity;
  const [values, setValues] = useState(() => valuesOf(p, request));
  const [proof, setProof] = useState("");
  const [done, setDone] = useState<string | null>(null);
  const [withdrawing, setWithdrawing] = useState(false);
  const set = (key: keyof RegisteredValues) => (e: { target: { value: string } }) => {
    setDone(null);
    if (key === "did") setProof("");
    setValues((v) => ({ ...v, [key]: e.target.value }));
  };

  const change: RegisteredDataChange = {};
  if (values.legalName.trim() !== p.legalName) change.legalName = values.legalName.trim();
  if (values.idType !== p.legalIdentifier.type || values.idValue.trim() !== p.legalIdentifier.value) {
    change.legalIdentifier = { type: values.idType, value: values.idValue.trim(), register: options.find((o) => o.type === values.idType)?.register };
  }
  if (values.country !== p.country) change.country = values.country;
  if (values.did.trim() !== p.did) change.did = values.did.trim();
  const [scheme, method, ...rest] = values.did.trim().split(":");
  const didError =
    change.did !== undefined && !(scheme === "did" && profile.didMethods.includes(method) && rest.length > 0)
      ? `Use a permitted DID method: ${profile.didMethods.map((m) => `did:${m}`).join(", ")} (9.1, P24).`
      : undefined;
  const differsFromRegistered = Object.keys(change).length > 0;
  const corrected = request !== undefined && !sameValues(values, valuesOf(p, request));
  const newDid = didError ? undefined : change.did;
  const canSubmit = differsFromRegistered && !didError && (request ? corrected : true) && (!newDid || proof.trim() !== "");

  // A pending request is never edited: a correction withdraws it and submits a new one.
  const submit = async () => {
    let withdrawn = false;
    const ok = await action.run(async () => {
      if (request) {
        await hub.withdrawChange(request.id);
        withdrawn = true;
      }
      await hub.requestChange(p.id, newDid ? { ...change, didProof: proof.trim() } : change);
    });
    if (ok) {
      setProof("");
      setDone(request ? "Corrected request submitted for verification" : "Change submitted for verification");
    } else if (withdrawn) {
      setDone("Previous request withdrawn");
      onWithdrawn();
    }
  };

  const withdraw = async () => {
    if (!request) return;
    if (await action.run(() => hub.withdrawChange(request.id))) {
      setWithdrawing(false);
      setValues(valuesOf(p));
      setDone("Request withdrawn");
    }
  };

  const closeWithdrawal = () => {
    action.clearError();
    setWithdrawing(false);
  };

  return (
    <Card title="Data in the MembershipCredential">
      <p>
        These values are claims of your MembershipCredential. Report a change within <Timing value={profile.timing.changeReporting} />. The
        issuer verifies it, issues a new credential and revokes the previous one.
      </p>
      {request && (
        <Notice title="A change request is waiting for verification">
          Submitted on {formatDate(request.requestedAt)}. The fields show the values you requested. Until the issuer decides, you can withdraw the
          request or replace it with a corrected one.
        </Notice>
      )}
      <div className="ptf-form-grid ptf-form-grid-2">
        <Field label="Registered name" required hint={registeredHint(values.legalName.trim() !== p.legalName, p.legalName)}>
          <input value={values.legalName} onChange={set("legalName")} />
        </Field>
        <Field label="Country" required hint={registeredHint(values.country !== p.country, countryName(p.country))}>
          <select value={values.country} onChange={set("country")}>
            {EU_COUNTRIES.map((c) => (
              <option key={c} value={c}>
                {countryName(c)}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Legal identifier type" required hint={registeredHint(values.idType !== p.legalIdentifier.type, IDENTIFIER_LABELS[p.legalIdentifier.type])}>
          <select value={values.idType} onChange={set("idType")}>
            {options.map((o) => (
              <option key={o.type} value={o.type}>
                {IDENTIFIER_LABELS[o.type]}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Identifier value" required hint={registeredHint(values.idValue.trim() !== p.legalIdentifier.value, p.legalIdentifier.value)}>
          <input value={values.idValue} onChange={set("idValue")} />
        </Field>
        <Field
          label="DID"
          required={!p.hosting}
          info={FIELD_INFO.did}
          wide
          hint={
            p.hosting
              ? "Managed by your hosting provider; a new DID comes with a change of provider."
              : registeredHint(values.did.trim() !== p.did, p.did, "A change of DID requires a new credential.")
          }
          error={didError}
        >
          <input value={values.did} onChange={set("did")} disabled={Boolean(p.hosting)} />
        </Field>
      </div>
      {newDid && (!request || corrected) && (
        <Notice title="Prove control of the new DID">
          <p>Sign the challenge with a key listed in the document of the new DID. The change can be submitted once it is signed.</p>
          <SignedChallenge key={newDid} request={() => hub.createDidChangeChallenge(p.id, { did: newDid })} value={proof} onChange={setProof} action={action} />
        </Notice>
      )}
      {request && !differsFromRegistered && (
        <p className="ptf-muted" style={{ marginTop: 12 }}>
          Nothing differs from the registered data. Withdraw the request to keep the registered values.
        </p>
      )}
      <ErrorText error={withdrawing ? null : action.error} />
      <div className="ptf-actions" style={{ marginTop: 12 }}>
        <button className="btn btn-primary" disabled={!canSubmit || action.busy} onClick={submit}>
          {request ? "Replace the request" : "Submit the change for verification"}
        </button>
        {request && (
          <button className="btn btn-danger" disabled={action.busy} onClick={() => setWithdrawing(true)}>
            Withdraw the request
          </button>
        )}
        {done && <SuccessMark>{done}</SuccessMark>}
      </div>
      {withdrawing && (
        <Modal
          title="Withdraw the change request"
          onClose={closeWithdrawal}
          actions={
            <>
              <button className="btn btn-secondary" disabled={action.busy} onClick={closeWithdrawal}>
                Cancel
              </button>
              <button className="btn btn-danger" disabled={action.busy} onClick={withdraw}>
                {action.busy ? "Working…" : "Withdraw"}
              </button>
            </>
          }
        >
          <p className="ptf-modal-description">The issuer will not verify the request, and your registered data stays as it is.</p>
          <ErrorText error={action.error} />
        </Modal>
      )}
    </Card>
  );
}

export function RegisteredDataPage() {
  const { id, participant } = useOwnParticipant();
  const pending = useQuery((hub) => hub.listChangeRequests({ participantId: id, status: "pending", limit: 1 }), [id]);
  const changes = usePagedQuery((hub, range) => hub.listChangeRequests({ participantId: id, ...range }), [id]);

  return (
    <div className="page ptf-wide">
      <PageHeader title="Registered data" subtitle="Keep the data the data space holds about you up to date." />
      <QueryView query={participant}>
        {(p) => (
          <div className="ptf-stack">
            <QueryView query={pending}>
              {(page) => (
                <ChangeForm
                  key={`${p.legalName}|${p.did}|${p.country}`}
                  p={p}
                  request={page.items[0]}
                  onWithdrawn={() => {
                    pending.reload();
                    changes.reload();
                  }}
                />
              )}
            </QueryView>
            <ContactForm p={p} />
          </div>
        )}
      </QueryView>
      <Card title="Changes" className="ptf-spaced">
        <QueryView query={changes}>
          {(page) => {
            const rows = changeRows(page.items);
            return (
              <>
                {/* A request takes one row per changed field, so the rows of a page are shown together and paged by request. */}
                <Table<ChangeRow<ChangeRequest>>
                  rows={rows}
                  pageSize={rows.length}
                  busy={changes.loading}
                  rowKey={(row) => row.key}
                  empty="No change has been reported."
                  columns={[
                    { header: "Requested", cell: ({ request }) => formatDate(request.requestedAt) },
                    { header: "Field", cell: (row) => row.field },
                    { header: "New value", cell: (row) => row.value },
                    { header: "Previous value", cell: (row) => row.previous },
                    { header: "Status", cell: ({ request }) => <RequestBadge status={request.status} /> },
                    { header: "Outcome", cell: ({ request }) => request.reason ?? (request.newCredentialId ? "New MembershipCredential issued" : "—") },
                  ]}
                />
                <Pager offset={changes.offset} limit={changes.limit} total={page.total} onChange={changes.setOffset} />
              </>
            );
          }}
        </QueryView>
      </Card>
    </div>
  );
}
