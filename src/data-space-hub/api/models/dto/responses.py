from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from uuid import UUID

from api.models.db.registration_request import RegistrationStatus
from pydantic import AnyHttpUrl, BaseModel, Field, JsonValue, field_validator
import json
import ast

class SimpleMessageResponse(BaseModel):
    """Response model for simple messages."""

    message: str


class ErrorResponse(BaseModel):
    """Response model for errors."""

    error: str
    detail: Optional[str] = None


class LocationResponse(BaseModel):
    """Response model for location"""

    id: str
    country: str  # ISO_CODE 3166
    city: str
    postal_code: str
    street: str
    building_number: str
    created_at: Optional[datetime] = Field(...)
    updated_at: Optional[datetime] = Field(...)


class ConnectorResponse(BaseModel):
    id: str
    did: str
    protocol_url: AnyHttpUrl
    name: Optional[str] = None
    created_at: Optional[datetime] = Field(...)
    updated_at: Optional[datetime] = Field(...)


class ParticipantResponse(BaseModel):
    """Response model for participant information."""
    id: str
    name: str
    full_name: str
    VAT_number: str
    email: str
    # None for participants auto-provisioned from an external login (e.g. iSHARE).
    location_id: Optional[str] = None
    location: Optional[LocationResponse] = None

    created_at: Optional[datetime] = Field(...)
    updated_at: Optional[datetime] = Field(...)

    data_space_components: dict[str, Any]

    @field_validator("data_space_components", mode="before")
    @classmethod
    def parse_components(cls, v):
        # Already a dict -> ok
        if isinstance(v, dict):
            return v

        # If it is a string, try JSON first, then python-literal dict
        if isinstance(v, str):
            s = v.strip()

            # 1) Try proper JSON
            try:
                return json.loads(s)
            except Exception:
                pass

            # 2) Try python dict literal string: "{'a': 1}"
            try:
                parsed = ast.literal_eval(s)
            except Exception as e:
                raise ValueError(f"data_space_components is not valid JSON or python dict literal: {e}")

            if not isinstance(parsed, dict):
                raise ValueError("data_space_components must be an object/dict")

            return parsed

        raise ValueError("data_space_components must be dict or string")

class IShareIdentityInfo(BaseModel):
    """The iSHARE party a managed connector acts as. The key and certificate stay in the
    virtual connector's vault, so only what identifies them is returned."""
    client_id: str
    certificate_subject: Optional[str] = None
    certificate_expires_at: Optional[str] = None


class IShareIdentityResponse(BaseModel):
    """Result of storing or replacing a managed connector's iSHARE identity."""
    message: str
    ishare: Optional[IShareIdentityInfo] = None


class VirtualConnectorRegistrationResponse(BaseModel):
    """Result of self-registering into the dataspace virtual connector.
    The connector password is emailed to the participant, never returned/stored."""
    message: str
    connector_id: str
    did: str
    participant_context_id: str
    keycloak_username: str
    sts_secret_alias: str
    visible_in_catalog: bool
    dsp_endpoint: str
    credentials_emailed: bool
    credentials_emailed_to: Optional[str] = None
    dashboard_url: Optional[str] = None
    # None when the connector inherits the virtual connector's own iSHARE party.
    ishare: Optional[IShareIdentityInfo] = None


class VirtualConnectorInfoResponse(BaseModel):
    """Current virtual-connector registration for the authenticated participant."""
    registered: bool
    connector_id: Optional[str] = None
    did: Optional[str] = None
    participant_context_id: Optional[str] = None
    keycloak_username: Optional[str] = None
    sts_secret_alias: Optional[str] = None
    visible_in_catalog: Optional[bool] = None
    dsp_endpoint: Optional[str] = None
    # None when Keycloak could not be asked - distinct from False.
    password_temporary: Optional[bool] = None
    dashboard_url: Optional[str] = None
    ishare: Optional[IShareIdentityInfo] = None


class FcTargetConnectorRef(BaseModel):
    """The hub's own record for a catalog entry, when the DID matches a stored connector."""
    id: str
    name: str
    participant_id: str
    participant_name: str
    is_virtual: bool
    visible_in_catalog: bool


class FcTargetResponse(BaseModel):
    """A Federated Catalog target node, joined with the connector that owns its DID."""
    id: str
    url: Optional[str] = None
    name: Optional[str] = None
    supportedProtocols: List[str] = Field(default_factory=list)
    # None when no stored connector carries this DID - a stale or externally added entry.
    connector: Optional[FcTargetConnectorRef] = None


class FcTargetDeleteResponse(BaseModel):
    """Outcome of removing one Federated Catalog entry."""
    message: str
    participant_id: str
    removed_from_catalog: bool = Field(..., description="False when the catalog had no such entry")
    connector_id: Optional[str] = None
    connector_name: Optional[str] = None
    visibility_disabled: bool = Field(
        False, description="True when a stored connector was flipped to hidden; the connector itself is kept"
    )


class HealthResponse(BaseModel):
    """Response model for health check."""

    status: str = Literal["UP", "DOWN"]
    service: str = Field(..., description="Service name")
    version: str = Field(..., description="Service version")


class VCResponse(BaseModel):
    """Response model for VC generating"""

    vc: Dict[str, Any] = Field(..., description="Verifiable Credential issued to the user")
    type: Literal["membership", "dataprocessor"] = Field(..., description="Type of the Verifiable Credential")
    connector_token: str = Field(..., description="Token that is used by participant to check integration")


class DIDResponse(BaseModel):
    """Response model for DID document."""

    service: List[Any]
    verificationMethod: List[Dict[str, Any]]
    authentication: List[str]
    assertionMethod: List[str]
    id: str
    context: List[Any] = Field(alias="@context")


class RegistrationRequestResponse(BaseModel):
    id: UUID = Field(..., description="id")
    error_detail: str = Field("")
    status: RegistrationStatus = Field(RegistrationStatus.REQUESTED, description="current status of registration")
    email_confirmed: bool = Field(False, description="is email confirmed")
    request_form: Optional[Dict[str, Any]] = Field(None, description="submitted registration form data")
    created_at: Optional[datetime] = Field(..., description="")
    updated_at: Optional[datetime] = Field(..., description="")
