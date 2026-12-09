// The catalog entries of the distribution model: src/edc-connector/extensions/dcat-distributions/README.md
import { asList, DISTRIBUTION_ID } from '../components/asset-editor-dialog/asset-distributions';

// the dashboard transfers by PULL only
export const PULL = 'HttpData-PULL';

const DCAT = 'http://www.w3.org/ns/dcat#';
const DCT = 'http://purl.org/dc/terms/';
const EDC = 'https://w3id.org/edc/v0.0.1/ns/';
// the DSP context types dcat:mediaType as an IRI
const IANA_MEDIA_TYPES = 'http://www.iana.org/assignments/media-types/';

export interface SourceDistribution {
  id: string;
  title: string;
  description: string;
  mediaType: string;
}

export interface OfferDistributions {
  sources: SourceDistribution[];
  /** Entries without a source: a transfer without a selection is offered. */
  hasGeneric: boolean;
  /** The provider publishes baseUrlDownloadable; absent (a provider without our extension) means the base URL can be fetched. */
  baseDownloadable: boolean;
}

export interface TransferChoice {
  destination: string;
  distributions: SourceDistribution[];
  proxyPath: string;
  proxyQueryParams: { key: string; value: string }[];
}

/** One PULL transfer: the paths the browser reads under its EDR endpoint, and the distributions storage fetches. */
export interface TransferOptions {
  proxyPath: string;
  proxyQueryParams: { key: string; value: string }[];
  paths: string[];
  bundle: SourceDistribution[];
}

function field(entry: any, ...keys: string[]): any {
  return keys.map(key => entry?.[key]).find(value => value !== undefined);
}

function text(value: any): string {
  const first = asList(value)[0];
  return typeof first === 'string' ? first : first?.['@value'] ?? first?.['@id'] ?? '';
}

/** What a dataset of the provider's DSP catalog offers by PULL; a dataset without PULL entries gets a plain PULL. */
export function offerDistributions(dataset: any): OfferDistributions {
  const sources = new Map<string, SourceDistribution>();
  let hasGeneric = false;
  let hasPull = false;
  for (const entry of asList(field(dataset, 'distribution', 'dcat:distribution', DCAT + 'distribution'))) {
    if (text(field(entry, 'format', 'dct:format', DCT + 'format')) !== PULL) continue;
    hasPull = true;
    // only our provider's entries carry a source; selecting anything else would read another sub-path or the base URL
    const source = text(field(entry, 'edc:sourceDistribution', 'sourceDistribution', EDC + 'sourceDistribution'));
    if (!DISTRIBUTION_ID.test(source)) {
      hasGeneric = true;
    } else if (!sources.has(source)) {
      sources.set(source, {
        id: source,
        title: text(field(entry, 'dct:title', DCT + 'title')),
        description: text(field(entry, 'dct:description', DCT + 'description')),
        mediaType: text(field(entry, 'dcat:mediaType', DCAT + 'mediaType')).replace(IANA_MEDIA_TYPES, ''),
      });
    }
  }
  if (!hasPull) {
    return { sources: [], hasGeneric: true, baseDownloadable: true };
  }
  const baseDownloadable = text(field(dataset, 'edc:baseUrlDownloadable', 'baseUrlDownloadable', EDC + 'baseUrlDownloadable')) !== 'false';
  return { sources: [...sources.values()], hasGeneric, baseDownloadable };
}

/** The dataset without its PUSH entries, for display: the dashboard offers PULL only, the provider still publishes both. */
export function withoutPushEntries(dataset: any): any {
  const key = ['distribution', 'dcat:distribution', DCAT + 'distribution'].find(name => dataset?.[name] !== undefined);
  if (!key) return dataset;
  const entries = asList(dataset[key]).filter(entry => text(field(entry, 'format', 'dct:format', DCT + 'format')) !== 'HttpData-PUSH');
  return { ...dataset, [key]: entries };
}

const SHOWN_ELSEWHERE = ['@id', '@type', '@context', 'id', 'hasPolicy', 'odrl:hasPolicy'];
// the connector's own fields; other edc: keys are the provider's metadata
const CONNECTOR_FIELDS = ['id', 'name', 'version', 'contenttype', 'baseUrl', 'proxyPath', 'proxyQueryParams', 'metadata', 'baseUrlDownloadable', 'originator', 'participantId'];

export function datasetMetadata(dataset: any): any {
  const connectorField = (key: string) => CONNECTOR_FIELDS.some(field => key === `edc:${field}` || key === EDC + field);
  return Object.fromEntries(Object.entries(withoutPushEntries(dataset))
    .filter(([key]) => !SHOWN_ELSEWHERE.includes(key) && !connectorField(key)));
}

export function transferOptions(choice: TransferChoice): TransferOptions {
  const ids = choice.distributions.map(distribution => distribution.id);
  return {
    proxyPath: ids.length ? '' : choice.proxyPath,
    proxyQueryParams: choice.proxyQueryParams,
    paths: ids.length ? ids.map(id => `distributions/${id}`) : [choice.proxyPath],
    bundle: choice.distributions,
  };
}

export function downloadName(assetId: string, path: string): string {
  const distribution = path.match(/^distributions\/(.+)$/)?.[1];
  return distribution ? `${assetId}-${distribution.replace(/[^A-Za-z0-9._-]/g, '_')}` : assetId;
}
