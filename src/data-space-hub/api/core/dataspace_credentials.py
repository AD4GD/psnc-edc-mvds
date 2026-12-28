"""The credentials that exist in this data space, per onboarding profile. One hub serves one data space, so this is its
only list: the hub decides by it what it issues and shows, the portal renders it, others read GET /dataspace/credentials.
"""
from dataclasses import dataclass
from typing import Literal, Optional

from api.core.settings import OnboardingSettings, VerifiableCredentialsSettings

MEMBERSHIP_CREDENTIAL = "MembershipCredential"
DATAPROCESSOR_CREDENTIAL = "DataProcessorCredential"
FEDERATED_CATALOG_CREDENTIAL = "FederatedCatalogCredential"

HUB_FORMAT = "VC1_0_JWT"
ISHARE_FORMAT = "VC2_0_JOSE"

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


@dataclass(frozen=True)
class DataspaceCredential:
    type: str
    issued_by: Literal["hub", "ishare"]
    holder: Literal["participant", "federated-catalog"] = "participant"
    # iSHARE only: the credential object id in the issuer's /dcp/metadata.
    schema: Optional[str] = None

    @property
    def issuer(self) -> str:
        settings = VerifiableCredentialsSettings
        return settings.vc_issuer_did if self.issued_by == "hub" else settings.ishare_issuer_did

    def to_dict(self) -> dict:
        return {
            "type": self.type,
            "issuer": self.issuer,
            "issued_by": self.issued_by,
            "holder": self.holder,
            "format": HUB_FORMAT if self.issued_by == "hub" else ISHARE_FORMAT,
            "schema": self.schema,
            # values the holder declares when requesting it
            "claims": {"region": REGIONS, "purpose": PURPOSES} if self.type == DATAPROCESSOR_CREDENTIAL else {},
        }


CREDENTIALS_BY_PROFILE: dict[str, list[DataspaceCredential]] = {
    "default": [
        DataspaceCredential(MEMBERSHIP_CREDENTIAL, "hub"),
        DataspaceCredential(DATAPROCESSOR_CREDENTIAL, "hub"),
        DataspaceCredential(FEDERATED_CATALOG_CREDENTIAL, "hub", holder="federated-catalog"),
    ],
    "ishare": [
        DataspaceCredential("TrustedParticipantCredential", "ishare", schema="https://schemas.ishare.eu/v3/trusted-participant/schema.json"),
        DataspaceCredential("PartyIdCredential", "ishare", schema="https://schemas.ishare.eu/v3/party-id/schema.json"),
        DataspaceCredential("FrameworkComplianceCredential", "ishare", schema="https://schemas.ishare.eu/v3/framework-compliance/schema.json"),
        DataspaceCredential(DATAPROCESSOR_CREDENTIAL, "hub"),
        DataspaceCredential(FEDERATED_CATALOG_CREDENTIAL, "hub", holder="federated-catalog"),
    ],
}


def dataspace_credentials() -> list[DataspaceCredential]:
    return CREDENTIALS_BY_PROFILE[OnboardingSettings.mode]


def participant_credentials() -> dict[str, DataspaceCredential]:
    """What a participant can hold here, by type, in display order."""
    return {c.type: c for c in dataspace_credentials() if c.holder == "participant"}
