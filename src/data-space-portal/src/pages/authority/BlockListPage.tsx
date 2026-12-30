import { useState } from "react";
import { Link } from "react-router-dom";
import { useAction, useHub, useQuery } from "../../api/apiContext";
import { hasFunction, useSession } from "../../auth/authContext";
import { BlockTable } from "../../components/TrustTables";
import { Card, ErrorText, Field, Notice, PageHeader, QueryView } from "../../components/ui";

export function BlockListPage() {
  const session = useSession();
  const hub = useHub();
  const action = useAction();
  const steering = hasFunction(session, "steering");
  const draft = useQuery((h) => h.getTrustedIssuerDraft(), []);
  const recognitions = useQuery((h) => h.listRecognisedDataSpaces(), []);
  const [did, setDid] = useState("");
  const [dataSpace, setDataSpace] = useState("");
  const [reason, setReason] = useState("");

  const add = async () => {
    if (await action.run(() => hub.addBlockedDid({ did: did.trim(), dataSpace: dataSpace || undefined, reason: reason.trim() }))) {
      setDid("");
      setReason("");
    }
  };

  return (
    <div className="page ptf-wide">
      <PageHeader
        title="Block list"
        subtitle="The governing authority cannot revoke the credentials of a member of a recognised data space. If such a member breaches the rules, it informs the other governing authority and may block the member's DID."
      />
      <ErrorText error={action.error} />
      <QueryView query={draft}>
        {(d) => (
          <>
            {d.changes.some((c) => c.startsWith("Block") || c.startsWith("Unblock")) && (
              <Notice tone="warning">
                The block list has unpublished changes. It is published together with the trusted issuer list:{" "}
                <Link to="/authority/trusted-issuers">publish a new version</Link>.
              </Notice>
            )}
            <Card title="Blocked DIDs">
              <BlockTable
                entries={d.blockList}
                actions={(b) =>
                  steering ? (
                    <button className="btn btn-secondary btn-sm" disabled={action.busy} onClick={() => action.run(() => hub.removeBlockedDid(b.id))}>
                      Remove
                    </button>
                  ) : null
                }
              />
            </Card>
          </>
        )}
      </QueryView>
      <Card title="Block a DID">
        {!steering && <Notice>Changes to the block list are made by the steering function.</Notice>}
        <div className="ptf-form-grid ptf-form-grid-2">
          <Field label="DID" required wide>
            <input value={did} onChange={(e) => setDid(e.target.value)} disabled={!steering} />
          </Field>
          <Field label="Reason" required wide>
            <textarea rows={3} value={reason} onChange={(e) => setReason(e.target.value)} disabled={!steering} />
          </Field>
          <Field label="Recognised data space" info="The recognised data space whose member holds this DID, if known.">
            <select value={dataSpace} onChange={(e) => setDataSpace(e.target.value)} disabled={!steering}>
              <option value="">Not specified</option>
              {(recognitions.data ?? []).map((r) => (
                <option key={r.id} value={r.name}>
                  {r.name}
                </option>
              ))}
            </select>
          </Field>
        </div>
        <div style={{ marginTop: 12 }}>
          <button className="btn btn-danger" disabled={!steering || action.busy || !did.trim() || !reason.trim()} onClick={add}>
            Add to the block list
          </button>
        </div>
      </Card>
    </div>
  );
}
