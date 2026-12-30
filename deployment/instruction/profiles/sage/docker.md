# Profile: sage - Docker

The steps and values that only the `sage` profile needs. The rest is in the
[Docker instruction](../../docker/README.md); the profile overview is in [README.md](README.md).

## Values the profile sets

`.env.example` already carries the SAGE production values:

| Variable | SAGE value |
| --- | --- |
| `ISSUER_DID` | `did:web:data-space-hub-sage-data-space.apps.bst2.paas.psnc.pl` - must equal the Data Space Hub's issuer DID, or every credential from it is rejected |
| `ISHARE_VC_ISSUER_DID` | `did:web:vc-issuer.gdds.eu` - the iSHARE VC issuer, trusted only for the iSHARE credential types |
| `CREDENTIAL_PROFILE` | `ishare` - membership and roles come from iSHARE credentials, see [Credentials](README.md#credentials) |
| `CREDENTIAL_DATASPACE_ID` | `https://schemas.gdds.eu/dataspaces/sage` - SAGE's id in credentials, not the registry's `ISHARE_GUARD_DATASPACE_ID` |
| `CREDENTIAL_CATALOG_ROLE` | `https://schemas.gdds.eu/roles/FederatedCatalog` - the role by which your connector recognises the catalog and shows it every offer |
| `FEDERATED_CATALOG_ADDRESS` | `https://federated-catalog-sage-data-space.apps.bst2.paas.psnc.pl` - the connector reads the catalog's DID (`did:web:federated-catalog-identity-hub-sage-data-space.apps.bst2.paas.psnc.pl:authority`) from `<address>/api/dsp/.well-known/federated-catalog` |
| `DATASPACE_HUB_URL` | `https://data-space-hub-sage-data-space.apps.bst2.paas.psnc.pl` |
| `ISHARE_PR_URL` | `https://pr-middleware.gdds.eu` |
| `ISHARE_PR_AUD` | `did:ishare:EU.NL.NTRPL-12345678` |
| `ISHARE_GUARD_DATASPACE_ID` | `EU.DS.GND.SAGE` |
| `DSH_API_KEY` | in `secrets/values.env` |

## iSHARE integration

Required in SAGE. It adds three things to the connector: authenticated Participant Registry (PR)
access, an iSHARE Satellite `/capabilities` endpoint, and a **dataspace guard** that checks every
incoming DSP request (catalog, contract negotiation, transfer) against the PR-derived member set.

Prerequisites:

1. A CA-signed certificate (iSHARE rejects self-signed) and a party registration approved in the
   PR, see [Participant Registry registration](#participant-registry-registration).
2. `IMAGE_TAG=latest` (the same image as the other profiles; this profile enables iSHARE).
3. The private key and certificate chain stored in Vault. The CA issues them as a `.p12` bundle
   with a password: the iSHARE test CA through
   [EJBCA enrollment](https://ca7.isharetest.net:8442/ejbca/ra/enrollmakenewrequest.xhtml),
   production through an eIDAS certificate service provider. After `make vault-init` (the
   `identity` profile / key-vault must be running):

   ```bash
   make upload-ishare-identity P12=./acme.p12 DRY_RUN=true
   make upload-ishare-identity P12=./acme.p12
   ```

   The first command only validates, the second stores the key under `ISHARE_VAULT_KEY_SECRET`
   and the chain under `ISHARE_VAULT_CERT_SECRET`. The bundle password is prompted for, or read
   from `ISHARE_P12_PASSWORD`. A key and chain as separate PEM files work too:
   `KEY_PEM=key.pem CERT_PEM=chain.pem` instead of `P12=`.

   Nothing is stored unless the pair would pass the registry: an RSA key of at least 2048 bits
   belonging to the leaf certificate, and a certificate that is currently valid. A PKCS#1 key is
   re-encoded as the PKCS#8 the connector requires, and the chain is stored leaf-first. The
   command prints the party id read from the certificate - the value for `ISHARE_CLIENT_ID`.
   Upload the certificate of the party this connector is registered as: a bundle of another
   party makes the PR answer every token request with `invalid_client`.

Identifiers — these must line up with the PR registration, or `/connect/token` rejects the connector
before any API call happens:

- `ISHARE_CLIENT_ID` and `ISHARE_PR_ISS` — **the same value**: the party's EORI exactly as the
  leaf certificate carries it (subject `serialNumber`, e.g. `EU.EORI.PL7770002062`), not the iSHARE 2.1 DID form.
- `ISHARE_PR_AUD` — the PR's own party id (set for SAGE). For another PR, read it, don't guess:

  ```bash
  curl -s $ISHARE_PR_URL/capabilities | jq -r .capabilities_token \
    | cut -d. -f2 | base64 -d 2>/dev/null | jq -r .capabilities_info.party_id
  ```

For failure signatures and how to read them, see [iSHARE extensions — Troubleshooting](../../../../src/shared-extensions/ishare/README.md#troubleshooting).

### Participant Registry registration

Ask the dataspace operator to register your party, or check your existing registration, with:

| Field | Value | Why |
| --- | --- | --- |
| party id | your EORI, as in the certificate's subject `serialNumber` | the PR checks `client_id` against the certificate |
| certificate | attached to the party | a party without a certificate fails authentication |
| `alsoKnownAs` | your connector's DID | the iSHARE issuer gives a [credential](README.md#credentials) only to a DID that a party names |
| `capability_url` | see the [onboarding options](../../docker/README.md#onboarding-options) | catalogs and guards read your DID and DSP endpoint there |
| role | `ServiceProvider` | the federated catalog only lists service providers |
| tags | `connector` | the federated catalog only lists parties tagged `connector` |
| agreement (`TermsOfUse` / `AccessionAgreement`) | names the dataspace `EU.DS.GND.SAGE` | catalogs and guards count only members of the dataspace |
| adherence | active | inactive parties are skipped |

The `capability_url` must be reachable from the internet and answer with a signed
`capabilitiesToken` (iSHARE v3.0) whose `participant_did` is your DID and which publishes a
`connector-dsp` service; `make verify-identity-hub` checks both. The federated catalog logs every party it
skips with the reason (`capabilities ... unreachable`, `publish no capabilitiesInfo.publicServices
entry (iSHARE v3.0) with identifier in [connector-dsp, dsp]`, `no did:web available`).

`.env` settings:

| Variable | Meaning |
|----------|---------|
| `ISHARE_AUTO_INIT` | Fetch a PR token at startup. `false` keeps the extension dormant. |
| `ISHARE_PR_URL` | Base URL of the Participant Registry (Needs backend). |
| `ISHARE_CLIENT_ID` | This participant's iSHARE id as registered in the PR (see above). |
| `ISHARE_PR_ISS` / `ISHARE_PR_AUD` | `iss`/`sub` and `aud` of the PR client assertion. |
| `ISHARE_VAULT_KEY_SECRET` / `ISHARE_VAULT_CERT_SECRET` | Vault secret names for the key and cert chain. |
| `ISHARE_GUARD_ENABLED` | Turn the incoming-DSP membership guard on/off. |
| `ISHARE_GUARD_MODE` | `audit` = log would-be denials but allow; `enforce` = reject non-members. |
| `ISHARE_GUARD_DATASPACE_ID` | Only parties with an agreement for this dataspace count as members (empty = any registered party). |
| `ISHARE_GUARD_ALLOWED_IDS` | Comma-separated DIDs always treated as members — bridge while PR registrations are incomplete. Each entry must equal the calling connector's `edc.participant.id` character for character: the guard compares the caller's DCP identity, which is always its DID, so an EORI never matches, and neither does a DID carrying another environment's host. |

The `/capabilities` endpoint (port 8087) is published by Traefik at `https://${CONNECTOR_HOST}/capabilities`
so other parties' catalog crawlers and guards can resolve this connector's `participant_did`.

Rollout: start with `ISHARE_GUARD_MODE=audit`, confirm the logs list the expected members and that your own identity would pass, then switch to `enforce`.

### Virtual connector: the runtime's identity and the tenants'

A virtual connector holds two kinds of iSHARE identity:

| identity | Vault names | signs | set up with |
| --- | --- | --- | --- |
| the runtime's own | `ISHARE_VAULT_KEY_SECRET`, `ISHARE_VAULT_CERT_SECRET` | calls made for the whole connector: the guard's member refresh and the default `/capabilities` | `make upload-ishare-identity`, above |
| one per tenant | `ishare-key-<login>`, `ishare-cert-<login>` | calls made as that tenant, and its capabilities at `/capabilities/<login>` | `make register-virtual-participant ... P12=`, see [8.3](../../docker/README.md#83-virtual-connector-adding-tenants---optional-skip-unless-you-need-it) |

Neither stands in for the other: the registry checks `client_id` against the certificate's
subject `serialNumber`, so every call is signed by the party it claims to be. A tenant without
an identity of its own acts as the runtime's party for its PR calls, but has no
`/capabilities/<login>` (it answers 404) and so cannot be registered in the PR: in SAGE, give
every tenant its own certificate.

## Troubleshooting

### PR calls fail with `401 unauthorized`

```
Failed to fetch access token: Token request failed with status 401: unauthorized
```

The party id is known to the PR but no registered certificate matches the presented `x5c`. Most often the party exists with **no certificate attached at all**. The full status-code map and how to query what the PR holds for a party are in [iSHARE extensions — Troubleshooting](../../../../src/shared-extensions/ishare/README.md#troubleshooting). `ISHARE_CLIENT_ID` and `ISHARE_PR_ISS` must be the same value, and `/capabilities` on the connector is a quick way to confirm the Vault key and chain load correctly: it is public and signed with exactly the same key as the PR client assertion.
