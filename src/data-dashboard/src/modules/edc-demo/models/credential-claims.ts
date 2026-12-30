export interface Claim {
  /** Names below the credential subject joined with dots. */
  path: string;
  type: string;
  /** The claim may have several values. */
  list: boolean;
  /** The only values the schema allows; empty when any is. */
  values: string[];
  description?: string;
}

/** A credential this connector trusts somebody to issue, with the claims its schema describes. */
export interface CredentialClaims {
  type: string;
  issuers: string[];
  /** Every participant is asked for it, also when it only browses the catalog. */
  requested: boolean;
  claims: Claim[];
  /** Why the claims are not known. */
  problem?: string;
}

export interface ClaimCondition {
  type: string;
  path: string;
  operator: ClaimOperator;
  values: string[];
}

export type ClaimOperator = 'eq' | 'isAnyOf' | 'isNoneOf' | 'in';

const CLAIM_PREFIX = 'https://w3id.org/psnc/policy/v1/claim/';
const PATH = /^[A-Za-z0-9_-]+(\.[A-Za-z0-9_-]+)*$/;

// no neq: W3C's ODRL context maps it to a term that does not exist, so the connector rejects it
export const CLAIM_OPERATORS: { id: ClaimOperator, name: string, multiple: boolean }[] = [
  { id: 'eq', name: 'is', multiple: false },
  { id: 'isAnyOf', name: 'is any of', multiple: true },
  { id: 'isNoneOf', name: 'is none of', multiple: true },
  { id: 'in', name: 'has only values of', multiple: true },
];

export function takesList(operator: ClaimOperator): boolean {
  return CLAIM_OPERATORS.find(o => o.id === operator)?.multiple === true;
}

/** The permission for whoever meets the condition; undefined while it is incomplete. */
export function claimPermission(condition: ClaimCondition): object | undefined {
  const { type, path, operator } = condition;
  const values = condition.values.map(v => v.trim()).filter(v => v);
  if (!type || !PATH.test(path) || values.length === 0) {
    return undefined;
  }
  // several values go into one string: EDC does not keep a list
  return {
    action: 'use',
    constraint: [{ leftOperand: `${CLAIM_PREFIX}${type}/${path}`, operator, rightOperand: takesList(operator) ? values.join(',') : values[0] }],
  };
}

/** Why a policy with this condition might not work as its author expects. */
export function conditionWarnings(credential: CredentialClaims | undefined, path: string): string[] {
  if (!credential) {
    return [];
  }
  const warnings: string[] = [];
  if (credential.problem) {
    warnings.push(`${credential.problem}. Import the data space again in Settings. Until then check the claim's name yourself: a wrong one refuses everyone.`);
  } else if (path && !credential.claims.some(c => c.path === path)) {
    warnings.push(`${credential.type} has no claim ${path} in its schema: this rule would refuse everyone.`);
  }
  if (!credential.requested) {
    warnings.push(`Participants are not asked for ${credential.type} when they browse the catalog. Use this rule in a contract policy; as an access policy it hides the offer from everyone.`);
  }
  return warnings;
}
