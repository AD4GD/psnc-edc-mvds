# Catalog Geo-Spatial & Metadata Filtering

Adds offer filters to the Federated Catalog, evaluated in the SQL catalog cache. How to write them and read the
answers, over the API key and over DSP, is described for clients in [QUERYING.md](../../QUERYING.md) only; this file
covers how the catalog evaluates them.

- `geo:*`: the offer's location against an area, with PostGIS;
- `json:*`: a value inside an offer property;
- `text:contains`: free text in the offer and its provider;
- `page:datasets` / `page:catalogs`: one offer or one provider catalog per row.

It also decides which offers a requester sees, see [Access policies](#access-policies), and serves the cache on the
catalog's own DSP endpoint.

The extension provides the `FederatedCatalogCacheStatements` that the stock `SqlFederatedCatalogCacheExtension`
injects as optional. It is part of the launcher in persistence mode only (`-Ppersistence=true`).

## Access policies

Providers send the crawler every offer with its access policy (`psnc:accessPolicies`, see
[psnc-policy-engine](../../../edc-connector/extensions/psnc-policy-engine/README.md#federated-catalog-listing)), and
the cache keeps them. Every query, filtered or not, goes through the per-dataset statements: each dataset keeps only
the offers the requester may see and loses the access policies, so no criterion can read them; a dataset left without
offers is dropped before paging and counting.

- **API key** (`/api/catalog/v4/catalogs/request`, `/count`): public offers only, as [QUERYING.md](../../QUERYING.md#two-ways-in)
  defines them; a prohibition without constraints does not make an offer restricted, as management v5 requires one in
  every policy.
- **DSP** (`/api/dsp/2025-1/catalog/request`): EDC verifies the requester's DCP token as a provider would
  (`ProtocolTokenValidator`), `AccessPolicyEvaluator` runs every distinct access policy of the cache through the policy
  engine in the `catalog` scope with this module's constraint functions, and the offers of the policies the requester
  satisfies are listed. The answer is the catalog's own catalog with the provider catalogs nested and the total in
  `https://w3id.org/psnc/catalog/v1/count`. A connector passes the criteria on only with its
  `federated-catalog-criteria` extension.

Catalog-level criteria and sort fields (`id`, `participantId`, `properties.*`) read the catalog without its datasets,
so `participantId.datasets` matches nothing and cannot probe offers hidden from the requester.

`GET <catalog>/api/dsp/.well-known/federated-catalog` is public and sits next to DSP's `/.well-known/dspace-version`.
It takes `participantId` from `edc.participant.id`, `dsp` from `edc.dsp.callback.address`, and `catalogApi` only when
DSP is published under `/api/dsp`.

A provider that sends no access policies at all (an older or a foreign connector) has only public offers; the
provider still evaluates its policies on negotiation. Our connectors v0.11.1 to v0.13.x send the crawler every offer
without access policies, so their restricted offers are public here until they are upgraded (a known limitation). An offer of a
provider that does send them, whose own access policy is missing or does not parse, is hidden from everyone. `DspCatalogExtension` replaces
EDC's `CatalogProtocolService` (EDC logs that it was replaced); dataset requests answer 404, ask the provider.

The cache table is stock EDC's `edc_federated_catalog` with two changes made at start by `catalog-cache-jsonb.sql`:
`catalog` is `jsonb` instead of `json` (converted in place once, so queries do not reparse the text), and
`access_policies` is a stored generated column holding every access policy of the catalog. Postgres fills it in the
same write as the catalog, so the policies `AccessPolicyEvaluator` reads always match the cache. Neither change is
visible outside the catalog: stock EDC names its columns and writes `?::json`, which Postgres casts to `jsonb`.
Check the table on an EDC upgrade that changes its `cache-schema.sql`.

## Requirements

- **PostGIS** in the catalog database, for the `geo:` filters. The devstack runs `postgis/postgis:17-3.5`, which
  enables the extension in `POSTGRES_DB` on first start. The PSNC deployments run `bitnami/postgresql`, which
  ships PostGIS, and enable it as superuser in their stateful phase
  ([federated-catalog-postgis.yaml](../../../../deployment/deploy-stateful-tasks/templates/federated-catalog-postgis.yaml)).
  Elsewhere, run `CREATE EXTENSION postgis;` in the catalog database once, as a superuser. Without PostGIS the
  catalog logs a warning at startup, `geo:` queries fail, and the other filters work.
- `edc.sql.schema.autocreate=true`: at boot the extension creates the SQL function `edc_fc_geo_match` from
  [geo-filtering-functions.sql](src/main/resources/geo-filtering-functions.sql).

## Evaluation

- Offer criteria (`geo:`, `json:`, `text:`, `datasets.*`) run per dataset inside the query; a catalog keeps only its
  matching datasets and is dropped without any. `page:datasets` makes each remaining dataset a row
  (`jsonb_set(cat.head, '{datasets}', [dataset])`), and `page:catalogs` is the stock row per catalog.
- `geo:` calls the SQL function `edc_fc_geo_match`, which reads every WKT literal under the path with PostGIS.
- Keys in paths and `sortField` are expanded with the built-in prefixes and `edc.catalog.query.namespaces`.
- `/count` validates the query first and answers 400 for an invalid criterion. The request answers a bare 500: the
  stock catalog query service reports every failure as unexpected, and the reason is in the catalog's log.

## Configuration

| Setting | Default | Purpose |
| --- | --- | --- |
| `edc.catalog.query.namespaces` | | Comma-separated `prefix=IRI` pairs merged over the built-in namespaces |
| `edc.catalog.query.geo.default.path` | `dct:spatial` | Location path used when a `geo:` criterion has a blank left operand |

## Notes

- Geometries are parsed from the stored WKT on every query; there is no geometry column or spatial index. If
  catalogs grow large, materialize one.
