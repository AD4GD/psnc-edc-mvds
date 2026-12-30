"""Separation of duties (2.2, 11.2). Every request names a record that does not exist, so that a missing check changes nothing."""

import pytest

NOBODY = "00000000-0000-4000-8000-000000000000"

DECISION = ("POST", f"/applications/{NOBODY}/decision")
CHECK = ("PUT", f"/applications/{NOBODY}/checks/existence")
APPOINTMENT_END = ("POST", f"/appointments/{NOBODY}/end")
EXTERNAL_ISSUER = ("DELETE", f"/trusted-issuers/external/{NOBODY}")
MEASURE = ("POST", f"/participants/{NOBODY}/measures")
REVOCATION = ("POST", f"/credentials/{NOBODY}/revocation")

REFUSED = {
    "steering": [DECISION, CHECK],
    "admission": [CHECK, APPOINTMENT_END, EXTERNAL_ISSUER],
    "issuer": [DECISION, APPOINTMENT_END, EXTERNAL_ISSUER, MEASURE],
    "consumer": [DECISION, CHECK, APPOINTMENT_END, EXTERNAL_ISSUER, MEASURE, REVOCATION],
}


@pytest.mark.parametrize("name, method, path", [
    pytest.param(name, method, path, id=f"{name}-{path.replace(NOBODY, 'x').strip('/')}") for name, calls in REFUSED.items() for method, path in calls])
def test_function_is_refused_to_others(hub, account, name, method, path):
    r = hub.request(method, path, account(name), json={})
    assert r.status_code == 403, f"HTTP {r.status_code}: {r.text[:200]}"


@pytest.mark.parametrize("name, function", [("steering", "steering"), ("admission", "admission")])
def test_authority_accounts_hold_one_function_each(hub, account, name, function):
    """2.2: the functions are separate, so one person should not hold them all."""
    session = hub.get("/session", account(name))
    assert session["functions"] == [function] and "governingAuthority" in session["roles"]


def test_participant_sees_its_own_records_only(hub, account):
    session = hub.get("/session", account("consumer"))
    assert [p["id"] for p in hub.all("/participants", account("consumer"))] == [session["participantId"]]
    assert {c["holderId"] for c in hub.all("/credentials", account("consumer"))} <= {session["participantId"]}
