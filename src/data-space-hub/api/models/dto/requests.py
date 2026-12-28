from typing import Any, Dict, List, Literal, Optional

import re

from api.core.dataspace_credentials import PURPOSES, REGIONS, participant_credentials
from pydantic import AnyHttpUrl, BaseModel, EmailStr, Field, field_validator, model_validator

CredentialType = Literal["MembershipCredential", "DataProcessorCredential"]
# FederatedCatalogCredential is issued to the Federated Catalog only, so participant requests use CredentialType
IssuableCredentialType = Literal["MembershipCredential", "DataProcessorCredential", "FederatedCatalogCredential"]


class LocationRequest(BaseModel):
    """Request model for creating or updating a location."""

    country: Optional[str] = Field(..., max_length=2)  # ISO_CODE 3166 alpha_2 - pycountry
    city: Optional[str] = Field(..., max_length=100)
    postal_code: Optional[str] = Field(..., max_length=20)
    street: str = Field(..., max_length=200)
    building_number: Optional[str] = Field(..., max_length=20)

class ConnectorRequest(BaseModel):
    did: str = Field(..., description="Participant DID")
    name: Optional[str] = Field(None, description="Participant connector name")
    protocol_url: AnyHttpUrl = Field(..., description="Participant connector protocol URL")

class ConnectorCreateRequest(BaseModel):
    """Request model for registering a participant-owned connector (a connector carries its own identity)."""
    name: str = Field(..., max_length=255, description="Connector display name")
    did: str = Field(..., description="DID of the connector")
    participant_context_id: Optional[str] = Field(
        None,
        description="Identity Hub participant context ID. Defaults to the last segment of the DID when omitted.",
    )
    dsp_url: Optional[AnyHttpUrl] = Field(None, description="Connector DSP protocol URL (required only when visible_in_catalog)")
    identity_hub_url: Optional[str] = Field(None, description="Identity Hub identity API URL (informational, pre-fills the push dialog)")
    visible_in_catalog: bool = Field(False, description="Whether the connector is registered in the Federated Catalog")

    @model_validator(mode="after")
    def _defaults_and_checks(self):
        if not self.participant_context_id and self.did:
            from api.core.identifiers import derive_participant_context_id
            self.participant_context_id = derive_participant_context_id(self.did)
        if self.visible_in_catalog and not self.dsp_url:
            raise ValueError("dsp_url is required when the connector is visible in the Federated Catalog")
        return self


class ConnectorUpdateRequest(BaseModel):
    """Partial update of a participant-owned connector."""
    name: Optional[str] = Field(None, max_length=255, description="Connector display name")
    did: Optional[str] = Field(None, description="DID of the connector")
    participant_context_id: Optional[str] = Field(None, description="Participant context ID used in the Identity Hub")
    dsp_url: Optional[AnyHttpUrl] = Field(None, description="Connector DSP protocol URL")
    identity_hub_url: Optional[str] = Field(None, description="Identity Hub identity API URL (informational, pre-fills the push dialog)")
    visible_in_catalog: Optional[bool] = Field(None, description="Whether the connector is registered in the Federated Catalog")


class IShareIdentityRequest(BaseModel):
    """The participant's own iSHARE party id and the CA-issued material that proves it.

    Supply either a PKCS#12 bundle (what most iSHARE CAs hand out) or a PEM certificate
    chain plus its private key. The key goes straight into the virtual connector's vault -
    the hub never stores it.
    """
    client_id: Optional[str] = Field(
        None,
        max_length=128,
        description=(
            "iSHARE party id (EORI). Read from the certificate's subject serialNumber, or its "
            "organizationIdentifier, when omitted; supply it to have the upload checked against the "
            "serialNumber, to override the organizationIdentifier, or when the certificate has neither."
        ),
    )
    certificate_chain_pem: Optional[str] = Field(
        None, max_length=131072, description="PEM certificate chain, leaf first (reordered if not)."
    )
    private_key_pem: Optional[str] = Field(
        None, max_length=32768, description="PEM private key belonging to the leaf certificate."
    )
    private_key_password: Optional[str] = Field(
        None, max_length=256, description="Passphrase, when the PEM private key is encrypted."
    )
    pkcs12_base64: Optional[str] = Field(
        None, max_length=524288, description="Base64 of a .p12/.pfx bundle, instead of the PEM pair."
    )
    pkcs12_password: Optional[str] = Field(None, max_length=256, description="Password of the PKCS#12 bundle.")

    @field_validator("client_id")
    @classmethod
    def _strip_client_id(cls, v: Optional[str]) -> Optional[str]:
        return v.strip() or None if v else None

    @model_validator(mode="after")
    def _exactly_one_form(self):
        has_pem = bool(self.certificate_chain_pem and self.private_key_pem)
        if self.pkcs12_base64 and has_pem:
            raise ValueError("Supply either a PKCS#12 bundle or a PEM pair, not both")
        if not self.pkcs12_base64 and not has_pem:
            raise ValueError("Supply a PKCS#12 bundle, or both certificate_chain_pem and private_key_pem")
        return self


class VirtualConnectorRegistrationRequest(BaseModel):
    """Self-registration into the dataspace-provided virtual connector.

    The participant only chooses `login` - it becomes the participant context id
    and the last segment of the DID (did:web:<virtual-ih>:<login>).
    """
    login: str = Field(
        ...,
        min_length=1,
        max_length=128,
        description="Participant context id / DID last segment. Letters, digits, '.', '_', '-'.",
    )
    visible_in_catalog: bool = Field(
        False,
        description="Register the connector in the Federated Catalog (DSP URL is constructed automatically).",
    )
    ishare: Optional["IShareIdentityRequest"] = Field(
        None,
        description=(
            "Optional iSHARE identity for the connector. Left unset, the connector inherits the host "
            "party and is not a party of its own in the Participant Registry."
        ),
    )

    @field_validator("login")
    @classmethod
    def _valid_login(cls, v: str) -> str:
        v = v.strip()
        if not re.fullmatch(r"[A-Za-z0-9._-]+", v):
            raise ValueError("login may contain only letters, digits, '.', '_' and '-'")
        return v


class FcTargetDeleteRequest(BaseModel):
    """Remove one entry from the Federated Catalog.

    The DID travels in the body, not the path: a did:web with a port carries a literal
    %3A that a path segment would percent-decode away.
    """
    participant_id: str = Field(..., min_length=1, description="Catalog entry id (the connector's DID)")

    @field_validator("participant_id")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("participant_id must not be blank")
        return v


class DataProcessorClaimsRequest(BaseModel):
    """User-declared claims embedded in the DataProcessorCredential (unverified for now)."""
    region: str = Field(..., description="Where the connector and its storage run: ISO 3166-1 alpha-2 code or EU")
    purpose: str = Field(..., description="Purpose of data processing: W3C DPV IRI, e.g. https://w3id.org/dpv#ScientificResearch")

    # Policies compare these literally, so a value outside the vocabulary would never match.
    @field_validator("region")
    @classmethod
    def _known_region(cls, v: str) -> str:
        if v not in REGIONS:
            raise ValueError("region must be an ISO 3166-1 alpha-2 code or EU, in upper case")
        return v

    @field_validator("purpose")
    @classmethod
    def _known_purpose(cls, v: str) -> str:
        if v not in PURPOSES:
            raise ValueError(f"purpose must be one of {', '.join(PURPOSES)}")
        return v


class IssueVcRequest(BaseModel):
    """Issue VCs for one of the participant's registered connectors."""
    connector_id: str = Field(..., description="ID of the registered connector to issue VCs for")
    credential_types: List[CredentialType] = Field(
        default_factory=lambda: ["MembershipCredential"],
        description="Credential types to issue (at least one required)",
    )
    claims: Optional[DataProcessorClaimsRequest] = Field(
        None, description="Required when DataProcessorCredential is requested"
    )

    @model_validator(mode="after")
    def _claims_required_for_dataprocessor(self):
        if "DataProcessorCredential" in self.credential_types and self.claims is None:
            raise ValueError("claims (region, purpose) are required when requesting a DataProcessorCredential")
        return self


class PushVcRequest(BaseModel):
    """Push an already-issued VC to the participant's Identity Hub (key is used transiently, never stored)."""
    identity_hub_identity_url: str = Field(..., description="Identity Hub identity API URL")
    identity_hub_api_key: str = Field(..., description="Identity Hub super-user API key")


class ListIhCredentialsRequest(BaseModel):
    """List the credentials stored in a connector's Identity Hub (key is used transiently, never stored)."""
    connector_id: str = Field(..., description="ID of the registered connector whose Identity Hub to query")
    identity_hub_identity_url: str = Field(..., description="Identity Hub identity API URL")
    identity_hub_api_key: str = Field(..., description="Identity Hub super-user API key")


class IdentityHubAccessRequest(BaseModel):
    """Identity Hub of an own connector (key is used transiently, never stored); the hub uses its own access for managed connectors."""
    identity_hub_identity_url: Optional[str] = Field(None, description="Identity Hub identity API URL")
    identity_hub_api_key: Optional[str] = Field(None, description="Identity Hub super-user API key")


class DeleteCredentialRequest(IdentityHubAccessRequest):
    resource_id: str = Field(..., min_length=1, max_length=200, description="Identity Hub id of the credential to delete")


IshareCredentialType = Literal["TrustedParticipantCredential", "PartyIdCredential", "FrameworkComplianceCredential"]


class OrderCredentialsRequest(IdentityHubAccessRequest):
    """Order credentials of this data space for a connector: iSHARE types through its Identity Hub, the others from the hub."""
    credential_types: List[str] = Field(..., min_length=1)
    claims: Optional[DataProcessorClaimsRequest] = Field(None, description="Required when DataProcessorCredential is ordered")

    @field_validator("credential_types")
    @classmethod
    def _used_in_this_dataspace(cls, v: List[str]) -> List[str]:
        unknown = [t for t in v if t not in participant_credentials()]
        if unknown:
            raise ValueError(f"not used in this data space: {', '.join(unknown)}")
        return v

    @model_validator(mode="after")
    def _claims_required_for_dataprocessor(self):
        if "DataProcessorCredential" in self.credential_types and self.claims is None:
            raise ValueError("claims (region, purpose) are required when ordering a DataProcessorCredential")
        return self


class OrderedCredential(BaseModel):
    type: IshareCredentialType
    holder_pid: str
    known_credential_ids: List[str] = Field(default_factory=list, description="Ids of the credentials of this type held before the order")


class OrderStatusRequest(IdentityHubAccessRequest):
    orders: List[OrderedCredential] = Field(..., min_length=1, max_length=10)


class InsertVcRequest(BaseModel):
    connector_did: str = Field(..., description="DID of participant owning the connector")
    participant_context_id: str = Field(..., description="Participant context ID (GUID) used in the Identity Hub")
    connector_dsp_url: str = Field(..., description="Connector DSP protocol URL (for FC target node registration)")
    identity_hub_identity_url: str = Field(..., description="Identity Hub identity API URL")
    identity_hub_api_key: Optional[str] = Field(None, description="Identity Hub super-user API key (omit to skip IH push)")


class RegistrationCreateRequest(BaseModel):
    """Request model for public self-registration (company info only, no infra details)."""
    name: str = Field(..., description="Company short name")
    full_name: str = Field(..., description="Company full legal name")
    VAT_number: str = Field(..., description="Company VAT number")
    email: EmailStr = Field(..., description="Contact email for the registering employee")
    location: LocationRequest = Field(..., description="Company address")


class ParticipantCreateRequest(BaseModel):
    """Request model for creating a new participant."""
    name: str = Field(..., description="Participant name")
    full_name: str = Field(..., description="Participant full name")
    VAT_number: str = Field(..., description="Participant VAT number")
    email: EmailStr = Field(..., description="Participant contact email")
    location: LocationRequest = Field(None, description="Location info")
    data_space_components: InsertVcRequest = Field(..., description="Data Space Components")

class ParticipantUpdateRequest(BaseModel):
    id: str = Field(..., description="Participant UUID")
    identity_hub_url: AnyHttpUrl = Field(..., description="Participant connector protocol URL")
    name: str = Field(..., description="Participant name")
    full_name: str = Field(None, description="Participant full name")
    VAT_number: str = Field(None, description="Participant VAT number")
    email: EmailStr = Field(..., description="Participant contact email")
    location: LocationRequest = Field(None, description="Location info")
    connector: ConnectorRequest = Field(..., description="Participant connector info")


class GenerateVcRequest(BaseModel):
    """Request model for VC creation dedicated to single user."""
    connector_did: str = Field(..., description="DID of participant owning the connector")
    participant_context_id: str = Field(..., description="Participant context ID used in the Identity Hub")
    vc_format: str = Field(..., description="vc format")
    credential_types: List[IssuableCredentialType] = Field(..., description="Credential types to generate")
    claims_by_type: Dict[str, Dict[str, Any]] = Field(default_factory=dict, description="Prebuilt claims per credential type")