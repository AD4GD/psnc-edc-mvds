# iShare Key Tools

Helper scripts for preparing and uploading iSHARE key and certificates to Vault.

## Files

- `upload_private_key_to_vault.py`  
  Parses a combined PEM file (private key + certificate chain) and stores:
  - Private key → Vault KV v2 `ishare-private-key` (`content` field)
  - Certificate chain → Vault KV v2 `ishare-certificate-chain` (`content` field)

- `requirements.txt`  
  Python dependencies (`hvac`).

## Requirements

- Python 3.10+
- `pip install -r requirements.txt`
- `openssl` in PATH

## Full workflow

### Step 1 — Obtain certificate and convert to PEM

The certificate can be obtained in two ways:

- **Test iSHARE CA** — via [EJBCA enrollment](https://ca7.isharetest.net:8442/ejbca/ra/enrollmakenewrequest.xhtml) (based on CSR)
- **Production eIDAS CA** — from a trusted certificate service provider

In both cases you receive a `.p12` file (PKCS#12) with a password. Convert to combined PEM (key + all certificates):

```bash
openssl pkcs12 -in cert.p12 -out combined.pem -nodes -legacy -password pass:password
```

> The `-legacy` flag is required for OpenSSL 3.x — P12 uses the deprecated RC2-40-CBC algorithm.

### Step 2 — Upload combined PEM to Vault

The script parses the file and stores two secrets in Vault KV v2:

```bash
export VAULT_ADDR="http://localhost:8200"
export VAULT_TOKEN="<token>"

python upload_private_key_to_vault.py \
  --combined-file ./combined.pem \
  --mount-point secret
```

With explicit parameters:

```bash
python upload_private_key_to_vault.py \
  --vault-url "http://localhost:8200" \
  --vault-token "<token>" \
  --combined-file ./combined.pem \
  --key-secret-path ishare-private-key \
  --cert-secret-path ishare-certificate-chain \
  --mount-point secret
```

After execution in Vault:

| Vault path | Field | Content |
|-----------|-------|---------|
| `ishare-private-key` | `content` | Private key in PEM format |
| `ishare-certificate-chain` | `content` | All certificates in PEM format (concatenated) |

### Step 3 — Connector configuration

In `configuration.properties`:

```properties
ishare.vault.key.secret=ishare-private-key
ishare.vault.cert.secret=ishare-certificate-chain
```
