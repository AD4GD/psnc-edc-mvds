# Demo notebooks

Runnable walkthroughs of the dataspace APIs, meant to be handed to partners: they
show what the calls look like and can be pointed at a live deployment to test a
connector end to end. Targets **EDC v0.17.0** / dataspace protocol **2025-1**.

| Notebook | What it covers |
|---|---|
| [psnc-connector-demo.ipynb](./psnc-connector-demo.ipynb) | Publish an asset, negotiate a contract, pull the data. Start here. |
| [psnc-virtual-connector-demo.ipynb](./psnc-virtual-connector-demo.ipynb) | The multi-tenant (virtual) connector: participant contexts, per-context config and data plane, publishing and consuming as one tenant, self-registration through the Data Space Hub. |
| [psnc-connector-example-cube.ipynb](./psnc-connector-example-cube.ipynb) | Offering a third-party API that needs a request body and provider-side credentials (GBIF occurrence downloads). |
| [json-dataset-uploader.ipynb](./json-dataset-uploader.ipynb) | Bulk-publish the datasets of a DCAT dump (`dcat-dump.jsonld`). |

[`dataspace_apis.py`](./dataspace_apis.py) holds the request wrappers all four
share.

## Running them

```bash
pip install requests jupyterlab
jupyter lab
```

Each notebook starts with a configuration cell holding the deployment URLs. The
defaults point at the `ceads-staging` environment on bst2; `sage-staging` has the
same layout and is listed in a comment, and `IS_LOCALHOST_DEPLOYMENT = True`
switches to the local docker stack (`bin/devstack`).

The management API key is read from the environment, so nothing secret is stored
in the notebooks:

```bash
EDC_API_KEY=... jupyter lab
```

Other variables the notebooks pick up:

| Variable | Used by |
|---|---|
| `EDC_API_KEY` | all — management API key |
| `CONSUMER_PARTICIPANT_CONTEXT_ID` | connector demo, cube — the tenant you negotiate as |
| `VIRTUAL_PARTICIPANT_LOGIN` | virtual connector demo — your login |
| `VIRTUAL_CONNECTOR_USERNAME`, `VIRTUAL_CONNECTOR_PASSWORD` | virtual connector demo — Keycloak account (prompts when unset) |
| `IDENTITY_HUB_API_KEY` | virtual connector demo — Identity Hub super-user key |
| `GBIF_USERNAME`, `GBIF_PASSWORD` | cube example (prompts when unset) |

### Picking the two participant contexts

Both sides of a transfer need a participant context whose DID resolves and which
holds the credentials the other side's policy asks for. The connector demo has a
cell that checks exactly that, without any credentials:

- `https://{identity-hub-host}/{login}/did.json` — `200` means the Identity Hub has
  a context under that login, `204` means it does not and every negotiation with it
  will be refused.
- `GET {federated-catalog}/api/targets/v1/targets` — every connector the crawler
  visits, with the DSP URL it uses. Handy as a template for your own address.
  Register one with `POST` to the same path (`{participantId, url, supportedProtocols}`) and
  remove it with `POST .../v1/targets/delete` — the DID goes in the body, because a `did:web`
  with a port carries a literal `%3A` that a URL path would decode away.

On the staging environments that leaves `edwin` (single-tenant connector) and the
tenants of the `*-public-connector`; the `anonymous` seed context of a virtual
connector has no Identity Hub context and cannot take part.

## Single-tenant vs virtual connectors

The same resources sit at two different prefixes, and every helper in
`dataspace_apis.py` takes the prefix rather than building it:

```python
management_base("https://connector/api/management")            # .../v3
management_base("https://connector/api/management", "my-login") # .../v5beta/participants/my-login
```

DSP addresses carry the participant context and the protocol version:

```python
dsp_address("https://connector", "my-login")   # https://connector/api/dsp/my-login/2025-1
```

A single-tenant connector still has a participant context — the one named by
`edc.participant.context.id` (`anonymous`, `edwin`, …) — and its DSP address
includes it, so the two cases differ only in the management prefix.

## What changed since v0.14.0

The v0.14.0 versions of these notebooks fail against v0.17.0 for these reasons:

- **JSON-LD context.** `{"edc": "https://w3id.org/edc/v0.0.1/ns/"}` →
  `["https://w3id.org/edc/connector/management/v2"]`.
- **Protocol.** `dataspace-protocol-http` → `dataspace-protocol-http:2025-1`.
- **DSP addresses.** `{connector}/api/dsp` →
  `{connector}/api/dsp/{participantContextId}/2025-1`. The catalog's `originator`
  is the unversioned base, so the version segment has to be appended before
  negotiating (`with_dsp_version()`).
  `GET {dsp}/.well-known/dspace-version` needs no auth and reports the versions a
  context speaks — the quickest connectivity check there is.
- **Federated Catalog.** The FC REST API moved into the management web context;
  `POST /api/catalog/v1alpha/catalog/query` is gone, use
  `POST /api/catalog/v4/catalogs/request` (v3 is still served).
- **Virtual connectors.** Management resources are also served per participant
  context under `/api/management/v5beta/participants/{id}/…`.
- **Transfer requests.** `@type` is `TransferRequest` (was `TransferRequestDto`);
  the destination is derived from `transferType`, and `connectorId`, `assetId` and
  `dataDestination` are no longer sent for a consumer pull.
- **Assets.** Private properties are `privateProperties`; the `private_properties`
  of older examples is dropped without an error. A key may not appear in both
  `properties` and `privateProperties` (HTTP 400 "duplicated keys").
- **Catalog responses** may be compacted (`dcat:dataset`) or fully expanded
  (`http://www.w3.org/ns/dcat#dataset`) depending on the endpoint, so field access
  goes through `jsonld_get()` / `jsonld_value()`.

## Quirks worth knowing

- **Creating a participant context**: `@id` sets the participant context id.
  Sending `participantContextId` instead makes the connector generate its own GUID,
  and sending both returns 500. Always read the id back from the response.
- **No `/profiles` endpoint** on the virtual connector. The dataspace profile is
  associated through `PUT /v5beta/participants/{id}/config` with the entry
  `edc.dataspace.profiles`; the `AssociateDataspaceProfile` call from older EDC
  docs 404s.
- **Key aliases vs key ids.** The `edc.transfer.proxy.token.*.alias` entries are
  vault names keyed by the participant context id (`{context}#key-1`) — the vault
  rejects the long DID-derived name once the DID holds a real hostname. The
  Identity Hub key descriptor's `keyId` is a DID URL, published as the
  verification-method id and used as the token `kid`.
- **Per-context data planes.** A single-tenant connector self-registers its data
  plane on startup; a virtual connector needs one registered per participant
  context.
- **EDRs.** `get_transfer_data_credentials()` tries the participant-scoped path and
  falls back to `/v3/edrs/{id}/dataaddress`, which is what the data dashboard uses.
- **Catalog latency.** The crawler runs on an interval (60 s on staging), so a
  freshly published asset is not in the federated catalog immediately.
  `request_connector_catalog()` asks the provider directly in the meantime.
- **Fixed `@id`s.** The demo objects use fixed ids, so re-running answers
  `409 Conflict`. That is expected, not a failure.
