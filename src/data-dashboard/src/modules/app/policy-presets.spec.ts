import { presetsForProfile } from './policy-presets';

describe('presetsForProfile', () => {
  const ids = (profile?: 'dsh' | 'ishare') => presetsForProfile(profile).map(p => p.id);

  it('offers purpose and location on both profiles', () => {
    expect(ids('dsh')).toEqual(jasmine.arrayContaining(['purpose', 'location']));
    expect(ids('ishare')).toEqual(jasmine.arrayContaining(['purpose', 'location']));
  });

  it('offers role and legal adherence on the iSHARE profile only', () => {
    expect(ids('ishare')).toEqual(jasmine.arrayContaining(['role', 'legaladherence']));
    expect(ids('dsh')).not.toContain('role');
    expect(ids()).not.toContain('legaladherence');
  });
});
