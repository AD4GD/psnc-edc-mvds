"""A suspension takes effect at the other connectors and ends when it is lifted (3.7, 10.6, 12.8)."""

import pytest
import requests

from dataspace_client import jsonld_get, jsonld_value, poll
from trust import VC_JWT, catalogue_status, direct_offer, is_set, status_bits

pytestmark = pytest.mark.measures
OPEN = {"permission": [{"action": "use"}], "prohibition": [{"action": "use"}]}


def membership(hub, caller) -> dict:
    newest = hub.all("/credentials?type=MembershipCredential", caller)
    return next(c for c in newest if c["status"] in ("valid", "suspended"))


def suspended_in_the_list(hub, did_web, credential: dict) -> bool:
    entry = next(e for e in credential["statusEntries"] if e["purpose"] == "suspension")
    r = hub.request("GET", f"/status-lists/{entry['statusListId']}", headers={"Accept": VC_JWT})
    return is_set(status_bits(did_web.verify(r.text)), entry["index"])


class RunningTransfer:
    def __init__(self, consumer, target: dict, timeouts: dict):
        offer = direct_offer(consumer, target)
        agreement = consumer.negotiate(offer, timeouts["negotiation_seconds"])
        self.consumer = consumer
        self.id = consumer.start_transfer(offer["counter_party_address"], agreement, timeouts["transfer_seconds"])
        edr = consumer.call("GET", f"/edrs/{self.id}/dataaddress")
        self.endpoint, self.token = (jsonld_value(jsonld_get(edr, key)) for key in ("endpoint", "authorization"))

    def state(self) -> str:
        return self.consumer.transfer_state(self.id)

    def data_status(self) -> int:
        return requests.get(self.endpoint, headers={"Authorization": self.token}, timeout=60).status_code


def test_suspended_member_is_refused_until_the_suspension_is_lifted(hub, account, participant, did_web, offers, settings):
    admission, member, connector = account("admission"), account("consumer"), participant("consumer")
    participant_id = hub.get("/session", member)["participantId"]
    if hub.get(f"/participants/{participant_id}", admission)["status"] != "active":
        pytest.skip("the consumer is not an active participant")
    target = offers.publish(OPEN, OPEN)
    timeout = settings["timeouts"]["status_seconds"]
    assert catalogue_status(connector, target) == 200
    transfer = RunningTransfer(connector, target, settings["timeouts"])
    assert transfer.data_status() == 200

    measure = hub.call("POST", f"/participants/{participant_id}/measures", admission,
                       {"type": "suspension", "breach": "Framework check, lifted by the same run.", "emergency": False})
    try:
        assert hub.get(f"/participants/{participant_id}", admission)["status"] == "suspended"
        assert membership(hub, member)["status"] == "suspended"
        assert suspended_in_the_list(hub, did_web, membership(hub, member))
        # connectors keep a downloaded status list, for 15 minutes by default
        poll("the suspended member to be refused", lambda: catalogue_status(connector, target) != 200, timeout, interval=10)
        poll("the running transfer to end", lambda: transfer.state() == "TERMINATED",
             settings["timeouts"]["running_transfer_seconds"], interval=10)
        assert transfer.data_status() in (401, 403)
    finally:
        hub.call("POST", f"/measures/{measure['id']}/lift", admission, {"reason": "End of the framework check."})
    assert membership(hub, member)["status"] == "valid"
    assert not suspended_in_the_list(hub, did_web, membership(hub, member))
    poll("the member to be accepted again", lambda: catalogue_status(connector, target) == 200, timeout, interval=10)
