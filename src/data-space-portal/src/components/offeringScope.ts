import type { CatalogueOffering, OfferingScope } from "../api/types";

export function scopeText(data: OfferingScope): string {
  return "allOfferings" in data ? "All offerings available on request" : data.offerings.join(", ");
}

export function covers(data: OfferingScope, datasetId: string): boolean {
  return "allOfferings" in data || data.offerings.includes(datasetId);
}

/** A contract offer of the offering requires an access authorization (12.7). */
export function onRequest(offering: CatalogueOffering): boolean {
  return offering.offers.some((o) => o.onRequest);
}
