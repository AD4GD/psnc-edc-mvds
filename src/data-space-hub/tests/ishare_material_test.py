"""Tests for parsing the iSHARE key/certificate a participant uploads."""

import base64
from datetime import datetime, timedelta, timezone

import pytest
from api.core.ishare_material import IShareMaterialError, describe, parse
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID

PARTY = "EU.EORI.PL0000000002"


def _key(bits=2048):
    return rsa.generate_private_key(public_exponent=65537, key_size=bits)


def _cert(key, *, party=PARTY, issuer_key=None, cn="Acme", not_before=None, not_after=None, serial=True, org_id=None):
    attrs = [x509.NameAttribute(NameOID.COMMON_NAME, cn)]
    if serial:
        attrs.append(x509.NameAttribute(NameOID.SERIAL_NUMBER, party))
    if org_id:
        attrs.append(x509.NameAttribute(NameOID.ORGANIZATION_IDENTIFIER, org_id))
    subject = x509.Name(attrs)
    issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Test CA")])
    now = datetime.now(timezone.utc)
    return (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(not_before or now - timedelta(days=1))
        .not_valid_after(not_after or now + timedelta(days=365))
        .sign(issuer_key or key, hashes.SHA256())
    )


def _pem(cert):
    return cert.public_bytes(serialization.Encoding.PEM).decode()


def _key_pem(key, fmt=serialization.PrivateFormat.PKCS8, password=None):
    encryption = (
        serialization.BestAvailableEncryption(password.encode())
        if password
        else serialization.NoEncryption()
    )
    return key.private_bytes(serialization.Encoding.PEM, fmt, encryption).decode()


@pytest.mark.unit
class TestIShareMaterial:
    def test_pem_pair(self):
        key = _key()
        material = parse(
            client_id=PARTY,
            certificate_chain_pem=_pem(_cert(key)),
            private_key_pem=_key_pem(key),
        )
        assert material.serial_number_attribute == PARTY
        assert material.chain_length == 1
        assert "BEGIN PRIVATE KEY" in material.private_key_pem

    def test_party_id_is_read_from_the_certificate(self):
        """Nobody types the EORI: it is the subject serialNumber the registry verifies."""
        key = _key()
        material = parse(
            certificate_chain_pem=_pem(_cert(key)),
            private_key_pem=_key_pem(key),
        )
        assert material.client_id == PARTY

    def test_pkcs1_key_is_reencoded_as_pkcs8(self):
        """The connector parses with PKCS8EncodedKeySpec, so a PKCS#1 upload must be converted."""
        key = _key()
        pkcs1 = _key_pem(key, fmt=serialization.PrivateFormat.TraditionalOpenSSL)
        assert "BEGIN RSA PRIVATE KEY" in pkcs1
        material = parse(client_id=PARTY, certificate_chain_pem=_pem(_cert(key)), private_key_pem=pkcs1)
        assert material.private_key_pem.startswith("-----BEGIN PRIVATE KEY-----")

    def test_encrypted_key_needs_its_password(self):
        key = _key()
        encrypted = _key_pem(key, password="s3cret")
        with pytest.raises(IShareMaterialError):
            parse(client_id=PARTY, certificate_chain_pem=_pem(_cert(key)), private_key_pem=encrypted)
        material = parse(
            client_id=PARTY,
            certificate_chain_pem=_pem(_cert(key)),
            private_key_pem=encrypted,
            private_key_password="s3cret",
        )
        assert material.serial_number_attribute == PARTY

    def test_pkcs12_bundle(self):
        key = _key()
        ca_key = _key()
        ca = _cert(ca_key, cn="Test CA", serial=False)
        leaf = _cert(key, issuer_key=ca_key)
        bundle = pkcs12.serialize_key_and_certificates(
            b"acme", key, leaf, [ca], serialization.BestAvailableEncryption(b"pw")
        )
        material = parse(
            client_id=PARTY,
            pkcs12_base64=base64.b64encode(bundle).decode(),
            pkcs12_password="pw",
        )
        assert material.chain_length == 2
        assert material.certificate_chain_pem.index(_pem(leaf)) == 0

    def test_chain_is_reordered_leaf_first(self):
        """x5c is leaf-first; a chain pasted the other way round is fixed, not rejected."""
        key = _key()
        ca_key = _key()
        ca = _cert(ca_key, cn="Test CA", serial=False)
        leaf = _cert(key, issuer_key=ca_key)
        material = parse(
            client_id=PARTY,
            certificate_chain_pem=_pem(ca) + _pem(leaf),
            private_key_pem=_key_pem(key),
        )
        assert material.certificate_chain_pem.startswith(_pem(leaf))

    def test_party_id_must_match_certificate_serial_number(self):
        key = _key()
        with pytest.raises(IShareMaterialError, match="EU.EORI.PL0000000002"):
            parse(
                client_id="EU.EORI.PL9999999999",
                certificate_chain_pem=_pem(_cert(key)),
                private_key_pem=_key_pem(key),
            )

    def test_certificate_without_serial_number_falls_back_to_the_given_party_id(self):
        key = _key()
        material = parse(
            client_id=PARTY,
            certificate_chain_pem=_pem(_cert(key, serial=False)),
            private_key_pem=_key_pem(key),
        )
        assert material.serial_number_attribute is None
        assert material.client_id == PARTY

    def test_certificate_without_serial_number_and_no_party_id_is_rejected(self):
        key = _key()
        with pytest.raises(IShareMaterialError, match="no subject serialNumber"):
            parse(
                certificate_chain_pem=_pem(_cert(key, serial=False)),
                private_key_pem=_key_pem(key),
            )

    def test_organization_identifier_is_the_party_id_when_there_is_no_serial_number(self):
        """eIDAS-style certificates identify the organisation this way instead."""
        key = _key()
        material = parse(
            certificate_chain_pem=_pem(_cert(key, serial=False, org_id="EORIES123412340")),
            private_key_pem=_key_pem(key),
        )
        assert material.serial_number_attribute is None
        assert material.client_id == "EORIES123412340"

    def test_declared_party_id_beats_organization_identifier(self):
        """The registry may spell the id differently from the certificate."""
        key = _key()
        material = parse(
            client_id="EU.EORI.ES123412340",
            certificate_chain_pem=_pem(_cert(key, serial=False, org_id="EORIES123412340")),
            private_key_pem=_key_pem(key),
        )
        assert material.client_id == "EU.EORI.ES123412340"

    def test_serial_number_beats_organization_identifier(self):
        key = _key()
        material = parse(
            certificate_chain_pem=_pem(_cert(key, org_id="EORIES123412340")),
            private_key_pem=_key_pem(key),
        )
        assert material.client_id == PARTY

    def test_describe_leaves_the_party_id_to_the_stored_config_when_only_organization_identifier_exists(self):
        """The registered id lives in the participant context config; the certificate's spelling must not shadow it."""
        key = _key()
        assert describe(_pem(_cert(key, serial=False, org_id="EORIES123412340"))).party_id is None

    def test_key_must_belong_to_the_certificate(self):
        with pytest.raises(IShareMaterialError, match="same issuance"):
            parse(
                client_id=PARTY,
                certificate_chain_pem=_pem(_cert(_key())),
                private_key_pem=_key_pem(_key()),
            )

    def test_expired_certificate_is_rejected(self):
        key = _key()
        now = datetime.now(timezone.utc)
        expired = _cert(key, not_before=now - timedelta(days=400), not_after=now - timedelta(days=1))
        with pytest.raises(IShareMaterialError, match="expired"):
            parse(client_id=PARTY, certificate_chain_pem=_pem(expired), private_key_pem=_key_pem(key))

    def test_non_rsa_key_is_rejected(self):
        key = ec.generate_private_key(ec.SECP256R1())
        with pytest.raises(IShareMaterialError, match="RSA"):
            parse(client_id=PARTY, certificate_chain_pem=_pem(_cert(key)), private_key_pem=_key_pem(key))

    def test_short_rsa_key_is_rejected(self):
        key = _key(bits=1024)
        with pytest.raises(IShareMaterialError, match="2048"):
            parse(client_id=PARTY, certificate_chain_pem=_pem(_cert(key)), private_key_pem=_key_pem(key))

    def test_material_is_required(self):
        with pytest.raises(IShareMaterialError):
            parse(client_id=PARTY)

    def test_describe_reads_back_a_stored_chain(self):
        """The portal card is rendered from this, not from anything the hub stored."""
        key = _key()
        leaf = _cert(key)
        info = describe(_pem(leaf))
        assert info.party_id == PARTY
        assert "Acme" in info.subject
        assert info.not_after == leaf.not_valid_after_utc

    def test_describe_rejects_a_non_certificate(self):
        with pytest.raises(IShareMaterialError):
            describe("not a certificate")
