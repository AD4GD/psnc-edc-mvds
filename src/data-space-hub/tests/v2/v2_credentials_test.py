"""Credentials of API v2: status lists, schema checks and vc+jwt signing (core 10.3, 10.6)."""
import base64
import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from api.services.clients import vault_service
from api.v2.credentials import status_list, validation, vc_jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

ISSUER = "did:web:hub.ceads.example"
LIST = "https://hub.ceads.example/api/v2/status-lists/1"
FROM = datetime(2027, 1, 15, 9, 0, tzinfo=timezone.utc)
UNTIL = FROM + timedelta(days=365)


def b64url_decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def membership_subject(**claims) -> dict:
    return {
        "id": "did:web:connector.greenfields.example",
        "legalName": "Green Fields Sp. z o.o.",
        "legalIdentifier": {"type": "vat", "value": "PL5260250274"},
        "country": "PL",
        "dataSpace": "ceads",
        "profileVersion": "0.2",
        "assuranceLevel": "basic",
        **claims,
    }


def both_entries(index: int = 7) -> list[dict]:
    return [status_list.entry(LIST, "revocation", index), status_list.entry(f"{LIST[:-1]}2", "suspension", index)]


class LocalSigner:
    def __init__(self):
        self.key = Ed25519PrivateKey.generate()

    def current_key(self) -> vc_jwt.SigningKey:
        return vc_jwt.SigningKey(version=3, kid=f"{ISSUER}#key-3")

    def sign(self, data: bytes, key: vc_jwt.SigningKey) -> bytes:
        return self.key.sign(data)


# ── Bitstring status list ─────────────────────────────────────────


def test_a_status_list_sets_the_bits_of_its_positions_from_the_left():
    encoded = status_list.encode({0, 9, 131071})
    bits = status_list.decode(encoded)

    assert encoded.startswith("u") and "=" not in encoded
    assert len(bits) == 16384
    assert bits[0] == 0x80 and bits[1] == 0x40 and bits[-1] == 0x01
    assert [p for p in (0, 1, 8, 9, 131070, 131071) if status_list.is_set(bits, p)] == [0, 9, 131071]


def test_the_specifications_example_of_an_empty_list_decodes():
    bits = status_list.decode("uH4sIAAAAAAAAA-3BMQEAAADCoPVPbQwfoAAAAAAAAAAAAAAAAAAAAIC3AYbSVKsAQAAA")

    assert bits == bytes(16384)


def test_a_status_list_has_at_least_the_minimum_size_and_only_positions_inside_it():
    with pytest.raises(ValueError):
        status_list.encode([], size=1024)
    with pytest.raises(ValueError):
        status_list.encode([131072])


def test_an_entry_and_a_status_list_credential_point_at_each_other():
    entry = status_list.entry(LIST, "suspension", 42)
    credential = status_list.status_list_credential(
        list_url=LIST, issuer_did=ISSUER, purpose="suspension", encoded_list=status_list.encode([42]), valid_from=FROM
    )

    assert entry == {
        "id": f"{LIST}#42",
        "type": "BitstringStatusListEntry",
        "statusPurpose": "suspension",
        "statusListIndex": "42",
        "statusListCredential": LIST,
    }
    assert credential["id"] == entry["statusListCredential"]
    assert credential["type"] == ["VerifiableCredential", "BitstringStatusListCredential"]
    assert credential["credentialSubject"]["statusPurpose"] == "suspension"
    assert status_list.is_set(status_list.decode(credential["credentialSubject"]["encodedList"]), 42)


# ── Schemas ───────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "credential_type, example",
    [
        ("MembershipCredential", "core/examples/membership-credential.json"),
        ("FederatedCatalogCredential", "core/examples/federated-catalog-credential.json"),
        ("DelegationCredential", "core/examples/delegation-credential.json"),
        ("AccessAuthorizationCredential", "core/examples/access-authorization-credential.json"),
        ("DataSharingInitiativeCredential", "ceads/examples/data-sharing-initiative-credential.json"),
    ],
)
def test_the_published_examples_pass_the_schemas(credential_type, example):
    validation.validate(json.loads((validation.schema_dir() / example).read_text(encoding="utf-8")), credential_type)


def authorization_subject(**claims) -> dict:
    return {
        "id": "did:web:connector.acme.example",
        "provider": "did:web:member-0412.dairy.example",
        "data": {"allOfferings": True},
        **claims,
    }


def test_an_access_authorization_takes_the_core_context():
    credential = vc_jwt.build(
        credential_type="AccessAuthorizationCredential",
        issuer_did=ISSUER,
        subject=authorization_subject(purpose="sustainability reporting"),
        valid_from=FROM,
        valid_until=FROM + timedelta(days=180),
        status=both_entries(),
    )

    assert credential["@context"] == ["https://www.w3.org/ns/credentials/v2", "https://w3id.org/psnc/credentials/v1"]
    assert credential["type"] == ["VerifiableCredential", "AccessAuthorizationCredential"]
    assert credential["credentialSubject"]["data"] == {"allOfferings": True}


@pytest.mark.parametrize(
    "credential_type, subject, fragment",
    [
        ("AccessAuthorizationCredential", authorization_subject(data={"offerings": ["herd-2026"], "allOfferings": True}), "data"),
        ("AccessAuthorizationCredential", authorization_subject(data={"category": "milk"}), "data"),
        ("AccessAuthorizationCredential", authorization_subject(onBehalfOf="member-7f3a91"), "Additional properties"),
        ("AccessAuthorizationCredential", {**authorization_subject(), "provider": "https://dairy.example"}, "provider"),
        (
            "DelegationCredential",
            {
                "id": "did:web:advisor.example",
                "delegator": "did:web:farm.example",
                "providers": ["did:web:machinery.example"],
                "data": {"category": "machine-telemetry"},
                "actions": ["read"],
            },
            "data",
        ),
    ],
)
def test_ptf_0_2_scopes_data_by_offerings_only(credential_type, subject, fragment):
    with pytest.raises(validation.InvalidCredential, match=fragment):
        vc_jwt.build(
            credential_type=credential_type,
            issuer_did=ISSUER,
            subject=subject,
            valid_from=FROM,
            valid_until=FROM + timedelta(days=180),
            status=both_entries(),
        )


def test_a_membership_credential_carries_one_status_entry_per_purpose():
    credential = vc_jwt.build(
        credential_type="MembershipCredential",
        issuer_did=ISSUER,
        subject=membership_subject(memberOf="did:web:dairy.example"),
        valid_from=FROM,
        valid_until=UNTIL,
        status=both_entries(),
    )

    assert credential["@context"] == ["https://www.w3.org/ns/credentials/v2", "https://w3id.org/psnc/credentials/v1"]
    assert credential["id"].startswith("urn:uuid:")
    assert credential["type"] == ["VerifiableCredential", "MembershipCredential"]
    assert (credential["validFrom"], credential["validUntil"]) == ("2027-01-15T09:00:00Z", "2028-01-15T09:00:00Z")
    assert [e["statusPurpose"] for e in credential["credentialStatus"]] == ["revocation", "suspension"]


def test_a_profile_credential_takes_the_profiles_context():
    credential = vc_jwt.build(
        credential_type="DataSharingInitiativeCredential",
        issuer_did=ISSUER,
        subject={"id": "did:web:dairy.example", "initiativeName": "Dairy Initiative", "scope": "national"},
        valid_from=FROM,
        valid_until=UNTIL,
        status=[status_list.entry(LIST, "revocation", 1)],
    )

    assert credential["@context"][-1] == "https://w3id.org/psnc/profiles/ceads/v1"
    assert credential["credentialStatus"]["statusPurpose"] == "revocation"


def test_the_catalogue_credential_is_also_a_membership_credential():
    credential = vc_jwt.build(
        credential_type="FederatedCatalogCredential",
        also_types=("MembershipCredential",),
        issuer_did=ISSUER,
        subject=membership_subject(id="did:web:catalogue.ceads.example", legalName="PCSS"),
        valid_from=FROM,
        valid_until=UNTIL,
        status=both_entries(),
    )

    assert credential["type"] == ["VerifiableCredential", "FederatedCatalogCredential", "MembershipCredential"]


@pytest.mark.parametrize(
    "change, fragment",
    [
        ({"subject": membership_subject(country="pl")}, "credentialSubject/country"),
        ({"subject": membership_subject(purpose="research")}, "Additional properties"),
        ({"subject": membership_subject(id="https://connector.example")}, "credentialSubject/id"),
        ({"status": [{**status_list.entry(LIST, "revocation", 1), "type": "StatusList2021Entry"}]}, "credentialStatus"),
        ({"issuer_did": "issuer.example"}, "issuer"),
        ({"valid_until": FROM}, "validity ends after it begins"),
    ],
)
def test_a_credential_that_breaks_its_schema_is_not_built(change, fragment):
    arguments = {
        "credential_type": "MembershipCredential",
        "issuer_did": ISSUER,
        "subject": membership_subject(),
        "valid_from": FROM,
        "valid_until": UNTIL,
        "status": both_entries(),
        **change,
    }

    with pytest.raises(validation.InvalidCredential, match=fragment):
        vc_jwt.build(**arguments)


def test_an_unknown_credential_type_is_refused():
    with pytest.raises(validation.InvalidCredential, match="No schema"):
        vc_jwt.build(
            credential_type="FarmerCredential", issuer_did=ISSUER, subject={}, valid_from=FROM, valid_until=UNTIL, status=both_entries()
        )


# ── Signing ───────────────────────────────────────────────────────


def membership() -> dict:
    return vc_jwt.build(
        credential_type="MembershipCredential",
        issuer_did=ISSUER,
        subject=membership_subject(),
        valid_from=FROM,
        valid_until=UNTIL,
        status=both_entries(),
    )


def test_a_signed_credential_is_a_vc_jwt_whose_payload_is_the_credential():
    signer = LocalSigner()
    credential = membership()

    issued = vc_jwt.sign(credential, signer, issued_at=FROM)

    header, payload, signature = issued.jwt.split(".")
    assert json.loads(b64url_decode(header)) == {"alg": "EdDSA", "typ": "vc+jwt", "cty": "vc", "kid": f"{ISSUER}#key-3"}
    claims = json.loads(b64url_decode(payload))
    assert {k: v for k, v in claims.items() if k in credential} == credential
    assert (claims["iss"], claims["sub"], claims["jti"]) == (ISSUER, "did:web:connector.greenfields.example", credential["id"])
    assert (claims["iat"], claims["nbf"], claims["exp"]) == (int(FROM.timestamp()), int(FROM.timestamp()), int(UNTIL.timestamp()))
    signer.key.public_key().verify(b64url_decode(signature), f"{header}.{payload}".encode())
    assert len(issued.sha256) == 64 and issued.kid == f"{ISSUER}#key-3"


def test_the_vault_signer_signs_with_the_key_version_named_in_the_kid():
    key_name = f"ptf-test-{uuid4().hex[:8]}"
    vault_service.transit.create_key(name=key_name, key_type="ed25519", mount_point=vault_service.transit_mount)
    signer = vc_jwt.VaultTransitSigner(ISSUER, key_name)

    first = vc_jwt.sign(membership(), signer, issued_at=FROM)
    vault_service.transit.rotate_key(name=key_name, mount_point=vault_service.transit_mount)
    second = vc_jwt.sign(membership(), signer, issued_at=FROM)

    keys = vault_service.transit.read_key(name=key_name, mount_point=vault_service.transit_mount)["data"]["keys"]
    for issued, version in ((first, "1"), (second, "2")):
        header, payload, signature = issued.jwt.split(".")
        assert json.loads(b64url_decode(header))["kid"] == f"{ISSUER}#key-{version}"
        public_key = Ed25519PublicKey.from_public_bytes(base64.b64decode(keys[version]["public_key"]))
        public_key.verify(b64url_decode(signature), f"{header}.{payload}".encode())
