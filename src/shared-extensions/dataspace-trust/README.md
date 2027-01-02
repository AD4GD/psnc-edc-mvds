# Data space trust

Which issuers a connector or a Federated Catalog trusts for which credential types, and how the data space and its catalog
are named in credentials. It is changed without a restart. One runtime serves one data space, so this is one setting
of the runtime, not of a participant.

| Source | Issuers | `dataspaceId`, `catalogRole` |
|---|---|---|
| Configuration | always trusted | used until the runtime description names them |
| Runtime description | added to the configured ones | replace the configured ones |

Removing an issuer from the runtime description stops it only if the configuration does not name it too.

## Configuration

EDC's own keys, one alias per issuer:

```properties
edc.iam.trustedissuer.hub.id=did:web:dsh.example
edc.iam.trustedissuer.hub.supportedtypes=["MembershipCredential","DataProcessorCredential"]
```

Without `supportedtypes` EDC trusts the issuer for every type. `edc.trusted.issuers` (a JSON array) still works for one
release and logs a warning; an issuer the keys above name is ignored in it. `psnc.policy.dataspace.id` and `psnc.policy.catalog.role` give the start values of the names.

## API

On the management port, `/v5beta/dataspace`:

| Call | Does |
|---|---|
| `GET` | `{"configuration": {...}, "runtime": {...} or null, "source": {"state", "checkedAt"} or null}` |
| `PUT` | replaces the runtime description |
| `DELETE` | removes it, the configuration applies alone |
| `GET /claims` | the claims of the trusted credentials, for building policies |
| `POST /fetch` `{"url": "..."}` | returns what a URL publishes, changes nothing; compare it and `PUT` it |

```json
{
  "dataspaceId": "https://schemas.example/dataspaces/soil",
  "catalogRole": "https://schemas.example/roles/FederatedCatalog",
  "trustedIssuers": [{"id": "did:web:dsh.example", "supportedTypes": ["DataProcessorCredential"],
                      "schemaUrls": {"DataProcessorCredential": "https://dsh.example/api/v1/schemas/DataProcessorCredential"}}],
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

`dataspace-trust-sql` keeps the description in table `psnc_dataspace_description` of the runtime's default datasource;
without it the description is lost at restart. Runtimes read it at most 5 s late after another replica changed it.
