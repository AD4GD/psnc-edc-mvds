# Composite API Authentication

Lets one web context accept **more than one** authentication scheme. A request is authenticated as soon as any of the listed schemes accepts it, which is what allows the dashboard (OIDC bearer token) and machine clients (`x-api-key`) to share the same API.

```properties
web.http.management.auth.type=composite
web.http.management.auth.includes=["tokenbased", "delegated"]
web.http.management.auth.key=edc
web.http.management.auth.dac.key.url=https://<keycloak>/realms/<realm>/protocol/openid-connect/certs
web.http.management.auth.dac.audience=<connector-id>
```

| Setting | Meaning |
|---------|---------|
| `auth.type=composite` | Selects this extension for the web context. |
| `auth.includes` | JSON array of the schemes to try, in order. Unknown names fail at startup. |
| `auth.audience` / `auth.dac.audience` | Required audiences. **All** listed values must appear in the token's `aud`. Applied to the `delegated` scheme only. |
| `auth.roles` / `auth.dac.roles` | Required roles; **any** match is enough. Read from `resource_access.*.roles`. Applied to the `delegated` scheme only. |

Types provided here: `composite` and `none`. `tokenbased` comes from EDC (`auth-tokenbased`), `delegated` is described below.

## The `delegated` scheme

`delegated` validates an OIDC bearer token against the IdP's JWK Set. This extension serves the type itself instead of the one from EDC's `auth-delegated`, reusing EDC's `DelegatedAuthenticationService`, its settings (`dac.key.url`, `dac.cache.validity`) and its validation rules — the only difference is key selection, see below. Audience and expiry checks still come from the rules EDC registers under the `management-api` context; the extension logs a warning at startup if that rule set is empty.

### Why key selection is our own

EDC's `JwksPublicKeyResolver` selects candidates by `kid` alone and aborts when more than one key matches:

```
[Delegated API Authentication] JWKSet contained 2 matching keys (desired keyId: '<kid>'), where only 1 is expected. Will abort!
```

Keycloak derives the `kid` of an **imported** key from the public key itself (`KeyUtils.createKeyId` = `base64url(SHA-256(SubjectPublicKeyInfo))`), so a realm that imports one key pair into both the `rsa` (`use=sig`) and `rsa-enc` (`use=enc`) providers publishes two JWK entries under a single `kid`. Every delegated request then fails.

The failure is easy to misread: the connector answers `401`, the dashboard renders its **"Insufficient permissions"** banner, and it looks like the user is missing a role. It is not — the audience and role checks never run, because authentication already failed.

`SignatureJwksPublicKeyResolver` narrows the candidates to keys that can actually verify a signature (`use != enc`, and `key_ops` containing `verify` when present). For a JWK Set with unique `kid`s the behaviour is identical to the EDC original. For a duplicated `kid` the signature key wins and the collision is logged **once per key id**, so the IdP-side misconfiguration stays visible:

```
JWKSet at <url> publishes 2 keys sharing keyId '<kid>': [...]. Using the signature key and ignoring the encryption key(s). Keys in a JWK Set should use distinct 'kid' values (RFC 7517, section 4.5) ...
```

Two signature keys under one `kid` are still refused — that is genuinely ambiguous.

Diagnosing a JWK Set from the outside needs no connector access:

```bash
curl -s https://<keycloak>/realms/<realm>/protocol/openid-connect/certs \
  | jq '[.keys[] | {kid, use, alg}]'   # every kid must be unique
```

### Delegates are built once

The per-scheme services are created on first use and cached for the lifetime of the composite instance (one instance per web context, built during the extension `prepare` phase). Building them per request would re-create the delegated scheme's JWKS source on every call, so `dac.cache.validity` would never apply and each API request would hit the IdP.

## Tests

```bash
./gradlew :auth-composite:test
```

Covers a conformant JWK Set, an encryption key colliding with a signature key (both with shared and with distinct key material), two colliding signature keys, a missing `kid`, and the one-time reporting of a duplicate. `CompositeAuthenticationServiceTest` covers delegate caching and the fall-through when one scheme cannot be built.
