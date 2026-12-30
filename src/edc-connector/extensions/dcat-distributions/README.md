# DCAT Distributions

Replaces the stock `DistributionResolver`, so the DSP catalog advertises the source distributions of an asset (for
example the STAC endpoints of a DCAT record) next to the generic `HttpData-PULL`/`-PUSH` entries, without revealing
where the data lives.

This is also the description of the whole distribution model, for our components and for participants that run
other software: [Flow](#flow), [Consumers without our extension](#consumers-without-our-extension),
[Federated catalogs](#federated-catalogs), [A dataspace without our extensions](#a-dataspace-without-our-extensions).

## Asset

Descriptive fields only in the properties; the source URLs and two flags in the DataAddress, which never leaves the
provider:

```json
"properties": {
  "dcat:distribution": [{"@id": "stac-items", "dct:title": "STAC items", "dcat:mediaType": "application/geo+json"}]
},
"dataAddress": {
  "type": "HttpData",
  "baseUrl": "https://stac.example.org/collections/ASA",
  "baseUrlDownloadable": "true",
  "proxyPath": "false",
  "distributionUrls": "{\"stac-items\": \"https://stac.example.org/collections/ASA/items\"}"
}
```

`distributionUrls` is a JSON string: a nested object would be stored as expanded JSON-LD with its keys rewritten.
A distribution `@id` is a JSON-LD IRI: one that starts with a known prefix (`stac:items`, `dct:x`) is expanded to a
full IRI and then rejected by the id pattern. Ids such as `urn:stac:collection:X:items` are kept as they are.

## Catalog entries

For the transfer types T of the asset (from the data plane) and N source distributions:

| `baseUrlDownloadable` | `proxyPath` | entries |
|---|---|---|
| `true` (default) | any | T generic + N×T |
| `false` | `true` | T generic + N×T |
| `false` | `false` (default) | N×T |

A source entry has `@id` `<distribution id>#<transfer type>`, `sourceDistribution` (EDC namespace) with the
distribution id, `dct:format`, `dcat:accessService` and `dcat:accessURL` of the connector, and the descriptive fields
of the source. Every entry has `format` and `accessService`, so the dataset stays valid DSP 2025-1 and passes an
unmodified Federated Catalog, which trims the entries to those two fields. A distribution without a URL in
`distributionUrls` is not advertised; when nothing is left, the generic entries are. An asset without
`dcat:distribution` gives the same entries as the stock resolver.

## Flags in the catalog

The consumer cannot read the DataAddress, so the dataset properties in the catalog carry `proxyPath`,
`proxyQueryParams` and `baseUrlDownloadable` with the values of the DataAddress, the ones the data plane enforces; a copy a client wrote into
the asset properties is overwritten in the catalog. A consumer UI shows the custom path and query parameter inputs
from them, and requires a distribution up front when `baseUrlDownloadable` is `false` (a download without a selection
would get a 400 that lists the distribution ids). A provider without the extension publishes none of them; consumers
treat a missing `baseUrlDownloadable` as `true`.

## How

The resolver writes the flags and the entries into the asset properties (the entries under `dcat:distribution`): the dataset copies the asset
properties after the distributions, so that list replaces the generic one. The SQL asset index returns a fresh asset
per query; with the in-memory index the written entries stay in the stored asset (`GET` shows them) and are reused.

## Data plane

Which source the provider data plane reads is decided in `data-plane-public-api-v2`.

- PULL: the EDR path `/distributions/<id>` (400 without a selection when `baseUrlDownloadable` is off).
- Query: a distribution URL may carry its own query. With `proxyQueryParams=true` the request's parameters are added to
  it and the provider's value wins for the same name (the same for `baseUrl`); see
  [data-plane-public-api-v2](../data-plane-public-api-v2/README.md#query-parameters).
- PUSH: `dataDestination.selectedDistribution` of the transfer request, one distribution per transfer, N transfers per
  agreement. A source decorator on the HTTP data source swaps `baseUrl` for the URL in `distributionUrls`. No key
  reads `baseUrl` (as today) when `baseUrlDownloadable` is on; when it is off, and for an id missing from the map, the
  data flow fails to start with an error listing the ids that are available. Ids match
  `^[A-Za-z0-9._~:-]{1,128}$`. A provider without the extension ignores the key and sends `baseUrl`.

## Flow

| Step | Who | What |
|---|---|---|
| publish | [uploader notebook](../../../notebooks/json-dataset-uploader.ipynb), dashboard asset editor, [migration script](../../../../bin/README.md) | flat DCAT properties with `dcat:distribution` (id, title, description, media type); URLs and flags in the DataAddress |
| validate | [asset-write](../asset-write/README.md) | rejects ids outside the pattern, URLs in the properties, connector fields in a distribution, a missing URL |
| advertise | this extension | the catalog entries above and the two flags in the dataset properties |
| collect | Federated Catalog ([catalog-distribution-hardening](../../../federated-catalog/extensions/catalog-distribution-hardening/README.md)) | keeps whole entries, skips a bad one instead of the provider's catalog |
| choose | data dashboard | reads the entries from the provider's catalog (`catalog/dataset/request`), offers the distributions that carry `sourceDistribution` |
| transfer | consumer: browser or [consumer-backend](../../../consumer-backend-py/README.md#distribution-bundles) | one PULL, then `/distributions/<id>` per chosen distribution under the EDR endpoint |
| serve | `data-plane-public-api-v2` | id to URL from `distributionUrls`, the two flags enforced |

The dashboard transfers by PULL only. The data plane also serves PUSH (below), for other consumers.

## Consumers without our extension

A plain EDC consumer negotiates any entry as usual: the offer is per dataset, so the chosen distribution plays no part
in the negotiation or the agreement. It then picks the source in the transfer:

- PULL: append `/distributions/<id>` to the EDR endpoint, one request per distribution, all with the same EDR token.
  The id is the `sourceDistribution` of the entry. Without the path the consumer gets the base URL, or a 400 that
  lists the ids when the base URL is not downloadable.
- PUSH: one transfer per distribution, with the id in the data destination; it needs `@type` for the management API
  to read `type`:

  ```json
  "dataDestination": {"@type": "DataAddress", "type": "HttpData", "baseUrl": "https://sink.example/in",
                      "selectedDistribution": "stac-items"}
  ```

  A PUSH transfer becomes `COMPLETED` once the destination has accepted the data, and `TERMINATED` with the reason if it
  refuses it. A delivery interrupted by a restart of the connector is repeated, so a destination can receive it twice.

  Without `selectedDistribution` the provider sends the base URL, or fails the transfer with the list of ids when the
  base URL is not downloadable.

Only an entry with `sourceDistribution` is a distribution to choose. A provider without this extension does not know
either convention: with `proxyPath=true` it would serve `/distributions/<id>` as a sub-path of its base URL, and a
PUSH sends its whole base URL. Consumers must not send them to such a provider.

## Federated catalogs

Our Federated Catalog stores the entries whole, so its query API returns them with title, media type and
`sourceDistribution`. An unmodified Federated Catalog 0.17 (or another one) keeps the provider in its results but trims
every entry to `dct:format` and `dcat:accessService`: it shows N×T entries without a description. The full entries
always come from the provider itself:

```
POST /api/management/v5beta/participants/<participant context id>/catalog/dataset/request
{"@context": ["https://w3id.org/edc/connector/management/v2"], "@type": "DatasetRequest",
 "@id": "<asset id>", "counterPartyAddress": "<provider DSP address>", "counterPartyId": "<provider DID>",
 "protocol": "dataspace-protocol-http:2025-1"}
```

## A dataspace without our extensions

| | behaviour |
|---|---|
| our connector as a provider, plain consumers | valid DSP 2025-1 catalog; the conventions above select a distribution, a consumer that ignores them gets the base URL as before |
| our connector as a consumer of a plain provider | entries without `sourceDistribution`: the dashboard offers no selection and transfers as before |
| our Federated Catalog, plain providers | the same response as an unmodified Federated Catalog |
| an unmodified Federated Catalog, our providers | providers visible, entries trimmed, queries answer 200 |
| an asset without `dcat:distribution` | the same catalog entries as the stock resolver |
