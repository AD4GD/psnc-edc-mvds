"""FederatedCatalogCredential: issued to the Federated Catalog only, typed with its own type only."""
import json
from unittest.mock import AsyncMock, patch

import pytest
from pydantic import ValidationError

from api.core.settings import FederatedCatalogSettings as FCS
from api.models.dto.requests import GenerateVcRequest, IssueVcRequest
from api.services.app.fc_credential_service import fc_credential_service
from api.services.app.vc_generator_service import (
    DATAPROCESSOR_CREDENTIAL,
    FEDERATED_CATALOG_CREDENTIAL,
    FEDERATED_CATALOG_CREDENTIAL_TYPES,
    MEMBERSHIP_CREDENTIAL,
    vc_generator_service,
)
from api.services.app.vc_saver_service import vc_saver_service

CATALOG_CREDENTIAL_TYPES = ["VerifiableCredential", FEDERATED_CATALOG_CREDENTIAL]


@pytest.fixture
def vault():
    with patch("api.services.app.vc_generator_service.vault_service") as vault, \
            patch("api.services.app.vc_generator_service.status_list_service.allocate", AsyncMock(return_value=0)):
        vault.get_public_key.return_value = {"version": 1}
        vault.make_jwt = AsyncMock(return_value="header.payload.signature")
        yield vault


def generate(*credential_types) -> GenerateVcRequest:
    return GenerateVcRequest(connector_did="did:web:fc", participant_context_id="authority",
                             vc_format="VC1_0_JWT", credential_types=list(credential_types))


def held(*types) -> dict:
    """An entry of the Identity Hub's credential listing."""
    return {"state": 500, "verifiableCredential": {"credential": {"type": ["VerifiableCredential", *types]}}}


def test_participants_cannot_request_it():
    with pytest.raises(ValidationError):
        IssueVcRequest(connector_id="connector", credential_types=[FEDERATED_CATALOG_CREDENTIAL])


@pytest.mark.asyncio
async def test_the_generator_refuses_it_by_default(vault):
    with pytest.raises(ValueError, match=FEDERATED_CATALOG_CREDENTIAL):
        await vc_generator_service.create_vc_set(generate(FEDERATED_CATALOG_CREDENTIAL))


@pytest.mark.asyncio
async def test_it_is_typed_only_as_the_catalog_credential(vault):
    [(manifest, credential_type)] = await vc_generator_service.create_vc_set(
        generate(FEDERATED_CATALOG_CREDENTIAL), allowed_types=FEDERATED_CATALOG_CREDENTIAL_TYPES)

    assert credential_type == FEDERATED_CATALOG_CREDENTIAL
    assert manifest["verifiableCredentialContainer"]["credential"]["type"] == CATALOG_CREDENTIAL_TYPES
    assert vault.make_jwt.call_args.args[0]["vc"]["type"] == CATALOG_CREDENTIAL_TYPES


@pytest.mark.asyncio
async def test_a_catalog_holding_the_participant_credentials_gets_it(vault):
    holding = [held(MEMBERSHIP_CREDENTIAL), held(DATAPROCESSOR_CREDENTIAL)]
    with patch.object(fc_credential_service, "list_credentials", AsyncMock(return_value=holding)), \
            patch.object(vc_saver_service, "push_to_identity_hub", AsyncMock()) as push:
        result = await fc_credential_service.ensure_credentials()

    assert result["issued"] == [FEDERATED_CATALOG_CREDENTIAL]
    pushed = json.loads(push.call_args.args[0])
    assert pushed["verifiableCredentialContainer"]["credential"]["type"] == CATALOG_CREDENTIAL_TYPES
    # the same claims as the catalog's MembershipCredential, so membership constraints read it alike
    assert vault.make_jwt.call_args.args[0]["vc"]["credentialSubject"]["membershipType"] == "FullMember"


@pytest.mark.asyncio
async def test_a_catalog_holding_it_gets_nothing_new(vault):
    holding = [held(MEMBERSHIP_CREDENTIAL), held(DATAPROCESSOR_CREDENTIAL),
               held(FEDERATED_CATALOG_CREDENTIAL)]
    with patch.object(fc_credential_service, "list_credentials", AsyncMock(return_value=holding)), \
            patch.object(vc_saver_service, "push_to_identity_hub", AsyncMock()) as push:
        result = await fc_credential_service.ensure_credentials()

    assert result["issued"] == []
    push.assert_not_called()


@pytest.mark.asyncio
async def test_an_ishare_catalog_gets_only_its_own_credential(vault):
    """SAGE must not issue membership to the catalog: the dataspace config narrows the set."""
    with patch.object(FCS, "credential_types", [FEDERATED_CATALOG_CREDENTIAL]), \
            patch.object(fc_credential_service, "_list_credentials_provisioning", AsyncMock(return_value=[])), \
            patch.object(vc_saver_service, "push_to_identity_hub", AsyncMock()) as push:
        result = await fc_credential_service.ensure_credentials()

    assert result["issued"] == [FEDERATED_CATALOG_CREDENTIAL]
    assert len(push.call_args_list) == 1
    pushed = json.loads(push.call_args.args[0])
    assert pushed["verifiableCredentialContainer"]["credential"]["type"] == CATALOG_CREDENTIAL_TYPES
