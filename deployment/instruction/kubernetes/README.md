# Deployment Instructions (Kubernetes)

## Intro
### Onboarding options

| Option | You deploy | Onboarding | Your `capability_url` in the Participant Registry |
| --- | --- | --- | --- |
| **PSNC managed virtual connector** | nothing | register on the Connectors page of the Data Space Portal, see [Onboard to dataspace as a participant](#onboard-to-dataspace-as-a-participant) | `https://sage-public-connector-sage-data-space.apps.bst2.paas.psnc.pl/capabilities/<your-login>` |
| **Your own connector** (single-tenant) | this guide, single-tenant mode | run the bootstrap steps below | `https://<connector_host>/capabilities` |
| **Your own virtual connector** | this guide, virtual mode | run the bootstrap steps below & provision each tenant | `https://<connector_host>/capabilities/<tenant-login>` per tenant |

SAGE is an iSHARE-based dataspace: every participant is a party in the iSHARE Participant
Registry (PR), and other participants find and admit you through that registration. The
federated catalog lists the parties registered for the dataspace and reads each party's
`capability_url`; the `/capabilities` document behind it tells them your DID and your DSP
endpoint. A party without a working `capability_url` stays invisible to the catalog, and the
dataspace guards of other connectors reject its requests.

#### Using the PSNC managed virtual connector

Using our managed virtual connector means there is nothing to deploy and nothing in the rest
of this guide applies to you, except this one setting: **the `capability_url` of your party in
the Participant Registry must point at your participant on our connector**:

```
https://sage-public-connector-sage-data-space.apps.bst2.paas.psnc.pl/capabilities/<your-login>
```

`<your-login>` is the participant name you choose when you click "Register now" in the Portal.
Set it in your PR registration before you onboard (you know the login you are going to pick),
or update it right after onboarding. The bare `/capabilities`, without your login, answers for
another participant and does not work for you.

You register in the Portal, the data space hub creates your participant context, keys and
dashboard user on our infrastructure, and the sign-in credentials are emailed to the address
on your Portal account. Your DID is issued under our Identity Hub
(`did:web:sage-public-identity-hub-sage-data-space.apps.bst2.paas.psnc.pl:<your-login>`) and
its signing key lives in our Vault. You can offboard from the Portal, which frees your login
for re-registration.

#### Running your own connector

Follow this guide instead when you would rather run the connector yourself to keep the
data plane, keys and logs in your own infrastructure, or to reach data sources only your
network can access. You can deploy it single-tenant for yourself, or deploy your own virtual
connector and host several participants on it, for instance to share it with other
participants. Both are supported; see
[Virtual connector mode](#virtual-connector-mode---optional-skip-unless-you-need-it).

Your `capability_url` is then served by your own connector: `https://<connector_host>/capabilities`
for a single-tenant connector, `https://<connector_host>/capabilities/<tenant-login>` for each
tenant of your own virtual connector. `make verify-identity-hub` prints the exact value and
checks that it answers.

### Version

This deployment targets **EDC v0.17.0** and dataspace protocol **2025-1**. Images are
published as `psncedcmvds/*:<tag>`. This fork's default is `sage-latest` - the SAGE build, and
the only one that bundles the iSHARE extensions. Every build is also published as
`sage-<short-commit-sha>`; use that to pin one.

| Tag | EDC version | Notes |
| --- | --- | --- |
| `latest`, `main-latest` | v0.17.0 | same as `v0.10.0-dcp` |
| `sage-latest` | v0.17.0 | **default for this fork** - `v0.10.0-dcp` plus the SAGE iSHARE extensions |
| `ceads-latest` | v0.17.0 | same as `v0.10.0-dcp` with custom modifications for the CEADS project |
| `v0.10.0-dcp` | v0.17.0 | adds virtual connector support |
| `v0.9.2-dcp` | v0.14.0 | previous major version |

### Migration

#### Upgrading an existing EDC 0.14.0 deployment (wipes connector, identity hub databases)

If you already have an EDC v0.14.0 connector deployed, using the updated instruction do the
following steps:

1. `make init` - initializes the repository for `env` files
2. Fill in settings in [vars/shared_vars.yaml](vars/shared_vars.yaml).
3. Set `image_tag: "sage-latest"` in [vars/shared_vars.yaml](vars/shared_vars.yaml) - a file
   carried over from 0.14.0 still names the old tag. Without `sage-latest` the connector has no
   iSHARE extensions, so it boots but drops out of the dataspace's PR-based discovery.
4. Fill secret values in [vars/secrets.yaml](vars/secrets.yaml) (grouped by service) with the
   values of your running deployment - Keycloak and Vault keep their data, so their
   passwords must not change. `make generate-secrets` then fills only what this version
   added and is still `change-me-...`.
5. `make deploy-env` - renderes `.env` files from `vars/` catalog to allow automatic scripts run later
6. `make migrate-edc-v0.14.0-to-v0.17.0` (`make migrate-edc-v0.14.0-to-v0.17.0 DRY_RUN=true` for preview)
7. Request and push a new set of VCs from the Data Space Portal

It makes the adjustments for you: adds the settings 0.17.0 introduced to
`vars/shared_vars.yaml`, re-renders the env files, replaces the databases, redeploys the
stack onto the new images, and re-runs the Vault unseal and Identity Hub bootstrap.

Important notes:

- **The result is a single-tenant connector.** The migration does not configure the
  deployment as a virtual one; that is a separate decision, see
  [Virtual connector mode](#virtual-connector-mode---optional-skip-unless-you-need-it).
- **There is no database migration path for connector entities.** Due to schema
  incompatibilities between EDC versions, the connector and Identity Hub PVCs have to be
  deleted and the stack redeployed, which removes all added assets, policies and other
  connector entities. The script asks for typed confirmation before it does this. Vault and
  Keycloak will not be deleted, so signing keys, DIDs and users are preserved.
- **Your Verifiable Credentials are wiped with the Identity Hub database.** The participant
  context and DID are recreated, but the credentials issued to them are not. Until you request
  them again through the Data Space Portal (see
  [Onboard to dataspace as a participant](#onboard-to-dataspace-as-a-participant)), every DSP
  exchange fails verification and `make verify-identity-hub` reports "No credentials found in
  Identity Hub". This is expected immediately after migrating.
- **Deployments bootstrapped by an earlier version of this guide publish a shared signing
  key.** Earlier versions created the Identity Hub participant context with a public key
  checked into this repository, whose private half is not yours. Replace it with
  `make set-participant-key REVOKE=true`: it generates a key pair of your own and drops the
  old key from the DID document; the stored VCs stay. `make verify-identity-hub` reports a
  DID document whose key does not match the Vault. See
  [The participant's signing key](#the-participants-signing-key).
- **Earlier versions also created the dashboard user `test` with the password `edc`**, which
  can manage your connector. Set `keycloak.dashboard_user_password` in `vars/secrets.yaml` and re-run
  `make deploy-env configure-keycloak`: it resets that user's password.

If you haven't already deployed an EDC connector, follow the instructions below.

## Requirements

- Access to a Kubernetes or OpenShift cluster (kubeconfig locally). On plain Kubernetes the
  cluster needs an ingress controller - see [Publishing the services](#publishing-the-services).
- Ansible + `kubernetes.core` collection.
- Package with secrets in YAML format (separate, private repository).
- An iSHARE certificate for your party (`.p12`, see [iSHARE integration](#ishare-integration))
  and a party registration in the Participant Registry.

### Platform and tools

- Kubernetes or OpenShift cluster access and a working kubeconfig.
- Permissions to create namespace/project resources.
- `Ansible` and `kubernetes.core` collection.
- `make`, `openssl`, `jq`, `python3` (for the bootstrap scripts).

Install the collection if needed:

```bash
ansible-galaxy collection install kubernetes.core
```

### Minimum resources

Recommended minimum for a full profile (required base + optional sections):

- CPU: 4 vCPU (recommended 8 vCPU)
- RAM: 12 GiB (recommended 16 GiB)
- Storage: at least 40 GiB persistent volume space across databases, Vault, and storage service

At deployment level, resources are controlled in `vars/shared_vars.yaml` by:

- `connector_resources`, `dashboard_resources`, `keycloak_resources`, `identity_hub_resources`, `storage_resources`, `consumer_backend_resources`, `vault_resources`
- `connector_db_storage_size`, `keycloak_db_storage_size`, `identity_hub_db_storage_size`, `vault_pvc_storage_size`, `storage_pvc_size`

The full profile creates 18 OpenShift Routes (21 with `enable_storage`); check your project's
route quota.

## Prepare namespace and Docker pull secret

### Namespace

Set your target namespace:

```bash
export NS=<your-namespace>
```

Create namespace/project if needed:

```bash
kubectl get ns "$NS" >/dev/null 2>&1 || kubectl create ns "$NS"
```

### DockerHUB secret

To prevent `ImagePullError` you need to create ImagePullSecret and connect it to the deployment phase.
1. Sign in or sign up into Docker Hub
2. Account Settings
3. Personal access tokens
4. Generate new token & copy it
5. Go to CLI and type:
```bash
kubectl -n "$NS" create secret docker-registry dockerhub-creds --docker-server=https://index.docker.io/v1/ --docker-username=<dockerhub-user> --docker-password=<dockerhub-token> --docker-email=<email>
```
6. Then type
```bash
oc -n "$NS" secrets link default dockerhub-creds --for=pull
```

If the secret already exists, delete it first and then create it again:

```bash
kubectl -n "$NS" delete secret dockerhub-creds
```

Verify secret:

```bash
kubectl -n "$NS" get secret dockerhub-creds
```

## Typical flow

1. `make init` - initializes the repository for `env` files
2. Fill in settings in [vars/shared_vars.yaml](vars/shared_vars.yaml): `k8s_namespace`,
   `connector_id`, the `hosts` section and your iSHARE party (`ishare_client_id`,
   `ishare_pr_iss`). The dataspace values are already set for SAGE, see
   [Provided by the dataspace](#provided-by-the-dataspace).
3. Decide which optional sections are needed for the participant.
4. `make generate-secrets` - fills every `change-me-...` in [vars/secrets.yaml](vars/secrets.yaml);
   then set the `PROVIDED_BY_DATA_SPACE` values by hand. See [Secrets](#secrets).
5. `make deploy-env` - renderes `.env` files from `vars/` catalog to allow automatic scripts run later
6. `make deploy-vault` - step to create vault for the first time. You can skip 6 and 7 if vault is already up & running 
7. `make init-vault` - initializes vault, creates tokens and saves it to local secret file.
   Run once. Vault seals itself on every pod restart; use `make unseal-vault` after that
   (it unseals only, without re-issuing the service token). See [Vault seal](#vault-seal).
8. `make upload-ishare-identity P12=./your-party.p12` - validates your iSHARE certificate and
   stores it in Vault (run it with `DRY_RUN=true` first). See [iSHARE integration](#ishare-integration).
9. `make deploy` - creates all of the containers \
... Usually it takes several minutes to fully launch services
10. `make sync-vault` - synchronizes vault tokens with the repository variables. Needs to be executed after all services that use key-vault are up,
   and again after every later `make deploy`: it re-applies the secrets from `vars/`, which puts
   the placeholder Vault token back, and the connector and Identity Hub get 403 from Vault until
   this runs.
11. `make configure-keycloak` - configures Keycloak
12. `make init-identity-hub` - configures identity-hub (participant context only; Verifiable
    Credentials are requested through the Data Space Portal). See
    [Shared bootstrap scripts](#shared-bootstrap-scripts).
13. Request your Verifiable Credentials in the Data Space Portal, see
    [Onboard to dataspace as a participant](#onboard-to-dataspace-as-a-participant).
14. `make verify-identity-hub` - checks the participant context, VCs, DID document, signing key,
    DSP endpoint and `/capabilities`, and prints your `capability_url`.
15. Set that `capability_url` on your party in the Participant Registry, see
    [Participant Registry registration](#participant-registry-registration).
16. Virtual connector only: `make register-virtual-participant LOGIN=<name>` per tenant.
    See [Adding tenants](#adding-tenants).

## Where the configuration lives

The connector and Identity Hub settings are one source for both instructions:

| path | what it holds |
| --- | --- |
| `deployment/instruction/common/config/connector.properties.template` | connector settings, non-secret |
| `deployment/instruction/common/config/identity-hub.properties.template` | Identity Hub settings, non-secret |
| `deployment/instruction/common/config/secrets.env.example` | the reference list of credentials, with placeholder values |
| `deployment/scripts/render-service-config` | fills the templates from your env file |

**Settings go in the properties files, credentials go in the environment.** EDC reads the
properties file first and then the environment, and the environment wins, so a credential
never has to appear in the file. That split is also why the same templates work for both
deployments: only the way secrets are delivered differs (a `Secret` object here,
per-service env files in the docker instruction).

`secrets.env.example` is the model for every place these values are kept — this
deployment, the Kubernetes one, and the private inventory repository. It lists each
credential with the EDC property it maps to, and carries placeholders only.

Settings whose names contain a hyphen, such as
`edc.negotiation.state-machine.iteration-wait-millis`, can only be expressed in the
properties file; environment variables cannot represent them. They used to be smuggled in
through `JAVA_TOOL_OPTIONS`, which is no longer needed.

## Shared bootstrap scripts

The dataspace and Keycloak bootstrap scripts are shared with the Docker instruction
and are kept in one place only:

| script | purpose |
| --- | --- |
| `deployment/scripts/render-dataspace-config` | turns the generated `.env` + `secrets/vault.secrets` into the config directory |
| `deployment/scripts/init-identity-hub` | creates the super-user, AES key and participant context |
| `deployment/scripts/verify-identity-hub` | checks the resulting state |
| `deployment/scripts/register-virtual-participant` | provisions one tenant on a virtual connector |
| `deployment/scripts/set-participant-key` | uploads or rotates the participant signing key |
| `deployment/scripts/keycloak/` | Keycloak bootstrap (`configure_participant.py`, `participant_ensure_connector.py`) |

Use them through `make` — the Makefile locates them, passes the paths for this
deployment and renders their config first. Call them directly only if you need a flag
the Makefile does not expose.

If you received this directory on its own, without the repository around it, copy the
scripts in once:

```bash
make bundle-shared-scripts SHARED_SCRIPTS_SRC=/path/to/deployment/scripts
```

That places them in `./scripts/shared/`, where the targets pick them up
automatically. `make` tells you to do this if it cannot find them.

### Preview a run

This reports every call it would make and changes nothing:

```bash
make init-identity-hub dry-run
```

Write it as a bare word, not `--dry-run`: `make` claims `--dry-run` as its own flag
and would only print the recipe. The same applies to `force-superuser` below.

### The Vault gate

`make init-identity-hub` refuses to run when the Vault is sealed or uninitialized, and
stops before creating anything:

```
FAIL: Vault at https://vault.example.org is SEALED. Unseal it first ('make init-vault' ...)
```

Every phase after that writes secrets to the Vault, so continuing would create the
super-user and then fail — leaving a half-initialized Identity Hub that used to require
wiping the database volume. Run `make unseal-vault` (or `make init-vault` on a fresh
deployment) and start again.

### The participant's signing key

`init-identity-hub` generates a P-256 signing key pair on its first run and stores both
halves in your Vault, under the alias the connector and the Identity Hub are configured
with (`edc.iam.sts.privatekey.alias`, `key-1` by default). The public half goes into the
DID document. There is nothing to prepare and no key material in this repository.

Re-runs reuse whatever is already in the Vault, so the key survives a repeated
`make init-identity-hub`.

**To use your own key**, put the private half in the Vault *before* the first run — the
script picks it up instead of generating one, and derives the public half from it:

```bash
vault kv put secret/key-1 content=@my-private-key.pem
```

Set `identity_hub.private_key_alias` in the rendered participant file if you use a
different alias.

**To replace the key on a running deployment**, use the dedicated target — it uploads the
pair to the Vault *and* publishes the new public half, which has to happen together:

```bash
make set-participant-key KEY=./my-key.pem   # upload your own
make set-participant-key                    # rotate to a freshly generated one
make set-participant-key dry-run            # preview either of the above
```

It takes the Identity Hub address, the API key and the Vault from the same rendered
config the other targets use, so there is nothing else to pass; `PARTICIPANT=<name>` picks
one when the config holds several. The Identity Hub deletes the old private key from the
Vault, but keeps the old public key in the DID document so that what it already signed
still verifies. If the old key leaked, add `REVOKE=true` to drop it from the DID document
at once.

Counterparties cache DID documents (five minutes by default in EDC,
`edc.did.resolver.cache.expiry`), and the old private key is gone, so for up to that long
after a replacement they reject this participant's requests. Plan it like a short outage.

The connector's data plane signs and verifies transfer (EDR) tokens with its own pair of
Vault entries, `key-1` and `<your-did>#key-1`. The first run stores the DID key there, which
the Identity Hub deletes when it is replaced, so `set-participant-key` then stores a new,
separate pair under those names. Nothing verifies EDR tokens against the DID document, so
the connector needs no change or restart; transfers started before the replacement have to
be started again.

Overwriting the Vault entry by hand is not enough and fails silently: the DID document
keeps advertising the old public key, so every counterparty rejects your signatures.
`make verify-identity-hub` compares the two and reports such a mismatch.

### Recreating the super-user

If a previous run left a super-user you need to replace, recreate it instead of wiping
the database volume.

The bootstrap endpoint is unauthenticated, so this destructive path is off by default
and has to be enabled on the Identity Hub itself. In `vars/shared_vars.yaml`:

```yaml
identity_hub_superuser_overwrite_enabled: true
```

To give the super-user a new API key at the same time, set
`secrets.identity_hub.ih_api_superuser_key` in `vars/secrets.yaml`, or set it to
`"change-me"` and run `make generate-secrets`. Then redeploy so the Identity Hub picks both
up:

```bash
make deploy
make sync-vault
make init-identity-hub force-superuser
```

`make sync-vault` is needed after `make deploy` anyway (it puts the Vault token back), and it
also restarts the Identity Hub, which is what loads a changed key.

This deletes the existing super-user participant context together with its keys and
creates it again, so the API key from `secrets.identity_hub.ih_api_superuser_key` takes
effect. It only touches the super-user — other participant contexts are left alone.
Preview it with `dry-run` first.

Set `identity_hub_superuser_overwrite_enabled` back to `false` and run `make deploy` and
`make sync-vault` once you are done. Without it, `force-superuser` is refused with HTTP 403 and nothing changes.


## How It Works

- `deploy.yaml` triggers subsequent playbooks.
- `deploy-env.yaml` renders `.env` and `secrets/vault.secrets` from `vars/shared_vars.yaml` and `vars/secrets.yaml`, then renders the connector and Identity Hub properties from the shared templates.
- `deploy-secrets.yaml` loads all YAML files from `secrets/` and renders Jinja variables from `vars/shared_vars.yaml` and `vars/secrets.yaml`.
- `deploy-databases.yaml` starts the stateful section components: connector DB, optional Keycloak DB, optional Identity Hub DB.
- `deploy-vault.yaml` deploys Vault and its route; it also runs on its own to initialize Vault for the first time.
- `deploy-stateless-services.yaml` starts connector, dashboard, and optional application services.
- `deploy-routes.yaml` publishes the services, as Ingresses or as OpenShift Routes - see
  [Publishing the services](#publishing-the-services).

## Publishing the services

Every public path is listed once, in `templates/expose/endpoints.yaml.j2`, and
`expose_with` in `vars/shared_vars.yaml` decides what is created from it:

| `expose_with` | creates | runs on |
| --- | --- | --- |
| `ingress` (default) | one `Ingress` per component | plain Kubernetes with an ingress controller, and OpenShift, which turns each Ingress into Routes |
| `route` | the OpenShift `Route`s earlier versions created, unchanged | OpenShift only |

The Ingress settings, all in `vars/shared_vars.yaml`:

- `ingress_class_name` - empty uses the cluster's default class.
- `ingress_tls_enabled` / `ingress_tls_secret_name` - TLS is on by default. Without a secret
  name the controller serves its default certificate; on OpenShift that is the router's
  wildcard certificate. On plain Kubernetes point it at a `kubernetes.io/tls` secret in the
  namespace, or let cert-manager create one through `ingress_annotations`.
- `ingress_annotations` - passed through to every Ingress, e.g.
  `{"cert-manager.io/cluster-issuer": "letsencrypt"}`, or `{"route.openshift.io/termination": "edge"}`
  on OpenShift.
- `route_ip_whitelist` - applied by the OpenShift router in both modes. Other controllers
  have their own annotation for it (for ingress-nginx: `nginx.ingress.kubernetes.io/whitelist-source-range`).

Redirecting plain `http://` to `https://` is up to the controller: OpenShift and
ingress-nginx do it for TLS hosts, Traefik needs its redirect middleware.

**Moving an existing OpenShift deployment to `ingress`.** The Routes this instruction created
before are not removed automatically, and they claim the same host and paths. Delete them
once the Ingresses are in place. Routes generated from an Ingress are owned by it, so this
removes only the old ones:

```bash
kubectl -n <namespace> get routes -o json \
  | jq -r '.items[] | select(.metadata.ownerReferences == null) | .metadata.name' \
  | xargs -r kubectl -n <namespace> delete route
```

Staying on `expose_with: route` keeps those Routes exactly as they are. Switching the other way leaves
the Ingresses in place; delete them with `kubectl -n <namespace> delete ingress -l app=<application>`.


## Configuration

### Deployment Model

There is one required base and three optional sections.

Required base `connector`:

- connector
- connector DB
- dashboard

Optional sections:

- `identity-provider` = keycloak + keycloak DB
- `identity-hub` = identity-hub + identity-hub DB + Vault
- `storage` = storage + consumer-backend

Set proper values of `enable_identity_provider`, `enable_identity_hub`, `enable_storage` to enable/disable

---

Do not enable only one service from an optional section. The sections are grouped by responsibility, not by image count.

### Provided by the dataspace

[vars/shared_vars.yaml](vars/shared_vars.yaml) already carries the SAGE production values:

| Variable | SAGE value |
| --- | --- |
| `issuer_did` | `did:web:data-space-hub-sage-data-space.apps.bst2.paas.psnc.pl` - must equal the Data Space Hub's issuer DID, or every credential is rejected |
| `federated_catalog_address` | `https://federated-catalog-sage-data-space.apps.bst2.paas.psnc.pl` |
| `data_space_hub_address` | `https://data-space-hub-sage-data-space.apps.bst2.paas.psnc.pl` |
| `ishare_pr_url` | `https://pr-middleware.gdds.eu` |
| `ishare_pr_aud` | `did:ishare:EU.NL.NTRPL-12345678` |
| `ishare_guard_dataspace_id` | `EU.DS.GND.SAGE` |
| `catalog_api_key` | ask the dataspace operator - the dashboard's catalog browser needs it |

Most important fields in [vars/shared_vars.yaml](vars/shared_vars.yaml):

- `k8s_namespace`: namespace for services.
- `application`: prefix of every Kubernetes object this guide creates, Secrets included. Two
  deployments can share a namespace only with different values.
- `connector_id`: connector instance identifier (set once per new connector deployment).
- `participant_id`: automatically generated. Can be overwritten explicitly.
- `participant_context_id`: derived from `connector_id`. Must equal the last `:` segment of
  `participant_id`.
- `public_scheme`: public address scheme (http or https).
- `hosts` section: public host names, used by the Ingresses or Routes.
- `is_auth`: enables/disables token-based auth for connector APIs (defaults to enabled).
- `image_tag`: tag for connector, dashboard, keycloak, identity-hub, consumer-backend (default
  `sage-latest`, the only build carrying the iSHARE extensions).

### Virtual connector mode - optional, skip unless you need it

The default is **single-tenant**: one connector, one participant. Leave
`is_virtual_connector: false` and skip this section.

A **virtual** connector hosts several participants on one deployment - your own
sub-organizations, or others you agree to host. Each tenant gets its own DID
(`did:web:<identity_hub_host>:<login>`), DSP path (`/api/dsp/<login>`) and capabilities
(`/capabilities/<login>`), and tenants are added at runtime, one command each. It needs your
own Keycloak, because every tenant needs a user there to sign in to the dashboard.

To use it, change these in `vars/shared_vars.yaml` - everything else stays as it is:

| `shared_vars.yaml` key | virtual value |
| --- | --- |
| `is_virtual_connector` | `true` |
| `participant_context_id` | a seed context id, e.g. `anonymous` |
| `participant_id` | `did:web:{{ identity_hub_host }}:anonymous` |
| `identity_hub_id` | `did:web:{{ identity_hub_host }}` - no participant suffix, the hub serves many |
| `identity_hub_sts_public_key_id` | `did:web:{{ identity_hub_host }}#key-1` |
| `sts_client_secret` | the seed context's alias, e.g. `anonymous-sts-secret` |
| `enable_identity_provider` | `true` - required |

The seed context is a placeholder the connector boots with; real tenants are added later and
do not use it. Never make a tenant's login the seed context: at every boot the connector
rewrites the seed context's stored configuration from its global settings, which would replace
the tenant's own keys and STS client. The bare `/capabilities` answers for the seed context;
tenants register `/capabilities/<login>`.

In SAGE, [iSHARE integration](#ishare-integration) is required for a virtual connector too:
the runtime needs an iSHARE identity of its own whether or not any tenant has one. The
dataspace guard refreshes the member set from the Participant Registry for the whole
connector, and `/capabilities` answers for it, so both sign as the runtime's party. Tenants
that are iSHARE parties add their own identity on top, see [Adding tenants](#adding-tenants).

#### Adding tenants

The connector's management API accepts Keycloak bearer tokens only (no API key) and reads three
claims from them: `participant_context_id` (the tenant), `role` (`provisioner` administers the
connector, `participant` is an ordinary tenant) and `scope` (`management-api:read`,
`management-api:write`). With `is_virtual_connector: true`, `make configure-keycloak` sets all of
that up in realm `Organizations`:

| what | why |
| --- | --- |
| user profile attributes `participant_context_id`, `edc_role` | Keycloak 26 silently drops undeclared attributes |
| mappers on `data-space-users`: `participant_context_id`, `edc_role` and `edc_role` → `role` | the dashboard reads `participant_context_id` and `edc_role`; the connector reads `role` and fails with a 500 without it |
| default client scopes `management-api:read`, `management-api:write` on `data-space-users` | the dashboard requests them at sign-in, and the connector refuses `v5beta` calls without them |
| the dashboard sign-in (`keycloak.dashboard_user` in [vars/secrets.yaml](vars/secrets.yaml)) as **provisioner** of the seed context | it administers the connector; `make register-virtual-participant` signs in with it |

Run `make configure-keycloak` before adding tenants, and again after switching an existing
deployment to virtual mode. For an ordinary (single-tenant) connector the same command puts a
fixed `role=participant` and `participant_context_id=$PARTICIPANT_CONTEXT_ID` into every token.

Then one command per tenant:

```bash
make register-virtual-participant LOGIN=alice
```

The login becomes the tenant's participant context id - the last segment of their DID and
the tenant segment of their DSP path. It must be 3-64 characters of `[a-zA-Z0-9._-]`:
Keycloak rejects shorter usernames, Vault rejects long key names.

It creates, per tenant: a P-256 key pair in the shared Vault, the connector participant
context and its config, the matching Identity Hub context (which generates the STS client
secret), and the tenant's Keycloak user carrying the `participant_context_id` and `edc_role=participant` attributes. It
prints a temporary password to hand over out of band; Keycloak forces a change on first
login.

A tenant can have more users: create them in the Keycloak admin console with the same
`participant_context_id` and `edc_role=participant` (both appear on the user's Details tab once
`make configure-keycloak` has declared them). Users created before that were stored without the
attributes; set them there the same way.

A tenant that is a party in the iSHARE Participant Registry brings its own CA-issued
certificate. Pass it at registration, or re-run later to add or replace it:

```bash
make register-virtual-participant LOGIN=alice P12=./alice.p12
```

The bundle is validated as in [iSHARE integration](#ishare-integration), stored as
`ishare-key-<login>` / `ishare-cert-<login>`, and the party id read from it goes into the
tenant's participant context config. The command then prints the tenant's `capability_url`,
`https://<connector_host>/capabilities/<login>` - what the party registers in the PR. A
re-run without `P12` keeps an identity stored earlier; `REMOVE=true` deletes it with the rest.

Re-running is safe - existing contexts and users are left alone. To free a login:

```bash
make register-virtual-participant LOGIN=alice REMOVE=true
```

Each tenant requests their own Verifiable Credentials through the Data Space Portal (see
[Onboard to dataspace as a participant](#onboard-to-dataspace-as-a-participant)); until then
their DSP exchanges fail verification.


Database service names (default):

- connector DB: <application>-connector-db
- keycloak DB: <application>-keycloak-db
- identity-hub DB: <application>-identity-hub-db

### iSHARE integration

Required in SAGE. It adds authenticated Participant Registry (PR) access, an iSHARE Satellite
`/capabilities` endpoint (port 8087, exposed via its own Route at
`https://{{ connector_host }}/capabilities`), and a **dataspace guard** that checks every
incoming DSP request (catalog, contract negotiation, transfer) against the PR-derived member
set.

Prerequisites:

1. A CA-signed certificate (iSHARE rejects self-signed) and a party registration approved in
   the PR, see [Participant Registry registration](#participant-registry-registration).
2. `image_tag: sage-latest` (the image that bundles the extensions).
3. The private key and certificate chain stored in Vault. The CA issues them as a `.p12` bundle
   with a password: the iSHARE test CA through
   [EJBCA enrollment](https://ca7.isharetest.net:8442/ejbca/ra/enrollmakenewrequest.xhtml),
   production through an eIDAS certificate service provider. After `make init-vault`, with
   `make deploy-env` run since the last change to `vars/shared_vars.yaml`:

   ```bash
   make upload-ishare-identity P12=./acme.p12 DRY_RUN=true
   make upload-ishare-identity P12=./acme.p12
   ```

   The first command only validates, the second stores the key under `ishare_vault_key_secret`
   and the chain under `ishare_vault_cert_secret`, through the Vault route. The bundle password
   is prompted for, or read from `ISHARE_P12_PASSWORD`. A key and chain as separate PEM files
   work too: `KEY_PEM=key.pem CERT_PEM=chain.pem` instead of `P12=`.

   Nothing is stored unless the pair would pass the registry: an RSA key of at least 2048 bits
   belonging to the leaf certificate, and a certificate that is currently valid. A PKCS#1 key is
   re-encoded as the PKCS#8 the connector requires, and the chain is stored leaf-first. The
   command prints the party id read from the certificate - the value for `ishare_client_id`.
   Upload the certificate of the party this connector is registered as: a bundle of another
   party makes the PR answer every token request with `invalid_client`.

Identifiers — these must line up with the PR registration, or `/connect/token` rejects the connector before any API call happens:

- `ishare_client_id` and `ishare_pr_iss` — **the same value**: the party's EORI Number exactly as the leaf certificate carries it (subject `serialNumber`, e.g. `EU.EORI.NN0000000000`), not the iSHARE 2.1 DID form.
- `ishare_pr_aud` — the PR's own party id (set for SAGE). For another PR, read it, don't guess:

  ```bash
  curl -s $ISHARE_PR_URL/capabilities | jq -r .capabilities_token \
    | cut -d. -f2 | base64 -d 2>/dev/null | jq -r .capabilities_info.party_id
  ```

For failure signatures and how to read them, see [iSHARE extensions — Troubleshooting](../../../src/shared-extensions/ishare/README.md#troubleshooting).

`vars/shared_vars.yaml` settings (rendered into the connector ConfigMap):

| Variable | Meaning |
|----------|---------|
| `ishare_auto_init` | Fetch a PR token at startup, so a misconfiguration shows in the boot log. |
| `ishare_pr_url` | Base URL of the Participant Registry. |
| `ishare_client_id` | This participant's iSHARE id as registered in the PR (see above). |
| `ishare_pr_iss` / `ishare_pr_aud` | `iss`/`sub` and `aud` of the PR client assertion. |
| `ishare_vault_key_secret` / `ishare_vault_cert_secret` | Vault secret names for the key and cert chain. |
| `ishare_guard_enabled` | Turn the incoming-DSP membership guard on/off. |
| `ishare_guard_mode` | `audit` = log would-be denials but allow; `enforce` = reject non-members. |
| `ishare_guard_dataspace_id` | Only parties with an agreement for this dataspace count as members (empty = any registered party). |
| `ishare_guard_allowed_ids` | Comma-separated DIDs always treated as members — bridge while PR registrations are incomplete. Each entry must equal the calling connector's `edc.participant.id` character for character: the guard compares the caller's DCP identity, which is always its DID, so an EORI never matches, and neither does a DID carrying another environment's host. |

Rollout: start with `ishare_guard_mode: audit`, confirm the logs list the expected members and
that your own identity would pass, then switch to `enforce`. Before enforcing, add the SAGE
federated catalog to `ishare_guard_allowed_ids`, so it keeps crawling your offers:
`did:web:federated-catalog-identity-hub-sage-data-space.apps.bst2.paas.psnc.pl:authority`.

The connector log shows at boot:

```
iShare Core Extension initialized successfully (default party '<your EORI>', context '<participant_context_id>'; ...)
Successfully fetched new token, valid for ... seconds
```

A `Token request failed with status 400: {"error":"invalid_client"...}` instead means the PR
does not accept your party: see [FAQ & debugging](#faq--debugging).

#### Participant Registry registration

Ask the dataspace operator to register your party, or check your existing registration, with:

| Field | Value | Why |
| --- | --- | --- |
| party id | your EORI, as in the certificate's subject `serialNumber` | the PR checks `client_id` against the certificate |
| certificate | attached to the party | a party without a certificate fails authentication |
| `capability_url` | see the [onboarding options](#onboarding-options) | catalogs and guards read your DID and DSP endpoint there |
| role | `ServiceProvider` | the federated catalog only lists service providers |
| tags | `connector` | the federated catalog only lists parties tagged `connector` |
| agreement (`TermsOfUse` / `AccessionAgreement`) | names the dataspace `EU.DS.GND.SAGE` | catalogs and guards count only members of the dataspace |
| adherence | active | inactive parties are skipped |

The `capability_url` must be reachable from the internet and answer with a signed
`capabilities_token` whose `participant_did` is your DID and which publishes a `connector-dsp`
feature; `make verify-identity-hub` checks both. The federated catalog logs every party it
skips with the reason (`capabilities ... unreachable`, `publish no public feature with id in
[connector-dsp, dsp]`, `no did:web available`).

#### Virtual connector: the runtime's identity and the tenants'

A virtual connector holds two kinds of iSHARE identity:

| identity | Vault names | signs | set up with |
| --- | --- | --- | --- |
| the runtime's own | `ishare_vault_key_secret`, `ishare_vault_cert_secret` | calls made for the whole connector: the guard's member refresh and the default `/capabilities` | `make upload-ishare-identity`, above |
| one per tenant | `ishare-key-<login>`, `ishare-cert-<login>` | calls made as that tenant, and its capabilities at `/capabilities/<login>` | `make register-virtual-participant ... P12=`, see [Adding tenants](#adding-tenants) |

Neither stands in for the other: the registry checks `client_id` against the certificate's
subject `serialNumber`, so every call is signed by the party it claims to be. A tenant without
an identity of its own acts as the runtime's party for its PR calls, but has no
`/capabilities/<login>` (it answers 404) and so cannot be registered in the PR: in SAGE, give
every tenant its own certificate.

## Secrets

See [secrets/README.md](secrets/README.md) for detailed examples and templates. Secret values
are maintained centrally in [vars/secrets.yaml](vars/secrets.yaml) and referenced from secret
manifests with `{{ secrets.<service>.<key> }}`. Services that share components must carry
matching credentials (for example the database user in both the database and the connector
secret); if they diverge, the section deploys but does not work.

`make generate-secrets` fills every `change-me-...` value in `vars/secrets.yaml` with the
commands below and keeps values that are already set, so it is safe to re-run. It needs
`openssl`. Values marked `PROVIDED_BY_DATA_SPACE` (`catalog_api_key`) and `dsh_api_key`,
if your data space hub requires one, come from your data space operator - fill them in by
hand.

### Normal secrets (by hand)
`make generate-secrets` uses this for all password-like values (S3 access keys get
`openssl rand -hex 16`, since `/` is a separator in their signature scope):

```bash
openssl rand -base64 32 | tr -d '\n'; echo
```
### Identity-Hub super-user secret (by hand)
```bash
IH_USER="super-user";  IH_SECRET="$(openssl rand -base64 24 | tr -d '\r\n')"; printf '%s.%s\n' \
  "$(printf '%s' "$IH_USER" | openssl base64 -A)" \
  "$(printf '%s' "$IH_SECRET" | openssl base64 -A)"
```
## Verification

After deployment, you can check the status of resources:

```bash
kubectl -n <namespace> get deploy,sts,svc,route
```

Then:

```bash
make verify-identity-hub
```

It checks, for your participant: the Identity Hub participant context, the stored Verifiable
Credentials, the DID document and its service endpoints, that the DID document publishes the
signing key held in Vault, that the DSP endpoint answers, and that `/capabilities` returns a
token advertising your DID and DSP endpoint. It ends by printing the `capability_url` to
register in the Participant Registry.

### API paths

- Management API: `<public_scheme>://<connector_host>/api/management/v3/…`, or
  `…/api/management/v5beta/participants/<participant-context-id>/…` in virtual mode. It accepts
  Keycloak bearer tokens only - an `x-api-key` is answered with `{"error":"Missing Authorization
  header"}`. For scripts, sign in as the dashboard user:

  ```bash
  curl -s -X POST https://<keycloak_host>/realms/Organizations/protocol/openid-connect/token \
    -d grant_type=password -d client_id=data-space-users \
    --data-urlencode username=<dashboard_user> --data-urlencode password=<dashboard_user_password> | jq -r .access_token
  ```
- DSP: `<public_scheme>://<connector_host>/api/dsp/<participant-context-id>/2025-1`,
  protocol string `dataspace-protocol-http:2025-1`.
  `GET <public_scheme>://<connector_host>/api/dsp/<participant-context-id>/.well-known/dspace-version`
  needs no auth and is the quickest check that the participant context resolves.
- Capabilities: `<public_scheme>://<connector_host>/capabilities` (and
  `…/capabilities/<login>` per tenant in virtual mode).
- Federated catalog: since EDC 0.17.0 its REST API is served on the *management* context at
  `<federated_catalog_address>/api/catalog`, and queries go to
  `<federated_catalog_address>/api/catalog/v4/catalogs/request`.
- The connector log should show `seeded participant context configuration for
  '<participant_context_id>'` at boot. `No configuration found for participant context`
  means `participant_context_id` is missing or wrong.

## Onboard to dataspace as a participant
Use Data Space Portal to register yourself as a participant to a dataspace. It consists of a few steps:
1. Sign in or sign up
2. Fill necessary information
3. Confirm your email
4. [If you deployed a connector] Request for Verifiable Credentials - fill necessary information and:
    - You can pass api_key to your identity hub so that portal injects VCs automatically straight to your identity hub
    - You can omit that and copy curl command, paste it into console, change API_KEY by yourself (identity hub's super-user key) and run the command

    Then set the `capability_url` of your party in the Participant Registry to your own
    connector's `/capabilities`, see [Participant Registry registration](#participant-registry-registration).
5. [If you decided to use PSNC managed connector] Register in the dataspace's virtual connector - click 'Register now' in the Connectors page, and provide your participant name which will be used as login
    - If your organisation is a party in the iSHARE Participant Registry, tick "I am a party in the iSHARE Participant Registry" and upload your `.p12` (or certificate chain and private key as PEM), at registration or later from the Connectors page. The party id is read from the certificate, and the key is stored in the managed connector's vault
    - Set the `capability_url` of your party in the Participant Registry to
      `https://sage-public-connector-sage-data-space.apps.bst2.paas.psnc.pl/capabilities/<your-login>`,
      with the login from the step above - before registering or right after. Without it the
      federated catalog does not list your offers and other connectors' guards reject you.
6. Check your offers in Federated Catalog browser

## Notes

- Required section is always deployed; optional sections are controlled by `enable_identity_provider`, `enable_identity_hub`, and `enable_storage`.
- Databases and storage are deployed as StatefulSets because they own persistent data; a standalone PVC is just storage allocation and not a workload controller.
- Vault deployment covers Kubernetes resources only. Vault initialization, unseal, and secret bootstrap still require an explicit operational step after deployment.
- Storage and consumer-backend services are created when `enable_storage=true`.
- Images come from Docker Hub: `psncedcmvds/connector`, `psncedcmvds/data-dashboard`, `psncedcmvds/consumer-backend`, `psncedcmvds/identity-hub`, `psncedcmvds/identity-provider`.
- Templates in `templates/*.yaml` are rendered by Ansible (they contain Jinja `{% if %}` blocks).

Critical note:
Those instructions were run for a full-deployment. If you want to launch only some of the services, you have to disable/enable desired ones and then provide proper hosts/addresses/secrets for services that are not deployed by your organization but you want to use.

Operational note:
`make deploy` only creates the Vault pod and its persistent storage. Initialization, unseal and
secret seeding are separate, explicit steps - see [Vault seal](#vault-seal).

### Vault seal

`make init-vault` initializes Vault, unseals it, writes the policy and service token, and
patches that token into the `<application>-connector-secret` / `<application>-identity-hub-secret`
Kubernetes secrets.
Run it once, after `make deploy-vault`.

The unseal key and root token are written to `secrets/vault.secrets` on **your workstation**
and are never stored in the cluster. There is no auto-unseal sidecar, so Vault comes back
sealed after every pod restart and the Connector and Identity Hub cannot read their keys
until someone unseals it:

```bash
make unseal-vault
```

That target unseals only - it does not re-issue the service token, so no secret re-patch or
rollout restart follows.

By default Vault uses a single unseal key (`vault_key_shares: 1`, `vault_key_threshold: 1` in
`vars/shared_vars.yaml`). To require several key holders, set both before `make init-vault`:

```yaml
vault_key_shares: 5
vault_key_threshold: 3
```

The shares are printed once and stored nowhere - distribute them immediately, they cannot be
recovered. `make unseal-vault` then prompts for `vault_key_threshold` of them, or reads
`VAULT_UNSEAL_KEYS` (comma-separated) for non-interactive runs. Do not persist
`VAULT_UNSEAL_KEYS` in `.env`: that puts every share back on one machine and undoes the split.
Changing the threshold on an existing Vault needs `vault operator rekey`, not a re-init.

Back up `secrets/vault.secrets`: without the unseal key the Vault - and with it your signing
keys and iSHARE certificate - cannot be opened again.

## Practical Rules

- If a participant does not need login and realm management, disable `identity-provider`.
- If a participant does not need Identity Hub APIs and Vault-backed secret material, disable `identity-hub`.
- If a participant does not need internal S3-compatible storage for transfers, disable `storage`.
- Keep section ownership strict. Do not move services between sections just because two images happen to talk to each other.

### FAQ & debugging

**`Token request failed with status 400: {"error":"invalid_client","error_description":"invalid client"}` in the connector log.**
The Participant Registry does not accept your party's client assertion: the certificate in
Vault does not belong to `ishare_client_id` (for example a bundle of another party), or the
party is not registered, or not with that certificate. Check what the certificate carries:
`make upload-ishare-identity P12=... DRY_RUN=true` prints its party id, which must equal
`ishare_client_id` and `ishare_pr_iss`. Upload the right bundle, or ask the operator to attach
that certificate to your party.

**Transfers end `TERMINATED` with `JWSSigner cannot be generated for private key 'key-1'`.** The
data plane signing key is missing from the Vault - a signing key replaced with an earlier version
of `set-participant-key` deleted it. `make verify-identity-hub` reports it; run
`make set-participant-key` once more, it stores a new data plane pair. See
[The participant's signing key](#the-participants-signing-key).

**`No public key could be resolved for key-ID '<your-did>#key-1'` on a transfer.** The data plane
verifies transfer tokens with the Vault secret `<your-did>#key-1`. Re-run `make init-identity-hub`:
it derives the public key from `key-1` and stores it. See
[The participant's signing key](#the-participants-signing-key).

**Contract negotiation fails with DSP `401` and reason `"Unauthorized"` (no trailing period),
while the federated catalog lists your offers.** A token arrived and failed verification. The
usual causes: the requester's Identity Hub cannot answer presentation queries (the
`EDC_JSONLD_HTTPS_ENABLED` setting, rendered by this guide), missing Verifiable Credentials
(`make verify-identity-hub`), or a DID document publishing a key the Identity Hub does not hold
(`make set-participant-key`). The reason `"Unauthorized."` (with a period) means no
token was presented at all. A crawled catalog proves little: answering a catalog request only
verifies the caller, it never queries your own Identity Hub.

**Your offers do not show up in the federated catalog.** Check the
[Participant Registry registration](#participant-registry-registration) (role, tag, dataspace
agreement, `capability_url`) and run `make verify-identity-hub`. The federated catalog refreshes
its target list every minute and logs each party it skips, with the reason.

**The dashboard shows "Insufficient permissions" although the user has every role.** Check the connector log for:

```
[Delegated API Authentication] JWKSet contained 2 matching keys (desired keyId: '<kid>'), where only 1 is expected. Will abort!
```

This is not an authorization problem — token validation never gets far enough to look at audiences or roles. The realm publishes two JWK entries under one `kid`, which happens when the same key pair is imported into both the `rsa` (`use=sig`) and `rsa-enc` (`use=enc`) key providers: Keycloak derives the `kid` of an imported key from the public key itself, so both entries collide. Verify from anywhere:

```bash
curl -s https://<keycloak>/realms/<realm>/protocol/openid-connect/certs \
  | jq '[.keys[] | {kid, use, alg}]'   # every kid must be unique
```

Connectors built from this repo tolerate the collision (they pick the signature key and log it once — see `src/shared-extensions/auth-composite/README.md`), but the JWK Set still violates RFC 7517 §4.5 and will break other consumers. Fix it in Keycloak by giving the encryption provider its own key pair (`rsa-enc-generated`); the signing provider keeps its certificate, so anything that depends on that certificate — including iSHARE `x5c` client assertions — is unaffected.

**No `--log-level=DEBUG` for the connector.** The runtime reads the log level from a program argument only (`ExtensionLoader.loadMonitor`), and the image entrypoint is `java $JVM_ARGS -jar /app/app.jar`, which has no slot for one. `JVM_ARGS` will not do: it is placed before `-jar` and the JVM rejects it. Raising the level therefore needs an entrypoint change.
