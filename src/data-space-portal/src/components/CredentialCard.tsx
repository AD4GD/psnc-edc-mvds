import { useState, type ReactNode } from "react";
import type { Credential } from "../api/types";
import { CredentialStatusBadge } from "./badges";
import { formatDate, formatDateTime } from "./format";
import { Card, Icon, KeyValues, Mono } from "./ui";

function downloadJson(fileName: string, json: string) {
  const url = URL.createObjectURL(new Blob([json], { type: "application/json" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url));
}

/** The credential as the wallet holds it (W3C VC Data Model 2.0, core 10.3). */
function credentialDocument(c: Credential): object {
  return {
    "@context": ["https://www.w3.org/ns/credentials/v2", "https://w3id.org/psnc/credentials/v1"],
    id: `urn:uuid:${c.id}`,
    type: ["VerifiableCredential", c.type],
    issuer: c.issuerDid,
    validFrom: c.validFrom,
    validUntil: c.validUntil,
    credentialStatus: c.statusEntries.map((e) => ({
      type: "BitstringStatusListEntry",
      statusPurpose: e.purpose,
      statusListIndex: String(e.index),
      statusListCredential: e.statusListCredential,
    })),
    credentialSubject: c.claims,
  };
}

export function CredentialCard({ credential: c, actions, footer }: { credential: Credential; actions?: ReactNode; footer?: ReactNode }) {
  const [showDocument, setShowDocument] = useState(false);
  const json = JSON.stringify(credentialDocument(c), null, 2);
  return (
    <Card boxed title={c.type} actions={<span className="ptf-badges"><CredentialStatusBadge credential={c} />{actions}</span>} tone={c.status === "valid" ? undefined : c.status === "expired" ? undefined : "danger"}>
      <KeyValues
        rows={[
          ["Holder", c.holderName],
          ["Holder DID", <Mono key="h">{c.holderDid}</Mono>],
          ["Issuer", c.issuerName],
          ["Issuer DID", <Mono key="i">{c.issuerDid}</Mono>],
          ["Valid from", formatDate(c.validFrom)],
          ["Valid until", formatDate(c.validUntil)],
          ...(c.statusReason
            ? [
                ["Status reason", c.statusReason] as [string, string],
                ["Status changed", formatDateTime(c.statusChangedAt)] as [string, string],
              ]
            : []),
          ...(c.replaces ? [["Replaces", <Mono key="rep">{c.replaces}</Mono>] as [string, ReactNode]] : []),
          ...(c.replacedBy ? [["Replaced by", <Mono key="repby">{c.replacedBy}</Mono>] as [string, ReactNode]] : []),
          ["Wallet", c.delivery === "delivered" ? "Delivered" : "Waiting for the wallet"],
        ]}
      />
      <div className="ptf-actions" style={{ marginTop: 12 }}>
        <button className="btn btn-secondary btn-sm" onClick={() => setShowDocument((v) => !v)}>
          {showDocument ? "Hide credential" : "Show credential"}
        </button>
        {showDocument && (
          <button className="btn btn-primary btn-sm" onClick={() => downloadJson(`${c.type}-${c.id}.json`, json)}>
            <Icon name="download" />
            Download JSON
          </button>
        )}
        {footer}
      </div>
      {showDocument && <pre className="ptf-code" style={{ marginTop: 12 }}>{json}</pre>}
    </Card>
  );
}
