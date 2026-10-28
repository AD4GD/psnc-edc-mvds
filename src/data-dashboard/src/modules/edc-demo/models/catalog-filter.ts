export type LocationRelation = 'intersects' | 'within';

/** A page of datasets across all providers, in dataset id order. */
export interface CatalogPage {
  offset: number;
  limit: number;
}

/** Dataset filters applied by the Federated Catalog (catalog-geo-spatial-filtering extension). */
export interface CatalogFilter {
  text?: string;
  location?: {
    relation: LocationRelation;
    /** WKT in lon/lat order, e.g. POLYGON((14 49, 24 49, 24 55, 14 55, 14 49)) */
    wkt: string;
  };
  /** Only these datasets (asset ids), from whichever providers offer them */
  assetIds?: string[];
}
