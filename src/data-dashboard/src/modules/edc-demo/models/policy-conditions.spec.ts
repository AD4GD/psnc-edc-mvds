import { Conditions, LOCATIONS, noConditions, permissionsFor, search, takePermission } from './policy-conditions';

const RESEARCH = 'https://w3id.org/dpv#ScientificResearch';
const filled: Conditions = {
  locations: ['PL', 'DE'], locationOperator: 'isAnyOf', purposes: [RESEARCH], purposeOperator: 'eq', roles: ['ServiceProvider', 'ServiceConsumer'], legalAdherence: true,
  from: '2027-01-01T08:00:00', until: '2027-02-01T08:00:00',
};
const constraint = (permission: any) => permission.constraint[0];

describe('search', () => {
  it('finds a country by its code and by its name', () => {
    expect(search(LOCATIONS, 'pl')[0].label).toBe('Poland (PL)');
    expect(search(LOCATIONS, 'Pola')[0].value).toBe('PL');
    expect(search(LOCATIONS, 'xyz')).toEqual([]);
    expect(search(LOCATIONS, '')[0].value).toBe('EU');
  });
});

describe('permissionsFor', () => {
  it('asks nothing for an empty form', () => {
    expect(permissionsFor(noConditions())).toEqual([]);
  });

  it('puts several values into one text', () => {
    const [location, purpose] = permissionsFor(filled);
    expect(constraint(location)).toEqual({ leftOperand: 'https://w3id.org/edc/v0.0.1/ns/regionLocation', operator: 'isAnyOf', rightOperand: 'PL,DE' });
    expect(constraint(purpose)).toEqual({ leftOperand: 'https://w3id.org/edc/v0.0.1/ns/purpose', operator: 'eq', rightOperand: RESEARCH });
  });

  it('keeps the chosen operator for a single value', () => {
    const operators = (conditions: Partial<Conditions>) => permissionsFor({ ...noConditions(), ...conditions }).map(p => constraint(p).operator);
    expect(operators({ locations: ['PL'], purposes: [RESEARCH] })).toEqual(['isAnyOf', 'isAnyOf']);
    expect(operators({ locations: ['PL'], locationOperator: 'eq', purposes: [RESEARCH] })).toEqual(['eq', 'isAnyOf']);
  });

  it('accepts a period with one end only', () => {
    const [period] = permissionsFor({ ...noConditions(), until: '2027-02-01T08:00' });
    expect(period.constraint.map((c: any) => c.operator)).toEqual(['lteq']);
  });
});

describe('takePermission', () => {
  const take = (permissions: any[]) => {
    const conditions = noConditions();
    return { taken: permissions.map(p => takePermission(conditions, p)), conditions };
  };

  it('reads back what the form saved', () => {
    const { taken, conditions } = take(permissionsFor(filled));
    expect(taken.every(t => t)).toBeTrue();
    expect(conditions).toEqual(filled);
  });

  it('reads the prefixed form the connector returns', () => {
    const { taken, conditions } = take([{
      'odrl:action': { '@id': 'odrl:use' },
      'odrl:constraint': { 'odrl:leftOperand': { '@id': 'https://w3id.org/psnc/policy/v1/location' }, 'odrl:operator': { '@id': 'odrl:eq' }, 'odrl:rightOperand': 'PL' },
    }, { action: 'use', constraint: [{ leftOperand: 'edc:purpose', operator: 'eq', rightOperand: RESEARCH }] }]);
    expect(taken).toEqual([true, true]);
    expect(conditions).toEqual({ ...noConditions(), locations: ['PL'], locationOperator: 'eq', purposes: [RESEARCH], purposeOperator: 'eq' });
  });

  it('leaves alone what the form cannot show exactly', () => {
    const rule = (leftOperand: string, operator: string, rightOperand: string) => ({ action: 'use', constraint: [{ leftOperand, operator, rightOperand }] });
    const location = 'https://w3id.org/psnc/policy/v1/location';
    const { taken, conditions } = take([
      rule(location, 'isNoneOf', 'PL'), rule(location, 'eq', 'pl'), rule('https://w3id.org/psnc/policy/v1/membership', 'eq', 'active'),
      { ...rule(location, 'eq', 'PL'), duty: [{ action: 'x' }] }, { action: 'use' },
      rule(location, 'eq', 'PL'), rule(location, 'eq', 'DE'),
    ]);
    expect(taken).toEqual([false, false, false, false, false, true, false]);
    expect(conditions.locations).toEqual(['PL']);
  });
});
