import { datasetMetadata, offerDistributions, PULL, TransferChoice, transferOptions, withoutPushEntries } from './offer-distributions';

const PUSH = 'HttpData-PUSH';
const service = { '@id': 'svc', '@type': 'DataService' };
const generic = (format: string) => ({ '@type': 'Distribution', format, accessService: service });
const source = (id: string, format: string, extra: object = {}) => ({
  '@id': `${id}#${format}`, '@type': 'Distribution', format, accessService: service, 'edc:sourceDistribution': id, ...extra,
});

describe('offerDistributions', () => {
  it('groups the PULL entries of a dataset from our provider by source', () => {
    const items = { 'dct:description': 'STAC items', 'dcat:mediaType': 'http://www.iana.org/assignments/media-types/application/geo+json' };
    const offered = offerDistributions({
      distribution: [generic(PULL), generic(PUSH), source('items', PULL, items), source('items', PUSH, items), source('preview', PULL),
        source('push-only', PUSH)],
    });

    expect(offered.sources).toEqual([
      { id: 'items', title: '', description: 'STAC items', mediaType: 'application/geo+json' },
      { id: 'preview', title: '', description: '', mediaType: '' },
    ]);
    expect(offered.hasGeneric).toBeTrue();
  });

  it('offers no selection for a plain EDC provider or a dataset without PULL entries', () => {
    const plain = offerDistributions({ 'dcat:distribution': { 'dct:format': { '@id': PULL }, 'dcat:accessURL': 'https://x' } });
    expect(plain).toEqual({ sources: [], hasGeneric: true, baseDownloadable: true });

    expect(offerDistributions({ distribution: [source('items', PUSH)] })).toEqual({ sources: [], hasGeneric: true, baseDownloadable: true });
  });

  it('requires a selection when only source entries are offered', () => {
    expect(offerDistributions({ distribution: source('items', PULL) }).hasGeneric).toBeFalse();
  });

  it('reads the published base URL flag, defaulting to downloadable', () => {
    const entries = [generic(PULL), source('items', PULL)];
    expect(offerDistributions({ distribution: entries }).baseDownloadable).toBeTrue();
    expect(offerDistributions({ distribution: entries, 'edc:baseUrlDownloadable': 'false' }).baseDownloadable).toBeFalse();
  });
});

describe('withoutPushEntries', () => {
  it('drops the PUSH entries in any spelling of the key and keeps the rest of the dataset', () => {
    const entries = [generic(PULL), generic(PUSH), source('items', PULL), source('items', PUSH)];
    for (const key of ['distribution', 'dcat:distribution', 'http://www.w3.org/ns/dcat#distribution']) {
      const shown = withoutPushEntries({ [key]: entries, 'dct:title': 't' });
      expect(shown[key]).toEqual([generic(PULL), source('items', PULL)]);
      expect(shown['dct:title']).toBe('t');
    }
  });

  it('reads the format as a plain string or as an IRI, and leaves a dataset without distributions alone', () => {
    const iri = { 'dct:format': { '@id': PUSH } };
    expect(withoutPushEntries({ distribution: [iri, generic(PULL)] }).distribution).toEqual([generic(PULL)]);
    expect(withoutPushEntries({ 'dct:title': 't' })).toEqual({ 'dct:title': 't' });
  });

  it('does not change the dataset it is given', () => {
    const dataset = { distribution: [generic(PUSH)] };
    withoutPushEntries(dataset);
    expect(dataset.distribution.length).toBe(1);
  });
});

describe('transferOptions', () => {
  const items = { id: 'items', title: 'Items', description: '', mediaType: 'application/geo+json' };
  const preview = { id: 'preview', title: '', description: '', mediaType: 'image/png' };
  const choice = (distributions: any[]): TransferChoice =>
    ({ destination: 'local', distributions, proxyPath: 'sub', proxyQueryParams: [] });

  it('reads every selected distribution in one transfer and drops the custom path', () => {
    const options = transferOptions(choice([items, preview]));
    expect(options.paths).toEqual(['distributions/items', 'distributions/preview']);
    expect(options.proxyPath).toBe('');
    expect(options.bundle).toEqual([items, preview]);
  });

  it('keeps the custom path without a selection', () => {
    expect(transferOptions(choice([]))).toEqual({ proxyPath: 'sub', proxyQueryParams: [], paths: ['sub'], bundle: [] });
  });
});

describe('datasetMetadata', () => {
  it('keeps the provider\'s edc: metadata and drops the connector\'s own fields', () => {
    const metadata = datasetMetadata({
      '@id': 'a', '@type': 'dcat:Dataset', 'edc:name': 'n', 'edc:contenttype': 'application/json', 'edc:version': '1.0', 'edc:baseUrlDownloadable': 'true',
      'edc:endpointTemplate': '/x/{id}', 'https://w3id.org/edc/v0.0.1/ns/exampleCall': '/x/1', 'dct:publisher': 'PCSS',
    });
    expect(metadata).toEqual({ 'edc:endpointTemplate': '/x/{id}', 'https://w3id.org/edc/v0.0.1/ns/exampleCall': '/x/1', 'dct:publisher': 'PCSS' });
  });
});
