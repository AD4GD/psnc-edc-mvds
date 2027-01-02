# Data Space Hub

## How to run
source .venv/bin/activate
pip install -r requirements.txt
uvicorn api.main:app --reload --port 8300

## Generate migration file (requires db connection)
alembic revision --autogenerate -m "<Msg>"

## Delete all data from the DB
DROP SCHEMA public CASCADE;
CREATE SCHEMA public;
GRANT ALL ON SCHEMA public TO postgres;
GRANT ALL ON SCHEMA public TO public;

## Deleting a Federated Catalog entry

`POST /api/v1/fc/targets/delete` (admin) takes `{"participant_id": "<did>"}`. It removes the
target node from the catalog and then sets `visible_in_catalog = false` on the connector
carrying that DID. The connector row, its participant, its Keycloak user and its credentials
are all kept - "delete" here means the connector leaves the catalog, not the Data Space.
Offboarding is a separate action (`DELETE /api/v1/participants/{id}` or the virtual-connector
offboard route).

- The DID goes in the body, not the path, for the reason in
  `src/federated-catalog/extensions/catalog-node-management-api/README.md`.
- Catalog first, then the DB: the reverse order can leave the crawler visiting a connector
  the hub already reports as hidden.
- A `%3A` in the node id is matched against a literal `:` in the stored DID, so entries
  seeded outside the hub still find their connector.
- Entries with no matching connector are dropped from the catalog alone; `404` only when
  neither the catalog nor the DB knows the DID.

## Onboarding mode

`ONBOARDING_MODE` picks how participants come in; the default is `default`.

| | `default` | `ishare` |
| --- | --- | --- |
| participant | must be onboarded here first | created on first use for any signed-in user (the Participants Registry has already vetted them) |
| `/auth/me` | `is_external` is false without a participant record | `is_external` is true; `onboarding_mode` tells the portal which flow to show |
| `.../virtual-connector-registration/ishare-identity` | 404, and `register` rejects the `ishare` block | available |
| push to the Federated Catalog | yes, unless `FEDERATED_CATALOG_PUSH_TARGETS=false` | no, unless `FEDERATED_CATALOG_PUSH_TARGETS=true` |

## Federated Catalog credentials

On startup, and on `POST /api/v1/fc/credentials` (admin; `?force=true` re-issues everything), the hub
issues the Federated Catalog the credential types it does not hold yet: those of the hub whose holders in the
[data space's description](#credentials-of-the-data-space) include the catalog. By default these are
`DataProcessorCredential` and `FederatedCatalogCredential`, on a DSH dataspace also `MembershipCredential`. The catalog
needs every type the connectors ask any requester for (their `default` DCP scopes): without one they answer its crawl
with 401. With the catalog credential connectors list every offer to the catalog, whatever its access policy (`src/edc-connector/extensions/psnc-policy-engine/README.md`,
"Federated Catalog listing").

```bash
# admin token of the hub
curl -X POST "$HUB_URL/api/v1/fc/credentials" -H "Authorization: Bearer $ADMIN_TOKEN"
```

- The portal's admin sees the catalog's credentials under Federated Catalog, Credentials
  (`GET /api/v1/fc/credentials/state`): validity, expiry and revocation, like a connector's. "Issue missing" replaces the
  ones that are missing, expired or revoked, "Renew all" every one (`POST /api/v1/fc/credentials/order`). On iSHARE the
  screen also has the `TrustedParticipantCredential`, which carries the catalog's role and is ordered from its issuer.
- The startup issuance and the daily renewal leave a revoked credential alone, so a revocation holds until the admin
  issues a new one.
- The catalog credential is typed only `FederatedCatalogCredential`. A second `MembershipCredential`
  type in the same credential would let the catalog satisfy membership policies: EDC accepts an
  issuer trusted for any one of a credential's types.
- Connectors ask for it through a `default` DCP scope of their own
  (`edc.iam.dcp.scopes.federatedcatalog`), so no policy constraint has to be added anywhere.
- Participants cannot obtain it: a description that lists them among its holders is refused.
- The claims are the membership claims (`membershipType`, `name`, `since`), so a policy that reads
  them keeps working when it is pointed at the catalog credential's type.

## Credentials of the data space

One hub serves one data space, so its description is the data space's only one: the credentials (type, issuer, holders,
schema), the data space's id in credentials and the role of its catalog. The hub decides by it what a connector's
credentials screen shows and what can be ordered.

`holders` says who may have a credential: `participant`, `federated-catalog` or both. The generator checks it for every
credential the hub issues, also at startup, in the renewal and for the virtual connector's tenants. Taking a holder away
does not revoke what it already has. A description saved with the former single `holder` is read with the catalog
among the holders of participants' credentials, as it got them then too.

- The admin edits it in the portal under Data space (`PUT` and `DELETE /api/v1/dataspace/credentials`, admin token). It is
  kept in table `dataspace_description`; until then the default of the onboarding profile (`ONBOARDING_MODE`,
  `default_description()` in `api/core/dataspace_credentials.py`) applies.
- Everyone reads it at `GET /api/v1/dataspace/credentials` (public). Connectors and catalogs import `trustedIssuers`,
  `dataspaceId` and `catalogRole` from there ([dataspace-trust](../shared-extensions/dataspace-trust/README.md)); a change
  reaches a connector only when one of its users imports it again.
- The Federated Catalog gets it when the admin presses "Apply to the catalog" on the portal's Federated Catalog screen,
  which shows first what would change (`GET` and `PUT /api/v1/fc/dataspace`, admin token). The hub writes it with
  `FEDERATED_CATALOG_API_KEY`; what the catalog's own configuration trusts stays trusted.
- `GET /api/v1/schemas/<type>` (public) is the JSON Schema of a credential the hub issues; the description names it, and
  providers build policies from its claims.
- A credential of another issuer is ordered from it by the connector's Identity Hub, `schemaUrl` being its id in the
  issuer's metadata. A new type the hub issues itself also needs its claims in `connector_credentials_service.py`.

`region` is an ISO 3166-1 alpha-2 code or `EU`, `purpose` a W3C DPV IRI. Policies compare them literally. Credentials
issued earlier with `eu` or `research` keep those values, also when renewed, until the holder requests a new one.
A new hub credential replaces the hub's older ones of that type in the Identity Hub (removed there, not revoked): policies
read the claims of every credential presented, so an old value next to the new one would fail an `eq` constraint.

## Credential revocation

Every credential the hub issues carries a `credentialStatus` entry (`BitstringStatusListEntry`, purpose
`revocation`) pointing at one public status list, `GET /api/v1/status-lists/revocation`: a JWT-VC
(`BitstringStatusListCredential`, VC 1.1 `vc` claim) signed with the issuer key. The bit of a credential is
its `status_index` in table `credential_status_entry`. Connectors and Identity Hubs check it through the
`jwt-revocation` extension and cache the list (`edc.iam.credential.revocation.cache.validity`, 15 min by
default), so a revocation takes effect within that time.

- Revoke (admin token): `POST /api/v1/verifiable-credentials/revoke` with `{"credential_ids": [...]}` (the
  `id` inside the VC) or `{"holder_did": "did:web:..."}` (everything issued to that DID, e.g. the Federated
  Catalog's credential).
- Inspect (admin token): `GET /api/v1/verifiable-credentials/status[?holder_did=...]`.
- Deleting a participant, self-offboarding and leaving the virtual connector revoke that participant's
  credentials before their records are removed.
- Credentials issued before this existed have no status entry and cannot be revoked; re-issue them.

## Credential renewal

Every `VC_RENEWAL_INTERVAL_HOURS` (24) the hub re-issues its credentials that expire within
`VC_RENEW_BEFORE_DAYS` (30) for the holders whose Identity Hub it manages: the Federated Catalog and the
virtual connector's tenants (the hub's types participants may hold; on SAGE only `DataProcessorCredential`, as
the iSHARE issuer covers membership). A renewed tenant `DataProcessorCredential` keeps the region/purpose the
user declared. External connectors request new credentials themselves; the portal shows each expiry date.

## Virtual connector key naming
Two different identifiers, do not merge them (`api/services/clients/virtual_connector_service.py`):

| | value | used for |
|---|---|---|
| `key_id` | `<did>#key-1` | IH `keyId`: published verification-method id + token `kid` |
| `public_key_alias` | `<participant_context_id>#key-1` | vault secret name (public key) |
| `private_key_alias` | `<participant_context_id>#key-1-private` | vault secret name (private key) |

- Vault names use the last DID segment only. The full DID is url-encoded twice in the
  vault path and the vault rejects the resulting name once the DID contains a real
  hostname. The segment is the login, so it is unique per participant.
- `keyId` must stay the full DID. The IH publishes it verbatim in the DID document and
  signs tokens with it as `kid`; EDC's `DidPublicKeyResolver` only accepts a `kid`
  shaped like `did:<method>:<id>[#fragment]`. Shortening it breaks contract negotiation
  (onboarding still succeeds), and it is never a vault name - the public key is sent to
  the IH inline as PEM.
- `edc.transfer.proxy.token.{verifier.publickey,signer.privatekey}.alias` in the
  participant-context config are vault names, so they use the short form.
- Participants registered before 2026-08-10 have keys at the old `<did>#key-1` names.
  They keep working, but offboard no longer deletes them - re-register to clean up.

## Virtual connector iSHARE identity

A managed participant context can act as its own iSHARE party instead of inheriting the
virtual connector's. iSHARE certificates are issued to a legal entity, so the participant
supplies the material through the portal - a PKCS#12 bundle, or a PEM chain plus key. The
party id is not asked for: it is the certificate's subject `serialNumber`, which is the copy
the registry verifies anyway, or the `organizationIdentifier` that eIDAS-style certificates
carry instead. A `client_id` in the request is checked against the `serialNumber`, overrides
the `organizationIdentifier` (the registry may spell the id differently), and is required for
a certificate that carries neither.

| route | effect |
|---|---|
| `POST /api/v1/participants/me/virtual-connector-registration` | optional `ishare` block, set at registration |
| `PUT  .../virtual-connector-registration/ishare-identity` | set it later, or rotate an expiring certificate |
| `DELETE .../virtual-connector-registration/ishare-identity` | drop it; the context falls back to the host party |

- The key and certificate go into the virtual connector's vault as
  `ishare-key-<participant_context_id>` / `ishare-cert-<participant_context_id>`, and the
  party id into the participant context config as `ishare.client.id`. The hub's own database
  holds none of it, so nothing here can go stale against an out-of-band rotation: the portal
  card reads the certificate back from the vault, which is one cheap call and carries the
  party id in its subject `serialNumber`. Only a certificate without one costs a management
  token and a config `GET`.
- `api/core/ishare_material.py` validates before anything is written: RSA >= 2048, the key
  belongs to the leaf certificate, and the certificate is currently valid. It also resolves
  the party id from the subject `serialNumber` - the Participant Registry compares the two
  itself and answers an unexplained `invalid_client` when they disagree.
- The key is re-encoded as PKCS#8: the connector parses it with `PKCS8EncodedKeySpec`, so a
  PKCS#1 (`BEGIN RSA PRIVATE KEY`) upload would load as a key and then fail to sign.
- The chain is stored leaf-first, reordering the upload if needed - that is the `x5c` order.
