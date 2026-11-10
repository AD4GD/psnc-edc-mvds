# Catalog Geo-Spatial & Metadata Filtering

Adds dataset filters to the Federated Catalog query API, evaluated in the SQL catalog cache:

- `geo:*`: the dataset's location (e.g. `dct:spatial` with a `dcat:bbox`) against an area, with PostGIS;
- `json:*`: a value inside a dataset property, e.g. `dcat:keyword` of the DCAT metadata;
- `text:contains`: free text in the dataset and its provider (the data dashboard's catalog search);
- `page:datasets`: page datasets instead of provider catalogs (the data dashboard's catalog pagination).

The extension provides the `FederatedCatalogCacheStatements` that the stock `SqlFederatedCatalogCacheExtension`
injects as optional. Queries without these operators are passed to the stock Postgres translation unchanged. It is
part of the launcher in persistence mode only (`-Ppersistence=true`).

## Requirements

- **PostGIS** in the catalog database, for the `geo:` filters. The devstack runs `postgis/postgis:17-3.5`, which
  enables the extension in `POSTGRES_DB` on first start. The PSNC deployments run `bitnami/postgresql`, which
  ships PostGIS, and enable it as superuser in their stateful phase
  ([federated-catalog-postgis.yaml](../../../../deployment/deploy-stateful-tasks/templates/federated-catalog-postgis.yaml)).
  Elsewhere, run `CREATE EXTENSION postgis;` in the catalog database once, as a superuser. Without PostGIS the
  catalog logs a warning at startup, `geo:` queries fail, and the other filters work.
- `edc.sql.schema.autocreate=true`: at boot the extension creates the SQL function `edc_fc_geo_match` from
  [geo-filtering-functions.sql](src/main/resources/geo-filtering-functions.sql).

## Query contract

Criteria go into the regular `filterExpression` of the catalog query (`POST /api/catalog/v4/catalogs/request`).
When at least one of them is present, the response contains **only the matching datasets** of each catalog, and
catalogs without any matching dataset are left out. All criteria must match (AND).

Give every criterion `"@type": "Criterion"`: the management context defines `operandLeft`, `operator` and
`operandRight` only for typed criteria, so without it they are dropped and the request fails.

```json
{
  "@context": ["https://w3id.org/edc/connector/management/v2"],
  "@type": "QuerySpec",
  "filterExpression": [
    { "@type": "Criterion", "operandLeft": "*", "operator": "text:contains", "operandRight": "baltic" },
    { "@type": "Criterion", "operandLeft": "dct:spatial", "operator": "geo:intersects",
      "operandRight": "POLYGON((14 49, 24 49, 24 55, 14 55, 14 49))" }
  ]
}
```

### Location: `geo:intersects`, `geo:within`, `geo:covers`, `geo:coversPoint`

- `operandLeft`: path to the dataset's location node (see [Paths](#paths)); blank uses
  `edc.catalog.query.geo.default.path` (`dct:spatial`).
- `operandRight`: a WKT `POINT`, `LINESTRING` or `POLYGON` (or `MULTI…`) in lon/lat order (CRS84).
- Every WKT literal found anywhere below the node counts, e.g. both a `dcat:bbox` and a `dcat:centroid`, and they
  are tested together: `intersects` = any part overlaps the area, `within` = the dataset lies inside the area,
  `covers` / `coversPoint` = the dataset covers the area or point.
- A GeoSPARQL `<CRS-IRI>` prefix on the stored literal is ignored, and longitudes beyond 180 (0–360 style) are
  folded back to -180–180. Stored literals that do not parse are skipped, and datasets without any geometry do not
  match.

### Metadata values: `json:eq`, `json:like`

```json
{ "operandLeft": "dcat:keyword", "operator": "json:eq",   "operandRight": "baltic-sea" }
{ "operandLeft": "dct:title",    "operator": "json:like", "operandRight": "%arctic%" }
```

- `json:eq` is an exact match, `json:like` a case-insensitive `ILIKE` pattern.
- Matches when any value at the path matches: the `@value` of a literal, the `@id` of a reference, or a plain value.

### Free text: `text:contains`

- `operandRight`: the text, matched case-insensitively as a substring (`%`, `_` and `\` are taken literally);
  `operandLeft` is ignored (send `*`).
- Searched: the dataset id, plain property values (name, version, …), literal values in nested properties (title,
  description, keywords, labels, …), and the catalog's participant id and originator. IRIs, types and keys are not.

### Paging datasets: `page:datasets`

```json
{ "@type": "Criterion", "operandLeft": "*", "operator": "page:datasets", "operandRight": "true" }
```

Not a filter. With it, the response holds **one catalog per matching dataset**: a copy of the provider's catalog
with only that dataset, ordered by dataset id (then participant id). `limit`/`offset` then count datasets across
all providers, so a client can page through the whole data space without loading it. It combines with every other
criterion here. The data dashboard's catalog browser always pages this way.

`sortField` orders by a dataset property instead: a key with a known prefix or a bare one (`edc:name`, `dct:title`,
`name`) or a full IRI, in the direction of `sortOrder`; `id` sorts by the dataset id. Ties go by dataset id, then
participant id, so pages stay stable; datasets without the property come last in `ASC`. Catalog fields
(`datasets.*`, `dataServices.*`) cannot be sorted on.

### Total: `POST /api/catalog/v4/catalogs/request/count`

Takes the body of a catalog query and answers `{"count": n}`, the number of rows its `limit`/`offset` page through:
matching datasets with `page:datasets`, catalogs otherwise. `limit`, `offset` and `sortField` are ignored, and an
invalid criterion is answered with HTTP 400. The data dashboard calls it through the connector's catalog proxy
(`POST /api/catalog-proxy/catalog/request/count`) to show the total next to the pages.

### Paths

Dot-separated segments, relative to the dataset's `properties`, e.g. `dct:spatial`. Prefixed segments
are expanded with the namespaces below; unprefixed ones use the EDC namespace (`https://w3id.org/edc/v0.0.1/ns/`).
Numeric segments select an array element and `@`-segments (`@id`, `@value`) are kept as they are. Every array along
the path is searched element by element.

| Prefix | IRI |
| --- | --- |
| `edc` | `https://w3id.org/edc/v0.0.1/ns/` |
| `dct`, `dcterms` | `http://purl.org/dc/terms/` |
| `dcat` | `http://www.w3.org/ns/dcat#` |
| `foaf` | `http://xmlns.com/foaf/0.1/` |
| `gsp`, `geosparql` | `http://www.opengis.net/ont/geosparql#` |
| `locn` | `http://www.w3.org/ns/locn#` |
| `skos` | `http://www.w3.org/2004/02/skos/core#` |
| `rdf` | `http://www.w3.org/1999/02/22-rdf-syntax-ns#` |

### Combining with standard criteria

- Catalog-level criteria (`id`, `participantId`, `properties.*`) keep their standard translation.
- `datasets.*` criteria (`=`, `!=`, `like`, `ilike`, `in`) are applied per dataset, so they narrow the returned
  `datasets` too.
- `dataServices.*` criteria and sorting by `datasets.*` cannot be combined with these filters (error).

## Configuration

| Setting | Default | Purpose |
| --- | --- | --- |
| `edc.catalog.query.namespaces` | | Comma-separated `prefix=IRI` pairs merged over the built-in namespaces |
| `edc.catalog.query.geo.default.path` | `dct:spatial` | Location path used when a `geo:` criterion has a blank left operand |

## Notes

- Geometries are parsed from the stored WKT on every query; there is no geometry column or spatial index. If
  catalogs grow large, materialize one.
- Without `page:datasets`, `limit`/`offset` page catalogs, not datasets.
- An invalid criterion (unknown operator, malformed WKT, bad path) is answered with a bare HTTP 500: the catalog
  query service reports every failure as unexpected. The reason is in the catalog's log.
