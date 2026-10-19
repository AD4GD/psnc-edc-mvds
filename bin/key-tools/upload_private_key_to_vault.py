#!/usr/bin/env python3
"""Parse combined PEM (private key + cert chain) and upload to Hashicorp Vault KV v2.

Reads a combined PEM file containing a private key and one or more certificates,
splits them, and writes two secrets in Vault:
  - ishare-private-key        → { "content": "<private key PEM>" }
  - ishare-certificate-chain  → { "content": "<all certs PEM concatenated>" }
"""

import argparse
import os
import re
import sys

import hvac


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Upload combined iSHARE PEM (private key + cert chain) to Vault KV v2."
    )
    parser.add_argument(
        "--vault-url",
        default=os.getenv("VAULT_ADDR"),
        help="Vault URL (default: VAULT_ADDR env var)",
    )
    parser.add_argument(
        "--vault-token",
        default=os.getenv("VAULT_TOKEN"),
        help="Vault token (default: VAULT_TOKEN env var)",
    )
    parser.add_argument(
        "--combined-file",
        required=True,
        help="Path to combined PEM file (private key + certificate chain)",
    )
    parser.add_argument(
        "--key-secret-path",
        default="ishare-private-key",
        help="KV path for private key (default: ishare-private-key)",
    )
    parser.add_argument(
        "--cert-secret-path",
        default="ishare-certificate-chain",
        help="KV path for certificate chain (default: ishare-certificate-chain)",
    )
    parser.add_argument(
        "--mount-point",
        default="secret",
        help="KV mount point (default: secret)",
    )
    return parser.parse_args()


def split_combined_pem(text: str):
    """Extract private key and all certificates from a combined PEM string.

    Iterates over all PEM blocks and classifies each as private key or
    certificate based on the header label.  Order-independent.
    Returns (private_key_pem | None, certs_pem | None).
    """
    keys: list[str] = []
    certs: list[str] = []

    for m in re.finditer(
        r"-----BEGIN\s+([A-Z][A-Za-z0-9 ]+?)-----\s*\r?\n"
        r"(.*?)"
        r"-----END\s+\1-----",
        text, re.DOTALL,
    ):
        label = m.group(1)
        block = m.group(0).strip()
        if 'PRIVATE KEY' in label:
            keys.append(block)
        elif 'CERTIFICATE' in label:
            certs.append(block)

    return (
        '\n\n'.join(keys) if keys else None,
        '\n\n'.join(certs) if certs else None,
    )


def vault_client(url: str, token: str) -> hvac.Client:
    client = hvac.Client(url=url, token=token)
    if not client.is_authenticated():
        print("ERROR: Vault authentication failed", file=sys.stderr)
        sys.exit(1)
    return client


def write_secret(client: hvac.Client, mount_point: str, path: str, content: str, label: str):
    try:
        client.secrets.kv.v2.create_or_update_secret(
            path=path,
            mount_point=mount_point,
            secret={"content": content},
        )
    except hvac.exceptions.InvalidPath as e:
        print(
            f"ERROR: Vault mount '{mount_point}' does not exist or is not KV v2.\n"
            f"Enable it first:\n\n"
            f"  curl -X POST -H 'X-Vault-Token: <token>' {client.url}/v1/sys/mounts/{mount_point} \\\n"
            f"    -d '{{\"type\":\"kv\",\"options\":{{\"version\":\"2\"}}}}'\n",
            file=sys.stderr,
        )
        sys.exit(1)

    print(f"Uploaded {label}")
    print(f"  Vault URL:    {client.url}")
    print(f"  Mount point:  {mount_point}")
    print(f"  Secret path:  {path}")
    print(f"  Field:        content")
    print()


def main() -> int:
    args = parse_args()

    if not args.vault_url:
        print("ERROR: --vault-url is required or set VAULT_ADDR", file=sys.stderr)
        return 1
    if not args.vault_token:
        print("ERROR: --vault-token is required or set VAULT_TOKEN", file=sys.stderr)
        return 1
    if not os.path.isfile(args.combined_file):
        print(f"ERROR: File not found: {args.combined_file}", file=sys.stderr)
        return 1

    with open(args.combined_file, "r", encoding="utf-8") as f:
        combined = f.read()

    private_key, certs_pem = split_combined_pem(combined)

    if not private_key:
        print("ERROR: No private key found in combined PEM file", file=sys.stderr)
        return 1
    if not certs_pem:
        print("ERROR: No certificates found in combined PEM file", file=sys.stderr)
        return 1

    client = vault_client(args.vault_url, args.vault_token)

    write_secret(client, args.mount_point, args.key_secret_path,
                 private_key, "private key")
    write_secret(client, args.mount_point, args.cert_secret_path,
                 certs_pem, "certificate chain")

    print("Done. Verify:")
    print(f"  vault kv get -mount={args.mount_point} -field=content {args.key_secret_path} | head -3")
    print(f"  vault kv get -mount={args.mount_point} -field=content {args.cert_secret_path} | head -3")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
