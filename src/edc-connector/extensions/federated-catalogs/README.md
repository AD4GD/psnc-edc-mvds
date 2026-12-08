# federated-catalogs

The Federated Catalogs a participant queries, and the endpoint the data dashboard's Catalog Browser uses.

## The list

A [participant setting](../participant-settings/README.md), `federatedCatalogs`:

```json
[
  {"name": "default", "label": "Data space catalog", "type": "dsp", "address": "https://<fc>/api/dsp/2025-1", "id": "did:web:<fc identity hub>"},
  {"name": "other-ds", "label": "Other data space", "type": "api-key", "address": "https://<fc>"}
]
```

| type | how the connector asks | what it sees |
| --- | --- | --- |
| `dsp` | DSP catalog request to the catalog's DSP endpoint, with its own credentials (DCP); `address` is the catalog (`https://<fc>`, the endpoint is then `/api/dsp/2025-1`), `https://<fc>/api/dsp` or the endpoint itself; `id` is the catalog's DID, optional: left out, the connector reads it (and the DSP endpoint) from `<fc>/api/dsp/.well-known/federated-catalog` once and keeps it until restart | public offers and the offers whose access policy it satisfies |
| `api-key` | the catalog API's `/v4/catalogs/request` (+ `/count`); `address` is the catalog (`https://<fc>`, the API is then `/api/catalog`), its API (`https://<fc>/api/catalog`) or the request endpoint itself with the secret setting `federatedCatalogs.<name>.apiKey` in `x-api-key` | public offers only |

`name` identifies a catalog (the request path, its API key setting) and is lower-case letters, digits and dashes; the
dashboard generates it once and never changes it. `label` is what people read, unique ignoring case; without it the
name is shown. Until the participant sets a list, it is one `dsp` catalog named `default` from the connector
configuration:

```properties
edc.federatedcatalog.address=https://<fc>/api/dsp/2025-1   # EDC_FEDERATEDCATALOG_ADDRESS
edc.federatedcatalog.id=did:web:<fc identity hub>           # EDC_FEDERATEDCATALOG_ID, optional
```

Without `edc.federatedcatalog.id` the DID comes from the catalog, as for any `dsp` catalog without `id`. Without
`edc.federatedcatalog.address` the default list is empty, and the participant adds its catalogs in Settings.

## The request

```
POST /api/management/v5beta/participants/<ctx>/federated-catalogs/<name>/request
```

The body is the bare query, see [Querying the Federated Catalog](../../../federated-catalog/QUERYING.md). A `dsp`
catalog's answer is passed on as it is. For an `api-key` catalog the connector wraps only the envelope: one
`dcat:Catalog` with the API's array under `dcat:catalog` and the `/count` total under
`https://w3id.org/psnc/catalog/v1/count`; the provider catalogs inside keep the catalog API's form (prefixed terms,
one-element lists as objects). A client reads both forms, as the dashboard does. Paging follows the catalog's endpoint: a `dsp` catalog pages offers
unless the query says `page:catalogs`, an `api-key` catalog pages provider catalogs unless it says `page:datasets`.
404 for an unknown name, 400 for an `api-key` catalog without a key, 502 when the catalog fails.
