# Asset Write

Hooks into asset create and update on the management API (`POST`/`PUT .../v3/assets` and
`.../v5beta/participants/{id}/assets`), and into the create of contract definitions and policy definitions.

## Generated ids

The request filter drops the top-level `@id` of every `POST` to `.../assets`, `.../contractdefinitions` and
`.../policydefinitions` (v3 and v5beta), so the connector always generates the id: the stock builders of `Asset`,
`ContractDefinition` and `PolicyDefinition` assign a random UUID v4 when there is none, and the v5beta schema does not
require `@id`. The id comes back in the 200 `IdResponse`; a client that sends its own `@id` gets a different one.
`PUT` keeps using `@id`, and entities that already have a manual id keep working. A contract definition refers to its
asset by that id (`edc:id` criterion), so clients must take the id from the create response.

The readable label is a property: `name` in the asset `properties`, `privateProperties.name` in a policy definition. A
contract definition has none.

### Policy name (spike)

Question: can a policy definition carry a `name` that is stored, returned and searchable?

Yes, with no extension. `PolicyDefinition` has `privateProperties` (stock, v3 and v5beta accept it on create):

- stored and returned by `GET` and by the query: `"privateProperties": {"name": "..."}`
- never in the DSP catalog: only the ODRL `Policy` is published, private properties stay in the management API
- query by name with the stock SQL store: `operandLeft` `privateProperties.'https://w3id.org/edc/v0.0.1/ns/name'`
  (the key is the expanded `edc:name`; plain `privateProperties.name` matches nothing)
- not covered by `text:contains` of the management-text-search extension (it searches id, assignee and constraint
  operands only), so a free-text search of the policy list does not find a name yet

Decision: policies get a generated id and the user supplies `privateProperties.name`; no new mechanism.

## Default `@context`

Clients may use the prefixes of [`asset-default-context.jsonld`](src/main/resources/document/asset-default-context.jsonld)
(`edc`, `dcat`, `dct`, `dspace`, `odrl`, `xsd`, `foaf`, `vcard`, `adms`, `locn`, `prov`, `skos`, `gsp`, `stac`) in asset properties
without declaring them. Without a declaration such a key (`dct:title`) used to be stored unexpanded, which later broke
the DSP catalog.

A request filter adds the defaults before the stock reader validates the v5beta schema and expands the JSON-LD:

| Client `@context` | Sent on |
|---|---|
| object | the missing default prefixes merged into it (EDC adds its `@vocab` only to an object context) |
| string or array | `https://psnc.pl/edc/context/asset-default/v1` prepended |
| none | unchanged |

The URL is never fetched: it is registered as a cached document served from the jar. Since the client's context
comes later, a client that defines `dcat` or `dct` itself keeps its own definition, and a client that sends its own
full context works as before. On v5beta the schema accepts only strings in `@context`, so a client there can redefine
a prefix only through a context URL.

Responses compact `dcat` and `dct` only, so a `GET` returns `dcat:distribution` and `dct:title`. Every prefix
registered for compaction also applies to policies, contract definitions and catalogs of the same API, so the rest
stay full IRIs; the only visible change elsewhere is two extra entries in the response `@context`.

## Name and title

An asset write fills in whichever of `name` and `dct:title` the client left out, from the other one: plain EDC tooling
reads `name`, DCAT consumers read `dct:title`. When both are sent, nothing changes. Only the compact keys are
recognised; a client that sends full IRIs gets no mirror. `bin/migrate-asset-metadata` fills in older assets.

## Compact keys in queries

In `POST .../assets/request`, `.../policydefinitions/request` and `.../contractdefinitions/request` (and their
`/count`) the stock query takes the `operandLeft` of a filter and the `sortField` as plain strings that must equal a
stored key, that is a full IRI: `dct:title` matched nothing and a sort by it was ignored. The request filter expands
`prefix:term` in both, with the prefixes of the default context and those the client defines in an object `@context`
(on v5beta only the defaults). Left as they are: full IRIs, quoted and `properties.` paths, `*`, `id`, `createdAt` and
the other columns (the stock mapping), and bare names, so on an asset `name` still matches nothing and `edc:name` works.

A policy definition and a contract definition keep their name in `privateProperties`, and the stock query fails with
a 500 on a bare `name`. There `name` and `edc:name` stand for `privateProperties.'<edc>name'`, and so do
`privateProperties.name` and `privateProperties.edc:name`, which matched nothing.

The `like` operator is rewritten to the stock `ilike`, so a text filter ignores the case; `=` stays exact. Sorting
follows the collation of the database (`en_US.UTF-8` in the devstack images ignores the case in the first place; a `C`
collation would put capitals first), which a query cannot change.

Filter and sort combine in one query. A sort by a property that some entries lack puts them last in `ASC` and first in
`DESC`, in no defined order among themselves, so pages can overlap: sort by a property every entry has (`edc:name` of
an asset, `id`). A contract definition has no name unless a client sets `privateProperties.name`; the dashboard does not.

## Validation of the DCAT distribution model

A validator registered for the Asset type (it runs next to the stock one, on create and update of v3 and v5beta,
on the expanded JSON-LD) answers HTTP 400 with every violation at once:

- a `dcat:distribution` without `@id`, with an id outside `^[A-Za-z0-9._~:-]{1,128}$`, or with a duplicate id
- `dcat:accessURL`, `dcat:downloadURL`, `dct:format` or `dcat:accessService` in a distribution: the connector adds them
- reserved keys in the properties: `@id`, `@type`, `odrl:hasPolicy`, `baseUrlDownloadable`, `distributionUrls`
- a distribution without a URL in `dataAddress.distributionUrls`, or a URL without a distribution
- `distributionUrls` that is not a JSON string with an object of id to absolute http(s) URL
- `baseUrlDownloadable` other than `"true"`/`"false"`, or `"false"` with no distributions (nothing to download)
- `baseUrlDownloadable: "true"` without a `baseUrl`

A write that does not send `baseUrlDownloadable` gets `"false"` when the dataAddress has no `baseUrl` (or a blank
one), and nothing otherwise, which the data plane reads as `true`. So a client states the flag only to withhold a base
URL it does give (a landing page); an asset with no `baseUrl` and no distributions is rejected as having nothing to
download. A flag the client sends is never overridden.

`metadata`, `baseUrl`, `proxyPath` and `proxyQueryParams` in the properties are still accepted: existing assets and
today's dashboard carry them. They become reserved once the assets are migrated (DEM-798). The model itself is
described in the [dcat-distributions README](../dcat-distributions/README.md).
