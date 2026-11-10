# iSHARE Key Tools

Preparing an iSHARE key and certificate for a party and uploading them to Vault.

- `upload_private_key_to_vault.py` - splits a combined PEM (private key + certificate chain) into
  the Vault KV v2 secrets `ishare-private-key` and `ishare-certificate-chain` (field `content`)
- `requirements.txt` - Python dependencies (`hvac`)

Requirements: Python 3.10+, `pip install -r requirements.txt`, OpenSSL 3.x.

## 1. Key and CSR

```bash
openssl req -new -newkey rsa:4096 -nodes -keyout private.key -out request.csr \
  -subj "/CN=Edwin Staging/O=Edwin Staging/C=PL/organizationIdentifier=EORIPL55000002"
```

The party id must be in the subject (`organizationIdentifier=EORI<CC><number>` or
`serialNumber=EU.EORI.<CC><number>`): the Participant Registry rejects `/connect/token` with
`unauthorized` for a certificate without it.

The Onboarding Portal prepends `EU.EORI.` to the id typed in: `PL55000002` becomes
`EU.EORI.PL55000002`, while `EORIPL55000002` becomes `EU.EORI.EORIPL55000002` (the SAGE staging
parties are registered that way). Everywhere below, use the party id exactly as the registry shows it.

## 2. Certificate

- Test: [iSHARE test CA (EJBCA)](https://ca7.isharetest.net:8442/ejbca/ra/enrollmakenewrequest.xhtml),
  enroll with `request.csr`, download the certificate with its chain as PEM, save it as `cert.pem`
- Production: an eIDAS e-seal from a trusted provider

The folder then holds `private.key`, `request.csr` and `cert.pem`.

## 3. PKCS#12 and full chain

```bash
openssl pkcs12 -export -inkey private.key -in cert.pem -out sage.p12 -name sage -passout pass:<password>
openssl pkcs12 -in sage.p12 -out fullchain.pem -nodes -passin pass:<password>
```

`fullchain.pem` holds the key and the whole chain. A `.p12` from a CA (not built as above) may use
RC2-40, which OpenSSL 3 reads only with `-legacy`.

Check that the key matches the certificate (both lines identical):

```bash
openssl x509 -in cert.pem -noout -pubkey | openssl sha256
openssl pkey -in private.key -pubout | openssl sha256
```

## 4. Where it goes

**Connector, federated catalog (own runtime):** upload `fullchain.pem` to the runtime's Vault.

```bash
export VAULT_ADDR="https://<vault>"
export VAULT_TOKEN="<token>"
python upload_private_key_to_vault.py --combined-file ./fullchain.pem --mount-point secret
```

and set the party id in the runtime's vars (`deployment/vars/...`):

```yaml
ISHARE_CLIENT_ID: EU.EORI.EORIPL55000002
ISHARE_PR_ISS: EU.EORI.EORIPL55000002
ISHARE_VAULT_KEY_SECRET: ishare-private-key
ISHARE_VAULT_CERT_SECRET: ishare-certificate-chain
```

**Participant of a virtual connector:** the participant uploads `sage.p12` (with its password) in
the dataspace portal, iSHARE identity section. The hub stores it in the virtual connector's Vault;
the same upload replaces an expiring certificate. Fill in the party id field: without it the hub
takes the bare `organizationIdentifier` (`EORIPL55000003`), which the registry does not know.

`*.pem` is git-ignored here; never commit keys or `.p12` files.
