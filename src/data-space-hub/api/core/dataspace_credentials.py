"""The credentials that exist in this data space and who issues them. One hub serves one data space, so this is its
only list: the hub decides by it what it issues and shows, the portal renders it, others read GET /dataspace/credentials.
"""
from typing import Literal, Optional

from api.core.settings import OnboardingSettings, ProjectSettings, VerifiableCredentialsSettings
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MEMBERSHIP_CREDENTIAL = "MembershipCredential"
FEDERATED_CATALOG_CREDENTIAL = "FederatedCatalogCredential"
ISHARE_MEMBERSHIP_CREDENTIAL = "TrustedParticipantCredential"

HUB_FORMAT = "VC1_0_JWT"
ISSUER_FORMAT = "VC2_0_JOSE"

HUB_CREDENTIALS = (MEMBERSHIP_CREDENTIAL, FEDERATED_CATALOG_CREDENTIAL)
DID = r"^did:[a-z0-9]+:\S+$"
IRI = r"^[a-z][a-z0-9+.-]*:\S+$"


def hub_schema_url(credential_type: str) -> str:
    return f"{ProjectSettings.app_url.rstrip('/')}/api/v1/schemas/{credential_type}"


class DataspaceCredential(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    type: str = Field(..., pattern=r"^[A-Za-z][A-Za-z0-9]*$", max_length=100)
    issuer: str = Field(..., pattern=DID, max_length=500)
    holder: Literal["participant", "federated-catalog"] = "participant"
    # also the credential's id in the issuer's metadata, by which the Identity Hub orders it
    schema_url: Optional[str] = Field(None, alias="schemaUrl", pattern=IRI, max_length=500)

    @property
    def issued_by_hub(self) -> bool:
        return self.issuer == VerifiableCredentialsSettings.vc_issuer_did

    def to_dict(self) -> dict:
        return {
            **self.model_dump(by_alias=True),
            "issued_by": "hub" if self.issued_by_hub else "issuer",
            "format": HUB_FORMAT if self.issued_by_hub else ISSUER_FORMAT,
        }


class DataspaceDescription(BaseModel):
    """What the members of the data space agree on. The admin edits it; connectors import it."""
    model_config = ConfigDict(populate_by_name=True)

    dataspace_id: Optional[str] = Field(None, alias="dataspaceId", pattern=IRI, max_length=500, description="Id of the data space in credentials")
    catalog_role: Optional[str] = Field(None, alias="catalogRole", pattern=IRI, max_length=500, description="Role type that makes a participant the Federated Catalog")
    credentials: list[DataspaceCredential] = Field(..., min_length=1, max_length=50)

    @field_validator("dataspace_id", "catalog_role", mode="before")
    @classmethod
    def _empty_is_unset(cls, v):
        return (v.strip() or None) if isinstance(v, str) else v

    @model_validator(mode="after")
    def _credentials_can_be_issued(self):
        types = [c.type for c in self.credentials]
        twice = sorted({t for t in types if types.count(t) > 1})
        if twice:
            raise ValueError(f"listed twice: {', '.join(twice)}")
        for credential in self.credentials:
            if credential.issued_by_hub and credential.type not in HUB_CREDENTIALS:
                raise ValueError(f"the hub does not issue {credential.type}, name its issuer")
            if not credential.issued_by_hub and credential.holder == "participant" and not credential.schema_url:
                raise ValueError(f"{credential.type} needs schemaUrl: the credential's id at its issuer")
        return self

    def participant_credentials(self) -> dict[str, DataspaceCredential]:
        """What a participant can hold here, by type, in display order."""
        return {c.type: c for c in self.credentials if c.holder == "participant"}

    def trusted_issuers(self) -> list[dict]:
        issuers: dict[str, dict] = {}
        for c in self.credentials:
            issuer = issuers.setdefault(c.issuer, {"id": c.issuer, "supportedTypes": [], "schemaUrls": {}})
            issuer["supportedTypes"].append(c.type)
            if schema_url := c.schema_url or (hub_schema_url(c.type) if c.issued_by_hub else None):
                issuer["schemaUrls"][c.type] = schema_url
        return list(issuers.values())

    def to_public(self) -> dict:
        """The connectors' import reads dataspaceId, catalogRole and trustedIssuers, the portal the credentials."""
        return {
            "dataspaceId": self.dataspace_id,
            "catalogRole": self.catalog_role,
            "trustedIssuers": self.trusted_issuers(),
            "credentials": [c.to_dict() for c in self.credentials],
        }


def default_description() -> DataspaceDescription:
    """The description until the admin changes it."""
    hub, ishare = VerifiableCredentialsSettings.vc_issuer_did, VerifiableCredentialsSettings.ishare_issuer_did

    def ishare_credential(credential_type: str, schema: str) -> DataspaceCredential:
        return DataspaceCredential(type=credential_type, issuer=ishare, schema_url=f"https://schemas.ishare.eu/v3/{schema}/schema.json")

    membership = [
        ishare_credential(ISHARE_MEMBERSHIP_CREDENTIAL, "trusted-participant"),
        ishare_credential("PartyIdCredential", "party-id"),
        ishare_credential("FrameworkComplianceCredential", "framework-compliance"),
    ] if OnboardingSettings.ishare else [DataspaceCredential(type=MEMBERSHIP_CREDENTIAL, issuer=hub)]
    return DataspaceDescription(credentials=[
        *membership,
        DataspaceCredential(type=FEDERATED_CATALOG_CREDENTIAL, issuer=hub, holder="federated-catalog"),
    ])
