# Querying the Federated Catalog

How an application (a portal, a script, a notebook) lists, filters, sorts and pages the offers of the data space:
the one description of the requests and responses of both ways in. How the catalog evaluates them (SQL, access
policies, configuration) is in [catalog-geo-spatial-filtering](extensions/catalog-geo-spatial-filtering/README.md);
ready requests are in the Bruno
collection `requests/EDC PSNC`, folders `Federated Catalog/Filtering` and `Federated Catalog/DSP` (with 13 filter use
cases).

## Two ways in

| | public offers | offers a participant may see |
| --- | --- | --- |
| who asks | the application itself, with the catalog's API key | a participant's connector, with the participant's credentials |
| endpoint | `POST <fc>/api/catalog/v4/catalogs/request` and `/count` | `POST <connector>/api/management/v5beta/participants/<ctx>/catalog/request`, aimed at the catalog |
| auth | `x-api-key` (or a Keycloak token of the catalog) | the user's bearer token for the connector |
| sees | public offers only | public offers and the restricted ones whose access policy the participant meets now |
| use for | browsing without login, harvesting the public offers | browsing as a logged-in user |

**Public** means the offer's access policy has a permission and no constraint in any rule and no assignee. Any
constraint (participant, membership, purpose, time, credential claim) makes the offer restricted. The access policy
decides only who sees an offer and is never part of the catalog. What `hasPolicy` shows is the contract policy, which
is checked at negotiation. Time constraints take absolute ISO-8601 instants; there is no recurring window (say,
8:00–17:00 every day).

The catalog describes itself at a public address. An application needs to know only the catalog's base address:

```
GET <fc>/api/dsp/.well-known/federated-catalog
```

```json
{
  "participantId": "did:web:federated-catalog-identity-hub-sage-staging-data-space.apps.bst2.paas.psnc.pl:authority",
  "dsp": "https://federated-catalog-sage-staging-data-space.apps.bst2.paas.psnc.pl/api/dsp/2025-1",
  "catalogApi": "https://federated-catalog-sage-staging-data-space.apps.bst2.paas.psnc.pl/api/catalog/v4/catalogs/request"
}
```

It changes only when the catalog is moved, so cache it.

The catalog also advertises its endpoints in its signed iSHARE capabilities document at
`GET <fc>/capabilities`. The response is `{"capabilitiesToken": "<JWT>"}`; `capabilitiesInfo.publicServices`
lists `catalog`, `dsp` (the DSP endpoint above), `federated-catalog` (the discovery document above) and
`identity-hub-did` (the catalog's DID document). An application that finds the catalog through the
Participant Registry can read its base address and these service URLs from that signed document.

## Public offers: the catalog API

```
POST <catalogApi>            -> one page
POST <catalogApi>/count      -> {"count": n}
x-api-key: <key>
Content-Type: application/json
```

The body of both is a [query](#the-query). `/count` takes the same body and ignores `limit`, `offset` and
`sortField`. Keep the API key on a server; it must never reach a browser.

## Offers for a participant: through its connector

The connector asks the catalog over the Dataspace Protocol (DSP) and proves who it is with its credentials (DCP); the
catalog lists what that participant may see.

```
POST <connector>/api/management/v5beta/participants/<participant_context_id>/catalog/request
Authorization: Bearer <access token>
Content-Type: application/json
```

```json
{
  "@context": ["https://w3id.org/edc/connector/management/v2"],
  "@type": "CatalogRequest",
  "counterPartyAddress": "<dsp from the description>",
  "counterPartyId": "<participantId from the description>",
  "protocol": "dataspace-protocol-http:2025-1",
  "querySpec": {
    "@type": "QuerySpec",
    "offset": 0,
    "limit": 20,
    "filterExpression": []
  }
}
```

`querySpec` is the [query](#the-query). There is no separate count: the total comes in the response.

The token must carry:

| claim | value | without it |
| --- | --- | --- |
| `role` | `participant` | 500 |
| `participant_context_id` | the participant's context in the connector, the same as in the path | 401 "participant context not found" |
| `scope` | includes `management-api:read` | 403 "Required scope ... missing" |

Take `<participant_context_id>` from the token's claim. Our deployments put these claims on the Keycloak client
`data-space-users`; a token issued for another client of the connector's Keycloak needs the same mappers and scopes.

The connector also serves the participant's own list of catalogs, used by the data dashboard:
`POST .../participants/<ctx>/federated-catalogs/<name>/request` with the bare query as the body. For a `dsp`
catalog the answer is the same as above; for an `api-key` catalog the provider catalogs keep the catalog API's form
inside a DSP-like envelope (see [federated-catalogs](../edc-connector/extensions/federated-catalogs/README.md)). The list belongs to the
participant and may change, so an application that always asks one catalog uses `catalog/request` as above.

## The query

A management API `QuerySpec` in JSON-LD:

```json
{
  "@context": ["https://w3id.org/edc/connector/management/v2"],
  "@type": "QuerySpec",
  "offset": 0,
  "limit": 20,
  "sortField": "dct:title",
  "sortOrder": "ASC",
  "filterExpression": [
    { "@type": "Criterion", "operandLeft": "*", "operator": "page:datasets", "operandRight": "true" },
    { "@type": "Criterion", "operandLeft": "*", "operator": "text:contains", "operandRight": "mercury" }
  ]
}
```

| field | values | default |
| --- | --- | --- |
| `offset` | 0 or more | 0 |
| `limit` | 1 or more; 0 is rejected | 50 |
| `sortField` | see [Sorting](#sorting) | none: offer id |
| `sortOrder` | `ASC`, `DESC` | `ASC` |
| `filterExpression` | criteria, all of which must match (AND) | none: everything visible |

Every criterion needs `"@type": "Criterion"`: the context defines `operandLeft`, `operator` and `operandRight` only
for typed criteria, and without the type they are dropped and the request fails. In `catalog/request`, `@context` sits
on the `CatalogRequest`, not on `querySpec`.

## Paging: offers or providers

Two criteria choose what one row of a page is. Their right operand is ignored and they exclude each other.

| | `page:datasets` | `page:catalogs` |
| --- | --- | --- |
| one row | one offer, inside a copy of its provider's catalog | one provider's catalog with all its matching offers |
| `limit`, `offset`, total | offers across all providers | providers |
| default on | DSP (`catalog/request` through a connector) | the catalog API (`/api/catalog/v4/...`) |

A list of offers sends `page:datasets` in both ways; then both page the same way, and a provider with many offers
does not fill a page on its own. `page:catalogs` suits a list of providers, see [Recipes](#recipes). With
`page:catalogs` and no offer criterion, providers without any offer are listed too, with no datasets.

## Filters

| operator | `operandLeft` | `operandRight` | matches when |
| --- | --- | --- | --- |
| `text:contains` | `*` | text | the text occurs, ignoring case, in the offer's id, plain values (name, version, ...), literal values of nested properties (title, description, keywords, labels, ...), or the provider's DID or address; `%`, `_` and `\` are taken literally |
| `json:eq` | a [path](#paths), e.g. `dcat:keyword` | a value | a value at the path equals it exactly |
| `json:like` | a path, e.g. `dct:title` | a pattern, `%` = any text | a value at the path matches, ignoring case |
| `geo:intersects` | a path to the location, blank = `dct:spatial` | WKT, lon/lat | the offer's location overlaps the area |
| `geo:within` | as above | WKT | the offer's location lies inside the area |
| `geo:covers` | as above | WKT | the offer's location covers the area |
| `geo:coversPoint` | as above | `POINT(lon lat)` | the offer's location covers the point |
| `=` | `participantId` | a DID | the offer's provider is this one |
| `in` | `participantId` | a JSON array of DIDs | the offer's provider is one of these |
| `=`, `!=`, `like`, `ilike`, `in` | `datasets.id` (or another `datasets.<field>`) | a value or array | the offer's own field, e.g. given offers by id |

- **Values** at a path: a `json:` criterion compares the `@value` of a literal, the `@id` of a reference, or a plain
  value, and matches if any of several values matches. `dct:license` given as `{"@id": "https://...CC-BY-4.0"}`
  matches `json:eq` with the IRI.
- **Locations**: WKT `POINT`, `LINESTRING`, `POLYGON` or `MULTI...` in longitude/latitude order (CRS84). Every WKT
  literal under the location node counts, and they are tested together (a `dcat:bbox` and a `dcat:centroid`). A
  GeoSPARQL `<CRS-IRI>` prefix on a stored literal is ignored and longitudes beyond 180 (0–360 style) are folded back
  to -180–180; literals that do not parse are skipped, and offers without a geometry do not match.
- With any offer criterion the response holds only the matching offers, and providers without one are left out.

### Paths

Dot-separated keys relative to the offer's properties, e.g. `dct:publisher.foaf:name`. Prefixed keys are expanded with
the prefixes below, unprefixed ones use `edc`, and a full IRI is taken as it is. Arrays along the path are searched
element by element; a numeric key picks one element, and `@id` and `@value` can be named.

| prefix | IRI |
| --- | --- |
| `edc` | `https://w3id.org/edc/v0.0.1/ns/` |
| `dct`, `dcterms` | `http://purl.org/dc/terms/` |
| `dcat` | `http://www.w3.org/ns/dcat#` |
| `foaf` | `http://xmlns.com/foaf/0.1/` |
| `gsp`, `geosparql` | `http://www.opengis.net/ont/geosparql#` |
| `locn` | `http://www.w3.org/ns/locn#` |
| `skos` | `http://www.w3.org/2004/02/skos/core#` |
| `rdf` | `http://www.w3.org/1999/02/22-rdf-syntax-ns#` |

Which properties an offer has is up to its provider. Look at a few offers before relying on a path.

## Sorting

With `page:datasets`, `sortField` names an offer property: a prefixed key (`dct:title`, `edc:name`, `dct:issued`), a
bare one (`name` = `edc:name`), a full IRI, or `id` for the offer id. Values are compared as text, so ISO-8601 dates
sort chronologically. Offers without the property come last in `ASC` and first in `DESC`. Ties are broken by offer id
and then provider, so pages are stable.

With `page:catalogs` only catalog fields sort (`id`, `participantId`); offer fields (`datasets.*`) cannot.
`dataServices.*` criteria cannot be combined with offer criteria.

## The response

Both ways return provider catalogs, each with its offers (`dataset`), its DSP endpoint (`service`) and its DID. With
`page:datasets` every catalog holds exactly one offer, and a provider repeats across the page.

DSP through a connector, one object with the provider catalogs under `catalog` (shortened):

```json
{
  "@id": "94fff953-...",
  "@type": "Catalog",
  "participantId": "did:web:fc.ih.localhost:piotr",
  "https://w3id.org/psnc/catalog/v1/count": 5,
  "catalog": [
    {
      "@id": "344cc359-...",
      "@type": "Catalog",
      "participantId": "did:web:provider.ih.localhost:anonymous",
      "edc:originator": "http://provider.connector.localhost/api/dsp/anonymous/2025-1",
      "service": [
        { "@id": "6f6b...", "@type": "DataService", "endpointDescription": "dspace:connector",
          "endpointURL": "http://provider.connector.localhost/api/dsp/anonymous/2025-1" }
      ],
      "dataset": [
        {
          "@id": "0ca40d6f-04ec-4cc5-9246-cce67421d80b",
          "@type": "Dataset",
          "hasPolicy": [
            {
              "@id": "MGZk...:MGNh...:M2E2...",
              "@type": "Offer",
              "permission": [
                { "action": "use",
                  "constraint": [
                    { "leftOperand": "https://w3id.org/psnc/policy/v1/claim/MembershipCredential/country", "operator": "eq", "rightOperand": "PL" }
                  ] }
              ],
              "prohibition": [ { "action": "use" } ],
              "assigner": "did:web:provider.ih.localhost:anonymous"
            }
          ],
          "distribution": [
            { "@type": "Distribution", "format": "HttpData-PULL", "accessService": { "@id": "d381...", "@type": "DataService" } }
          ],
          "dct:title": "DEM-843 conditional",
          "id": "0ca40d6f-04ec-4cc5-9246-cce67421d80b",
          "edc:name": "DEM-843 conditional",
          "edc:contenttype": "application/json"
        }
      ]
    }
  ],
  "@context": ["https://w3id.org/dspace/2025/1/context.jsonld", "https://w3id.org/edc/dspace/v0.0.1"]
}
```

The catalog API, an array of provider catalogs (shortened):

```json
[
  {
    "@id": "344cc359-...",
    "@type": "dcat:Catalog",
    "dspace:participantId": { "@id": "did:web:provider.ih.localhost:anonymous" },
    "edc:originator": "http://provider.connector.localhost/api/dsp/anonymous/2025-1",
    "dcat:service": {
      "@id": "6f6b...", "@type": "dcat:DataService",
      "dcat:endpointDescription": "dspace:connector",
      "dcat:endpointURL": "http://provider.connector.localhost/api/dsp/anonymous/2025-1"
    },
    "dcat:dataset": {
      "@id": "07d0fd85-cb2c-463f-8f7b-4e659f37064a",
      "@type": "dcat:Dataset",
      "odrl:hasPolicy": {
        "@id": "ODQy...:MDdk...:MjRk...",
        "@type": "odrl:Offer",
        "odrl:permission": { "odrl:action": { "@id": "odrl:use" } },
        "odrl:prohibition": { "odrl:action": { "@id": "odrl:use" } },
        "odrl:obligation": [],
        "odrl:assigner": "did:web:provider.ih.localhost:anonymous"
      },
      "dcat:distribution": [
        { "@type": "dcat:Distribution", "dct:format": { "@id": "HttpData-PULL" },
          "dcat:accessService": { "@id": "c94d...", "@type": "dcat:DataService" } }
      ],
      "dct:title": "DEM-843 open",
      "edc:id": "07d0fd85-cb2c-463f-8f7b-4e659f37064a",
      "edc:name": "DEM-843 open"
    },
    "@context": ["https://w3id.org/edc/connector/management/v2", { "dcat": "http://www.w3.org/ns/dcat#", "...": "..." }]
  }
]
```

| | catalog API | DSP through a connector |
| --- | --- | --- |
| root | an array of provider catalogs | the catalog's own catalog, providers under `catalog` |
| total | `/count` → `{"count": n}` | `https://w3id.org/psnc/catalog/v1/count` |
| DCAT, ODRL, DSP terms | prefixed: `dcat:dataset`, `odrl:hasPolicy`, `dspace:participantId`, `dct:format` | bare: `dataset`, `hasPolicy`, `participantId`, `format` |
| other properties | prefixed: `dct:title`, `edc:name`, `edc:originator` | the same |
| a one-element list | an object | `catalog`, `dataset`, `hasPolicy`, `distribution`, `service`: always an array |
| provider DID | `{"@id": "did:..."}` | `"did:..."` |
| offer id | `@id` of the dataset (also `edc:id`) | `@id` of the dataset (also `id`) |
| `@context` | on every catalog | once, on the root |

One parser serves both if it reads every term bare and prefixed, takes a value as "an object or an array of them" and
a DID as "a string or `{"@id": ...}`". An offer is identified by its provider's DID and the dataset `@id`. A dataset
with several entries in `hasPolicy` has alternative offers.

The data dashboard opens an offer at

```
<dashboard>/offer/<dataset @id>?participantId=<provider DID>&originator=<edc:originator>
```

with both query values URL-encoded.

## Recipes

**Search box.** `text:contains` with the user's text, plus `page:datasets`. For an exact title use `json:eq` on
`dct:title`; for a word in the title `json:like` with `%word%`.

**A page of results with the total.** Through a connector, one request: the page and
`https://w3id.org/psnc/catalog/v1/count`. Through the catalog API, the same body to the request and to `/count`.

**Providers with their numbers of offers (a facet).** Send a second request in the background with the same criteria,
`page:catalogs` instead of `page:datasets`, and a `limit` above the number of providers (100). Each catalog in the
answer is a provider with all its matching offers, so the length of its `dataset` is the provider's number. Leave out
providers with none. Paging the offers cannot give these numbers, as a page holds only some of them. To keep the
other providers selectable while one is chosen, leave the `participantId` criterion out of this request.

The catalog has only DIDs; the names people read come from the Participant Registry or the application's own list.
The same answer holds every matching offer, so facets on other properties (publisher, license, type) can be counted
from it as well.

**Common filters.**

| filter | criterion |
| --- | --- |
| provider (one or several) | `participantId` `in` `["did:...", "did:..."]` |
| keyword | `json:eq` `dcat:keyword` |
| title contains | `json:like` `dct:title` `%text%` |
| publisher | `json:eq` `dct:publisher.foaf:name`, or `dct:publisher` when it is a plain value or a reference |
| author | `json:like` `dct:creator...` |
| license | `json:eq` `dct:license` with the license IRI or value |
| identifier (DOI) | `json:eq` `dct:identifier` |
| area / point | `geo:intersects` or `geo:coversPoint` |
| newest first | `sortField` `dct:issued` or `dct:modified`, `sortOrder` `DESC` |

Paths for publisher, author, license and identifier depend on how providers describe their offers; check a few
offers first.

**Harvesting the public offers.** Through the catalog API with `page:datasets` and `sortField` `id`, page through with
`limit` 100 until the `/count` total is reached. Keep the provider DID and the dataset `@id` as the key.

## Errors

| answer | cause |
| --- | --- |
| 400 `must have a minimum value of 1` | `limit` 0 (connector) |
| 400 from `/count` | an invalid criterion: unknown operator, malformed WKT, a bad path |
| 500 from the request | the same invalid criterion: the catalog reports every query failure as unexpected; the reason is in its log |
| 401 | catalog API: no or wrong key; connector: the context in the token does not exist |
| 403 | connector: the token lacks `management-api:read` |
| 500 from the connector at once | the token lacks `role` |

## Not supported

- OR between criteria: all criteria must match. The one exception is `in` on `participantId` or `datasets.<field>`;
  for several values of another property, send one query per value and merge.
- Negation on offer metadata; `!=` exists for `datasets.<field>` only.
- Ranking by relevance.
- `limit` 0 for a count only: use `/count`, or `limit` 1 through a connector.
