# Deployment Instructions (Kubernetes)

## Intro
### Onboarding options

| Option | You deploy | Onboarding |
| --- | --- | --- |
| **PSNC managed virtual connector** | nothing | register on the Connectors page of the Data Space Portal [Onboard to dataspace as a participant](#onboard-to-dataspace-as-a-participant) |
| **Your own connector** (single-tenant) | this guide, single-tenant mode | run the bootstrap steps below |
| **Your own virtual connector** | this guide, virtual mode | run the bootstrap steps below & provision each tenant |

Using our managed virtual connector means there is nothing to deploy and nothing in the rest
of this guide applies to you: you register in the Portal, the data space hub creates your
participant context, keys and dashboard user on our infrastructure, and the sign-in
credentials are emailed to the address on your Portal account. Your DID is issued under our
Identity Hub (`did:web:<psnc-identity-hub>:<your-login>`) and its signing key lives in our
Vault. You can offboard from the Portal, which frees your login for re-registration.

Follow this guide instead when you would rather run the connector yourself to keep the
data plane, keys and logs in your own infrastructure, or to reach data sources only your
network can access. You can deploy it single-tenant for yourself, or deploy your own virtual
connector and host several participants on it, for instance to share it with other participants. Both are supported; see
[Virtual connector mode](#virtual-connector-mode---optional-skip-unless-you-need-it).

### Version

This deployment targets **EDC v0.17.0** and dataspace protocol **2025-1**. Images are
published as `psncedcmvds/*:<tag>`; `v0.10.0-dcp` is the EDC 0.17.0 build this instruction uses.

| Tag | EDC version | Notes |
| --- | --- | --- |
| `latest`, `main-latest` | v0.17.0 | same as `v0.10.0-dcp` |
| `sage-latest` | v0.17.0 | same as `v0.10.0-dcp` with custom modifications for the SAGE project |
| `ceads-latest` | v0.17.0 | same as `v0.10.0-dcp` with custom modifications for the CEADS project |
| `v0.10.0-dcp` | v0.17.0 | adds virtual connector support |
| `v0.9.2-dcp` | v0.14.0 | previous major version |

### Migration

#### Upgrading an existing EDC 0.14.0 deployment (wipes connector, identity hub databases)

If you already have an EDC v0.14.0 connector deployed.

Using the updated instruction do the following steps:
1. `make init` - initializes the repository for `env` files
2. Fill in settings in [vars/shared_vars.yaml](vars/shared_vars.yaml).
3. Fill secret values in [vars/secrets.yaml](vars/secrets.yaml) (grouped by service) with the
   values of your running deployment - Keycloak and Vault keep their data, so their
   passwords must not change. `make generate-secrets` then fills only what this version
   added and is still `change-me-...`.
4. `make deploy-env` - renderes `.env` files from `vars/` catalog to allow automatic scripts run later
5. `make migrate-edc-v0.14.0-to-v0.17.0` (`make migrate-edc-v0.14.0-to-v0.17.0 DRY_RUN=true` for preview)
6. Request and push a new set of VCs from the Data Space Portal

It makes the adjustments for you: adds the settings 0.17.0 introduced to
`vars/shared_vars.yaml`, re-renders the env files, replaces the databases, redeploys the
stack onto the new images, and re-runs the Vault unseal and Identity Hub bootstrap.

Two important notes:

- **The result is a single-tenant connector.** The migration does not configure the
  deployment as a virtual one; that is a separate decision, see
  [Virtual connector mode](#virtual-connector-mode---optional-skip-unless-you-need-it).
- **There is no database migration path for connector entities.** There is no database migration path. Due to schema incompatibilities between EDC versions, the connector and Identity Hub PVCs have to be deleted and the stack redeployed, which removes all added assets, policies and other connector entities. The script asks for typed confirmation before it does this. Vault and Keycloak will not be deleted, so signing keys, DIDs and users are preserved.
- **Your Verifiable Credentials are wiped with the Identity Hub database.** The participant context and DID are recreated, but the credentials issued to them are not. Until you request them again through the Data Space Portal (see [Onboard to dataspace as a participant](#onboard-to-dataspace-as-a-participant)), every DSP exchange fails verification and `make verify-identity-hub` reports "No credentials found in Identity Hub". This is expected immediately after migrating.

If you haven't already deployed an EDC connector, follow the instructions below.

## Requirements

- Access to a Kubernetes or OpenShift cluster (kubeconfig locally). On plain Kubernetes the
  cluster needs an ingress controller - see [Publishing the services](#publishing-the-services).
- Ansible + `kubernetes.core` collection.
- Package with secrets in YAML format (separate, private repository).

### Platform and tools

- Kubernetes or OpenShift cluster access and a working kubeconfig.
- Permissions to create namespace/project resources.
- `Ansible` and `kubernetes.core` collection.
- `make`, `openssl`, `jq`, `python3` (for the bootstrap scripts).

Install collection if needed:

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

Collection installation (if needed):

```bash
ansible-galaxy collection install kubernetes.core
```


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
kubectl create secret docker-registry dockerhub-creds --docker-server=https://index.docker.io/v1/ --docker-username=<dockerhub-user> --docker-password=<dockerhub-token> --docker-email=<email>`
```
6. Then type
```bash
oc secrets link default dockerhub-creds --for=pull
```


If the secret already exists, replace command with:

```bash
kubectl delete secret dockerhub-creds
```

and then paste previous command to create secret

OpenShift equivalent command can use `oc` instead of `kubectl`.

Verify secret:

```bash
kubectl get secret dockerhub-creds
```

## Typical flow
1. `make init` - initializes the repository for `env` files
2. Fill in settings in [vars/shared_vars.yaml](vars/shared_vars.yaml).
3. Decide which optional sections are needed for the participant.
4. `make generate-secrets` - fills every `change-me-...` in [vars/secrets.yaml](vars/secrets.yaml);
   then set the `PROVIDED_BY_DATA_SPACE` values by hand. See [Secrets](#secrets).
5. `make deploy-env` - renderes `.env` files from `vars/` catalog to allow automatic scripts run later
6. `make deploy-vault` - step to create vault for the first time. You can skip 6 and 7 if vault is already up & running 
7. `make init-vault` - initializes vault, creates tokens and saves it to local secret file.
   Run once. Vault seals itself on every pod restart; use `make unseal-vault` after that
   (it unseals only, without re-issuing the service token). See [Vault seal](#vault-seal).
8. `make deploy` - creates all of the containers \
... Usually it takes several minutes to fully launch services
9. `make sync-vault` - synchronizes vault tokens with the repository variables. Needs to be executed after all services that use key-vault are up,
   and again after every later `make deploy`: it re-applies the secrets from `vars/`, which puts
   the placeholder Vault token back, and the connector and Identity Hub get 403 from Vault until
   this runs.
10. `make configure-keycloak` - configures keycloak
11. `make init-identity-hub` - configures identity-hub (participant context only; Verifiable
    Credentials are requested through the Data Space Portal). See
    [Shared bootstrap scripts](#shared-bootstrap-scripts).
12. `make verify-identity-hub`
13. Virtual connector only: `make register-virtual-participant LOGIN=<name>` per tenant.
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
- `deploy-databases.yaml` starts the stateful section components: connector DB, optional Keycloak DB, optional Identity Hub DB, and optional Vault.
- `deploy-stateless-services.yaml` starts connector, dashboard, and optional application services.
- `deploy-routes.yaml` publishes the services, as Ingresses or as OpenShift Routes - see
  [Publishing the services](#publishing-the-services).
- `deploy-vault.yaml` allows to run a key-vault only to initialize it for the first time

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

### Provided by a dataspace

Important placeholders to replace with real Data Space values:

- `ISSUER_DID`
- `FEDERATED_CATALOG_ADDRESS`
- `DATASPACE_HUB_URL`
- `CATALOG_API_KEY`

Most important fields in [vars/shared_vars.yaml](vars/shared_vars.yaml):

- `k8s_namespace`: namespace for services.
- `connector_id`: connector instance identifier (set once per new connector deployment).
- `participant_id`: automatically generated. Can be overwritten explicitly.
- `participant_context_id`: derived from `connector_id`. Must equal the last `:` segment of
  `participant_id`.
- `public_scheme`: public address scheme (http or https).
- `hosts` section: public host names, used by the Ingresses or Routes.
- `is_auth`: enables/disables token-based auth for connector APIs (defaults to enabled).

### Virtual connector mode - optional, skip unless you need it

The default is **single-tenant**: one connector, one participant. Leave
`is_virtual_connector: false` and skip this section.

A **virtual** connector hosts several participants on one deployment - your own
sub-organizations, or others you agree to host. Each tenant gets its own DID
(`did:web:<identity_hub_host>:<login>`) and DSP path (`/api/dsp/<login>`), and tenants are
added at runtime, one command each. It needs your own Keycloak, because every tenant needs a
user there to sign in to the dashboard.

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
do not use it.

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
deployment to virtual mode. An ordinary (single-tenant) connector gets the same attributes,
mappers and scopes, and the command gives the dashboard user
`participant_context_id=$PARTICIPANT_CONTEXT_ID` and `edc_role=$DASHBOARD_USER_ROLE` (default
`participant`); set both attributes in Keycloak on every other user that should reach the
management API.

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

## Secrets

See [secrets/README.md](secrets/README.md) for detailed examples and templates.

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
kubectl -n <namespace> get deploy,svc,ingress
```


### API paths

- Management API: `<public_scheme>://<connector_host>/api/management/v3/…`, or
  `…/api/management/v5beta/participants/<participant-context-id>/…` in virtual mode.
- DSP: `<public_scheme>://<connector_host>/api/dsp/<participant-context-id>/2025-1`,
  protocol string `dataspace-protocol-http:2025-1`.
  `GET <dsp>/.well-known/dspace-version` needs no auth and is the quickest check that the
  participant context resolves.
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
5. [If you decided to use PSNC managed connector] Register in the dataspace's virtual connector - click 'Register now' in the Connectors page, and provide your participant name which will be used as login
6. Check your offers in Federated Catalog browser

## Notes

- Required section is always deployed; optional sections are controlled by `enable_identity_provider`, `enable_identity_hub`, and `enable_storage`.
- Databases and storage are deployed as StatefulSets because they own persistent data; a standalone PVC is just storage allocation and not a workload controller.
- Vault deployment covers Kubernetes resources only. Vault initialization, unseal, and secret bootstrap still require an explicit operational step after deployment.
- Storage and consumer-backend services are created when `enable_storage=true`.
- Images come from Docker Hub: `psncedcmvds/connector`, `psncedcmvds/data-dashboard`, `psncedcmvds/consumer-backend`, `psncedcmvds/identity-hub`.
- Templates in `templates/*.yaml` are rendered by Ansible (they contain Jinja `{% if %}` blocks).

Critical note:
Those instructions were run for a full-deployment. If you want to launch only some of the services, you have to disable/enable desired ones and then provide proper hosts/addresses/secrets for services that are not deployed by your organization but you want to use. 

Operational note:
`make deploy` only creates the Vault pod and its persistent storage. Initialization, unseal and
secret seeding are separate, explicit steps - see [Vault seal](#vault-seal).

### Vault seal

`make init-vault` initializes Vault, unseals it, writes the policy and service token, and
patches that token into the `connector-secret` / `identity-hub-secret` Kubernetes secrets.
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

Secret values should be maintained centrally in [vars/secrets.yaml](vars/secrets.yaml) and referenced from secret manifests with `{{ secrets.<service>.<key> }}`.

Secret values should be maintained centrally in [vars/secrets.yaml](vars/secrets.yaml) and referenced from secret manifests with `{{ secrets.<service>.<key> }}`.

Critical note:
Different services must contain matching credentials as they share components or use each others. If they diverge, the section deploys but does not work.

Data Space note:
Fill `issuer_did`, `federated_catalog_address`, `data_space_hub_address` in `vars/shared_vars.yaml`.

## Practical Rules

- If a participant does not need login and realm management, disable `identity-provider`.
- If a participant does not need Identity Hub APIs and Vault-backed secret material, disable `identity-hub`.
- If a participant does not need internal S3-compatible storage for transfers, disable `storage`.
- Keep section ownership strict. Do not move services between sections just because two images happen to talk to each other.

