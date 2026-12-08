/** leftOperand of the connector's participant constraint (psnc-policy-engine). */
export const PARTICIPANT_LEFT_OPERAND = 'https://w3id.org/psnc/policy/v1/participant';

const ODRL_NS = 'http://www.w3.org/ns/odrl/2/';
const ALLOW_OPERATORS = ['isAnyOf', 'eq'];
const EXCLUDE_OPERATORS = ['isNoneOf', 'neq'];

export interface Audience {
  /** the policy applies to these participants only; undefined when it is not restricted to a list */
  only?: string[];
  /** the policy never applies to these participants */
  except: string[];
}

/**
 * The permission that restricts a policy to the given participants, or undefined for all participants.
 * The DIDs go into one comma-separated string: the connector stores a JSON array operand in a form that never matches.
 */
export function participantPermission(dids: string[]): any | undefined {
  return dids.length
    ? { action: 'use', constraint: [{ leftOperand: PARTICIPANT_LEFT_OPERAND, operator: 'isAnyOf', rightOperand: dids.join(',') }] }
    : undefined;
}

/** The participants of a permission that only restricts its policy to them, as participantPermission writes it. */
export function participantsOfPermission(permission: any): string[] | undefined {
  const constraints = asArray(term(permission, 'constraint'));
  const restrictsOnly = localName(idOf(term(permission, 'action'))) === 'use'
    && !term(permission, 'duty')
    && constraints.length > 0
    && constraints.every(constraint => isParticipantConstraint(constraint) && ALLOW_OPERATORS.includes(operatorOf(constraint)));
  return restrictsOnly ? unique(constraints.flatMap(didsOf)) : undefined;
}

/**
 * Who a policy applies to: its ODRL assignee and the participant constraints of its permissions and prohibitions.
 * Accepts policies as the management API and the catalogs return them: bare, "odrl:"-prefixed or expanded terms.
 */
export function audienceOf(policy: any): Audience {
  const allowLists: string[][] = [];
  const except: string[] = [];

  const assignee = idOf(term(policy, 'assignee'));
  if (assignee) {
    allowLists.push([assignee]);
  }
  const rules = [
    ...asArray(policy?.permissions ?? term(policy, 'permission')).map(rule => ({ rule, prohibited: false })),
    ...asArray(policy?.prohibitions ?? term(policy, 'prohibition')).map(rule => ({ rule, prohibited: true })),
  ];
  for (const { rule, prohibited } of rules) {
    for (const constraint of asArray(term(rule, 'constraint')).filter(isParticipantConstraint)) {
      // a prohibition applies to the participants its constraint matches, so it excludes them
      const allows = ALLOW_OPERATORS.includes(operatorOf(constraint)) !== prohibited;
      if (allows) {
        allowLists.push(didsOf(constraint));
      } else {
        except.push(...didsOf(constraint));
      }
    }
  }

  // every restriction must hold, so the participants allowed are those on all allow lists
  const only = allowLists.length ? allowLists.reduce((left, right) => left.filter(did => right.includes(did))) : undefined;
  return { only: only && unique(only), except: unique(except) };
}

/** Who a policy applies to, for display: an optional heading and the participants listed under it. */
export function audienceSummary(policy: any): { heading?: string, participants: string[] } {
  const { only, except } = audienceOf(policy);
  if (only) {
    const participants = only.filter(did => !except.includes(did));
    return { heading: participants.length ? undefined : 'No participant', participants };
  }
  return { heading: except.length ? 'All participants except' : 'All participants', participants: except };
}

export type Accessibility =
  | { verdict: 'yes' | 'no' | 'unknown' }
  | { verdict: 'conditional', conditions: string[] };

/**
 * Whether the participant with this DID can access an offer under its contract policy: its participant constraints
 * decide yes or no, and its other constraints (purpose, region, time, …) become the conditions of a yes.
 * An undefined DID gives 'unknown' only when the policy restricts participants.
 */
export function accessibilityFor(policy: any, did: string | undefined): Accessibility {
  const { only, except } = audienceOf(policy);
  if (only || except.length) {
    if (!did) {
      return { verdict: 'unknown' };
    }
    if ((only && !only.includes(did)) || except.includes(did)) {
      return { verdict: 'no' };
    }
  }
  const conditions = [
    ...asArray(policy?.permissions ?? term(policy, 'permission')).flatMap(rule => otherConstraints(rule).map(describe)),
    ...asArray(policy?.prohibitions ?? term(policy, 'prohibition')).flatMap(rule => otherConstraints(rule).map(c => `not when ${describe(c)}`)),
  ];
  return conditions.length ? { verdict: 'conditional', conditions: unique(conditions) } : { verdict: 'yes' };
}

const CONDITION_LABELS: Record<string, string> = { purpose: 'purpose', location: 'region', regionLocation: 'region', membership: 'membership' };
const CONDITION_OPERATORS: Record<string, string> = {
  eq: 'is', neq: 'is not', isAnyOf: 'is one of', in: 'is one of', isPartOf: 'is one of', isNoneOf: 'is none of',
  lt: 'before', lteq: 'until', gt: 'after', gteq: 'from',
};

function otherConstraints(rule: any): any[] {
  return asArray(term(rule, 'constraint')).filter(constraint => !isParticipantConstraint(constraint));
}

function describe(constraint: any): string {
  const leftOperand = idOf(term(constraint, 'leftOperand'));
  if (!leftOperand) {
    return 'other conditions apply';
  }
  const name = leftOperand.replace(/^.*[/#:]/, '');
  const operator = CONDITION_OPERATORS[operatorOf(constraint)] ?? operatorOf(constraint);
  const value = asArray(term(constraint, 'rightOperand')).map(idOf).filter(Boolean).join(', ');
  // a time window reads as "until 2027-01-31", the rest as "purpose is research"
  return name === 'timeInterval' ? `${operator} ${value}` : `${CONDITION_LABELS[name] ?? name} ${operator} ${value}`;
}

function isParticipantConstraint(constraint: any): boolean {
  return idOf(term(constraint, 'leftOperand')) === PARTICIPANT_LEFT_OPERAND;
}

function operatorOf(constraint: any): string {
  return localName(idOf(term(constraint, 'operator')));
}

function didsOf(constraint: any): string[] {
  return (idOf(term(constraint, 'rightOperand')) ?? '').split(',').map(did => did.trim()).filter(did => did !== '');
}

function term(item: any, name: string): any {
  if (!item || typeof item !== 'object') {
    return undefined;
  }
  return item[name] ?? item[`odrl:${name}`] ?? item[ODRL_NS + name];
}

// a plain string, {"@id": ...} or {"@value": ...}, possibly wrapped in a one-element array
function idOf(value: any): string | undefined {
  const single = Array.isArray(value) ? value[0] : value;
  const id = single && typeof single === 'object' ? single['@id'] ?? single['@value'] : single;
  return typeof id === 'string' && id !== '' ? id : undefined;
}

function localName(iri: string | undefined): string {
  return (iri ?? '').replace(ODRL_NS, '').replace(/^odrl:/, '');
}

function asArray(value: any): any[] {
  if (Array.isArray(value)) return value;
  return value ? [value] : [];
}

function unique(values: string[]): string[] {
  return [...new Set(values)];
}
