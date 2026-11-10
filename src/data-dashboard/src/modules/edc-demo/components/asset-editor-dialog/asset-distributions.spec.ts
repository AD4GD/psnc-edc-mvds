import {
  distributionErrors, distributionRows, distributionsForSave, emptyRow, legacyDistributionRows,
} from './asset-distributions';

describe('asset distributions', () => {
  // as GET returns a migrated asset: a single distribution as an object, a language-tagged title
  const properties = {
    'dcat:distribution': {
      '@id': 'urn:stac:x:items', 'dct:license': 'other',
      'dct:title': { '@value': 'Items', '@language': 'en' }, 'dcat:mediaType': 'application/geo+json',
    },
  };
  const dataAddress = { distributionUrls: '{"urn:stac:x:items": "https://example.org/items"}' };

  it('reads the entries with their URLs and saves edits without losing untouched fields', () => {
    const rows = distributionRows(properties, dataAddress);
    expect(rows.map(row => [row.id, row.title, row.url])).toEqual([['urn:stac:x:items', 'Items', 'https://example.org/items']]);

    rows[0].description = 'STAC items';
    rows[0].mediaType = '';
    expect(distributionsForSave(rows)).toEqual({
      entries: [{
        '@id': 'urn:stac:x:items', 'dct:license': 'other',
        'dct:title': { '@value': 'Items', '@language': 'en' }, 'dct:description': 'STAC items',
      }],
      urls: { 'urn:stac:x:items': 'https://example.org/items' },
    });
  });

  it('moves the URL out of a legacy metadata distribution and drops the connector fields', () => {
    const rows = legacyDistributionRows({
      'dcat:distribution': [{
        '@id': 'a', '@type': 'dcat:Distribution', 'dcat:accessURL': { '@id': 'https://source/a' },
        'dct:format': 'text/csv', 'dcat:accessService': {},
      }],
    });
    expect(rows[0].url).toBe('https://source/a');
    expect(distributionsForSave(rows).entries).toEqual([{ '@id': 'a', 'dcat:mediaType': 'text/csv' }]);
  });

  it('reports what the connector validator rejects', () => {
    expect(distributionErrors(distributionRows(properties, dataAddress), 'https://base')).toEqual([]);
    const nothing = ['Give a base URL or at least one distribution: there is nothing to download'];
    expect(distributionErrors([], '')).toEqual(nothing);
    expect(distributionErrors([], ' ')).toEqual(nothing);
    expect(distributionErrors([], 'https://base')).toEqual([]);
    expect(distributionErrors(distributionRows(properties, dataAddress), '')).toEqual([]);

    const rows = [emptyRow([]), emptyRow([])];
    rows[0].url = 'ftp://x';
    rows[1].url = 'https://ok';
    expect(distributionErrors(rows, '')).toEqual([
      'Distribution 1: the URL must be an http(s) URL', 'Distribution 2: the id "distribution-1" is used twice',
    ]);
    rows[0].id = 'has space';
    expect(distributionErrors(rows, '')[0]).toContain('may use only');
    expect(emptyRow(rows.slice(1)).id).toBe('distribution-2');
  });
});
