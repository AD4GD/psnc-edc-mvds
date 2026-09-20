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
published as `psncedcmvds/*:<tag>`. This fork's default is `sage-latest` - the SAGE build, and the only one that bundles the iSHARE extensions.

| Tag | EDC version | Notes |
| --- | --- | --- |
| `latest`, `main-latest` | v0.17.0 | same as `v0.10.0-dcp` |
| `sage-latest` | v0.17.0 | **default for this fork** - `v0.10.0-dcp` plus the SAGE iSHARE extensions |
| `ceads-latest` | v0.17.0 | same as `v0.10.0-dcp` with custom modifications for the CEADS project |
| `v0.10.0-dcp` | v0.17.0 | adds virtual connector support |
| `v0.9.2-dcp` | v0.14.0 | previous major version |

### Migration

#### Upgrading an existing EDC 0.14.0 deployment (wipes connector, identity hub databases)

If you already have an EDC v0.14.0 connector deployed.

Using the updated instruction do the following steps:
1. `make init` - initializes the repository for `env` files
2. Fill in settings in [vars/shared_vars.yaml](vars/shared_vars.yaml).
3. Fill secret values in [vars/secrets.yaml](vars/secrets.yaml) (grouped by service).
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
    See [Adding tenants](#adding-tenants).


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
- `image_tag`: tag for connector, dashboard, keycloak, identity-hub, consumer-backend (default `latest`).
  (participant registry, capabilities, dataspace guard) is published under `sage-latest`. The
  extensions stay dormant unless enabled, so this is safe to keep even without iSHARE.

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

Virtual mode uses two Keycloak user attributes, and `make configure-keycloak` adds a protocol
mapper for each on the `data-space-users` client when `is_virtual_connector: true`:

| attribute | purpose |
| --- | --- |
| `participant_context_id` | which tenant a user belongs to |
| `edc_role` | `provisioner` marks the account that administers the connector, as opposed to an ordinary tenant |

Setting an attribute on a user is not enough on its own - without the mapper the claim never
reaches the token and the dashboard cannot read it. Run `make configure-keycloak` before
adding tenants.

You also need one **provisioner** account in realm `Organizations`: a user carrying
`edc_role=provisioner` plus a `participant_context_id`. Create it in the Keycloak admin
console (Users → Add user → Attributes) - nothing in this instruction creates it for you.

Then one command per tenant:

```bash
make register-virtual-participant LOGIN=alice
```

The login becomes the tenant's participant context id - the last segment of their DID and
the tenant segment of their DSP path. It must be 3-64 characters of `[a-zA-Z0-9._-]`:
Keycloak rejects shorter usernames, Vault rejects long key names.

It creates, per tenant: a P-256 key pair in the shared Vault, the connector participant
context and its config, the matching Identity Hub context (which generates the STS client
secret), and the tenant's Keycloak user carrying the `participant_context_id` attribute. It
prints a temporary password to hand over out of band; Keycloak forces a change on first
login.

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

### iSHARE integration (optional)

Only needed when joining an **iSHARE-based dataspace** (e.g. SAGE). It adds authenticated
Participant Registry (PR) access, an iSHARE Satellite `/capabilities` endpoint (port 8087, exposed
via its own Route at `https://{{ connector_host }}/capabilities`), and a **dataspace guard** that
checks every incoming DSP request (catalog, contract negotiation, transfer) against the PR-derived
member set.

Prerequisites:

1. A CA-signed certificate (iSHARE rejects self-signed) and a participant registration approved in the PR.
2. `image_tag: sage-latest` (the image that bundles the extensions).
3. Private key + certificate chain stored in Vault (KV v2 at `secret/`). Use the helper in
   [`bin/key-tools`](../../../bin/key-tools/README.md) — it parses a combined PEM (key + cert chain)
   and writes both secrets (`ishare-private-key`, `ishare-certificate-chain`). Point it at Vault via
   a port-forward to the Vault pod:

   ```bash
   kubectl -n <namespace> port-forward svc/<application>-vault-<connector_id>-ih 8200:8200 &
   export VAULT_ADDR="http://127.0.0.1:8200"
   export VAULT_TOKEN="<root-or-service-token>"   # from the Vault init output

   cd ../../../bin/key-tools && pip install -r requirements.txt
   python upload_private_key_to_vault.py \
     --combined-file ./pcss-public-connector-combined.pem \
     --mount-point secret
   ```

   See [bin/key-tools/README.md](../../../bin/key-tools/README.md) for the full workflow, including
   obtaining the certificate and converting a `.p12` into the combined PEM.

Identifiers — these must line up with the PR registration, or `/connect/token` rejects the connector before any API call happens:

- `ishare_client_id` and `ishare_pr_iss` — **the same value**: the party's EORI Number exactly as the leaf certificate carries it (subject `serialNumber`, e.g. `EU.EORI.NN0000000000`), not the iSHARE 2.1 DID form.
- `ishare_pr_aud` — the PR's own party id. Read it, don't guess:

  ```bash
  curl -s $ISHARE_PR_URL/capabilities | jq -r .capabilities_token \
    | cut -d. -f2 | base64 -d 2>/dev/null | jq -r .capabilities_info.party_id
  ```

- The private key must be **PKCS#8** (`-----BEGIN PRIVATE KEY-----`). Convert a PKCS#1 key with
  `openssl pkcs8 -topk8 -nocrypt -in key.pem -out key.pkcs8.pem`.

Ask the dataspace operator to confirm two things in your PR registration: that **your certificate is attached to the party** (a registered party without a certificate still fails), and that its `TermsOfUse` / `AccessionAgreement` names the dataspace — otherwise the connector authenticates but stays invisible to catalog crawlers and guards.

For failure signatures and how to read them, see [iSHARE extensions — Troubleshooting](../../../src/shared-extensions/ishare/README.md#troubleshooting). 

`vars/shared_vars.yaml` settings (rendered into the connector ConfigMap):

| Variable | Meaning |
|----------|---------|
| `ishare_auto_init` | Fetch a PR token at startup. `false` keeps the extension dormant. |
| `ishare_pr_url` | Base URL of the Participant Registry. |
| `ishare_client_id` | This participant's iSHARE id as registered in the PR (see above). |
| `ishare_pr_iss` / `ishare_pr_aud` | `iss`/`sub` and `aud` of the PR client assertion. |
| `ishare_vault_key_secret` / `ishare_vault_cert_secret` | Vault secret names for the key and cert chain. |
| `ishare_guard_enabled` | Turn the incoming-DSP membership guard on/off. |
| `ishare_guard_mode` | `audit` = log would-be denials but allow; `enforce` = reject non-members. |
| `ishare_guard_dataspace_id` | Only parties with an agreement for this dataspace count as members (empty = any registered party). |
| `ishare_guard_allowed_ids` | Comma-separated DIDs/EORIs always treated as members — bridge while PR registrations are incomplete. |

Rollout: start with `ishare_guard_mode: audit`, confirm the logs list the expected members and that your own identity would pass, then switch to `enforce`.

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

### FAQ & debugging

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
