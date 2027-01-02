"""The credentials that exist in this data space and who issues them. One hub serves one data space, so this is its
only list: the hub decides by it what it issues and shows, the portal renders it, others read GET /dataspace/credentials.
"""
from typing import Literal, Optional

from api.core.settings import OnboardingSettings, ProjectSettings, VerifiableCredentialsSettings
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MEMBERSHIP_CREDENTIAL = "MembershipCredential"
DATAPROCESSOR_CREDENTIAL = "DataProcessorCredential"
FEDERATED_CATALOG_CREDENTIAL = "FederatedCatalogCredential"
ISHARE_MEMBERSHIP_CREDENTIAL = "TrustedParticipantCredential"

HUB_FORMAT = "VC1_0_JWT"
ISSUER_FORMAT = "VC2_0_JOSE"

# ISO 3166-1 alpha-2; EU is its exceptionally reserved code for the European Union.
REGIONS = ["EU", *(
    "AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ "
    "CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO "
    "FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE "
    "JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO "
    "MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW "
    "PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM "
    "TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW").split()]

# Purposes of the W3C Data Privacy Vocabulary; it has no purpose for education.
PURPOSES = [f"https://w3id.org/dpv#{term}" for term in (
    "ScientificResearch", "AcademicResearch", "CommercialResearch", "NonCommercialResearch", "ResearchAndDevelopment",
    "CommercialPurpose", "NonCommercialPurpose", "PublicBenefit")]

DEFAULT_REGION = REGIONS[0]
DEFAULT_PURPOSE = PURPOSES[0]


HUB_CREDENTIALS = (MEMBERSHIP_CREDENTIAL, DATAPROCESSOR_CREDENTIAL, FEDERATED_CATALOG_CREDENTIAL)
Holder = Literal["participant", "federated-catalog"]
EVERYONE: list[Holder] = ["participant", "federated-catalog"]
DID = r"^did:[a-z0-9]+:\S+$"
IRI = r"^[a-z][a-z0-9+.-]*:\S+$"


def hub_schema_url(credential_type: str) -> str:
    return f"{ProjectSettings.app_url.rstrip('/')}/api/v1/schemas/{credential_type}"


class DataspaceCredential(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    type: str = Field(..., pattern=r"^[A-Za-z][A-Za-z0-9]*$", max_length=100)
    issuer: str = Field(..., pattern=DID, max_length=500)
    holders: list[Holder] = Field(["participant"], min_length=1, max_length=2)
    # also the credential's id in the issuer's metadata, by which the Identity Hub orders it
    schema_url: Optional[str] = Field(None, alias="schemaUrl", pattern=IRI, max_length=500)

    @model_validator(mode="before")
    @classmethod
    def _single_holder(cls, data):
        """Descriptions saved before a credential could have several holders; the catalog got participants' credentials too."""
        if isinstance(data, dict) and "holder" in data and "holders" not in data:
            return {**data, "holders": EVERYONE if data["holder"] == "participant" else [data["holder"]]}
        return data

    @property
    def issued_by_hub(self) -> bool:
        return self.issuer == VerifiableCredentialsSettings.vc_issuer_did

    def to_dict(self) -> dict:
        return {
            **self.model_dump(by_alias=True),
            "issued_by": "hub" if self.issued_by_hub else "issuer",
            "format": HUB_FORMAT if self.issued_by_hub else ISSUER_FORMAT,
            # values the holder declares when requesting it
            "claims": {"region": REGIONS, "purpose": PURPOSES} if self.type == DATAPROCESSOR_CREDENTIAL else {},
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
            if credential.type == FEDERATED_CATALOG_CREDENTIAL and "participant" in credential.holders:
                raise ValueError(f"participants cannot hold {credential.type}: it opens every offer, whatever its access policy")
            if not credential.issued_by_hub and not credential.schema_url:
                raise ValueError(f"{credential.type} needs schemaUrl: the credential's id at its issuer")
        return self

    def held_by(self, holder: Holder) -> dict[str, DataspaceCredential]:
        """What this holder can have here, by type, in display order."""
        return {c.type: c for c in self.credentials if holder in c.holders}

    def hub_types_for(self, holder: Holder) -> list[str]:
        """What the hub itself issues to this holder."""
        return [t for t, c in self.held_by(holder).items() if c.issued_by_hub]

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

    # Connectors ask the catalog, like any requester, for the membership and the DataProcessorCredential and answer 401 without them.
    membership = [
        ishare_credential(ISHARE_MEMBERSHIP_CREDENTIAL, "trusted-participant").model_copy(update={"holders": EVERYONE}),
        ishare_credential("PartyIdCredential", "party-id"),
        ishare_credential("FrameworkComplianceCredential", "framework-compliance"),
    ] if OnboardingSettings.ishare else [DataspaceCredential(type=MEMBERSHIP_CREDENTIAL, issuer=hub, holders=EVERYONE)]
    return DataspaceDescription(credentials=[
        *membership,
        DataspaceCredential(type=DATAPROCESSOR_CREDENTIAL, issuer=hub, holders=EVERYONE),
        DataspaceCredential(type=FEDERATED_CATALOG_CREDENTIAL, issuer=hub, holders=["federated-catalog"]),
    ])
