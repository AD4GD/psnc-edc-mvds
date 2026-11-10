# Catalog Response Context

The query API `/v4/catalogs/request` compacts each catalog in its JSON-LD scope, but the stock Federated Catalog
registers no prefixes there, so catalogs came back with full IRIs. This extension registers the prefixes of the
connector's default asset context (`edc`, `dcat`, `dct`, `dspace`, `odrl`, `xsd`, `foaf`, `vcard`, `adms`, `locn`,
`prov`, `skos`, `gsp`, `stac`) for that scope. Every catalog then carries them in its `@context`; terms of other
namespaces stay full IRIs.

`/v3/catalogs/request` is left as it is: it already answers 500 with the stock contexts (compaction fails to load a
remote context), and every client uses v4.

The context is the Federated Catalog's own, the same for every provider: a provider's context is used up when the
crawler expands its DSP catalog, and the database holds full IRIs. Filters still name the expanded form or a prefix
(`dct:spatial`) as before.

```json
[{
  "@context": ["https://w3id.org/edc/connector/management/v2", {"dcat": "http://www.w3.org/ns/dcat#", "dct": "http://purl.org/dc/terms/", "odrl": "http://www.w3.org/ns/odrl/2/", "...": "..."}],
  "@id": "...", "@type": "dcat:Catalog",
  "dspace:participantId": {"@id": "did:web:provider.example"},
  "edc:originator": "https://provider.example/api/dsp/2025-1",
  "dcat:dataset": [{
    "@id": "asset-id", "@type": "dcat:Dataset",
    "dct:title": "...", "edc:name": "...",
    "odrl:hasPolicy": {"@id": "...", "@type": "odrl:Offer", "odrl:permission": {"odrl:action": {"@id": "odrl:use"}}},
    "dcat:distribution": [{"@type": "dcat:Distribution", "dct:format": {"@id": "HttpData-PULL"}, "dcat:accessService": {"...": "..."}}]
  }]
}]
```

Before it, the same catalog had keys such as `http://www.w3.org/ns/dcat#dataset` and `https://w3id.org/dspace/2025/1/participantId`.
A client that reads the expanded keys has to read the prefixed ones (or expand the response).
