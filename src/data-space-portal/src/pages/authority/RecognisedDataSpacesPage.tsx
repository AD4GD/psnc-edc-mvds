import { useState } from "react";
import { useAction, useHub, useQuery } from "../../api/apiContext";
import type { RecognisedDataSpace, RecognitionPrerequisites } from "../../api/types";
import { hasFunction, useSession } from "../../auth/authContext";
import { dateInputToIso, formatDate, todayPlusDays } from "../../components/format";
import { Table } from "../../components/Table";
import { Badge, Card, Empty, ErrorText, Field, KeyValues, Modal, Mono, Notice, PageHeader, QueryView, ReasonDialog, SuccessMark } from "../../components/ui";

const STATUS: Record<RecognisedDataSpace["status"], { label: string; tone: "warning" | "success" | "neutral" }> = {
  inPreparation: { label: "In preparation", tone: "warning" },
  active: { label: "Recognised", tone: "success" },
  ended: { label: "Ended", tone: "neutral" },
};

function NewRecognitionDialog({ onClose }: { onClose: () => void }) {
  const hub = useHub();
  const action = useAction();
  const [name, setName] = useState("");
  const [dataSpaceId, setDataSpaceId] = useState("");
  const [authority, setAuthority] = useState("");
  const [issuerDid, setIssuerDid] = useState("");
  const [issuerName, setIssuerName] = useState("");
  const [population, setPopulation] = useState("");
  const [mutual, setMutual] = useState(true);
  const [noticeHours, setNoticeHours] = useState(24);
  const [defaultUntil] = useState(() => todayPlusDays(730));
  const [until, setUntil] = useState(defaultUntil);

  const submit = async () => {
    const ok = await action.run(() =>
      hub.createRecognition({
        name: name.trim(),
        dataSpaceId: dataSpaceId.trim(),
        governingAuthority: authority.trim(),
        issuers: [{ did: issuerDid.trim(), name: issuerName.trim(), population: population.trim() }],
        mutual,
        noticeHours,
        prerequisites: { checksEquivalent: false, standardVersions: false, didMethods: false },
        validUntil: dateInputToIso(until),
      }),
    );
    if (ok) onClose();
  };

  return (
    <Modal
      title="Prepare a recognition"
      wide
      onClose={onClose}
      actions={
        <>
          <button className="btn btn-secondary" onClick={onClose}>
            Cancel
          </button>
          <button className="btn btn-primary" disabled={action.busy || !name || !issuerDid || !population} onClick={submit}>
            Record the agreement
          </button>
        </>
      }
    >
      <p className="ptf-modal-description">
        A recognition rests on a written agreement between the two governing authorities. Its issuers join the trusted issuer list for the
        MembershipCredential once the recognition takes effect.
      </p>
      <div className="ptf-form-grid ptf-form-grid-2">
        <Field label="Data space" required>
          <input value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
        <Field label="Recognised issuer DID" required>
          <input value={issuerDid} onChange={(e) => setIssuerDid(e.target.value)} />
        </Field>
        <Field label="Population of the issuer" required info={'The organisations the recognised issuer issues credentials to, for example "participants of data space X".'}>
          <input value={population} onChange={(e) => setPopulation(e.target.value)} />
        </Field>
        <Field label="Recognised until" required>
          <input type="date" value={until} onChange={(e) => setUntil(e.target.value)} />
        </Field>
        <Field
          label="Notification of suspensions, exclusions and incidents (hours)"
          required
          info="Within how many hours the other data space notifies suspensions, exclusions and incidents that concern its participants."
        >
          <input type="number" min={1} value={noticeHours} onChange={(e) => setNoticeHours(Number(e.target.value))} />
        </Field>
      </div>
      <div className="ptf-form-grid ptf-form-grid-2">
        <Field label="Data space identifier">
          <input value={dataSpaceId} onChange={(e) => setDataSpaceId(e.target.value)} />
        </Field>
        <Field label="Its governing authority">
          <input value={authority} onChange={(e) => setAuthority(e.target.value)} />
        </Field>
        <Field label="Issuer name">
          <input value={issuerName} onChange={(e) => setIssuerName(e.target.value)} />
        </Field>
      </div>
      <label className="ptf-check">
        <input type="checkbox" checked={mutual} onChange={(e) => setMutual(e.target.checked)} />
        <span>Mutual recognition (otherwise one-directional)</span>
      </label>
      <ErrorText error={action.error} />
    </Modal>
  );
}

function RecognitionCard({ r, steering }: { r: RecognisedDataSpace; steering: boolean }) {
  const hub = useHub();
  const action = useAction();
  const [pre, setPre] = useState<RecognitionPrerequisites>(r.prerequisites);
  const [ending, setEnding] = useState(false);
  const [saved, setSaved] = useState(false);
  const preparing = r.status === "inPreparation";
  const ready = pre.checksEquivalent && pre.standardVersions && pre.didMethods && Boolean(pre.conformanceTestedWith);
  const edit = (change: (p: RecognitionPrerequisites) => RecognitionPrerequisites) => {
    setSaved(false);
    setPre(change);
  };
  const toggle = (key: "checksEquivalent" | "standardVersions" | "didMethods") => edit((p) => ({ ...p, [key]: !p[key] }));
  const changed =
    pre.checksEquivalent !== r.prerequisites.checksEquivalent ||
    pre.standardVersions !== r.prerequisites.standardVersions ||
    pre.didMethods !== r.prerequisites.didMethods ||
    (pre.conformanceTestedWith ?? "") !== (r.prerequisites.conformanceTestedWith ?? "");

  return (
    <Card title={r.name} actions={<Badge tone={STATUS[r.status].tone}>{STATUS[r.status].label}</Badge>}>
      <KeyValues
        rows={[
          ["Governing authority", r.governingAuthority],
          ["Direction", r.mutual ? "Mutual" : "One-directional"],
          ["Notification time", `${r.noticeHours} hours`],
          ["Valid until", formatDate(r.validUntil)],
          ...(r.activatedAt ? [["In effect since", formatDate(r.activatedAt)] as [string, string]] : []),
          ...(r.endedAt
            ? [
                ["Ended", formatDate(r.endedAt)] as [string, string],
                ["Reason", r.endedReason ?? "—"] as [string, string],
              ]
            : []),
        ]}
      />
      <h3 className="ptf-subhead">Issuers</h3>
      <Table
        rows={r.issuers}
        rowKey={(i) => i.did}
        columns={[
          { header: "Issuer", cell: (i) => i.name },
          { header: "DID", cell: (i) => <Mono>{i.did}</Mono> },
          { header: "Population", cell: (i) => i.population },
        ]}
      />
      {preparing && (
        <div className="ptf-stack" style={{ marginTop: 14 }}>
          <strong style={{ fontSize: 14 }}>Before the recognition takes effect</strong>
          <label className="ptf-check">
            <input type="checkbox" checked={pre.checksEquivalent} disabled={!steering} onChange={() => toggle("checksEquivalent")} />
            <span>Its admission checks and assurance levels are at least equivalent to ours.</span>
          </label>
          <label className="ptf-check">
            <input type="checkbox" checked={pre.standardVersions} disabled={!steering} onChange={() => toggle("standardVersions")} />
            <span>It uses the standard versions in force.</span>
          </label>
          <label className="ptf-check">
            <input type="checkbox" checked={pre.didMethods} disabled={!steering} onChange={() => toggle("didMethods")} />
            <span>Our connectors can resolve its DID methods.</span>
          </label>
          <Field label="Conformance test run with the member">
            <input
              value={pre.conformanceTestedWith ?? ""}
              disabled={!steering}
              placeholder="DID of the member tested"
              onChange={(e) => edit((p) => ({ ...p, conformanceTestedWith: e.target.value || undefined }))}
            />
          </Field>
          <div className="ptf-actions">
            <button
              className="btn btn-secondary"
              disabled={!steering || !changed || action.busy}
              onClick={async () => setSaved(await action.run(() => hub.updateRecognitionPrerequisites(r.id, pre)))}
            >
              Save the prerequisites
            </button>
            <button
              className="btn btn-primary"
              disabled={!steering || action.busy || !ready}
              onClick={() =>
                action.run(async () => {
                  await hub.updateRecognitionPrerequisites(r.id, pre);
                  await hub.activateRecognition(r.id);
                })
              }
            >
              Put the recognition into effect
            </button>
            {saved && <SuccessMark>Prerequisites saved</SuccessMark>}
          </div>
        </div>
      )}
      {r.status === "active" && steering && (
        <div style={{ marginTop: 12 }}>
          <button className="btn btn-danger btn-sm" onClick={() => setEnding(true)}>
            End the recognition
          </button>
        </div>
      )}
      <ErrorText error={ending ? null : action.error} />
      {ending && (
        <ReasonDialog
          title={`End the recognition of ${r.name}`}
          description="Its issuers are removed from the trusted issuer list; its members lose access once verifiers refresh the list."
          confirmLabel="End"
          tone="danger"
          busy={action.busy}
          error={action.error}
          onClose={() => {
            action.clearError();
            setEnding(false);
          }}
          onConfirm={async (reason) => {
            if (await action.run(() => hub.endRecognition(r.id, { reason }))) setEnding(false);
          }}
        />
      )}
    </Card>
  );
}

export function RecognisedDataSpacesPage() {
  const session = useSession();
  const steering = hasFunction(session, "steering");
  const recognitions = useQuery((h) => h.listRecognisedDataSpaces(), []);
  const [creating, setCreating] = useState(false);

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Recognised data spaces"
        subtitle="Data spaces connect through their trust anchors. Members of a recognised data space exchange data with our participants using their own credentials, where a policy names their data space."
        actions={
          <button className="btn btn-primary" disabled={!steering} onClick={() => setCreating(true)}>
            Prepare a recognition
          </button>
        }
      />
      <Notice>
        Recognised data spaces are listed in the profile. Changes to the trusted issuer list take effect once a new version is published.
      </Notice>
      <QueryView query={recognitions}>
        {(list) => (list.length === 0 ? <Card><Empty>No data space is recognised.</Empty></Card> : list.map((r) => <RecognitionCard key={r.id} r={r} steering={steering} />))}
      </QueryView>
      {creating && <NewRecognitionDialog onClose={() => setCreating(false)} />}
    </div>
  );
}
