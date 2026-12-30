import { Conditions, noConditions, permissionsFor, ROLES, search, takePermission } from './policy-conditions';

const filled: Conditions = {
  roles: ['ServiceProvider', 'ServiceConsumer'], legalAdherence: true, from: '2027-01-01T08:00:00', until: '2027-02-01T08:00:00',
};
const ROLE = 'https://w3id.org/psnc/policy/v1/role';
const constraint = (permission: any) => permission.constraint[0];

describe('search', () => {
  it('finds a role by its value and by its name', () => {
    expect(search(ROLES, 'serviceprovider')[0].value).toBe('ServiceProvider');
    expect(search(ROLES, 'service con')[0].value).toBe('ServiceConsumer');
    expect(search(ROLES, 'xyz')).toEqual([]);
    expect(search(ROLES, '')).toEqual(ROLES);
  });
});

describe('permissionsFor', () => {
  it('asks nothing for an empty form', () => {
    expect(permissionsFor(noConditions())).toEqual([]);
  });

  it('puts several values into one text', () => {
    expect(constraint(permissionsFor(filled)[0])).toEqual({ leftOperand: ROLE, operator: 'isAnyOf', rightOperand: 'ServiceProvider,ServiceConsumer' });
    expect(constraint(permissionsFor({ ...noConditions(), roles: ['ServiceProvider'] })[0]).operator).toBe('eq');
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
      'odrl:constraint': { 'odrl:leftOperand': { '@id': ROLE }, 'odrl:operator': { '@id': 'odrl:eq' }, 'odrl:rightOperand': 'ServiceProvider' },
    }]);
    expect(taken).toEqual([true]);
    expect(conditions).toEqual({ ...noConditions(), roles: ['ServiceProvider'] });
  });

  it('leaves alone what the form cannot show exactly', () => {
    const rule = (leftOperand: string, operator: string, rightOperand: string) => ({ action: 'use', constraint: [{ leftOperand, operator, rightOperand }] });
    const { taken, conditions } = take([
      rule(ROLE, 'isNoneOf', 'ServiceProvider'), rule(ROLE, 'eq', 'serviceprovider'), rule('https://w3id.org/psnc/policy/v1/membership', 'eq', 'active'),
      rule('https://w3id.org/edc/v0.0.1/ns/purpose', 'eq', 'research'),
      { ...rule(ROLE, 'eq', 'ServiceProvider'), duty: [{ action: 'x' }] }, { action: 'use' },
      rule(ROLE, 'eq', 'ServiceProvider'), rule(ROLE, 'eq', 'ServiceConsumer'),
    ]);
    expect(taken).toEqual([false, false, false, false, false, false, true, false]);
    expect(conditions.roles).toEqual(['ServiceProvider']);
  });
});
