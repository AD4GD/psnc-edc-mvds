export interface TrustedIssuer {
  id: string;
  supportedTypes: string[];
  /** Where a type's JSON Schema is; policies take the claims from it. */
  schemaUrls?: Record<string, string>;
}

/** Whom a connector trusts to issue which credentials, and how its data space is named in them. */
export interface DataspaceDescription {
  dataspaceId?: string | null;
  catalogRole?: string | null;
  trustedIssuers: TrustedIssuer[];
  sourceUrl?: string | null;
}

export interface DataspaceView {
  configuration: DataspaceDescription;
  /** Null while only the configuration applies. */
  runtime: DataspaceDescription | null;
  /** How the imported description compares with its source; null until compared. */
  source: { state: 'SAME' | 'CHANGED' | 'UNREACHABLE', checkedAt: string } | null;
  /** The governing authority's signed list; once loaded, only its issuers count. */
  issuerList?: SignedIssuerList | null;
  /** Why the last refresh of the signed list failed. */
  issuerListProblem?: string | null;
}

export interface SignedIssuerList {
  signer: string;
  dataspaceId: string;
  version: number;
  publishedAt: string;
  checkedAt: string;
  issuers: { did: string, credentialTypes: string[], validUntil: string, dataSpace?: string }[];
  blockList: string[];
}

export interface DataspaceDraft {
  dataspaceId: string;
  catalogRole: string;
  sourceUrl: string | null;
  issuers: { id: string, types: string, schemaUrls?: Record<string, string> }[];
}

export function draftOf(description: DataspaceDescription | null): DataspaceDraft {
  return {
    dataspaceId: description?.dataspaceId ?? '',
    catalogRole: description?.catalogRole ?? '',
    sourceUrl: description?.sourceUrl ?? null,
    issuers: (description?.trustedIssuers ?? []).map(i => ({ id: i.id, types: i.supportedTypes.join(', '), schemaUrls: i.schemaUrls })),
  };
}

export function descriptionOf(draft: DataspaceDraft): DataspaceDescription {
  return {
    dataspaceId: draft.dataspaceId.trim() || null,
    catalogRole: draft.catalogRole.trim() || null,
    sourceUrl: draft.sourceUrl,
    trustedIssuers: draft.issuers.map(i => ({
      id: i.id.trim(), supportedTypes: typesOf(i.types), ...(i.schemaUrls ? { schemaUrls: i.schemaUrls } : {}),
    })),
  };
}

/** Adds the issuers and types the draft lacks; names and the source stay. */
export function withIssuers(draft: DataspaceDraft, added: TrustedIssuer[]): DataspaceDraft {
  const issuers = draft.issuers.map(i => ({ ...i }));
  for (const { id, supportedTypes, schemaUrls } of added) {
    const known = issuers.find(i => i.id.trim() === id);
    if (known) {
      known.types = [...new Set([...typesOf(known.types), ...supportedTypes])].join(', ');
      known.schemaUrls = known.schemaUrls || schemaUrls ? { ...known.schemaUrls, ...schemaUrls } : undefined;
    } else {
      issuers.push({ id, types: supportedTypes.join(', '), schemaUrls });
    }
  }
  return { ...draft, issuers };
}

/** One line per thing that saving `to` over `from` changes. */
export function differences(from: DataspaceDescription | null, to: DataspaceDescription): string[] {
  const lines: string[] = [];
  const name = (label: string, before?: string | null, after?: string | null) => {
    if ((before ?? null) !== (after ?? null)) {
      lines.push(`${label}: ${before ?? 'not set'} → ${after ?? 'not set'}`);
    }
  };
  name('Data space id', from?.dataspaceId, to.dataspaceId);
  name('Catalog role', from?.catalogRole, to.catalogRole);
  const before = pairs(from), after = pairs(to);
  after.filter(p => !before.includes(p)).forEach(p => lines.push(`Trust ${p}`));
  before.filter(p => !after.includes(p)).forEach(p => lines.push(`Stop trusting ${p}`));
  const schemasBefore = schemas(from), schemasAfter = schemas(to);
  [...new Set([...Object.keys(schemasBefore), ...Object.keys(schemasAfter)])]
    .forEach(type => name(`Schema of ${type}`, schemasBefore[type], schemasAfter[type]));
  name('Source', from?.sourceUrl, to.sourceUrl);
  return lines;
}

function typesOf(types: string): string[] {
  return [...new Set(types.split(/[\s,]+/).filter(t => t))];
}

function pairs(description: DataspaceDescription | null): string[] {
  return (description?.trustedIssuers ?? []).flatMap(i => i.supportedTypes.map(type => `${i.id} for ${type}`));
}

function schemas(description: DataspaceDescription | null): Record<string, string> {
  return Object.assign({}, ...(description?.trustedIssuers ?? []).map(i => i.schemaUrls ?? {}));
}
