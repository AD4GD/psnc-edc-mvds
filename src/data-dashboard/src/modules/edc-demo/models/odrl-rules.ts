const ODRL_NS = 'http://www.w3.org/ns/odrl/2/';
const LIST_TERMS = ['permission', 'prohibition', 'obligation', 'duty', 'constraint', 'refinement', 'consequence', 'remedy',
  'and', 'or', 'xone', 'andSequence'];

/**
 * Catalog rules in the bare form a contract request needs: "odrl:" prefixes dropped, {"@id": ...} and {"@value": ...}
 * unwrapped, and constraints and duties as lists. The virtual connector's v5beta API validates the raw request against
 * a schema that rejects prefixed terms and a single constraint given as an object; IRIs and DIDs are left as they are.
 */
export function toBareRules(rules: any): any[] {
  return asArray(rules).map(rule => bare(rule));
}

function bare(value: any): any {
  if (Array.isArray(value)) {
    return value.map(item => bare(item));
  }
  if (value && typeof value === 'object') {
    const keys = Object.keys(value);
    if (keys.length === 1 && keys[0] === '@id') {
      return bare(value['@id']);
    }
    if ('@value' in value && keys.every(key => key === '@value' || key === '@type')) {
      return value['@value'];
    }
    const result: any = {};
    for (const [key, item] of Object.entries(value)) {
      const term = bareTerm(key);
      result[term] = LIST_TERMS.includes(term) ? asArray(item).map(entry => bare(entry)) : bare(item);
    }
    return result;
  }
  return typeof value === 'string' ? bareTerm(value) : value;
}

function bareTerm(term: string): string {
  for (const prefix of ['odrl:', ODRL_NS]) {
    if (term.startsWith(prefix)) {
      return term.substring(prefix.length);
    }
  }
  return term;
}

function asArray(value: any): any[] {
  if (Array.isArray(value)) return value;
  return value == null ? [] : [value];
}
