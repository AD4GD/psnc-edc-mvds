"""Wire models for the connector's TransferProcessStarted callback.

Field aliases are the EDC JSON-LD property IRIs; renaming anything here changes
the accepted callback shape, which is frozen by openapi.yaml (P3).
"""
from typing import List, Optional

from pydantic import BaseModel, Field


class DataAddressProperties(BaseModel):
    type: str = Field(..., alias="https://w3id.org/edc/v0.0.1/ns/type")
    endpoint: str = Field(..., alias="https://w3id.org/edc/v0.0.1/ns/endpoint")
    auth_type: str = Field(..., alias="https://w3id.org/edc/v0.0.1/ns/authType")
    endpoint_type: str = Field(..., alias="https://w3id.org/edc/v0.0.1/ns/endpointType")
    authorization: str = Field(..., alias="https://w3id.org/edc/v0.0.1/ns/authorization")


class DataAddress(BaseModel):
    properties: DataAddressProperties


class CallbackAddress(BaseModel):
    uri: str
    events: List[str]
    transactional: bool
    auth_key: Optional[str] = Field(None, alias="authKey")
    auth_code_id: Optional[str] = Field(None, alias="authCodeId")


class Payload(BaseModel):
    transfer_process_id: str = Field(..., alias="transferProcessId")
    callback_addresses: List[CallbackAddress] = Field(..., alias="callbackAddresses")
    asset_id: str = Field(..., alias="assetId")
    type: str
    contract_id: str = Field(..., alias="contractId")
    data_address: DataAddress = Field(..., alias="dataAddress")


class TransferProcessStarted(BaseModel):
    id: str
    at: int
    payload: Payload
    type: str
