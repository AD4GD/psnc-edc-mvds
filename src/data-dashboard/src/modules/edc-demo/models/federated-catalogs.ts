export type FederatedCatalogType = 'dsp' | 'api-key';

export interface FederatedCatalog {
  /** stable identifier: the request path and the API key setting; generated once, never shown */
  name: string;
  label?: string;
  type: FederatedCatalogType;
  address: string;
  id?: string;
}

/** One entry of the participant settings: a plain value, or for a secret only whether it is set. */
export interface ParticipantSetting<T = unknown> {
  value?: T;
  default?: boolean;
  sensitive?: boolean;
  set?: boolean;
}

export type ParticipantSettings = Record<string, ParticipantSetting | undefined>;

export const FEDERATED_CATALOGS = 'federatedCatalogs';

export const apiKeySetting = (name: string) => `${FEDERATED_CATALOGS}.${name}.apiKey`;

export const catalogsOf = (settings: ParticipantSettings): FederatedCatalog[] =>
  (settings[FEDERATED_CATALOGS]?.value as FederatedCatalog[] | undefined) ?? [];

export const labelOf = (catalog: FederatedCatalog): string => catalog.label || catalog.name;

/** A catalog as edited in the form; name is empty until saved; apiKey is a key to store, empty keeps the current one. */
export interface CatalogRow extends Required<FederatedCatalog> {
  apiKey: string;
}

export interface CatalogRowErrors {
  label?: string;
  address?: string;
  id?: string;
}

const MAX_LABEL = 100;

export function catalogRows(settings: ParticipantSettings): CatalogRow[] {
  return catalogsOf(settings).map(c => ({ name: c.name, label: labelOf(c), type: c.type, address: c.address, id: c.id ?? '', apiKey: '' }));
}

/** A new identifier from the label, e.g. "CEADS Staging" -> "ceads-staging", "-2" etc. when taken. */
export function nameFor(label: string, taken: string[]): string {
  const base = label.normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
    .replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 56) || 'catalog';
  let name = base;
  for (let i = 2; taken.includes(name); i++) {
    name = `${base}-${i}`;
  }
  return name;
}

export function catalogRowErrors(rows: CatalogRow[]): CatalogRowErrors[] {
  return rows.map(row => {
    const errors: CatalogRowErrors = {};
    const label = row.label.trim().toLowerCase();
    if (label === '' || label.length > MAX_LABEL) {
      errors.label = `A name of 1 to ${MAX_LABEL} characters is required.`;
    } else if (rows.filter(other => other.label.trim().toLowerCase() === label).length > 1) {
      errors.label = 'Another catalog has this name.';
    }
    if (!isHttpUrl(row.address)) {
      errors.address = 'An http(s) address is required.';
    }
    // optional: left empty, the connector reads it from the catalog
    if (row.type === 'dsp' && row.id.trim() !== '' && !row.id.trim().startsWith('did:')) {
      errors.id = 'A DID starts with "did:".';
    }
    return errors;
  });
}

/** The PATCH body: the whole list, new keys, and null for keys no api-key catalog uses any more. */
export function catalogSettingsPatch(rows: CatalogRow[], settings: ParticipantSettings): Record<string, unknown> {
  const taken = rows.map(row => row.name).filter(Boolean);
  rows = rows.map(row => {
    if (row.name) {
      return row;
    }
    const name = nameFor(row.label, taken);
    taken.push(name);
    return { ...row, name };
  });
  const patch: Record<string, unknown> = {
    [FEDERATED_CATALOGS]: rows.map(({ name, label, type, address, id }) => {
      const common = { name, label: label.trim(), type, address: address.trim() };
      return type === 'dsp' && id.trim() !== '' ? { ...common, id: id.trim() } : common;
    }),
  };
  for (const row of rows) {
    if (row.type === 'api-key' && row.apiKey !== '') {
      patch[apiKeySetting(row.name)] = row.apiKey;
    }
  }
  const usedKeys = rows.filter(row => row.type === 'api-key').map(row => apiKeySetting(row.name));
  for (const key of Object.keys(settings)) {
    if (key.startsWith(`${FEDERATED_CATALOGS}.`) && key.endsWith('.apiKey') && settings[key]?.set && !usedKeys.includes(key)) {
      patch[key] = null;
    }
  }
  return patch;
}

function isHttpUrl(value: string): boolean {
  try {
    return ['http:', 'https:'].includes(new URL(value.trim()).protocol);
  } catch {
    return false;
  }
}
