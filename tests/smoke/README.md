# Smoke tests

End-to-end checks against a running, configured data space. They exercise the real services
over HTTP; nothing is mocked.

| test | checks |
|---|---|
| `test_management_api_accepts_participant_token` | each participant's Keycloak token is accepted by its management API |
| `test_offer_negotiate_and_pull[<provider>-><consumer>]` | the provider publishes an asset with an open policy, the Federated Catalog crawls it, the consumer negotiates it and pulls data through the provider's data plane |
| `test_catalog_filtering.py` | the provider publishes six assets with DCAT metadata: bounding boxes in Poland, Patagonia and across the antimeridian (0-360 longitudes), a CRS-prefixed `dcat:centroid` point, an unparseable WKT literal, and no location; Federated Catalog queries with `text:contains` (ids, metadata values, provider DID; not IRIs), `geo:*` and `json:*` criteria return exactly the matching datasets; `page:datasets` pages them in id order after filtering; both also through the consumer's catalog-proxy |
| `test_management_search.py` | on the provider and on the psnc tenant: assets, policy definitions and contract definitions queried with `text:contains` (asset properties and nested metadata values, constraint values and assignees, policy and selector asset ids; LIKE wildcards literal, property IRIs not searched) return exactly the matching entries, paged in id order after the search |
| `test_assigned_offer_is_negotiable_by_the_assignee_only[<provider>-><assignee>-only]` | the provider publishes an offer whose contract policy names an assignee and a foreign assigner; the stored policy and the catalog offer carry the provider as assigner, a third participant's negotiation is rejected, and the assignee negotiates and pulls data |
| `test_offer_for_a_participant_list[<provider>-><first>+<second>]` | the provider publishes one offer whose contract policy lists both other participants in a `participant isAnyOf` constraint, as the data dashboard writes it, and one that excludes the second (`isNoneOf`); the list reaches the catalog intact, both listed participants negotiate the first offer and one pulls data, and only the first participant can negotiate the second offer |
| `test_offer_with_a_participant_scoped_access_policy[<provider>-><listed>-only]` | the provider publishes an offer whose access policy lists one participant; the Federated Catalog lists it all the same, a direct DSP catalog request shows it to the listed participant but not to a third one, the third one's negotiation is rejected, and the listed participant negotiates and pulls data |
| `test_several_odrl_assignees_are_rejected[<participant>]` | a policy definition with two ODRL assignees is refused with HTTP 400 on the v3 and the v5beta management API, instead of EDC silently keeping the first |
| `test_local_download_gets_declared_type_and_source_bytes[<provider>-<format>]` | the offer carries the asset's declared content type, and the provider's data plane returns the source's bytes and Content-Type unchanged - what the data dashboard names a local download from |
| `test_storage_names_object_by_format[<provider>-<format>]` | consumer-backend, called back with the declared type as the dashboard does, stores the payload under the right extension and content type (e.g. a PNG served as `application/octet-stream` is stored as `.png`, an asset declared `application/x-mmzx` as `.mmzx`) |

The pairs are provider -> consumer, provider -> psnc and psnc -> consumer; psnc is a tenant
of the virtual connector, so both kinds of connector are covered on both sides. The asset
proxies to data-source's `/data/{path}` echo endpoint, so a pulled response proves the data
went through the provider's data plane.

The format tests run every format in `test_file_formats.py` from provider and from psnc to the
participant served by consumer-backend. The payloads are data-source's PNG and zip samples
(`/formats/sample/{kind}` with their own media type, `/formats/untyped/{kind}` as
`application/octet-stream`) and its CSV. The storage tests leave their objects in
consumer-backend's bucket, under `<participant>/transfers/`.

## Running

Against the devstack, after `./devstack up -d` and `./configure-dataspace`:

```bash
cd bin
./smoke-tests                      # all tests
./smoke-tests -k "psnc"            # a subset; any pytest argument works
./smoke-tests --junitxml=smoke.xml # JUnit report, e.g. for a pipeline
```

A catalog crawl runs every 60 s, so a full run takes a few minutes.

## Other environments

The stack under test is described by [devstack.json](devstack.json): service URLs, the
participants and the Keycloak logins their management APIs accept, and consumer-backend with
the API key the connectors' callbacks carry (`consumer-callback-api-key` in their vaults). Point `SMOKE_CONFIG` at
another file with the same shape to test a different stack.

In a pipeline the tests can run from a container attached to the stack's network: the
`*.localhost` names there are aliases of the Traefik container, so devstack.json works
unchanged, e.g.

```bash
docker run --rm --network <project>_default -v "$PWD:/repo" -w /repo python:3.13-slim \
  sh -c "pip install -q -r tests/smoke/requirements.txt && python -m pytest tests/smoke --junitxml=smoke.xml"
```

On the host the runner loads `bin/dataspace/sitecustomize.py`, because glibc does not resolve
`*.localhost` without nss-myhostname.

## Adding a test

Keep each test independent of earlier runs against the same stack: derive ids from the
`run_id` fixture and take participants and URLs from the `settings` / `participants`
fixtures rather than hard-coding them. `dataspace_client.py` holds the EDC request shapes;
`src/notebooks/dataspace_apis.py` documents why each field is needed.
