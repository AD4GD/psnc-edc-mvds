"""API v2 foundations: mounting, errors, paging, session, profile. No database needed."""
import re
from datetime import datetime, timezone
from unittest.mock import patch

import pytest
from api.v2.app import app as api_v2
from api.v2.clock import add_working_days
from api.v2.paging import Paging, paging
from api.v2.profile import profile
from api.v2.schemas import DataSpaceProfile
from api.v2.session import optional_session, session_from_claims
from pydantic import ValidationError

from .conftest import user

CONTRACT_TIMING_KEYS = {
    "admissionDecision",
    "changeReporting",
    "withdrawalNotice",
    "remedyPeriod",
    "appealPeriod",
    "membershipValidity",
    "delegationValidity",
    "statusUpdate",
    "emergencySuspension",
    "appointedRoleReview",
    "incidentReporting",
}


@pytest.mark.asyncio
async def test_the_profile_is_the_ceads_profile_with_provisional_annex_b_values(api):
    response = await api.get("/profile")

    assert response.status_code == 200
    profile = response.json()
    assert profile["dataSpace"] == {"id": "ceads", "name": "Common European Agricultural Data Space"}
    assert profile["naturalPersons"] == {
        "admitted": True,
        "onlyThroughCommunity": True,
        "description": "Farmers and other natural persons with a registered agricultural activity.",
    }
    assert profile["communityRegistration"] == {"enabled": True, "repeatedChecks": ["existence"]}
    assert profile["catalogue"] == {"enabled": True, "visibleToVisitors": False}
    assert profile["didMethods"] == ["web"]
    assert profile["acceptedCredentials"][0]["schema"].endswith("DataSharingInitiativeCredential.schema.json")
    assert profile["acceptedCredentials"][0]["maxValidityMonths"] is None
    assert profile["timing"]["admissionDecision"] == {"value": 10, "unit": "workingDays", "provisional": True}
    assert CONTRACT_TIMING_KEYS <= set(profile["timing"])
    assert len(profile["timing"]) == 26
    assert all(v["provisional"] for v in [*profile["timing"].values(), *profile["serviceLevels"].values()])


@pytest.mark.asyncio
async def test_the_profile_follows_ptf_0_2(api):
    profile = (await api.get("/profile")).json()

    assert (profile["coreVersion"], profile["profileVersion"]) == ("0.2", "0.2")
    assert profile["delegation"] == {"enabled": False}
    access = profile["accessAuthorization"]
    assert (access["enabled"], access["passingOn"]) == (True, True)
    assert access["mechanisms"] == ["policy", "registry", "credential"]
    assert access["issuers"] == "Central CEADS issuer (PCSS)"
    assert access["service"].startswith("The Data Space Hub operated by PCSS")
    assert "authorizationValidity" in profile["timing"]
    assert [case["name"][:5] for case in profile["useCases"]] == ["IP-01", "IP-02", "IP-03", "IP-04", "IP-05", "IP-06"]
    assert profile["useCases"][2] == {
        "name": "IP-03 Request and approval access",
        "whoMayObtain": ["onRequest"],
        "howDataMoves": ["delivery"],
    }


@pytest.mark.parametrize(
    "case, module",
    [
        ({"name": "Approval", "whoMayObtain": ["onRequest"], "howDataMoves": ["delivery"]}, "access authorization (P28)"),
        (
            {"name": "Advisor", "whoMayObtain": ["members"], "onWhoseBehalf": ["delegated"], "howDataMoves": ["delivery"]},
            "delegation (P23)",
        ),
    ],
)
def test_a_use_case_needs_the_module_it_relies_on(case, module):
    ceads = profile().model_dump(by_alias=True)
    ceads["accessAuthorization"]["enabled"] = False
    ceads["useCases"] = [case]

    with pytest.raises(ValidationError, match=re.escape(module)):
        DataSpaceProfile.model_validate(ceads)


@pytest.mark.parametrize("missing, message", [({"mechanisms": []}, "at least one permitted mechanism"), ({"issuers": None}, "needs an issuer")])
def test_enabled_access_authorization_is_complete(missing, message):
    ceads = profile().model_dump(by_alias=True)
    ceads["accessAuthorization"].update(missing)

    with pytest.raises(ValidationError, match=message):
        DataSpaceProfile.model_validate(ceads)


@pytest.mark.asyncio
async def test_the_profile_carries_every_parameter(api):
    profile = (await api.get("/profile")).json()

    for key in (
        "governingAuthority", "functions", "representation", "eligibility", "assuranceLevels", "acceptedIdentifiers",
        "issuers", "acceptedCredentials", "policyConstraints", "metadata", "standards", "superiorRules", "governingLaw",
        "regulation", "costs", "fees", "continuation", "recognisedDataSpaces", "externalEvidence", "useCases",
        "delegation", "accessAuthorization", "didMethods", "naturalPersons", "communityRegistration", "catalogue",
    ):
        assert key in profile, key
    assert profile["fees"] is None


@pytest.mark.asyncio
async def test_the_accession_agreement(api):
    response = await api.get("/accession-agreement")

    assert response.status_code == 200
    assert response.json()["version"] == "0.2-draft"
    assert response.json()["publishedAt"] == "2026-12-21T00:00:00.000Z"
    assert "core 0.2 and the CEADS profile 0.2" in response.json()["text"][1]
    assert len(response.json()["text"]) == 5


@pytest.mark.asyncio
async def test_the_session_needs_a_signed_in_user(api):
    response = await api.get("/session")

    assert response.status_code == 401
    assert response.json() == {"code": "unauthenticated", "message": "Sign in to continue."}


@pytest.mark.asyncio
async def test_the_session_leaves_out_the_ids_the_user_does_not_have(api):
    api.sign_in(user("applicant", application_id="a-1"))

    response = await api.get("/session")

    assert response.status_code == 200
    assert response.json() == {
        "user": {"id": "user-applicant", "name": "Test applicant", "email": "applicant@example.org"},
        "roles": ["applicant"],
        "functions": [],
        "applicationId": "a-1",
    }


def test_the_session_comes_from_the_realm_roles_and_attributes():
    session = session_from_claims(
        {
            "sub": "kc-1",
            "name": "Maria Jansen",
            "email": "maria@example.org",
            "realm_access": {"roles": ["governing-authority", "admission-function", "steering-function", "offline_access", "admin"]},
            "participant_id": "p-7",
            "application_id": "",
        }
    )

    assert session.roles == ["governingAuthority"]
    assert session.functions == ["steering", "admission"]
    assert session.participant_id == "p-7"
    assert session.application_id is None
    assert session.user.name == "Maria Jansen"


@pytest.mark.asyncio
async def test_an_expired_token_is_refused(api):
    api_v2.dependency_overrides.pop(optional_session)
    with patch("api.v2.session.keycloak_service.introspect_token", side_effect=ValueError("Inactive token")):
        response = await api.client.get("/api/v2/session", headers={"Authorization": "Bearer expired"})

    assert response.status_code == 401
    assert response.json()["message"] == "Your session has expired. Sign in again."


@pytest.mark.asyncio
async def test_a_valid_token_is_introspected(api):
    api_v2.dependency_overrides.pop(optional_session)
    claims = {"active": True, "sub": "kc-2", "email": "a@example.org", "realm_access": {"roles": ["applicant"]}, "application_id": "a-1"}
    with patch("api.v2.session.keycloak_service.introspect_token", return_value=claims) as introspect:
        response = await api.client.get("/api/v2/session", headers={"Authorization": "Bearer good"})

    introspect.assert_called_once_with("good")
    assert response.json()["roles"] == ["applicant"]
    assert response.json()["applicationId"] == "a-1"


@pytest.mark.asyncio
async def test_an_unreachable_identity_provider_is_not_reported_as_a_bad_token(api):
    api_v2.dependency_overrides.pop(optional_session)
    with patch("api.v2.session.keycloak_service.introspect_token", side_effect=ConnectionError()):
        response = await api.client.get("/api/v2/session", headers={"Authorization": "Bearer good"})

    assert response.status_code == 503


@pytest.mark.asyncio
async def test_errors_have_a_code_and_a_message(api):
    missing = await api.get("/no-such-endpoint")
    wrong_method = await api.client.delete("/api/v2/profile")
    invalid = await api.get("/directory?entityType=robot")

    assert missing.status_code == 404 and missing.json()["code"] == "notFound"
    assert wrong_method.status_code == 405 and wrong_method.json()["code"] == "methodNotAllowed"
    assert invalid.status_code == 422 and invalid.json()["code"] == "invalid"
    assert invalid.json()["message"].startswith("The request is not valid: entityType")


@pytest.mark.asyncio
async def test_v1_is_still_served_beside_v2(api):
    response = await api.client.get("/api/v1/auth/me")

    assert response.status_code == 401


@pytest.mark.asyncio
async def test_v2_publishes_its_own_openapi_description(api):
    docs = await api.get("/docs")
    description = (await api.get("/openapi.json")).json()

    assert docs.status_code == 200
    assert "/api/v2/openapi.json" in docs.text
    assert {"/profile", "/session", "/applications", "/applications/{application_id}/decision"} <= set(description["paths"])


def test_paging_is_clamped_like_the_portal_mock():
    assert paging(offset=-5, limit=1000) == Paging(offset=0, limit=100)
    assert paging(offset=10, limit=0) == Paging(offset=10, limit=1)
    assert paging() == Paging(offset=0, limit=25)


def test_working_days_skip_weekends():
    friday = datetime(2026, 12, 11, 9, 30, tzinfo=timezone.utc)

    assert add_working_days(friday, 1) == datetime(2026, 12, 14, 9, 30, tzinfo=timezone.utc)
    assert add_working_days(friday, 10) == datetime(2026, 12, 25, 9, 30, tzinfo=timezone.utc)
