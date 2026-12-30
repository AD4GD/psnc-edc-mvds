"""The MembershipCredential of two active participants, its status and the conformance test."""

import json
from datetime import datetime, timedelta

import pytest
from jsonschema import Draft202012Validator

from trust import MIN_STATUS_LIST_BITS, VC_JWT, is_set, status_bits


@pytest.fixture(params=["provider", "consumer"])
def holder(request, hub, account):
    """(account, participant id, valid MembershipCredential)"""
    caller = account(request.param)
    participant_id = hub.get("/session", caller)["participantId"]
    valid = hub.all("/credentials?type=MembershipCredential&status=valid", caller)
    assert len(valid) == 1, f"{len(valid)} valid MembershipCredentials"
    return caller, participant_id, valid[0]


def test_membership_states_what_the_framework_defines(holder, schemas):
    """10.1, 10.3: the schema refuses every further claim, such as a declared purpose or region."""
    credential = holder[2]
    schema = json.loads((schemas / "MembershipCredential.schema.json").read_text(encoding="utf-8"))
    subject = {"$defs": schema["$defs"], **schema["properties"]["credentialSubject"]}
    Draft202012Validator(subject).validate({"id": credential["holderDid"], **credential["claims"]})


def test_membership_comes_from_a_trusted_issuer(holder, trusted_issuers):
    """9.3"""
    credential = holder[2]
    trusted = {i["did"]: i["credentialTypes"] for i in trusted_issuers["credentialSubject"]["issuers"]}
    # the issuer's own membership comes from the governing authority (1.2)
    assert "MembershipCredential" in trusted.get(credential["issuerDid"], []) or credential["issuerDid"] == trusted_issuers["issuer"]


def test_membership_is_valid_for_the_agreed_time(holder, hub):
    """10.4"""
    credential, validity = holder[2], hub.get("/profile")["timing"]["membershipValidity"]
    assert validity["unit"] == "months"
    start, end = (datetime.fromisoformat(credential[k].replace("Z", "+00:00")) for k in ("validFrom", "validUntil"))
    assert end - start <= timedelta(days=31 * validity["value"])
    assert credential["delivery"] == "delivered", "the wallet does not hold it yet"


def test_membership_has_a_status_that_can_be_checked(holder, hub, did_web):
    """10.6"""
    credential = holder[2]
    assert {e["purpose"] for e in credential["statusEntries"]} == {"revocation", "suspension"}
    for entry in credential["statusEntries"]:
        # by the path, since the list has to be reachable where the hub is under test
        r = hub.request("GET", f"/status-lists/{entry['statusListId']}", headers={"Accept": VC_JWT})
        assert r.status_code == 200 and entry["statusListCredential"].endswith(f"/status-lists/{entry['statusListId']}")
        status_list = did_web.verify(r.text)
        assert status_list["issuer"] == credential["issuerDid"]
        assert status_list["credentialSubject"]["statusPurpose"] == entry["purpose"]
        bits = status_bits(status_list)
        assert len(bits) * 8 >= MIN_STATUS_LIST_BITS and not is_set(bits, entry["index"])


def test_conformance_test_passes(holder, hub):
    """4.1; the hub negotiates for a hosted participant, any other has to negotiate the test offering first."""
    caller, participant_id, _ = holder
    result = hub.call("POST", f"/participants/{participant_id}/conformance-tests", caller)
    assert {c["id"] for c in result["checks"]} == {"didResolves", "walletPresents", "catalogueAnswers", "unauthenticatedRejected"}
    assert [c for c in result["checks"] if not c["passed"]] == []
