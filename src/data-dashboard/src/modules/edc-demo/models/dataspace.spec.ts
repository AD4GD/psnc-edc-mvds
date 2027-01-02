import { descriptionOf, differences, draftOf, withIssuers, withTypes } from './dataspace';

const hub = { id: 'did:web:hub', supportedTypes: ['A', 'B'] };
const saved = { dataspaceId: 'https://ds', catalogRole: null, sourceUrl: 'https://hub/list', trustedIssuers: [hub] };

describe('data space description', () => {
  it('survives editing unchanged', () => {
    expect(descriptionOf(draftOf(saved))).toEqual(saved);
    expect(differences(saved, descriptionOf(draftOf(saved)))).toEqual([]);
  });

  it('reads types separated by commas, spaces or lines, once each', () => {
    const draft = { ...draftOf(null), issuers: [{ id: ' did:web:hub ', types: withTypes(['A'], 'A,B  C\nB,') }] };
    expect(descriptionOf(draft).trustedIssuers).toEqual([{ id: 'did:web:hub', supportedTypes: ['A', 'B', 'C'] }]);
  });

  it('adds issuers without dropping what is there', () => {
    const merged = descriptionOf(withIssuers(draftOf(saved), [{ id: 'did:web:hub', supportedTypes: ['B', 'C'] }, { id: 'did:web:soil', supportedTypes: ['S'] }]));
    expect(merged).toEqual({ ...saved, trustedIssuers: [{ id: 'did:web:hub', supportedTypes: ['A', 'B', 'C'] }, { id: 'did:web:soil', supportedTypes: ['S'] }] });
  });

  it('keeps where the schemas are, and names a changed one', () => {
    const schemaUrls = { A: 'https://hub/schemas/A' };
    const published = { ...saved, trustedIssuers: [{ ...hub, schemaUrls }] };
    expect(descriptionOf(draftOf(published))).toEqual(published);
    expect(descriptionOf(withIssuers(draftOf(saved), published.trustedIssuers))).toEqual(published);
    expect(differences(saved, published)).toEqual(['Schema of A: not set → https://hub/schemas/A']);
  });

  it('names every change, and none for another order', () => {
    expect(differences(saved, { ...saved, trustedIssuers: [{ id: 'did:web:hub', supportedTypes: ['B', 'A'] }] })).toEqual([]);
    expect(differences(saved, { trustedIssuers: [{ id: 'did:web:hub', supportedTypes: ['B', 'C'] }], sourceUrl: 'https://hub/list' })).toEqual([
      'Data space id: https://ds → not set',
      'Trust did:web:hub for C',
      'Stop trusting did:web:hub for A',
    ]);
  });
});
