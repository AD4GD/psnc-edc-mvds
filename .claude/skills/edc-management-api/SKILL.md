---
name: edc-management-api
description: Call the EDC 0.17 management API (v5beta) of our connectors - Keycloak tokens and the claims v5 needs, virtual connector tenants, assets, policies, contract definitions, catalog, negotiations, transfers, EDRs. Use when scripting or debugging calls to a connector, in any environment.
---

# EDC management API

Base `https://<connector>/api/management`; every connector, single-tenant too, serves
`/v5beta/participants/<participant_context_id>/...` (EDRs at `.../edrs/<transfer id>/dataaddress`,
extension `management-edr-api`). There is no `/v3` (404; it ignored the tenant, DEM-829). The API takes a Keycloak bearer token
(realm `Organizations` of the connector's Keycloak); `x-api-key` is rejected on 0.17 with
`management.context.enabled`.

## Token

The token must carry, otherwise:

| claim | value | without it |
| --- | --- | --- |
| `role` | `participant` (tenant API) or `provisioner`/`admin` (`/participants`, `/config`) | **500** (NPE in EDC, not 401) |
| `participant_context_id` | an existing context in the connector, equal to the one in the path for `participant` | 401 "participant context not found" |
| `scope` | `management-api:read` / `management-api:write` | 403 "Required scope ... missing" |

No role covers everything: a provisioner gets 403 on a tenant's assets, a participant 403 on
`/participants`. Mappers and scopes are set by `bin/configure-keycloak` locally and by
`deployment/scripts/keycloak` elsewhere.

## Traps

- Asset properties through v5: our connector adds a default `@context` to asset writes (extension `asset-write`),
  so `dct:title`, `dcat:keyword` and the other default prefixes work as they are; the readable label is `name`
  (it and `dct:title` fill in each other). A stock EDC does not: there `dct:` is stored as an IRI with scheme `dct`
  and breaks the DSP catalog of the **whole tenant** (500 `IRI_CONFUSED_WITH_PREFIX`), so use full IRIs
  (`http://purl.org/dc/terms/title`). On v5beta `@context` may only hold strings.
- `ContractRequest` v5: at least one permission and one prohibition, empty lists give 400; rules need
  compact ODRL terms (`{"action": "use"}`). FC returns expanded IRIs, so compact them
  (`compact_odrl` in `src/notebooks/dataspace_apis.py`).
- The policy in a contract request must echo the catalog offer exactly; otherwise the provider
  terminates with "Policy in the agreement is not equal".
- Several contract definitions for one asset = alternative offers. The access policy filters who sees
  an offer and never appears in the catalog.
- `GET` of an asset returns its whole `dataAddress` with secrets in plain text (headers, auth codes,
  OAuth secrets). Never paste such responses into tickets, MRs or the repo. The DSP catalog does not
  carry the dataAddress.
- EDR tokens on 0.17 have no `exp`, and the EDR store is in memory: a provider restart makes every
  issued EDR return 403; negotiate or re-fetch the EDR.
- In zsh write `"${B}:edwin"`, not `"$B:edwin"`: `:e` is a zsh modifier and silently mangles the DID
  (the provider then answers 401 with an audience mismatch visible only at DEBUG).
- Debug logging in a connector container: `java -jar /app/app.jar --log-level=DEBUG`.

Python helpers for all of this: `src/notebooks/dataspace_apis.py`, `tests/smoke/dataspace_client.py`.
