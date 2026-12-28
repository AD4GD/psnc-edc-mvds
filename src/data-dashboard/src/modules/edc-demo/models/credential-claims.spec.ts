import { claimPermission, conditionWarnings, CredentialClaims } from './credential-claims';

const credential: CredentialClaims = {
  type: 'TrustedParticipantCredential', issuers: ['did:web:ishare'], requested: true,
  claims: [{ path: 'dataspaces.roles.type', type: 'string', list: true, values: [] }],
};

describe('claimPermission', () => {
  it('names the claim and joins several values', () => {
    expect(claimPermission({ type: 'TrustedParticipantCredential', path: 'dataspaces.roles.type', operator: 'isAnyOf', values: ['A', ' B ', ''] })).toEqual({
      action: 'use',
      constraint: [{
        leftOperand: 'https://w3id.org/psnc/policy/v1/claim/TrustedParticipantCredential/dataspaces.roles.type',
        operator: 'isAnyOf', rightOperand: 'A,B',
      }],
    });
  });

  it('keeps a comma in a single value', () => {
    expect(JSON.stringify(claimPermission({ type: 'T', path: 'name', operator: 'eq', values: ['PSNC, Poznan'] }))).toContain('"rightOperand":"PSNC, Poznan"');
  });

  it('is not there until the condition is complete', () => {
    expect(claimPermission({ type: '', path: 'name', operator: 'eq', values: ['x'] })).toBeUndefined();
    expect(claimPermission({ type: 'T', path: 'na me', operator: 'eq', values: ['x'] })).toBeUndefined();
    expect(claimPermission({ type: 'T', path: 'name', operator: 'eq', values: [' '] })).toBeUndefined();
  });
});

describe('conditionWarnings', () => {
  it('warns about a claim the schema does not have, and about a credential not everyone is asked for', () => {
    expect(conditionWarnings(credential, 'dataspaces.roles.type')).toEqual([]);
    expect(conditionWarnings(credential, 'nothing')[0]).toContain('refuse everyone');
    expect(conditionWarnings({ ...credential, requested: false }, 'dataspaces.roles.type')[0]).toContain('contract policy');
    expect(conditionWarnings({ ...credential, claims: [], problem: 'No schema' }, 'x').length).toBe(1);
  });
});
