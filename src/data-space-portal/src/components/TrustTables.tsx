import type { ReactNode } from "react";
import type { BlockedDid, TrustBasis, TrustedIssuerEntry } from "../api/types";
import { formatDate } from "./format";
import { Table } from "./Table";
import { Badge, Mono } from "./ui";

const BASIS_LABELS: Record<TrustBasis, string> = {
  governingAuthority: "Governing authority",
  appointment: "Appointed issuer",
  externalRecognition: "Recognised external issuer",
  recognisedDataSpace: "Issuer of a recognised data space",
};

export function IssuerTable({ issuers, actions }: { issuers: TrustedIssuerEntry[]; actions?: (e: TrustedIssuerEntry) => ReactNode }) {
  return (
    <Table<TrustedIssuerEntry>
      rows={issuers}
      rowKey={(e) => e.id}
      empty="The list names no issuer."
      columns={[
        {
          header: "Issuer",
          cell: (e) => (
            <>
              {e.name}
              <span className="ptf-cell-sub">
                <Mono>{e.did}</Mono>
              </span>
            </>
          ),
        },
        { header: "Credential types", cell: (e) => <span className="ptf-badges">{e.credentialTypes.map((t) => <Badge key={t}>{t}</Badge>)}</span> },
        { header: "Population", cell: (e) => e.population },
        { header: "Basis", cell: (e) => BASIS_LABELS[e.basis] },
        { header: "Valid", cell: (e) => `${formatDate(e.validFrom)} – ${formatDate(e.validUntil)}` },
        ...(actions ? [{ header: "Actions", cell: actions }] : []),
      ]}
    />
  );
}

export function BlockTable({ entries, actions }: { entries: BlockedDid[]; actions?: (b: BlockedDid) => ReactNode }) {
  return (
    <Table<BlockedDid>
      rows={entries}
      rowKey={(b) => b.id}
      empty="No DID is blocked."
      columns={[
        { header: "DID", cell: (b) => <Mono>{b.did}</Mono> },
        { header: "Data space", cell: (b) => b.dataSpace ?? "—" },
        { header: "Reason", cell: (b) => b.reason },
        { header: "Added", cell: (b) => formatDate(b.addedAt) },
        ...(actions ? [{ header: "Actions", cell: actions }] : []),
      ]}
    />
  );
}
