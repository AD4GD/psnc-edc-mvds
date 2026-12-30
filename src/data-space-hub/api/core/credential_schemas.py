"""JSON Schemas of the credentials the hub issues, by which providers build policies on their claims.

The credentials do not name them in `credentialSchema`: EDC would then validate each one against its schema.
"""
from api.core.dataspace_credentials import (
    DATAPROCESSOR_CREDENTIAL,
    FEDERATED_CATALOG_CREDENTIAL,
    HUB_CREDENTIALS,
    MEMBERSHIP_CREDENTIAL,
    PURPOSES,
    REGIONS,
    hub_schema_url,
)

_MEMBERSHIP_CLAIMS = {
    "membershipType": {"type": "string", "enum": ["FullMember"]},
    "name": {"type": "string", "description": "Short name of the organization"},
    "legalName": {"type": "string", "description": "Full legal name of the organization"},
    "vatNumber": {"type": "string"},
    "contact": {"type": "string", "description": "Contact e-mail"},
    "since": {"type": "string", "format": "date-time", "description": "Member since"},
    "country": {"type": "string", "description": "Country of the organization's address"},
}

_CLAIMS = {
    MEMBERSHIP_CREDENTIAL: (_MEMBERSHIP_CLAIMS, ["membershipType", "name", "since"]),
    FEDERATED_CATALOG_CREDENTIAL: (_MEMBERSHIP_CLAIMS, ["membershipType", "name", "since"]),
    DATAPROCESSOR_CREDENTIAL: ({
        "region": {"type": "string", "enum": REGIONS, "description": "ISO 3166-1 alpha-2 code or EU, declared by the holder"},
        "purpose": {"type": "string", "enum": PURPOSES, "description": "W3C DPV purpose, declared by the holder"},
        "contractVersion": {"type": "string"},
        "level": {"type": "string", "enum": ["processing"]},
    }, ["region", "purpose", "contractVersion", "level"]),
}
assert _CLAIMS.keys() == set(HUB_CREDENTIALS)


def credential_schema(credential_type: str) -> dict | None:
    if credential_type not in _CLAIMS:
        return None
    claims, required = _CLAIMS[credential_type]
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": hub_schema_url(credential_type),
        "title": credential_type,
        "type": "object",
        "properties": {
            "credentialSubject": {
                "type": "object",
                "properties": {"id": {"type": "string", "description": "DID of the holder"}, **claims},
                "required": ["id", *required],
            },
        },
        "required": ["credentialSubject"],
    }
