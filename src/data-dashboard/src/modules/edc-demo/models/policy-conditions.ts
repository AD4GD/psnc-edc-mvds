import { CLAIM_OPERATORS, ClaimOperator } from './credential-claims';
import { toBareRules } from './odrl-rules';

export interface Option {
  value: string;
  label: string;
}

export type ValueOperator = Extract<ClaimOperator, 'eq' | 'isAnyOf'>;
export const VALUE_OPERATORS = CLAIM_OPERATORS.filter(o => o.id === 'eq' || o.id === 'isAnyOf');

/** What a provider can ask of a participant in the policy form; an empty field asks nothing. */
export interface Conditions {
  roles: string[];
  legalAdherence: boolean;
  /** Local date and time as a datetime-local input gives it. */
  from: string;
  until: string;
}

const EDC = 'https://w3id.org/edc/v0.0.1/ns/';
const PSNC = 'https://w3id.org/psnc/policy/v1/';

// the role terms of https://schemas.ishare.eu/vocab
export const ROLES: Option[] = [
  'ServiceProvider', 'ServiceConsumer', 'EntitledParty', 'AuthorisationRegistry', 'IdentityProvider', 'IdentityBroker', 'ParticipantRegistry',
].map(term => ({ value: term, label: words(term) }));

export const noConditions = (): Conditions => ({
  roles: [], legalAdherence: false, from: '', until: '',
});

/** Options whose value or label contains the text; those that start with it, or equal it, come first. */
export function search(options: Option[], text: string): Option[] {
  const query = text.trim().toLowerCase();
  const rank = ({ value, label }: Option) => value.toLowerCase() === query ? 0 : label.toLowerCase().startsWith(query) ? 1 : 2;
  return query
    ? options.filter(o => o.value.toLowerCase().includes(query) || o.label.toLowerCase().includes(query)).sort((a, b) => rank(a) - rank(b))
    : options;
}

/** One permission per filled in field. The connector requires all permissions of a policy to hold. */
export function permissionsFor(conditions: Conditions): any[] {
  const permission = (...constraint: any[]) => ({ action: 'use', constraint });
  // several values go into one string: EDC does not keep a list
  const compare = (leftOperand: string, operator: ValueOperator, values: string[]) =>
    permission({ leftOperand, operator, rightOperand: values.join(',') });
  const at = (operator: string, local: string) =>
    ({ leftOperand: `${EDC}timeInterval`, operator, rightOperand: { '@type': 'xsd:date', '@value': new Date(local).toISOString() } });

  const { roles, legalAdherence, from, until } = conditions;
  return [
    ...(roles.length ? [compare(`${PSNC}role`, roles.length > 1 ? 'isAnyOf' : 'eq', roles)] : []),
    ...(legalAdherence ? [permission({ leftOperand: `${PSNC}legalAdherence`, operator: 'eq', rightOperand: 'true' })] : []),
    ...(from || until ? [permission(...(from ? [at('gteq', from)] : []), ...(until ? [at('lteq', until)] : []))] : []),
  ];
}

/** A rule the form has no field for, in the words of ODRL. */
export function describeRule(rule: any): string {
  const [bare] = toBareRules(rule);
  const constraints = (bare?.constraint ?? []).map((c: any) => c.leftOperand
    ? `${operandName(c.leftOperand)} ${c.operator} ${typeof c.rightOperand === 'object' ? JSON.stringify(c.rightOperand) : c.rightOperand}` : JSON.stringify(c));
  return constraints.join(' and ') || JSON.stringify(bare);
}

/** Allows or forbids use without saying when. New policies get them because a contract request without them is refused. */
export function isPlainRule(rule: any): boolean {
  const [bare] = toBareRules(rule);
  return bare?.action === 'use' && Object.keys(bare).every(key => key === 'action' || (Array.isArray(bare[key]) && bare[key].length === 0));
}

/** Takes a saved permission into the form. False when the form cannot show it exactly, or already has that field filled in. */
export function takePermission(conditions: Conditions, permission: any): boolean {
  const [rule] = toBareRules(permission);
  const constraints: any[] = rule?.constraint ?? [];
  if (rule?.action !== 'use' || constraints.length === 0 || Object.keys(rule).some(key => key !== 'action' && key !== 'constraint')) {
    return false;
  }
  const operands = [...new Set(constraints.map(c => operandName(c.leftOperand)))];
  if (operands.length !== 1) {
    return false;
  }

  if (operands[0] === 'timeInterval') {
    const from = constraints.filter(c => c.operator === 'gteq');
    const until = constraints.filter(c => c.operator === 'lteq');
    const dates = constraints.map(c => new Date(c.rightOperand));
    if (conditions.from || conditions.until || from.length > 1 || until.length > 1 || from.length + until.length !== constraints.length
      || dates.some(date => isNaN(date.getTime()))) {
      return false;
    }
    conditions.from = from.length ? localTime(from[0].rightOperand) : '';
    conditions.until = until.length ? localTime(until[0].rightOperand) : '';
    return true;
  }

  const { operator, rightOperand } = constraints[0];
  if (constraints.length !== 1 || !['eq', 'isAnyOf'].includes(operator)) {
    return false;
  }
  const values = operator === 'eq' ? [String(rightOperand)] : String(rightOperand).split(',').map(v => v.trim()).filter(v => v);
  if (operands[0] === 'legalAdherence') {
    return !conditions.legalAdherence && (conditions.legalAdherence = values.join() === 'true');
  }
  if (operands[0] !== 'role' || conditions.roles.length || !values.length || !values.every(v => ROLES.some(o => o.value === v))) {
    return false;
  }
  conditions.roles = values;
  return true;
}

/** The term without its namespace; the connector returns its own namespace as the prefix "edc:". */
function operandName(leftOperand: any): string {
  const term = String(leftOperand);
  const namespace = [EDC, PSNC, 'edc:'].find(prefix => term.startsWith(prefix));
  return namespace ? term.slice(namespace.length) : term;
}

function localTime(iso: string): string {
  const date = new Date(iso);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 19);
}

// ScientificResearch -> Scientific research
function words(term: string): string {
  const text = term.replace(/([a-z])([A-Z])/g, '$1 $2').toLowerCase();
  return text.charAt(0).toUpperCase() + text.slice(1);
}
