import { useState } from "react";
import { useAction, useHub, useQuery } from "../../api/apiContext";
import { hasFunction, useSession } from "../../auth/authContext";
import { dateInputToIso, formatDateTime, todayPlusDays } from "../../components/format";
import { BlockTable, IssuerTable } from "../../components/TrustTables";
import { Card, ErrorText, Field, KeyValues, Modal, Mono, Notice, PageHeader, QueryView } from "../../components/ui";
import { useProfile } from "../../profile/profileContext";

function ExternalIssuerDialog({ onClose }: { onClose: () => void }) {
  const hub = useHub();
  const profile = useProfile();
  const action = useAction();
  const [did, setDid] = useState("");
  const [name, setName] = useState("");
  const [types, setTypes] = useState("");
  const [population, setPopulation] = useState("");
  const [defaultUntil] = useState(() => todayPlusDays(365));
  const [until, setUntil] = useState(defaultUntil);
  const external = profile.acceptedCredentials.filter((c) => c.kind === "external");

  return (
    <Modal
      title="Recognise an external issuer"
      onClose={onClose}
      actions={
        <>
          <button className="btn btn-secondary" onClick={onClose}>
            Cancel
          </button>
          <button
            className="btn btn-primary"
            disabled={action.busy || !did || !name || !types || !population}
            onClick={async () => {
              const credentialTypes = types.split(",").map((t) => t.trim()).filter(Boolean);
              if (await action.run(() => hub.addExternalIssuer({ did: did.trim(), name: name.trim(), credentialTypes, population: population.trim(), validUntil: dateInputToIso(until) }))) onClose();
            }}
          >
            Add to the draft
          </button>
        </>
      }
    >
      <p className="ptf-modal-description">
        Issuers of external attribute credentials are recognised for those credential types only and get no other role. The external
        credential must be listed in the profile's accepted credentials.
      </p>
      {external.length === 0 && <Notice tone="warning">The profile currently accepts no external credential.</Notice>}
      <Field label="DID" required>
        <input value={did} onChange={(e) => setDid(e.target.value)} placeholder="did:web:issuer.example.org" />
      </Field>
      <Field label="Name" required>
        <input value={name} onChange={(e) => setName(e.target.value)} />
      </Field>
      <Field label="Credential types" required hint="Comma-separated. Never a credential the framework itself defines, such as MembershipCredential.">
        <input value={types} onChange={(e) => setTypes(e.target.value)} />
      </Field>
      <Field label="Population" required info={'The organisations the issuer issues these credentials to, for example "certified organic farms in the EU".'}>
        <input value={population} onChange={(e) => setPopulation(e.target.value)} />
      </Field>
      <Field label="Recognised until" required>
        <input type="date" value={until} onChange={(e) => setUntil(e.target.value)} />
      </Field>
      <ErrorText error={action.error} />
    </Modal>
  );
}

export function TrustedIssuerListPage() {
  const session = useSession();
  const hub = useHub();
  const action = useAction();
  const steering = hasFunction(session, "steering");
  const draft = useQuery((h) => h.getTrustedIssuerDraft(), []);
  const published = useQuery((h) => h.getTrustedIssuerList(), []);
  const [adding, setAdding] = useState(false);

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Trusted issuer list"
        subtitle="The list follows from the issuer appointments, the recognised external issuers and the recognised data spaces. The governing authority signs and publishes each version."
        actions={
          <button className="btn btn-secondary" disabled={!steering} onClick={() => setAdding(true)}>
            Recognise an external issuer
          </button>
        }
      />
      <ErrorText error={action.error} />
      <QueryView query={draft}>
        {(d) => (
          <Card title={d.changes.length ? "Unpublished changes" : "Draft"} tone={d.changes.length ? "warning" : undefined}>
            {d.changes.length === 0 ? (
              <p>The draft matches the published version {d.basedOnVersion}.</p>
            ) : (
              <>
                <ul className="ptf-evidence">
                  {d.changes.map((c) => (
                    <li key={c}>{c}</li>
                  ))}
                </ul>
                <div className="ptf-actions" style={{ marginTop: 12 }}>
                  <button className="btn btn-primary" disabled={!steering || action.busy} onClick={() => action.run(() => hub.publishTrustedIssuerList())}>
                    Sign and publish version {d.basedOnVersion + 1}
                  </button>
                </div>
              </>
            )}
            <h3 style={{ fontSize: 14, margin: "18px 0 8px" }}>Issuers in the draft</h3>
            <IssuerTable
              issuers={d.issuers}
              actions={(e) =>
                e.basis === "externalRecognition" && steering ? (
                  <button className="btn btn-secondary btn-sm" disabled={action.busy} onClick={() => action.run(() => hub.removeExternalIssuer(e.id))}>
                    Remove
                  </button>
                ) : null
              }
            />
            <h3 style={{ fontSize: 14, margin: "18px 0 8px" }}>Block list in the draft</h3>
            <BlockTable entries={d.blockList} />
          </Card>
        )}
      </QueryView>
      <QueryView query={published}>
        {(p) => (
          <Card title={`Published version ${p.version}`}>
            <KeyValues
              rows={[
                ["Published", formatDateTime(p.publishedAt)],
                ["Signed by", <Mono key="s">{p.signedBy}</Mono>],
                ["Issuers", p.issuers.length],
                ["Blocked DIDs", p.blockList.length],
              ]}
            />
          </Card>
        )}
      </QueryView>
      <p className="ptf-muted">
        Verifiers refresh the list at the interval the core sets. The list is published as a credential signed by the governing authority, and connectors
        load it from its URL (9.3).
      </p>
      {adding && <ExternalIssuerDialog onClose={() => setAdding(false)} />}
    </div>
  );
}
