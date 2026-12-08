import { CatalogRow, catalogRowErrors, catalogSettingsPatch, nameFor, ParticipantSettings } from './federated-catalogs';

const dsp: CatalogRow = { name: 'default', label: 'Data space catalog', type: 'dsp', address: 'http://fc.localhost/api/dsp/2025-1', id: 'did:web:fc', apiKey: '' };
const apiKey: CatalogRow = { name: 'other', label: 'Other', type: 'api-key', address: 'http://fc.localhost/api/catalog', id: '', apiKey: '' };

const settings: ParticipantSettings = {
  federatedCatalogs: { value: [dsp, apiKey].map(({ name, label, type, address, id }) => ({ name, label, type, address, id })), default: false },
  'federatedCatalogs.other.apiKey': { sensitive: true, set: true },
};

describe('catalogRowErrors', () => {
  it('accepts valid rows', () => {
    expect(catalogRowErrors([dsp, apiKey])).toEqual([{}, {}]);
  });

  it('checks the label, its uniqueness ignoring case, the address scheme and the DID of a DSP catalog', () => {
    const errors = catalogRowErrors([
      { ...dsp, label: ' ', address: 'ftp://x', id: '' },
      { ...dsp, id: 'fc.example' },
      { ...apiKey, label: 'data SPACE catalog' },
    ]);

    expect(errors[0].label).toContain('required');
    expect(errors[0].address).toBeDefined();
    expect(errors[0].id).toBeUndefined();
    expect(errors[1].id).toBeDefined();
    expect(errors[1].label).toContain('Another');
    expect(errors[2].label).toContain('Another');
    expect(errors[2].id).toBeUndefined();
  });
});

describe('nameFor', () => {
  it('derives a free identifier from the label', () => {
    expect(nameFor('CEADS Staging', [])).toBe('ceads-staging');
    expect(nameFor('Łódź  Catalog!', [])).toBe('odz-catalog');
    expect(nameFor('CEADS Staging', ['ceads-staging', 'ceads-staging-2'])).toBe('ceads-staging-3');
    expect(nameFor('***', [])).toBe('catalog');
  });
});

describe('catalogSettingsPatch', () => {
  it('sends the list without the DID of api-key catalogs and keeps a stored key when none is typed', () => {
    expect(catalogSettingsPatch([dsp, apiKey], settings)).toEqual({
      federatedCatalogs: [
        { name: 'default', label: 'Data space catalog', type: 'dsp', address: 'http://fc.localhost/api/dsp/2025-1', id: 'did:web:fc' },
        { name: 'other', label: 'Other', type: 'api-key', address: 'http://fc.localhost/api/catalog' },
      ],
    });
  });

  it('leaves out an empty DID, for the connector to read it from the catalog', () => {
    expect((catalogSettingsPatch([{ ...dsp, id: ' ' }], settings)['federatedCatalogs'] as any[])[0].id).toBeUndefined();
  });

  it('sends a new key', () => {
    expect(catalogSettingsPatch([{ ...apiKey, apiKey: 'k' }], settings)['federatedCatalogs.other.apiKey']).toBe('k');
  });

  it('keeps the identifier and the key of a relabelled catalog', () => {
    const relabelled = catalogSettingsPatch([dsp, { ...apiKey, label: 'Partner Space' }], settings);

    expect((relabelled['federatedCatalogs'] as any[])[1].name).toBe('other');
    expect('federatedCatalogs.other.apiKey' in relabelled).toBeFalse();
  });

  it('names a new catalog from its label and stores its key there; removes the key of a removed catalog', () => {
    const patch = catalogSettingsPatch([dsp, { ...apiKey, name: '', label: 'Default', apiKey: 'k' }], settings);

    expect((patch['federatedCatalogs'] as any[])[1].name).toBe('default-2');
    expect(patch['federatedCatalogs.default-2.apiKey']).toBe('k');
    expect(patch['federatedCatalogs.other.apiKey']).toBeNull();
  });
});
