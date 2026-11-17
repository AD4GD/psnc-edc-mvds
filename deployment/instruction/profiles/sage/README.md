# Profile: sage

The SAGE data space. Connectors are discovered and admitted through the iSHARE Participant
Registry (PR), so this is the only profile that enables the iSHARE integration.

| Setting | Value |
| --- | --- |
| Image tag | `latest` (same image as the other profiles; this profile enables iSHARE) |
| Keycloak image | `identity-provider` (the iSHARE variant only runs on the SAGE shared node) |
| iSHARE | enabled (`ISHARE_ENABLED=true` / `ishare_enabled: true`) |
| iSHARE VC issuer | `did:web:vc-issuer.gdds.eu` (`ISHARE_VC_ISSUER_DID` / `ishare_vc_issuer_did`) |
| Dashboard brand | `sage` (`DASHBOARD_BRAND_ID` / `dashboard_brand`) |

iSHARE VC policy support is derived from the iSHARE core settings, so there is no separate
`ISHARE_VC_ENABLED` flag to set. The profile trusts both the Data Space Hub issuer and the iSHARE
VC issuer in `edc.trusted.issuers`.

Apply it with `make init PROFILE=sage` in [docker](../../docker/README.md) or
[kubernetes](../../kubernetes/README.md). The steps that only SAGE needs:

- [Docker](docker.md): the values the profile sets, iSHARE integration, Participant Registry
  registration, troubleshooting
- [Kubernetes](kubernetes.md): the same for the Kubernetes instruction

## How SAGE onboarding works

SAGE is an iSHARE-based dataspace: every participant is a party in the iSHARE Participant
Registry (PR), and other participants find and admit you through that registration. The
federated catalog lists the parties registered for the dataspace and reads each party's
`capability_url`; the `/capabilities` document behind it tells them your DID and your DSP
endpoint. A party without a working `capability_url` stays invisible to the catalog, and the
dataspace guards of other connectors reject its requests.

| Option | You deploy | Onboarding | Your `capability_url` in the Participant Registry |
| --- | --- | --- | --- |
| **PSNC managed virtual connector** | nothing | register on the Connectors page of the Data Space Portal [Onboard to dataspace as a participant](../../docker/README.md#9-onboard-to-dataspace-as-a-participant) | `https://sage-public-connector-sage-data-space.apps.bst2.paas.psnc.pl/capabilities/<your-login>` |
| **Your own connector** (single-tenant) | the deployment guide, single-tenant mode | run its bootstrap steps | `https://<CONNECTOR_HOST>/capabilities` |
| **Your own virtual connector** | the deployment guide, virtual mode | run its bootstrap steps & provision each tenant | `https://<CONNECTOR_HOST>/capabilities/<tenant-login>` per tenant |

## Using the PSNC managed virtual connector

Using our managed virtual connector means there is nothing to deploy and nothing in the rest
of the deployment guide applies to you, except this one setting: **the `capability_url` of your party in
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

Your `capability_url` is then served by your own connector: `https://<CONNECTOR_HOST>/capabilities`
for a single-tenant connector, `https://<CONNECTOR_HOST>/capabilities/<tenant-login>` for each
tenant of your own virtual connector. `make verify-identity-hub` prints the exact value and
checks that it answers.
