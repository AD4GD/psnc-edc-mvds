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
pip install requests python-dotenv jupyterlab
cp .env.example .env   # then fill it in
jupyter lab
```

Each notebook loads `.env` from this directory on import; its values override the
kernel's environment, and an empty value falls back to the notebook's default.
[`.env.example`](./.env.example) lists every variable; `.env` itself is gitignored.
After editing `.env`, re-run the import cell and the cells below it.

Each notebook starts with a configuration cell holding the deployment URLs. The
defaults point at the `ceads-staging` environment on bst2; `sage-staging` has the
same layout and is listed in a comment, and `IS_LOCALHOST_DEPLOYMENT=true` in `.env`
switches to the local docker stack (`bin/devstack`).

On the local stack the Keycloak accounts are `psnc` / `edc` on the provider and
consumer Keycloaks, and `provisioner` / `edc` plus `psnc` / `edc` on
`dsh.keycloak.localhost` for the virtual connector.

### Logging in

The management APIs are called with a Keycloak bearer. Each connector trusts its
own Keycloak (`edwin-keycloak-*` for the single-tenant connector,
`data-space-keycloak-*` for the public connector and the federated catalog), so the
connector demo and the cube example log in twice: `provider_headers` and
`consumer_headers`.

The configuration cell reads a username and password per connector from `.env`;
a password left empty is asked for at login, so it never has to be stored.

The virtual connector demo logs in twice as well, for a different reason: `/v5beta`
checks the token's `role`, and no role covers the whole notebook. `provisioner` /
`admin` may create contexts and their config but gets 403 on a context's assets;
`participant` works only inside the context of its `participant_context_id` and
gets 403 on `/participants`. Hence `operator_headers` and `participant_headers`.

`keycloak_login()` returns a `KeycloakBearerHeaders`, which works wherever a header
dict does. It holds the token and replaces it once it is within 30 s of expiry —
with the refresh token, or by logging in again when that is gone too — so a cell
run an hour after the login cell still sends a valid token. Login fails in the
login cell, not halfway through a negotiation.

The token has to carry what the connector checks: `participant_context_id`, `role`
and the `management-api:*` scopes on the virtual connector's `/v5beta` API, and the
connector's audience on a single-tenant one. The login cell prints the claims.

Variables the notebooks pick up:

| Variable | Used by |
|---|---|
| `PROVIDER_USERNAME`, `PROVIDER_PASSWORD` | connector demo, cube, uploader — provider connector's Keycloak |
| `CONSUMER_USERNAME`, `CONSUMER_PASSWORD` | connector demo, cube — consumer connector's Keycloak |
| `CONSUMER_PARTICIPANT_CONTEXT_ID` | connector demo, cube — the tenant you negotiate as |
| `IS_LOCALHOST_DEPLOYMENT` | all — `true` for the local docker stack |
| `VIRTUAL_OPERATOR_USERNAME`, `VIRTUAL_OPERATOR_PASSWORD` | virtual connector demo — provisioning account (`superuser` by default) |
| `VIRTUAL_PARTICIPANT_USERNAME`, `VIRTUAL_PARTICIPANT_PASSWORD` | virtual connector demo — participant account |
| `VIRTUAL_PARTICIPANT_LOGIN` | virtual connector demo — that participant's context |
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

Both serve the management resources per participant context under
`/v5beta/participants/{id}` (management `/v3` is not served: it ignored the tenant), and
every helper in `dataspace_apis.py` takes the prefix rather than building it:

```python
management_base("https://connector/api/management", "edwin")    # .../v5beta/participants/edwin
management_base("https://connector/api/management", "my-login") # .../v5beta/participants/my-login
```

DSP addresses carry the participant context and the protocol version:

```python
dsp_address("https://connector", "my-login")   # https://connector/api/dsp/my-login/2025-1
```

A single-tenant connector still has a participant context — the one named by
`edc.participant.context.id` (`anonymous`, `edwin`, …) — and its DSP address
includes it, so the two cases look the same to a client.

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
- **Management API.** Resources are served per participant context under
  `/api/management/v5beta/participants/{id}/…`, on single-tenant connectors too;
  `/api/management/v3/…` is not served (DEM-829).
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

- **Negotiating through `/v5beta`**: the contract request is validated against a
  JSON schema that wants at least one permission and one prohibition, with bare
  ODRL terms (`{"action": "use"}`), and the policy has to echo the offer. So the
  notebooks publish policies with the data dashboard's defaults
  (`DEFAULT_PERMISSIONS`, `DEFAULT_PROHIBITIONS`), `get_offer()` compacts the
  expanded rules the federated catalog returns, and an offer with an empty policy
  cannot be negotiated. A policy created
  before this change keeps its empty rules until deleted.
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
- **EDRs.** `get_transfer_data_credentials()` reads
  `/v5beta/participants/{id}/edrs/{transferId}/dataaddress`, served by our
  `management-edr-api` extension (EDC 0.17 has EDRs on v3 only).
- **Catalog latency.** The crawler runs on an interval (60 s on staging), so a
  freshly published asset is not in the federated catalog immediately.
  `request_connector_catalog()` asks the provider directly in the meantime.
- **Generated ids.** The connector generates the id of every asset, policy and
  contract definition and ignores a requested `@id` on create. `created_id(response)`
  reads it from the create response; the notebooks keep it in `asset_id`, `policy_id`
  and `contract_definition_id`. Re-running a notebook therefore creates new objects
  instead of answering `409 Conflict`, so clean up with the `delete_*` cells.
