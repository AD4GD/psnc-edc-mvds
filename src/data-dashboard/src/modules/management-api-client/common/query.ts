// The management context defines operandLeft/operator/operandRight only for criteria typed "Criterion";
// the API answers untyped ones with HTTP 400.
export function toJsonLdCriteria(criteria: any[] | undefined): any[] {
  return (criteria ?? []).map(criterion => ({ '@type': 'Criterion', ...criterion }));
}

/** Server-side search of the connector's management-text-search extension (assets, policies, contract definitions). */
export function textSearchCriteria(text: string): any[] {
  const trimmed = text.trim();
  // operandLeft must name a real field for the API's query validation; the search itself covers more than the id
  return trimmed ? [{ operandLeft: 'id', operator: 'text:contains', operandRight: trimmed }] : [];
}
