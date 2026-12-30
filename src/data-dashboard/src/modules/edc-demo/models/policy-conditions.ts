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
  locations: string[];
  locationOperator: ValueOperator;
  purposes: string[];
  purposeOperator: ValueOperator;
  roles: string[];
  legalAdherence: boolean;
  /** Local date and time as a datetime-local input gives it. */
  from: string;
  until: string;
}

const EDC = 'https://w3id.org/edc/v0.0.1/ns/';
const PSNC = 'https://w3id.org/psnc/policy/v1/';

// ISO 3166-1 alpha-2, the values the Data Space Hub accepts in a DataProcessorCredential (api/core/dataspace_credentials.py)
const REGIONS = ('AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ '
  + 'CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO '
  + 'FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE '
  + 'JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO '
  + 'MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW '
  + 'PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM '
  + 'TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW').split(' ');
const regionNames = new Intl.DisplayNames(['en'], { type: 'region' });
const region = (code: string): Option => ({ value: code, label: `${regionNames.of(code)} (${code})` });

export const LOCATIONS: Option[] = [region('EU'), ...REGIONS.map(region).sort((a, b) => a.label.localeCompare(b.label))];

export const PURPOSES: Option[] = [
  'ScientificResearch', 'AcademicResearch', 'CommercialResearch', 'NonCommercialResearch', 'ResearchAndDevelopment',
  'CommercialPurpose', 'NonCommercialPurpose', 'PublicBenefit',
].map(term => ({ value: `https://w3id.org/dpv#${term}`, label: words(term) }));

// the role terms of https://schemas.ishare.eu/vocab
export const ROLES: Option[] = [
  'ServiceProvider', 'ServiceConsumer', 'EntitledParty', 'AuthorisationRegistry', 'IdentityProvider', 'IdentityBroker', 'ParticipantRegistry',
].map(term => ({ value: term, label: words(term) }));

export const noConditions = (): Conditions => ({
  locations: [], locationOperator: 'isAnyOf', purposes: [], purposeOperator: 'isAnyOf', roles: [], legalAdherence: false, from: '', until: '',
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

  const { locations, locationOperator, purposes, purposeOperator, roles, legalAdherence, from, until } = conditions;
  return [
    ...(locations.length ? [compare(`${EDC}regionLocation`, locationOperator, locations)] : []),
    ...(purposes.length ? [compare(`${EDC}purpose`, purposeOperator, purposes)] : []),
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
  const field = ({ regionLocation: 'locations', location: 'locations', purpose: 'purposes', role: 'roles' } as const)[operands[0]];
  const options = { locations: LOCATIONS, purposes: PURPOSES, roles: ROLES };
  if (!field || conditions[field].length || !values.length || !values.every(v => options[field].some(o => o.value === v))) {
    return false;
  }
  conditions[field] = values;
  if (field === 'locations') {
    conditions.locationOperator = operator;
  } else if (field === 'purposes') {
    conditions.purposeOperator = operator;
  }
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
