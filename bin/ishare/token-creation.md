# M2M token from the Participant Registry (iSHARE) — practical guide

Supplement to the official documentation: https://dev.ishare.eu/version-2.0.1/ishare-satellite-role/access-token-m2m

Scripts in this directory:

| Script | Purpose |
|--------|---------|
| [`get-pr-token.sh`](./get-pr-token.sh) | Builds the `client_assertion` JWT and exchanges it for an access token at `POST /connect/token` |
| [`gen-assertion.sh`](./gen-assertion.sh) | Prints only the `client_assertion` JWT (for pasting into an HTTP client) |
| [`call-pr.sh`](./call-pr.sh) | Fetches a token and calls a PR endpoint with it |

---

## 1. From the iSHARE certificate to a combined PEM

### 1.1. What you start with

| File | Where it comes from |
|------|---------------------|
| `cert-fullchain.pem` | iSHARE — the issued certificate together with the CA chain |
| `private.key` (RSA, PEM) | [CSR generator](https://onboarding-portal.62.3.175.232.nip.io/csr-generator/) — generated locally together with the CSR |
| `request.csr` | the same CSR generator — sent to iSHARE to obtain the certificate; not needed afterwards |

The private key never leaves your machine — iSHARE only sees the CSR.

### 1.2. Key + certificate → P12

Pack the key and the certificate chain into a single PKCS#12 container. `-name` is the
friendly name (alias) of the entry — use something that identifies the party and the
issue date:

```bash
openssl pkcs12 -export \
  -inkey private.key \
  -in cert-fullchain.pem \
  -out sage.p12 \
  -name sage-2026-07-01
```

OpenSSL asks for an export password — it is required, and you will need it again in the next step.

> If `cert-fullchain.pem` contains only the leaf certificate, add the CA chain with
> `-certfile ca-chain.pem`, otherwise the `x5c` array in the JWT will be incomplete.

### 1.3. P12 → combined PEM

The combined PEM (private key + full certificate chain in one file) is the input format for
every script in this directory and for the Vault upload.

See **Step 1** in [`../key-tools/README.md`](../key-tools/README.md#step-1--obtain-certificate-and-convert-to-pem):

```bash
openssl pkcs12 -in sage.p12 -out combined.pem -nodes -legacy -password pass:<export-password>
```

> `-nodes` writes the private key **unencrypted**. In production, encrypt it or keep it in Vault only.

### 1.4. Splitting into separate files (optional)

Useful when a component expects the key and the certificate as separate files.

```bash
# Private key (unencrypted, PKCS#8)
openssl pkcs12 -in sage.p12 -nocerts -nodes -out private-key.pem

# Public certificate (leaf only, no chain)
openssl pkcs12 -in sage.p12 -clcerts -nokeys -out public-cert.pem

# CA chain (intermediates + root, no leaf)
openssl pkcs12 -in sage.p12 -cacerts -nokeys -out ca-chain.pem
```

### 1.5. Verification

```bash
# Check that the key matches the certificate (both sha256)
openssl pkey -in private-key.pem -pubout -outform der | sha256sum
openssl x509 -in public-cert.pem -pubkey -noout -outform der | sha256sum
# Both must print the same hash.

# Inspect the certificate subject
openssl x509 -in public-cert.pem -noout -subject
```

### 1.6. Finding your identifier (client_id)

Your `client_id` for the PR is the `serialNumber` from the leaf certificate:

```bash
openssl x509 -in public-cert.pem -noout -subject | grep -o 'serialNumber=[^,]*'
# → serialNumber = EU.EORI.PL12345678
```

The DID form (`did:ishare:EU.NL.NTRPL-12345678`) is read from a different attribute
(organizationIdentifier) and **does not work** for the M2M token (see section 3).

### 1.7. Upload to Vault (for the EDC connector)

`../key-tools/upload_private_key_to_vault.py` parses the combined PEM and writes the
**private key** and the **certificate chain** to Vault KV v2 in one command — full description in
**Step 2** of [`../key-tools/README.md`](../key-tools/README.md#step-2--upload-combined-pem-to-vault):

```bash
export VAULT_ADDR="http://localhost:8200"
export VAULT_TOKEN="<token>"

python bin/key-tools/upload_private_key_to_vault.py \
  --combined-file combined.pem \
  --mount-point secret
```

Resulting connector configuration (see **Step 3** of the same document):

```properties
ishare.vault.key.secret=ishare-private-key
ishare.vault.cert.secret=ishare-certificate-chain
```

---

## 2. Generating the token

[`get-pr-token.sh`](./get-pr-token.sh) does everything in one shot: it extracts the private key and
all certificates from the combined PEM, builds the `x5c` array (DER → base64), signs the
`client_assertion` JWT with RS256 and posts it to `POST <pr>/connect/token`.

```
./get-pr-token.sh <combined.pem> <client_id> [aud] [pr_url]
```

| Argument | Default | Meaning |
|----------|---------|---------|
| `combined.pem` | — | Private key + certificate chain (section 1.3) |
| `client_id` | — | `serialNumber` from the certificate, e.g. `EU.EORI.PL12345678` |
| `aud` | `client_id` | EORI of the server you are calling (section 3.2) |
| `pr_url` | `https://pr-middleware.62.3.175.232.nip.io` | PR address |

### Usage:

```bash
# Basic: PEM + client_id, aud defaults to client_id, default PR URL
./get-pr-token.sh combined.pem EU.EORI.PL12345678

# Explicit aud (e.g. when calling a different PR)
./get-pr-token.sh combined.pem EU.EORI.PL12345678 EU.EORI.PL12345678

# Different PR address
./get-pr-token.sh combined.pem EU.EORI.PL12345678 EU.EORI.PL12345678 https://other-pr.example.com

# Extract just the access_token into a variable
TOKEN=$(./get-pr-token.sh combined.pem EU.EORI.PL12345678 2>/dev/null \
  | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')
echo "$TOKEN"
```

### Assertion only

When you drive the request from an HTTP client (e.g. the collections in `requests/`), use
[`gen-assertion.sh`](./gen-assertion.sh) — it prints the bare JWT and sends nothing.
The assertion is valid for 30 seconds, so generate it right before firing the request:

```bash
./gen-assertion.sh combined.pem EU.EORI.PL12345678 did:ishare:EU.NL.NTRPL-12345678
```

### Decoding a token (payload preview):

```bash
echo "$TOKEN" | python3 -c '
import sys,base64,json
p = sys.stdin.read().split(".")[1]
p += "=" * (-len(p) % 4)
print(json.dumps(json.loads(base64.urlsafe_b64decode(p)), indent=2))'
```

---

## 3. Insights — what the official documentation does not say

### 3.1. EORI vs DID — which identifier where

| Identifier | Format | Where it is used |
|------------|--------|------------------|
| `EU.EORI.PL12345678` | EORI (eIDAS) | **client_id / iss / sub** in the client_assertion JWT |
| `did:ishare:EU.NL.NTRPL-12345678` | DID (Decentralized Identifier) | **`aud`** in the client_assertion JWT, `party_id` in the PR capabilities, realm in the PR Keycloak, `registrarSatelliteID` in party.json |

**A DID does not work as `client_id`/`iss`/`sub`** — those must carry the EORI, because that is the
`serialNumber` in the leaf certificate. But `aud` is the opposite: it must carry the **DID**.

> **Changed 2026-08-19.** `aud` used to be the EORI. Our PR's `PARTY_ID` (`.env` → `partyId` in
> `app-mw-config.yaml`) is now the DID form, and `aud` must match it exactly, so an EORI `aud` now
> fails with a bare `unauthorized`. Verified working: `aud=did:ishare:EU.NL.NTRPL-12345678` →
> `access_token`, then `/capabilities` and `/parties` both 200.

### 3.2. The `aud` value — whom you are knocking at

`aud` in the client_assertion must be the **identifier of the server** you are sending the request to
(not your own), and it must match that server's own `partyId` **character for character**. For our PR
(`pr-middleware.62.3.175.232.nip.io`) that is `did:ishare:EU.NL.NTRPL-12345678`, as set by `PARTY_ID`
in `.env` and rendered into `partyId` in `app-mw-config.yaml`.

Whenever `PARTY_ID` changes form, every caller's `aud` must change with it — there is no normalisation
between the EORI and DID forms on the middleware side.

When calling a different PR or another iSHARE server, use whatever identifier that server publishes as
its `party_id` in `/capabilities`.

### 3.3. The assertion lives for 30 seconds

The assertion JWT has `exp = iat + 30s`. That is deliberate — the attack window is minimal.
The script generates and sends it in a single command.

The returned `access_token` is valid for 1 hour.

### 3.4. PR-side validation order (from the ishare_mw logs)

| # | Condition | Error when unmet |
|---|-----------|------------------|
| 1 | `scope=iSHARE` | `Invalid Scope` |
| 2 | `client_id` known to the PR | `invalid client id` |
| 3 | Certificate chain → trusted iSHARE root | certificate validation error |
| 4 | `iss` == `serialNumber` from the leaf certificate | `ParseWithClaims invalid request` |
| 5 | `aud` == the server's own partyId | `ParseWithClaims invalid request` |
| 6 | Valid RS256 signature, `exp-iat=30s`, not expired | `ParseWithClaims invalid request` |

Note the split: #4 wants the **EORI** (it compares `iss` against the certificate `serialNumber`),
while #5 wants the **DID** (it compares `aud` against the middleware's own `partyId`). Getting either
one in the wrong form returns a bare `unauthorized` with no detail, so check both before digging.

### 3.5. The certificate chain in x5c

Order of the `x5c` array:

1. **Leaf certificate** (PCSS PR) — signs the JWT
2. **CA certificate** (iSHARE EU Issuing Certification Authority G5) — issuer of the leaf
3. **Root certificate** (iSHARE Foundation eIDAS) — issuer of the CA

The root is not strictly required in `x5c` (the PR has a Trusted List of roots), but the script adds it
for completeness. The PR validates the chain against its Trusted List anyway.

### 3.6. Required client_assertion claims

```json
{
  "alg": "RS256",
  "typ": "JWT",
  "x5c": ["<leaf DER base64>", "<CA DER base64>", "<root DER base64>"]
}
```

```json
{
  "iss": "EU.EORI.PL12345678",
  "sub": "EU.EORI.PL12345678",
  "aud": "EU.EORI.PL12345678",
  "jti": "uuid-unique-every-time",
  "iat": 1700000000,
  "exp": 1700000030
}
```

- `jti` must be unique (the script draws a UUID)
- `iat` and `exp` in Unix seconds (not milliseconds)
- `exp - iat` = 30 seconds (anything longer is rejected by the PR)

---

## 4. Using the token — calling PR endpoints

[`call-pr.sh`](./call-pr.sh) wraps "fetch a token, then GET an endpoint":

```bash
./call-pr.sh /parties
./call-pr.sh /parties/EU.EORI.PL7770002062
PEM=combined.pem CLIENT_ID=EU.EORI.PL12345678 ./call-pr.sh /trusted_list
```

Manually:

```bash
TOKEN=$(./get-pr-token.sh combined.pem EU.EORI.PL12345678 2>/dev/null \
  | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')

# Participant list
curl -s -H "Authorization: Bearer $TOKEN" \
  "https://pr-middleware.62.3.175.232.nip.io/parties" | head -c 2000

# Single participant
curl -s -H "Authorization: Bearer $TOKEN" \
  "https://pr-middleware.62.3.175.232.nip.io/parties/EU.EORI.PL7770002062" | head -c 2000

# Trusted List
curl -s -H "Authorization: Bearer $TOKEN" \
  "https://pr-middleware.62.3.175.232.nip.io/trusted_list" | head -c 2000

# Dataspaces
curl -s -H "Authorization: Bearer $TOKEN" \
  "https://pr-middleware.62.3.175.232.nip.io/dataspaces" | head -c 2000
```

The PR responses for `/parties`, `/trusted_list` and `/dataspaces` are wrapped in a JWT (the `*_token`
field). Decode them the same way as in section 2.
