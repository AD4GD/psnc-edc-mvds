import { accessibilityFor, PARTICIPANT_LEFT_OPERAND } from './participant-restriction';

const ODRL = 'http://www.w3.org/ns/odrl/2/';
const PSNC = 'https://w3id.org/psnc/policy/v1/';
const me = 'did:web:me';

function constraint(leftOperand: string, operator: string, rightOperand: string) {
  return { [ODRL + 'leftOperand']: { '@id': leftOperand }, [ODRL + 'operator']: { '@id': ODRL + operator }, [ODRL + 'rightOperand']: rightOperand };
}

function policy(permissionConstraints: any[], prohibitionConstraints: any[] = []) {
  return {
    [ODRL + 'permission']: { [ODRL + 'action']: { '@id': ODRL + 'use' }, [ODRL + 'constraint']: permissionConstraints },
    [ODRL + 'prohibition']: { [ODRL + 'action']: { '@id': ODRL + 'use' }, [ODRL + 'constraint']: prohibitionConstraints },
  };
}

describe('accessibilityFor', () => {
  it('is yes for an unrestricted policy, whatever the DID; the bare prohibition is ignored', () => {
    expect(accessibilityFor(policy([]), undefined)).toEqual({ verdict: 'yes' });
  });

  it('decides on the participant constraints', () => {
    const onlyMe = policy([constraint(PARTICIPANT_LEFT_OPERAND, 'isAnyOf', `did:web:other, ${me}`)]);
    const exceptMe = policy([constraint(PARTICIPANT_LEFT_OPERAND, 'isNoneOf', me)]);

    expect(accessibilityFor(onlyMe, me)).toEqual({ verdict: 'yes' });
    expect(accessibilityFor(onlyMe, 'did:web:third')).toEqual({ verdict: 'no' });
    expect(accessibilityFor(exceptMe, me)).toEqual({ verdict: 'no' });
    expect(accessibilityFor(onlyMe, undefined)).toEqual({ verdict: 'unknown' });
  });

  it('turns the other constraints into conditions', () => {
    const conditional = policy(
      [constraint(PARTICIPANT_LEFT_OPERAND, 'eq', me), constraint(PSNC + 'purpose', 'eq', 'research'),
        constraint(PSNC + 'timeInterval', 'lteq', '2027-01-31')],
      [constraint(PSNC + 'location', 'eq', 'US')],
    );

    expect(accessibilityFor(conditional, me)).toEqual({
      verdict: 'conditional',
      conditions: ['purpose is research', 'until 2027-01-31', 'not when region is US'],
    });
    expect(accessibilityFor(conditional, 'did:web:other')).toEqual({ verdict: 'no' });
  });

  it('reads bare terms as the management API returns them', () => {
    const bare = { permission: [{ action: 'use', constraint: [{ leftOperand: PSNC + 'membership', operator: 'odrl:eq', rightOperand: 'active' }] }] };

    expect(accessibilityFor(bare, me)).toEqual({ verdict: 'conditional', conditions: ['membership is active'] });
  });
});
