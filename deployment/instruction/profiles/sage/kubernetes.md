# Profile: sage - Kubernetes

The steps and values that only the `sage` profile needs. The rest is in the
[Kubernetes instruction](../../kubernetes/README.md); the profile overview is in [README.md](README.md).

## Values the profile sets

`vars/shared_vars.yaml` already carries the SAGE production values:

| Variable | SAGE value |
| --- | --- |
| `issuer_did` | `did:web:data-space-hub-sage-data-space.apps.bst2.paas.psnc.pl` - must equal the Data Space Hub's issuer DID, or every credential from it is rejected |
| `ishare_vc_issuer_did` | `did:web:vc-issuer.gdds.eu` - the iSHARE VC issuer, trusted only for the iSHARE credential types |
| `credential_profile` | `ishare` - membership and roles come from iSHARE credentials, see [Credentials](README.md#credentials) |
| `credential_dataspace_id` | `https://schemas.gdds.eu/dataspaces/sage` - SAGE's id in credentials, not the registry's `ishare_guard_dataspace_id` |
| `credential_catalog_role` | `https://schemas.gdds.eu/roles/FederatedCatalog` - the role by which your connector recognises the catalog and shows it every offer |
| `federated_catalog_address` | `https://federated-catalog-sage-data-space.apps.bst2.paas.psnc.pl` - the connector reads the catalog's DID (`did:web:federated-catalog-identity-hub-sage-data-space.apps.bst2.paas.psnc.pl:authority`) from `<address>/api/dsp/.well-known/federated-catalog` |
| `data_space_hub_address` | `https://data-space-hub-sage-data-space.apps.bst2.paas.psnc.pl` |
| `ishare_pr_url` | `https://pr-middleware.gdds.eu` |
| `ishare_pr_aud` | `did:ishare:EU.NL.NTRPL-12345678` |
| `ishare_guard_dataspace_id` | `EU.DS.GND.SAGE` |

## iSHARE integration

Required in SAGE. It adds authenticated Participant Registry (PR) access, an iSHARE Satellite
`/capabilities` endpoint (port 8087, exposed through the Ingress at
`https://{{ connector_host }}/capabilities`), and a **dataspace guard** that checks every
incoming DSP request (catalog, contract negotiation, transfer) against the PR-derived member
set.

Prerequisites:

1. A CA-signed certificate (iSHARE rejects self-signed) and a party registration approved in
   the PR, see [Participant Registry registration](#participant-registry-registration).
2. `image_tag: latest` (the same image as the other profiles; this profile enables iSHARE).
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
   and the chain under `ishare_vault_cert_secret`, through the Vault Ingress. The bundle password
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

For failure signatures and how to read them, see [iSHARE extensions — Troubleshooting](../../../../src/shared-extensions/ishare/README.md#troubleshooting).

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
does not accept your party: see [FAQ & debugging](../../kubernetes/README.md#faq--debugging).

### Participant Registry registration

Ask the dataspace operator to register your party, or check your existing registration, with:

| Field | Value | Why |
| --- | --- | --- |
| party id | your EORI, as in the certificate's subject `serialNumber` | the PR checks `client_id` against the certificate |
| certificate | attached to the party | a party without a certificate fails authentication |
| `alsoKnownAs` | your connector's DID | the iSHARE issuer gives a [credential](README.md#credentials) only to a DID that a party names |
| `capability_url` | see the [onboarding options](../../kubernetes/README.md#onboarding-options) | catalogs and guards read your DID and DSP endpoint there |
| role | `ServiceProvider` | the federated catalog only lists service providers |
| tags | `connector` | the federated catalog only lists parties tagged `connector` |
| agreement (`TermsOfUse` / `AccessionAgreement`) | names the dataspace `EU.DS.GND.SAGE` | catalogs and guards count only members of the dataspace |
| adherence | active | inactive parties are skipped |

The `capability_url` must be reachable from the internet and answer with a signed
`capabilitiesToken` (iSHARE v3.0) whose `participant_did` is your DID and which publishes a
`connector-dsp` service; `make verify-identity-hub` checks both. The federated catalog logs every party it
skips with the reason (`capabilities ... unreachable`, `publish no capabilitiesInfo.publicServices
entry (iSHARE v3.0) with identifier in [connector-dsp, dsp]`, `no did:web available`).

### Virtual connector: the runtime's identity and the tenants'

A virtual connector holds two kinds of iSHARE identity:

| identity | Vault names | signs | set up with |
| --- | --- | --- | --- |
| the runtime's own | `ishare_vault_key_secret`, `ishare_vault_cert_secret` | calls made for the whole connector: the guard's member refresh and the default `/capabilities` | `make upload-ishare-identity`, above |
| one per tenant | `ishare-key-<login>`, `ishare-cert-<login>` | calls made as that tenant, and its capabilities at `/capabilities/<login>` | `make register-virtual-participant ... P12=`, see [Adding tenants](../../kubernetes/README.md#adding-tenants) |

Neither stands in for the other: the registry checks `client_id` against the certificate's
subject `serialNumber`, so every call is signed by the party it claims to be. A tenant without
an identity of its own acts as the runtime's party for its PR calls, but has no
`/capabilities/<login>` (it answers 404) and so cannot be registered in the PR: in SAGE, give
every tenant its own certificate.
