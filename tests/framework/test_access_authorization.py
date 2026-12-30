"""An access authorization through the credential mechanism, from the request to the withdrawal (12.7 and its module)."""

from datetime import datetime, timedelta, timezone

import pytest

from dataspace_client import DataspaceError, poll
from trust import direct_offer

PSNC = "https://w3id.org/psnc/policy/v1/"
OPEN = {"permission": [{"action": "use"}], "prohibition": [{"action": "use"}]}
ON_REQUEST = {**OPEN, "permission": [{"action": "use", "constraint": [
    {"leftOperand": f"{PSNC}authorization", "operator": "eq", "rightOperand": "active"}]}]}


@pytest.fixture(scope="module")
def approval(hub, account, participant):
    """Has the consumer ask for offerings and the provider approve them; what is still in force is withdrawn at the end."""
    provider, consumer = account("provider"), account("consumer")
    if "credential" not in hub.get("/profile")["accessAuthorization"]["mechanisms"]:
        pytest.skip("the profile does not permit the credential mechanism (P28)")
    provider_id = hub.get("/session", provider)["participantId"]
    hub.call("PUT", f"/participants/{provider_id}/access-mechanism", provider, {"mechanism": "credential"})
    granted = []

    def approve(*offerings: str) -> str:
        terms = {"data": {"offerings": list(offerings)}, "purpose": "Framework check.",
                 "validUntil": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()}
        request = hub.call("POST", "/access-requests", consumer, {"providerDid": participant("provider").did, **terms})
        decided = hub.call("POST", f"/access-requests/{request['id']}/decision", provider, {"outcome": "approved", **terms})
        granted.append(decided["authorizationId"])
        return granted[-1]

    yield approve
    in_force = {a["id"] for a in hub.all("/access-authorizations", provider) if a["status"] == "active"}
    for authorization in in_force.intersection(granted):
        hub.call("POST", f"/access-authorizations/{authorization}/withdrawal", provider, {"reason": "End of the framework check."})


def refused(attempt) -> bool:
    try:
        attempt()
        return False
    except DataspaceError as e:
        assert "TERMINATED" in str(e), e
        return True


def test_only_an_authorization_for_the_offering_admits(approval, offers, participant, settings):
    consumer, timeouts = participant("consumer"), settings["timeouts"]
    approved, other = (direct_offer(consumer, offers.publish(OPEN, ON_REQUEST)) for _ in range(2))
    assert refused(lambda: consumer.negotiate(approved, timeouts["negotiation_seconds"])), "a contract without an authorization"

    approval(approved["asset_id"])
    agreement = consumer.negotiate(approved, timeouts["negotiation_seconds"])
    assert consumer.pull(approved["counter_party_address"], agreement, timeouts["transfer_seconds"])["authorization"]
    assert refused(lambda: consumer.negotiate(other, timeouts["negotiation_seconds"])), "a contract for another offering"


@pytest.mark.measures
def test_no_transfer_starts_after_the_withdrawal(approval, hub, account, offers, participant, settings):
    consumer, timeouts = participant("consumer"), settings["timeouts"]
    offer = direct_offer(consumer, offers.publish(OPEN, ON_REQUEST))
    authorization = approval(offer["asset_id"])
    agreement = consumer.negotiate(offer, timeouts["negotiation_seconds"])

    hub.call("POST", f"/access-authorizations/{authorization}/withdrawal", account("provider"), {"reason": "Framework check."})

    # connectors and wallets keep a downloaded status list, for 15 minutes by default
    poll("a transfer to be refused", lambda: refused(lambda: consumer.pull(offer["counter_party_address"], agreement, timeouts["transfer_seconds"])),
         timeouts["status_seconds"], interval=10)
