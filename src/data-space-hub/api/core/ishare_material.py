"""Parsing and validation of a participant's iSHARE signing material.

A tenant of the virtual connector is its own iSHARE party: the Participant Registry
binds the party id to the signing certificate (it checks ``client_id`` against the
leaf certificate's subject ``serialNumber``), so every tenant needs its own CA-issued
key and certificate. iSHARE certificates are issued to a legal entity and cannot be
generated for the tenant, so the participant supplies them - as a PEM pair or as the
PKCS#12 bundle most iSHARE CAs hand out.

Everything that can be checked here is checked here: a mismatch that slips through
surfaces at runtime as an opaque ``invalid_client`` from the registry.
"""
from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass
from datetime import datetime, timezone

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID

MIN_RSA_KEY_BITS = 2048


class IShareMaterialError(ValueError):
    """The supplied key/certificate cannot be used as an iSHARE identity."""


@dataclass(frozen=True)
class IShareMaterial:
    """Normalised material, ready for the vault, plus what the portal displays."""

    client_id: str
    private_key_pem: str
    certificate_chain_pem: str
    subject: str
    serial_number_attribute: str | None
    not_before: datetime
    not_after: datetime
    fingerprint_sha256: str
    chain_length: int


def parse(
    *,
    client_id: str | None = None,
    certificate_chain_pem: str | None = None,
    private_key_pem: str | None = None,
    private_key_password: str | None = None,
    pkcs12_base64: str | None = None,
    pkcs12_password: str | None = None,
) -> IShareMaterial:
    """Validate the material and return it normalised, with the party id resolved.

    `client_id` is optional: the party id is the leaf certificate's subject serialNumber,
    which is what the registry compares against anyway, or the organizationIdentifier that
    eIDAS-style certificates carry instead. Passing one turns it into a check against the
    serialNumber, and overrides the organizationIdentifier.
    """
    if pkcs12_base64:
        key, chain = _load_pkcs12(pkcs12_base64, pkcs12_password)
    elif certificate_chain_pem and private_key_pem:
        key = _load_private_key(private_key_pem, private_key_password)
        chain = _load_certificates(certificate_chain_pem)
    else:
        raise IShareMaterialError(
            "Provide either a PKCS#12 bundle or both a certificate chain and a private key."
        )

    if not isinstance(key, RSAPrivateKey):
        raise IShareMaterialError("iSHARE requires an RSA key (the client assertion is signed with RS256).")
    if key.key_size < MIN_RSA_KEY_BITS:
        raise IShareMaterialError(f"RSA key is {key.key_size} bits; at least {MIN_RSA_KEY_BITS} are required.")

    leaf, ordered = _order_leaf_first(chain, key)
    _assert_currently_valid(leaf)
    serial_attribute = _subject_serial_number(leaf)
    resolved_client_id = _resolve_client_id(
        client_id, serial_attribute, _subject_attribute(leaf, NameOID.ORGANIZATION_IDENTIFIER)
    )

    return IShareMaterial(
        client_id=resolved_client_id,
        private_key_pem=key.private_bytes(
            encoding=serialization.Encoding.PEM,
            # The connector parses the key with PKCS8EncodedKeySpec, so a PKCS#1
            # ("BEGIN RSA PRIVATE KEY") upload has to be re-encoded, not passed through.
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        ).decode(),
        certificate_chain_pem="".join(
            c.public_bytes(serialization.Encoding.PEM).decode() for c in ordered
        ),
        subject=leaf.subject.rfc4514_string(),
        serial_number_attribute=serial_attribute,
        not_before=leaf.not_valid_before_utc,
        not_after=leaf.not_valid_after_utc,
        fingerprint_sha256=leaf.fingerprint(hashes.SHA256()).hex(),
        chain_length=len(ordered),
    )


@dataclass(frozen=True)
class CertificateInfo:
    """What a stored certificate says about itself, for display."""

    subject: str
    party_id: str | None
    not_after: datetime


def describe(certificate_chain_pem: str) -> CertificateInfo:
    """Read back a chain already in the vault. Raises `IShareMaterialError` if unreadable."""
    leaf = _load_certificates(certificate_chain_pem)[0]
    return CertificateInfo(
        subject=leaf.subject.rfc4514_string(),
        party_id=_subject_serial_number(leaf),
        not_after=leaf.not_valid_after_utc,
    )


def _resolve_client_id(
    declared: str | None, from_certificate: str | None, organization_identifier: str | None = None
) -> str:
    """The party id, preferring the certificate's serialNumber: it is the copy the registry verifies.

    Without one the organizationIdentifier is used, but a declared id beats it: the registry
    may spell the party id differently from the certificate.
    """
    if from_certificate is None:
        resolved = declared or organization_identifier
        if resolved:
            return resolved
        raise IShareMaterialError(
            "The certificate carries no subject serialNumber or organizationIdentifier, so the iSHARE "
            "party id cannot be read from it - enter the party id as registered in the Participant Registry."
        )
    if declared and declared != from_certificate:
        raise IShareMaterialError(
            f"The certificate identifies party '{from_certificate}', not '{declared}'. The Participant "
            "Registry checks client_id against the certificate's subject serialNumber, so the two must match."
        )
    return from_certificate


def _load_pkcs12(bundle_base64: str, password: str | None):
    try:
        raw = base64.b64decode(bundle_base64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise IShareMaterialError(f"The PKCS#12 bundle is not valid base64: {exc}")
    try:
        key, cert, extra = pkcs12.load_key_and_certificates(
            raw, password.encode() if password else None
        )
    except Exception as exc:  # pylint: disable=W0718
        raise IShareMaterialError(
            f"Could not open the PKCS#12 bundle (wrong password, or not a .p12/.pfx file): {exc}"
        )
    if key is None:
        raise IShareMaterialError("The PKCS#12 bundle contains no private key.")
    if cert is None:
        raise IShareMaterialError("The PKCS#12 bundle contains no certificate.")
    return key, [cert, *(extra or [])]


def _load_private_key(pem: str, password: str | None):
    try:
        return serialization.load_pem_private_key(
            pem.encode(), password.encode() if password else None
        )
    except Exception as exc:  # pylint: disable=W0718
        raise IShareMaterialError(f"Could not read the private key: {exc}")


def _load_certificates(pem: str) -> list[x509.Certificate]:
    try:
        certs = x509.load_pem_x509_certificates(pem.encode())
    except Exception as exc:  # pylint: disable=W0718
        raise IShareMaterialError(f"Could not read the certificate chain: {exc}")
    if not certs:
        raise IShareMaterialError("No PEM certificate found in the certificate chain.")
    return certs


def _order_leaf_first(chain: list[x509.Certificate], key) -> tuple[x509.Certificate, list[x509.Certificate]]:
    """The x5c header is leaf-first; a chain pasted root-first is reordered rather than rejected."""
    own = _public_key_der(key.public_key())
    for index, cert in enumerate(chain):
        if _public_key_der(cert.public_key()) == own:
            return cert, [cert, *chain[:index], *chain[index + 1:]]
    raise IShareMaterialError(
        "None of the certificates matches the private key - they are not from the same issuance."
    )


def _public_key_der(public_key) -> bytes:
    return public_key.public_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )


def _assert_currently_valid(cert: x509.Certificate) -> None:
    now = datetime.now(timezone.utc)
    if cert.not_valid_after_utc < now:
        raise IShareMaterialError(f"The certificate expired on {cert.not_valid_after_utc:%Y-%m-%d}.")
    if cert.not_valid_before_utc > now:
        raise IShareMaterialError(f"The certificate is not valid before {cert.not_valid_before_utc:%Y-%m-%d}.")


def _subject_serial_number(cert: x509.Certificate) -> str | None:
    """The party id iSHARE carries in the subject DN. Absent in some test certificates,
    in which case the registry has the final word and the upload is let through."""
    return _subject_attribute(cert, NameOID.SERIAL_NUMBER)


def _subject_attribute(cert: x509.Certificate, oid) -> str | None:
    values = cert.subject.get_attributes_for_oid(oid)
    return str(values[0].value).strip() if values else None
