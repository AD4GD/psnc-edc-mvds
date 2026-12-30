# Data space trust

Which issuers a connector or a Federated Catalog trusts for which credential types, and how the data space and its catalog
are named in credentials. It follows the signed list of the governing authority, or is changed without a restart. One runtime
serves one data space, so this is one setting of the runtime, not of a participant.

| Source | Issuers | `dataspaceId`, `catalogRole` |
|---|---|---|
| Configuration | always trusted | used until the runtime description names them |
| Runtime description | added to the configured ones | replace the configured ones |
| [Signed list](#signed-trusted-issuer-list), once loaded | replaces both | its data space id is used if nothing else names one |

Removing an issuer from the runtime description stops it only if the configuration does not name it too.

## Signed trusted issuer list

The governing authority of a PTF data space publishes its trusted issuer list as a signed credential (`ptf/spec/core.md`,
9.3). The Data Space Hub serves it at `/api/v2/trusted-issuers/credential`.

| Setting | Default | Purpose |
|---|---|---|
| `psnc.trusted.issuer.list.url` | empty | address of the list; without it no list is used |
| `psnc.trusted.issuer.list.signer` | empty | DID of the governing authority, required together with the address; the hub's is `<ISSUER_DID>:governance` by default |
| `psnc.trusted.issuer.list.refresh.seconds` | `3600` | how often the list is refreshed; a failed refresh is repeated every minute |
| `psnc.trusted.issuer.list.max.age.seconds` | `86400` | age from which a copy that could not be refreshed is no longer used; at most the profile's `issuerListRefresh` |

The configured issuers are trusted until the first list has been loaded. From then on only the list counts:

- An issuer is trusted for its credential types while its entry is valid.
- Credentials issued by or to a DID on the block list are refused (7.3).
- A MembershipCredential or FederatedCatalogCredential has to name the data space of its issuer. For an issuer of a recognised
  data space this is the entry's `dataSpace`, so it cannot issue membership in this one (7.2).

A list is refused if it is not signed with a key of the governing authority, or was published before the one in use. The
last valid copy stays in use, also over a restart. **Once it reaches its maximum age, no credential is accepted** until a
refresh succeeds. `GET /v5beta/dataspace` shows the list in use as `issuerList` and the reason of a failed refresh as
`issuerListProblem`; the dashboard shows both under its settings.

The `population` of an issuer is a text for people, which a connector cannot check. Issuers have to keep to it themselves (10.4).
In an iSHARE data space, the list would have to name the iSHARE issuer too.

## Verified credentials

The credentials that a participant presented are recorded once they have passed every check, so that their validity and status
can be checked again while a transfer is running
([Running transfers](../../edc-connector/extensions/psnc-policy-engine/README.md#running-transfers)). A record is replaced
by the next presentation of the same participant.

| Setting | Default | Purpose |
|---|---|---|
| `psnc.credential.status.max.age.seconds` | `21600` | how long a credential is relied on after its status was last determined; at most the profile's `statusCacheAge` |

## Configuration

EDC's own keys, one alias per issuer:

```properties
edc.iam.trustedissuer.hub.id=did:web:dsh.example
edc.iam.trustedissuer.hub.supportedtypes=["MembershipCredential","FederatedCatalogCredential","AccessAuthorizationCredential"]
```

Without `supportedtypes` EDC trusts the issuer for every type. `edc.trusted.issuers` (a JSON array) still works for one
release and logs a warning. `psnc.policy.dataspace.id` and `psnc.policy.catalog.role` give the start values of the names.

## API

On the management port, `/v5beta/dataspace`:

| Call | Does |
|---|---|
| `GET` | `{"configuration": {...}, "runtime": {...} or null, "source": {"state", "checkedAt"} or null, "issuerList": {...} or null, "issuerListProblem": "..." or null}` |
| `PUT` | replaces the runtime description |
| `DELETE` | removes it, the configuration applies alone |
| `GET /claims` | the claims of the trusted credentials, for building policies |
| `POST /fetch` `{"url": "..."}` | returns what a URL publishes, changes nothing; compare it and `PUT` it |

```json
{
  "dataspaceId": "https://schemas.example/dataspaces/soil",
  "catalogRole": "https://schemas.example/roles/FederatedCatalog",
  "trustedIssuers": [{"id": "did:web:dsh.example", "supportedTypes": ["MembershipCredential"],
                      "schemaUrls": {"MembershipCredential": "https://dsh.example/api/v1/schemas/MembershipCredential"}}],
  "sourceUrl": "https://dsh.example/api/v1/dataspace/credentials"
}
```

Only `trustedIssuers` is required, its `schemaUrls` are optional. An issuer without types, or with `*`, is rejected. The Data Space Hub publishes this
shape at `GET /api/v1/dataspace/credentials`; any other server can too.

In the connector everyone who may use its dashboard changes it (role `participant`, `provisioner` or `admin`). On a
connector shared by several participants the change applies to all of them. In the catalog it takes the management API
key; a user's token is not enough, because the catalog's API lets every user of the data space in to read offers. The Data
Space Hub uses that key when its admin presses "Apply to the catalog" in the portal.

## Claims

`GET /claims` lists every trusted credential type with its issuers, whether everyone is asked for it (`requested`) and the
claims its JSON Schema describes: `path`, `type`, `list`, and `values` when the schema allows only those. Schemas come from
`schemaUrls`, may refer to others on the same server and are kept for an hour. For issuers in the configuration name them in
`edc.iam.trustedissuer.<alias>.properties={"schemaUrls":{"<type>":"<url>"}}`. Without a schema `problem` says why the claims
are unknown; a policy can still name them.

## Comparing with the source

A description with a `sourceUrl` is compared with what that address publishes a minute after start and then every
`psnc.dataspace.source.check.seconds` (a day). The outcome is `SAME`, `CHANGED` or `UNREACHABLE` in `GET` and a warning in
the log. Nothing changes by itself: the list decides whom the runtime trusts, so somebody has to import the new one.

## Storage

`dataspace-trust-sql` keeps the description in table `psnc_dataspace_description` and the last signed list in
`psnc_trusted_issuer_list` of the runtime's default datasource, and the verified credentials in `psnc_verified_credential`. Without
it all three are lost at restart. Runtimes read the description at most 5 s late after another replica changed it.
