## Intro
### Managed Connector

PSNC runs centralized services responsible for authority and user onboarding for the CEADS and SAGE projects including the Data Space Hub, the Data Space Portal, the Federated Catalog, and the data space Keycloak as well as a managed virtual connector (multi-tenant connector), which participants can use for onboarding in case they want to avoid deploying their own.

That gives you three ways to join:

| Option | You deploy | Onboarding |
| --- | --- | --- |
| **PSNC managed virtual connector** | nothing | register on the Connectors page of the Data Space Portal |
| **Your own connector** (single-tenant) | this guide, single-tenant mode | you run the bootstrap steps below |
| **Your own virtual connector** | this guide, virtual mode | you provision each tenant yourself |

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
[Connector mode](#connector-mode-single-tenant-or-virtual).

### Version

This deployment targets **EDC v0.17.0** and dataspace protocol **2025-1**. Images are
published as `psncedcmvds/*:<tag>`; `latest`,`v0.10.0-dcp` is the EDC 0.17.0 build this instruction uses.

| Tag | EDC version | Notes |
| --- | --- | --- |
| `latest` | v0.17.0 | same as `v0.10.0-dcp` what this instruction targets |
| `v0.10.0-dcp` | v0.17.0 | adds virtual connector support |
| `v0.9.2-dcp` | v0.14.0 | previous major version |
| `sage-latest` | v0.14.0 | Sage project fork; currently tracks `v0.9.2-dcp` plus custom modifications for participants registry |

### Migration

#### Upgrading an existing EDC 0.14.0 deployment

If you already have an EDC v0.14.0 connector deployed, run:

```bash
make migrate-edc-v0.14.0-to-v0.17.0
```

It makes the adjustments for you: adds the settings 0.17.0 introduced to
`vars/shared_vars.yaml`, re-renders the env files, replaces the databases, redeploys the
stack onto the new images, and re-runs the Vault unseal and Identity Hub bootstrap. Preview
everything first with `DRY_RUN=true`:

```bash
make migrate-edc-v0.14.0-to-v0.17.0 DRY_RUN=true
```

Two important notes:

- **The result is a single-tenant connector.** The migration does not configure the
  deployment as a virtual one; that is a separate decision, see
  [Connector mode](#connector-mode-single-tenant-or-virtual).
- **There is no database migration path.** The EDC 0.17.0 runtime checks the schema at boot
  and aborts on an EDC 0.14.0 shape (`column dataplane_metadata of relation edc_asset does
  not exist`). The connector and Identity Hub PVCs therefore have to be deleted and the
  stack redeployed, which removes all added assets, policies and other connector entities.
  The script asks for typed confirmation before it does this. Vault and Keycloak are left
  untouched, so signing keys, DIDs and users survive. To carry connector rows across
  instead, stop before that step, dump the database and use
  `deployment/scripts/migrate-connector-data`, which loads 0.14.0 rows into a clean 0.17.0
  schema.

## Requirements

- Access to an Openshift x Kubernetes cluster (kubeconfig locally).
- Plain Kubernetes (without OpenShift Routes) is not supported by this version yet. Plain Kubernetes support will be added later.
- Ansible + `kubernetes.core` collection.
- Package with secrets in YAML format (separate, private repository).

### Platform and tools

- OpenShift cluster access and a working kubeconfig.
- Permissions to create namespace/project resources.
- `Ansible` and `kubernetes.core` collection.
- `make`, `openssl`, `python3` (for optional bootstrap scripts).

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
4. Fill secret values in [vars/secrets.yaml](vars/secrets.yaml) (grouped by service).
5. `make deploy-env` - renderes `.env` files from `vars/` catalog to allow automatic scripts run later
6. `make deploy-vault` - step to create vault for the first time. You can skip 6 and 7 if vault is already up & running 
7. `make init-vault` - initializes vault, creates tokens and saves it to local secret file.
   Run once. Vault seals itself on every pod restart; use `make unseal-vault` after that
   (it unseals only, without re-issuing the service token). See [Vault seal](#vault-seal).
8. `make deploy` - creates all of the containers \
... Usually it takes several minutes to fully launch services
9. `make sync-vault` - synchronizes vault tokens with the repository variables. Needs to be executed after all services that use key-vault are up.
10. `make configure-keycloak` - configures keycloak
11. `make init-identity-hub` - configures identity-hub (participant context only; Verifiable
    Credentials are requested through the Data Space Portal)
12. `make verify-identity-hub`
13. Virtual connector only: `make register-virtual-participant LOGIN=<name>` per tenant.
    See [Registering a tenant on a virtual connector](#registering-a-tenant-on-a-virtual-connector).


## How It Works

- `deploy.yaml` triggers subsequent playbooks.
- `deploy-env.yaml` renders `.env` and `.env.secrets` from `vars/shared_vars.yaml` and `vars/secrets.yaml` for the scripts under `scripts/`.
- `deploy-secrets.yaml` loads all YAML files from `secrets/` and renders Jinja variables from `vars/shared_vars.yaml` and `vars/secrets.yaml`.
- `deploy-databases.yaml` starts the stateful section components: connector DB, optional Keycloak DB, optional Identity Hub DB, and optional Vault.
- `deploy-stateless-services.yaml` starts connector, dashboard, and optional application services.
- `deploy-routes.yaml` creates routes for proper proxy to specific services.
- `deploy-vault.yaml` allows to run a key-vault only to initialize it for the first time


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
- `hosts` section: host addresses for Ingress.
- `is_auth`: enables/disables token-based auth for connector APIs (defaults to enabled).

### Connector mode (single-tenant or virtual)

Both modes run the same images; only `vars/shared_vars.yaml` values differ.

- **Single-tenant** (the default): this connector serves one participant.
- **Virtual**: one connector and one shared Identity Hub serve multiple participants
  instead of just one - deploy this mode if you want to host several tenants behind a
  single connector, e.g. to share it across your own sub-organizations or with other
  participants you choose. Participant contexts are created at runtime, each tenant
  appears in the DSP path (`/api/dsp/<participant-context-id>`) and in the DID
  (`did:web:<identity_hub_host>:<login>`). Each tenant signs in to the dashboard with a
  Keycloak user carrying their `participant_context_id`, so this mode requires your own
  Keycloak — you have to be able to create those users.

| `shared_vars.yaml` key | single-tenant | virtual |
| --- | --- | --- |
| `connector_id` | your connector id | your connector id (it feeds the catalog-proxy audience) |
| `participant_context_id` | `{{ connector_id }}` | a seed context id of your choice, e.g. `anonymous` — tenants get their own at runtime |
| `participant_id` | `did:web:{{ identity_hub_host }}:{{ connector_id }}` | `did:web:{{ identity_hub_host }}:<seed context id>` |
| `identity_hub_id` | `{{ participant_id }}` | `did:web:{{ identity_hub_host }}` — no participant suffix, the hub serves many |
| `identity_hub_sts_public_key_id` | `{{ participant_id }}#key-1` | `did:web:{{ identity_hub_host }}#key-1` |
| `sts_client_secret` | your alias | the seed context's alias, e.g. `anonymous-sts-secret` |
| `keycloak_host` | your own Keycloak | your own Keycloak (realm `Organizations`) |
| `enable_identity_provider` | `true` | `true` — required, you create each tenant's user |
| `is_virtual_connector` | `false` | `true` |

`is_virtual_connector` only affects the dashboard: `true` makes it build
`/api/management/v5beta/participants/<ctx>/…` paths and take `<ctx>` from the
`participant_context_id` claim of the Keycloak token. A tenant whose token lacks that claim
cannot use the dashboard.

[4.4 Connector mode](../docker/README.md#44-connector-mode-single-tenant-or-virtual).

#### Registering a tenant on a virtual connector

Running a virtual connector requires **your own Keycloak** (`enable_identity_provider:
true`): every tenant needs a user there to sign in to the dashboard, and only its admin can
create one. The script refuses to run without the deployment's Keycloak admin credentials.

`make init-identity-hub` only bootstraps the deployment itself (Identity Hub super-user, AES
key, the seed participant context). Each tenant is provisioned separately:

```bash
make register-virtual-participant LOGIN=alice
```

The login becomes the tenant's participant context id, so it is also the last segment of
their DID and the tenant segment of their DSP path. It must be 3–64 characters of
`[a-zA-Z0-9._-]` — Keycloak rejects shorter usernames and Vault rejects long key names.

Per tenant, the script
([scripts/configure/register-virtual-participant.sh](scripts/configure/register-virtual-participant.sh)):

1. generates a P-256 key pair and writes it into the shared Vault as `<login>#key-1` and
   `<login>#key-1-private`
2. creates the connector participant context (`@id` = login) and pushes its config —
   dataspace profile, STS client id/secret alias, transfer-proxy key aliases
3. creates the matching Identity Hub participant context, which generates the STS client
   secret under `<login>-sts-secret`
4. creates the tenant's Keycloak user in realm `Organizations`, carrying the
   `participant_context_id` attribute

That Keycloak user is **how the tenant accesses the dashboard** — it is their sign-in. The
script prints the username and a temporary password to hand over out of band; Keycloak
forces a change on first login. The dashboard reads the tenant's context from the
`participant_context_id` attribute, so a user without it can sign in but cannot address the
virtual connector's management paths.

Re-running is safe: an existing context or user is left alone. To free a login again:

```bash
make register-virtual-participant LOGIN=alice REMOVE=true
```

Verifiable Credentials are deliberately **not** issued here — the tenant requests them
through the Data Space Portal (see
[Onboard to dataspace as a participant](#onboard-to-dataspace-as-a-participant)). Until they
are issued, DSP requests for that context fail verification. Getting the tenant into the
federated catalog is likewise on the operator's side, since PSNC runs it.

These are the same steps the data space hub performs when a participant self-registers on
PSNC's managed virtual connector
(`src/data-space-hub/api/services/app/virtual_registration_service.py`) — the script does
them for a deployment the hub does not drive, so a tenant provisioned here looks the same to
the data space as one registered there.


Database service names (default):

- connector DB: <application>-connector-db
- keycloak DB: <application>-keycloak-db
- identity-hub DB: <application>-identity-hub-db

## Secrets

See [secrets/README.md](secrets/README.md) for detailed examples and templates.

### Normal secrets
Use this random generator for all password-like values:

```bash
openssl rand -base64 32 | tr -d '\n'; echo
```
### Identity-Hub super-user secret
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
4. Request for Verifiable Credentials - fill necessary information and:
    - You can pass api_key to your identity hub so that portal injects VCs automatically straight to your identity hub
    - You can omit that and copy curl command, paste it into console, change API_KEY by yourself (identity hub's super-user key) and run the command
5. Check your offers in Federated Catalog browser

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

### FAQ & debugging