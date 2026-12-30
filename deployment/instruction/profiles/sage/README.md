# Profile: sage

The SAGE data space. Connectors are discovered and admitted through the iSHARE Participant
Registry (PR), so this is the only profile that enables the iSHARE integration.

| Setting | Value |
| --- | --- |
| Image tag | `latest` (same image as the other profiles; this profile enables iSHARE) |
| Keycloak image | `identity-provider` (the iSHARE variant only runs on the SAGE shared node) |
| iSHARE | enabled (`ISHARE_ENABLED=true` / `ishare_enabled: true`) |
| iSHARE VC issuer | `did:web:vc-issuer.gdds.eu` (`ISHARE_VC_ISSUER_DID` / `ishare_vc_issuer_did`) |
| Credential profile | `ishare` (`CREDENTIAL_PROFILE` / `credential_profile`): membership and roles come from iSHARE credentials |
| Dashboard brand | `sage` (`DASHBOARD_BRAND_ID` / `dashboard_brand`) |

The iSHARE VC issuer is trusted only for the iSHARE credential types; a policy asks for one of them
with the constraint `iSHARE.credential EQ <type>`.

The `purpose` and `location` policy concepts read the `DataProcessorCredential` of the data space hub
(`DATASPACE_HUB_URL`), which is trusted next to the iSHARE issuer. iSHARE has no claim for them, so the values the participant
declares when it requests the credential are used as declared, not verified.

Apply it with `make init PROFILE=sage` in [docker](../../docker/README.md) or
[kubernetes](../../kubernetes/README.md). The steps that only SAGE needs:

- [Docker](docker.md): the values the profile sets, iSHARE integration, Participant Registry
  registration, troubleshooting
- [Kubernetes](kubernetes.md): the same for the Kubernetes instruction

## Credentials

A SAGE connector needs two credentials. Without both, every catalog request, negotiation and transfer
with another participant is refused.

| Credential | Issuer | Says |
| --- | --- | --- |
| `TrustedParticipantCredential` | iSHARE, from your party in the Participant Registry | that you are a member of SAGE, and your roles |
| `DataProcessorCredential` | the Data Space Hub | where you process data and for what purpose, as you declare it |

To get them, with your own connector and with the PSNC managed one alike:

1. Ask the dataspace operator to add your connector's DID to `alsoKnownAs` of your party in the Participant
   Registry. The iSHARE issuer refuses a DID that no party names.
2. In the Data Space Portal open Connectors, "Credentials" next to your connector. For your own connector give
   the Identity Hub URL and its super-user key.
3. Choose your location (a country or the European Union) and purpose, and request both credentials. The iSHARE one
   may take a moment; the screen shows whether it was issued or why it was refused.

The screen also offers `PartyIdCredential` and `FrameworkComplianceCredential`. You need them only when a provider's
policy asks for them.

The same screen shows when each credential expires; request it again before that. Keep one
`DataProcessorCredential` per connector: policies read the values of all of them together, so two with
different locations fail a policy that asks for exactly one.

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
