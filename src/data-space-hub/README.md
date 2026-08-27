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