# Running local docker deployment
This folder contains all necessary scripts to run local docker deployment of PCSS-based dataspace

## Fresh data space

```bash
./devstack down -v      # optional: wipe every volume first
./devstack up -d
./configure-dataspace
./smoke-tests           # optional: offer -> catalog -> negotiation -> transfer, see tests/smoke
```

`./configure-dataspace` turns the running stack into a working data space and can be re-run
at any time - every step checks the current state first:

1. **keycloak** - on the dsh Keycloak the `dataspace` realm (Data Space Hub and portal
   clients, the portal `admin`) and the virtual connector's `Organizations` realm with its
   `superuser` provisioner; the `Organizations` realm of the provider and consumer Keycloaks.
   These are the partner instruction's scripts
   ([deployment/scripts/keycloak](../deployment/scripts/keycloak)), run by
   [configure-keycloak](configure-keycloak) with the values in their `local/*.env` files.
2. **identity** - Identity Hub AES keys and super-users (provider, consumer, virtual, federated
   catalog), the provider / consumer participant contexts with their signing keys, and the
   virtual connector's transfer-proxy key pair:
   [init-identity-hub](../deployment/scripts/init-identity-hub) with
   [config/devstack](../deployment/scripts/config/devstack).
3. **onboarding** - the participants in [dataspace/devstack.json](dataspace/devstack.json)
   register in the portal, get approved by the admin and receive their Membership
   credential; PSNC joins the virtual connector. Local only: confirmation links
   are read from Mailpit and the emailed temporary passwords are replaced.
4. **verify** - [verify-identity-hub](../deployment/scripts/verify-identity-hub).

`--only <phase>` runs one phase, `--skip-onboarding` stops after the identity hubs. It needs
`python3` (with venv), `jq`, `openssl` and `curl`; Python dependencies go to `bin/.venv`.

Afterwards (passwords `edc`, Keycloak consoles `admin` / `edc`):

| | URL | login |
|---|---|---|
| Portal | http://portal.localhost | `admin`, `provider@example.com`, `consumer@example.com`, `psnc@example.com` |
| Provider / consumer dashboards | http://provider.dashboard.localhost, http://consumer.dashboard.localhost | `psnc` |
| Virtual connector dashboard | http://virtual.dashboard.localhost | `superuser` (provisioner), `psnc` (tenant) |
| Mail sent by the stack | http://mailpit.localhost | |

### Federated Catalog database

The catalog's database runs `postgis/postgis` in the volume `federated-catalog-postgis`, because its
`geo:` filters need PostGIS. A stack created before that starts the catalog on an empty database, and
the hub registers crawl targets only when a participant onboards, so the catalog stays empty: recreate
the data space with `./devstack down -v && ./devstack up -d && ./configure-dataspace`.

## Possible commands
### Docker commands
All of below scripts can take arguments that are compatible with `docker compose` 

`./devstack` - runs all of the services that are specified in [base](../compose/base.yaml), [consumer](../compose/consumer.yaml), [provider](../compose/provider.yaml) and [virtual](../compose/virtual.yaml) yaml files. For `up` / `start` it first initializes and unseals the vaults (`vault-unseal`), so the service configs are rendered with their tokens; after `restart` it unseals them again.

`./configure-keycloak [dataspace|provider|consumer|virtual]` - only the Keycloak part of `./configure-dataspace`: runs [deployment/scripts/keycloak](../deployment/scripts/keycloak) with the local values in its `local/*.env` files. `dataspace` is the hub's `dataspace` realm with the portal `admin`, `virtual` the virtual connector's realm with its `superuser` provisioner, `provider` / `consumer` their realms with the `psnc` dashboard user and the token claims management API v5 needs. Without arguments it configures all four; safe to re-run.

`./smoke-tests` - runs the end-to-end [smoke tests](../tests/smoke) against the configured devstack; extra arguments go to pytest

`./framework-checks` - checks CEADS staging, or another deployed data space, against the PCSS Trust Framework ([tests/framework](../tests/framework)); extra arguments go to pytest

`./migrate-asset-metadata` - rewrites the assets of one connector (or one tenant of a virtual connector, `--participant`) from the
nested `metadata` property to the flat DCAT model of [dcat-distributions](../src/edc-connector/extensions/dcat-distributions/README.md),
for any environment. It drops `metadata`, `baseUrl`, `proxyPath` and `proxyQueryParams` from the properties and moves distribution URLs
into the DataAddress; `dcat:landingPage`, `foaf:page` and `dcat:qualifiedRelation` stay as they are. It also makes `name` and `dct:title` the same: `name` takes the value of `dct:title`, and an asset with only one of them gets the other. `--proxy-path keep|off` decides whether migrated assets still allow custom sub-paths. Dry run unless `--apply`,
which first saves the original assets to a backup file (it holds DataAddress secrets). Needs `requests`; the Keycloak password comes
from `MIGRATE_PASSWORD` or a prompt. Safe to re-run.

```bash
./migrate-asset-metadata --management-url https://<connector>/api/management --realm-url https://<keycloak>/realms/Organizations \
  --username <user> --proxy-path keep            # add --participant <id> for a virtual connector, --apply to write
```

### Helpers in `lib/` (called by the scripts above, not directly)

`lib/compose` - loads [secrets](secrets/), renders the configs, then runs docker compose in [compose](../compose) with the arguments it gets.

`lib/compose.defaults` - registry and project-name defaults sourced by `lib/compose`.

`lib/render-secrets-config` - renders the vault tokens into the service configs under [.generated](../compose/.generated/docker).

`lib/render-traefik-aliases` - generates Traefik's network aliases from the routing files; `--list` prints the hostnames.

`lib/vault-init-unseal.sh` - initializes and unseals the vaults configured in [vaults.json](../compose/vaults.json); run inside the `vault-unseal` service. \
**Initialization** - generates `key shard` and `hvs token` which are later stored in proper env file in [secrets](secrets/), unseals vault, creates `secrets engine`

[dataspace/](dataspace) holds the onboarding seeder and demo participants used by `./configure-dataspace`.
