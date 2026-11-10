// The distribution model: src/edc-connector/extensions/dcat-distributions/README.md

export const DISTRIBUTION_ID = /^[A-Za-z0-9._~:-]{1,128}$/;

// the connector adds these to the catalog entries and rejects them in an asset
const CONNECTOR_FIELDS = ['@type', 'dcat:accessURL', 'dcat:downloadURL', 'dcat:accessService', 'dct:format'];
const EDITED_FIELDS = { title: 'dct:title', description: 'dct:description', mediaType: 'dcat:mediaType' } as const;

/** One source distribution as the form edits it; `entry` keeps the fields the form does not show. */
export interface DistributionRow {
  id: string;
  title: string;
  description: string;
  mediaType: string;
  url: string;
  entry: Record<string, any>;
}

export function asList(value: any): any[] {
  return value === undefined || value === null ? [] : Array.isArray(value) ? value : [value];
}

function text(value: any): string {
  const first = asList(value)[0];
  return typeof first === 'string' ? first : first?.['@value'] ?? first?.['@id'] ?? '';
}

function row(entry: Record<string, any>, url: string): DistributionRow {
  return {
    id: entry['@id'] ?? '',
    title: text(entry[EDITED_FIELDS.title]),
    description: text(entry[EDITED_FIELDS.description]),
    mediaType: text(entry[EDITED_FIELDS.mediaType]),
    url,
    entry,
  };
}

export function emptyRow(taken: DistributionRow[]): DistributionRow {
  let n = taken.length + 1;
  while (taken.some(existing => existing.id === `distribution-${n}`)) n++;
  return row({ '@id': `distribution-${n}` }, '');
}

/** The distributions of an asset in the distribution model. */
export function distributionRows(properties: Record<string, any>, dataAddress: Record<string, any>): DistributionRow[] {
  let urls: Record<string, string> = {};
  try {
    urls = JSON.parse(dataAddress['distributionUrls'] || '{}');
  } catch {
    // the connector's validator rejects such an asset; the form shows the rows without URLs
  }
  return asList(properties['dcat:distribution']).map(entry => row(entry, urls[entry['@id']] ?? ''));
}

/** The distributions of a `metadata` record from before the distribution model, with their URLs moved out. */
export function legacyDistributionRows(metadata: Record<string, any>): DistributionRow[] {
  return asList(metadata['dcat:distribution']).map(source => {
    const entry = Object.fromEntries(Object.entries(source).filter(([key]) => !CONNECTOR_FIELDS.includes(key)));
    // dct:format in DSP names the transfer type; the file format is dcat:mediaType
    if (source['dct:format'] && !entry['dcat:mediaType']) {
      entry['dcat:mediaType'] = source['dct:format'];
    }
    return row(entry, text(source['dcat:accessURL']) || text(source['dcat:downloadURL']));
  });
}

/** `dcat:distribution` for the properties and `distributionUrls` for the dataAddress. */
export function distributionsForSave(rows: DistributionRow[]): { entries: Record<string, any>[]; urls: Record<string, string> } {
  const entries = rows.map(current => {
    const entry: Record<string, any> = { ...current.entry, '@id': current.id.trim() };
    for (const [field, key] of Object.entries(EDITED_FIELDS)) {
      const value = current[field as keyof typeof EDITED_FIELDS].trim();
      // an untouched field keeps its original value, e.g. a language-tagged title
      if (value === text(current.entry[key])) continue;
      if (value) entry[key] = value;
      else delete entry[key];
    }
    return entry;
  });
  const urls = Object.fromEntries(rows.map(current => [current.id.trim(), current.url.trim()]));
  return { entries, urls };
}

/** What the connector's asset validator would reject, so the form can say it before sending. */
export function distributionErrors(rows: DistributionRow[], baseUrl: string): string[] {
  const errors: string[] = [];
  const ids = rows.map(current => current.id.trim());
  ids.forEach((id, i) => {
    if (!DISTRIBUTION_ID.test(id)) {
      errors.push(`Distribution ${i + 1}: the id may use only A-Z a-z 0-9 . _ ~ : - (max 128)`);
    } else if (ids.indexOf(id) !== i) {
      errors.push(`Distribution ${i + 1}: the id "${id}" is used twice`);
    }
    if (!isHttpUrl(rows[i].url.trim())) {
      errors.push(`Distribution ${i + 1}: the URL must be an http(s) URL`);
    }
  });
  if (rows.length === 0 && !baseUrl.trim()) {
    errors.push('Give a base URL or at least one distribution: there is nothing to download');
  }
  return errors;
}

function isHttpUrl(value: string): boolean {
  try {
    const url = new URL(value);
    return (url.protocol === 'http:' || url.protocol === 'https:') && url.hostname !== '';
  } catch {
    return false;
  }
}
